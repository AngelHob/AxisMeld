# SPDX-FileCopyrightText: 2026 Blender Authors
# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-3.0-or-later

"""AxisMeld stdio tools. Run in a separate MCP SDK environment with python -I.

Adapted from mcp/blmcp/__init__.py and mcp/blmcp/tools_helpers/connection.py
at https://projects.blender.org/lab/blender_mcp
revision dbbf836ad4b1025f14a2b3b504c43903f39e0b04.
Keep FastMCP and NUL-framed single requests, replacing code generation and
environment-based routing with named actions and one pinned local instance.
"""

import json
import os
from pathlib import Path
import re
import secrets
import socket
import stat
import sys
import time
from typing import Any, Literal

_REQUEST_MAX = 1 << 20
_RESPONSE_MAX = 8 << 20
_TIMEOUT = 300.0


def _windows_private(path):
    """Validate the owner and inherited ACL created by Windows Python's mkdir(0o700)."""
    import ctypes as c
    from ctypes.wintypes import DWORD, HANDLE

    api = c.WinDLL('advapi32')
    kernel = c.WinDLL('kernel32')
    ptr = c.c_void_p
    ref = c.byref
    owner, acl, descriptor = ptr(), ptr(), ptr()
    # SE_FILE_OBJECT, OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION.
    if api.GetNamedSecurityInfoW(str(path), 1, 5, ref(owner), None, ref(acl), None, ref(descriptor)):
        return False
    token = HANDLE()
    try:
        if not owner or not acl or not api.OpenProcessToken(HANDLE(-1), 8, ref(token)):
            return False
        size = DWORD()
        api.GetTokenInformation(token, 1, None, 0, ref(size))  # TokenUser
        user = c.create_string_buffer(size.value)
        if not api.GetTokenInformation(token, 1, user, size, ref(size)):
            return False
        sid = ptr.from_buffer(user)
        if not (api.EqualSid(owner, sid) or api.IsWellKnownSid(owner, 26)):  # Elevated admin owner
            return False
        # ACL.AceCount at byte 4. Accept only ordinary allow/deny entries.
        count = c.c_ushort.from_address(acl.value + 4).value
        for index in range(count):
            ace = ptr()
            if not api.GetAce(acl, index, ref(ace)):
                return False
            kind = c.c_ubyte.from_address(ace.value).value
            if kind == 1:
                continue
            if kind != 0:
                return False
            trustee = ptr(ace.value + 8)  # ACCESS_ALLOWED_ACE.SidStart
            if (api.EqualSid(trustee, sid) or api.IsWellKnownSid(trustee, 22) or
                    api.IsWellKnownSid(trustee, 26)):
                continue  # Current user, Local System, Administrators
            # Python grants OWNER RIGHTS (S-1-3-4) instead of a named user.
            if c.string_at(trustee, 12) != bytes.fromhex('010100000000000304000000'):
                return False
        return True
    finally:
        if token:
            kernel.CloseHandle(token)
        kernel.LocalFree(descriptor)


def _check_private(path, directory):
    info = path.lstat()
    if (not (stat.S_ISDIR if directory else stat.S_ISREG)(info.st_mode) or
            (not directory and info.st_nlink != 1)):
        raise ValueError
    if os.name == 'nt':
        if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT or not _windows_private(path):
            raise ValueError
    elif info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError
    return info


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def _read_session(path):
    if not path.is_absolute() or '..' in path.parts or str(path).startswith(('\\\\', '//')):
        raise ValueError
    if os.name == 'nt' and (':' in str(path)[2:] or not re.fullmatch('[a-zA-Z]:', path.drive)):
        raise ValueError
    _check_private(path.parent, True)
    info = _check_private(path, False)
    with path.open('rb') as handle:
        opened = os.fstat(handle.fileno())
        if not os.path.samestat(info, opened):
            raise ValueError
        raw = handle.read(4097)
    if len(raw) > 4096:
        raise ValueError
    record = json.loads(raw.decode('utf8'), object_pairs_hook=_unique)
    if (not isinstance(record, dict) or record.keys() != {'version', 'instance', 'port', 'token'} or
            type(record['version']) is not int or record['version'] != 1 or
            type(record['port']) is not int or not 1 <= record['port'] <= 65535 or
            not isinstance(record['instance'], str) or not re.fullmatch('[0-9a-f]{32}', record['instance']) or
            not isinstance(record['token'], str) or not re.fullmatch('[0-9a-f]{64}', record['token'])):
        raise ValueError
    return record, (opened.st_dev, opened.st_ino, opened.st_ctime_ns)


def _exchange(port, request):
    deadline = time.monotonic() + _TIMEOUT
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(_TIMEOUT)
        sock.connect(('127.0.0.1', port))
        sock.settimeout(max(0, deadline - time.monotonic()))
        sock.sendall(request)
        buf = bytearray()
        while len(buf) < _RESPONSE_MAX:
            sock.settimeout(max(0, deadline - time.monotonic()))
            chunk = sock.recv(min(65536, _RESPONSE_MAX - len(buf)))
            if not chunk:
                break
            buf.extend(chunk)
            if b'\0' in chunk:
                if not chunk.endswith(b'\0'):
                    raise ValueError
                return json.loads(buf[:-1].decode('utf8'), object_pairs_hook=_unique)
    raise ValueError


def _encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf8')


def _validate(response, header, token, path):
    if (not isinstance(response, dict) or type(response.get('version')) is not int or
            any(response.get(k) != v for k, v in header.items())):
        raise ValueError
    if response.get('status') == 'ok':
        if response.keys() != header.keys() | {'status', 'result'}:
            raise ValueError
    elif response.get('status') == 'error':
        error = response.get('error')
        if (response.keys() != header.keys() | {'status', 'error'} or
                not isinstance(error, dict) or error.keys() != {'kind', 'message'} or
                not all(isinstance(value, str) for value in error.values())):
            raise ValueError
    else:
        raise ValueError
    # Reject non-finite numbers, unpaired surrogates and accidental session echoes.
    rendered = _encode(response).decode('utf8').casefold().replace('\\\\', '/')
    if token in rendered or path.as_posix().casefold() in rendered:
        raise ValueError


class _Client:
    def __init__(self, path):
        self._path = path
        self._record, self._identity = _read_session(path)

    def call(self, action, **params):
        header = dict(version=1, instance=self._record['instance'], id=secrets.token_hex(16))

        def error(kind, message):
            return dict(header, status='error', error=dict(kind=kind, message=message))

        params = {k: v for k, v in params.items() if v is not None or k == 'value'}
        token = self._record['token']
        try:
            if any(type(params[k]) is not int or params[k] < 0 for k in ('area', 'offset', 'limit') if k in params):
                raise ValueError
            frame = _encode(dict(header, action=action, params=params, token=token)) + b'\0'
            if len(frame) > _REQUEST_MAX:
                raise ValueError
        except (ValueError, TypeError, RecursionError):
            return error('ValueError', 'Invalid or oversized request.')
        try:
            if _read_session(self._path) != (self._record, self._identity):
                raise ValueError
        except (OSError, ValueError, RecursionError):
            return error('SessionError', 'Session unavailable or changed. Start a new client.')
        try:
            response = _exchange(self._record['port'], frame)
            _validate(response, header, token, self._path)
        except (OSError, ValueError, RecursionError):
            return error('TransportError', 'No valid response. The operation may have run. Check before retrying.')
        return response


def _server(client):
    from mcp.server.fastmcp import FastMCP
    from pydantic import ValidationError, validate_call

    actions = {}

    class AxisMeldServer(FastMCP):
        async def call_tool(self, name, arguments):
            # FastMCP normally re-parses JSON-looking strings in Any fields
            # (e.g. set(..., "null")). Preserve literal user data and reject extras.
            if name not in actions:
                raise ValueError('Unknown tool')
            try:
                return actions[name](**arguments)
            except ValidationError:
                raise ValueError('Invalid tool parameters') from None

    server = AxisMeldServer(
        'AxisMeld',
        instructions=(
            'One local AxisMeld session. Inspect permissions and areas with axismeld_session. '
            'Area indices are optional. Check status and error even for structured responses. '
            'Do not retry an operation with unknown outcome.'
        ),
    )

    def tool(fn):
        actions[fn.__name__] = validate_call(config={'strict': True})(fn)
        return server.tool()(fn)

    @tool
    def axismeld_session() -> dict[str, Any]:
        """Inspect the connected instance, application version, permissions and areas."""
        return client.call('session')

    @tool
    def axismeld_scene(area: int | None = None) -> dict[str, Any]:
        """Read the current scene, selection and mode including edit mesh counts."""
        return client.call('scene', area=area)

    @tool
    def axismeld_catalog(category: Literal['operators', 'types'] = 'operators', prefix: str = '',
                         offset: int = 0, limit: int = 100, area: int | None = None) -> dict[str, Any]:
        """List registered operators or RNA types. Limit is 1..1000."""
        return client.call('catalog', category=category, prefix=prefix, offset=offset, limit=limit, area=area)

    @tool
    def axismeld_describe(path: str, member: str | None = None, area: int | None = None) -> dict[str, Any]:
        """Inspect public operator or RNA metadata, optionally for one member."""
        return client.call('describe', path=path, member=member, area=area)

    @tool
    def axismeld_poll(path: str, area: int | None = None) -> dict[str, Any]:
        """Check operator availability in context. Requires edit or full permission."""
        return client.call('poll', path=path, area=area)

    @tool
    def axismeld_operator(path: str, kwargs: dict[str, Any] | None = None, execution: str | None = None,
                          undo: bool | None = None, area: int | None = None) -> dict[str, Any]:
        """Run an authorized bpy.ops operator. May modify the current file.
        Use arrays for enum flags. Only with full access, RNA pointer inputs accept
        {"$rna": "bpy.context.active_object"} or another public data/context reference.
        """
        return client.call('operator', path=path, kwargs=kwargs, execution=execution, undo=undo, area=area)

    @tool
    def axismeld_get(path: str, offset: int | None = None, limit: int | None = None,
                     area: int | None = None) -> dict[str, Any]:
        """Read an allowed RNA path, optionally paging a collection."""
        return client.call('get', path=path, offset=offset, limit=limit, area=area)

    @tool
    def axismeld_set(path: str, value: Any, area: int | None = None) -> dict[str, Any]:
        """Write an authorized RNA property. With full access, pass arrays for enum flags
        and {"$rna": "bpy.context.active_object"} for an RNA pointer. Use null to clear nullable pointers.
        """
        return client.call('set', path=path, value=value, area=area)

    @tool
    def axismeld_method(path: str, args: list[Any] | None = None, kwargs: dict[str, Any] | None = None,
                        area: int | None = None) -> dict[str, Any]:
        """Call an authorized RNA method. May modify the current file.
        Use arrays for enum flags and {"$rna": "bpy.context.active_object"} for RNA pointers.
        """
        return client.call('method', path=path, args=args, kwargs=kwargs, area=area)

    @tool
    def axismeld_python(code: str, area: int | None = None) -> dict[str, Any]:
        """Execute trusted Python with full local access. Requires explicit full permission."""
        return client.call('python', code=code, area=area)

    return server


def main(argv):
    if len(argv) != 2 or argv[0] != '--session':
        print('Usage: python -I mcp_stdio.py --session <absolute path>', file=sys.stderr)
        return 2
    try:
        client = _Client(Path(argv[1]))
    except (OSError, ValueError, RecursionError):
        print('AxisMeld session is unavailable, invalid or insufficiently private.', file=sys.stderr)
        return 2
    try:
        server = _server(client)
    except ImportError:
        print('A separate Python environment with the MCP SDK is required.', file=sys.stderr)
        return 2
    server.run(transport='stdio')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
