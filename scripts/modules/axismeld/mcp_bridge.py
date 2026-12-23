# SPDX-FileCopyrightText: 2026 Blender Authors
# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Local foreground-session transport. No scene access from a background thread.

Adapted from Blender Lab blender_mcp dbbf836ad4b1, add-on interactive
polling and NUL-terminated JSON framing. Replace the source-code endpoint
with authenticated, structured, single-request calls.
"""

from dataclasses import dataclass, field
import json
import logging
import math
import os
from pathlib import Path
import re
import secrets
import socket
import tempfile
from time import monotonic

MAX_REQUEST = 1 << 20
MAX_RESPONSE = 8 << 20
CHUNK = 1 << 16
MAX_CLIENTS = 4
IDLE_SECONDS = 8.0
_FIELDS = frozenset(('version', 'instance', 'token', 'id', 'action', 'params'))
_log = logging.getLogger(__name__)


class ContextUnavailable(RuntimeError):
    """An existing operation cannot run in this window or mode."""


def _write_ticket(path, data):
    # mkdtemp creates a private directory, including a restricted ACL on Windows
    # with the Python bundled with Blender. Never put pairing material in argv.
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as file:
        file.write(json.dumps(data, allow_nan=False).encode('ascii'))


def _invalid_number(value):
    raise ValueError('Expected a finite number')


def _finite_float(text):
    value = float(text)
    # JSON exponents can overflow even with parse_constant disabled.
    if not math.isfinite(value):
        raise ValueError('Expected a finite number')
    return value


def _encode(data):
    return json.dumps(data, allow_nan=False, ensure_ascii=False, separators=(',', ':')).encode('utf8') + b'\0'


@dataclass
class _Client:
    sock: socket.socket
    updated: float = field(default_factory=monotonic)
    data: bytearray = field(default_factory=bytearray)
    output: memoryview | None = None

    def write(self):
        try:
            count = self.sock.send(self.output[:CHUNK])
        except BlockingIOError:
            return True
        self.updated = monotonic()
        self.output = self.output[count:]
        return bool(count and self.output)


class Session:
    """Pair one explicit user session with the currently open file."""

    def __init__(self, dispatch, *, directory=None):
        self.clients = []
        self.instance = secrets.token_hex(16)
        self._token = secrets.token_hex(32)
        self.dispatch = dispatch
        self.ticket = None
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            self.socket.bind(('127.0.0.1', 0))
            self.port = self.socket.getsockname()[1]
            self.socket.setblocking(False)
            self.socket.listen(MAX_CLIENTS)
            self.ticket = Path(tempfile.mkdtemp(prefix='axismeld-mcp-', dir=directory)) / 'session.json'
            _write_ticket(self.ticket, {'version': 1, 'instance': self.instance,
                                        'port': self.port, 'token': self._token})
        except BaseException:
            self.close()
            raise

    def close(self):
        self.socket.close()
        for client in self.clients:
            client.sock.close()
        self.clients.clear()
        self.dispatch = None
        self._token = None
        if self.ticket is not None:
            path, self.ticket = self.ticket, None
            try:
                path.unlink(missing_ok=True)
                path.parent.rmdir()
            except FileNotFoundError:
                pass  # Blender's temporary directory may already be gone on exit.
            except OSError as error:
                _log.warning('Could not remove expired AxisMeld MCP session file (%s)', error.errno)

    def _request(self, raw):
        try:
            data = json.loads(raw.decode('utf8'), parse_constant=_invalid_number, parse_float=_finite_float)
            if b'\\u' in raw:
                # json.loads accepts unpaired UTF-16 surrogates in escaped strings.
                _encode(data)
        except (ValueError, RecursionError):
            return None
        if (type(data) is not dict or data.keys() != _FIELDS or type(data['version']) is not int or
                data['version'] != 1 or data['instance'] != self.instance or
                type(data['token']) is not str or not data['token'].isascii() or
                not secrets.compare_digest(data['token'], self._token) or
                type(data['id']) is not str or not re.fullmatch('[0-9a-f]{32}', data['id']) or
                type(data['action']) is not str or type(data['params']) is not dict):
            return None
        return data

    def _response(self, request):
        base = dict(version=1, instance=self.instance, id=request['id'])

        def error(kind, message):
            detail = str(message)[:2048].encode('utf8', 'replace').decode('utf8')
            return _encode(dict(base, status='error', error={'kind': kind, 'message': detail}))

        try:
            result = self.dispatch(request['action'], request['params'])
        except PermissionError as exc:
            return error('permission', exc)
        except ContextUnavailable as exc:
            return error('context', exc)
        except LookupError as exc:
            return error('missing', exc)
        except (ValueError, TypeError, OverflowError, SyntaxError) as exc:
            return error('arguments', exc)
        except (RuntimeError, AttributeError, ReferenceError, OSError) as exc:
            return error('execution', exc)
        except Exception as exc:
            _log.exception('MCP handler raised %s', type(exc).__name__)
            return error('execution', type(exc).__name__)

        try:
            reply = _encode(dict(base, status='ok', result=result))
        except (ValueError, TypeError, RecursionError, OverflowError):
            return error('result', 'Result is not finite JSON. Check scene state before retrying.')
        if len(reply) > MAX_RESPONSE:
            return error('result', 'Response too large. Use a smaller page or select a single member.')
        return reply

    def _read(self, client):
        try:
            data = client.sock.recv(min(CHUNK, MAX_REQUEST + 1 - len(client.data)))
        except BlockingIOError:
            return True
        if not data:
            return False
        client.updated = monotonic()
        client.data.extend(data)
        if len(client.data) > MAX_REQUEST:
            return False
        if b'\0' not in data:
            return True
        # Do not accept HTTP requests or multiple commands on one connection.
        if data[-1:] != b'\0' or b'\0' in data[:-1]:
            return False
        request = self._request(client.data[:-1])
        client.data.clear()
        if request is None:
            return False
        client.output = memoryview(self._response(request))
        if self.dispatch is None:  # An operation may have triggered load_pre.
            return False
        return client.write()

    def poll(self):
        """One submitter per timer tick, bounded nonblocking I/O and no worker threads."""
        if self.dispatch is None:
            return False
        if len(self.clients) < MAX_CLIENTS:
            try:
                sock, _ = self.socket.accept()
            except BlockingIOError:
                pass  # No pending local connection.
            else:
                sock.setblocking(False)
                self.clients.append(_Client(sock))
        for client in tuple(self.clients):
            keep = False
            if monotonic() - client.updated <= IDLE_SECONDS:
                try:
                    keep = client.write() if client.output is not None else self._read(client)
                except (ConnectionError, TimeoutError) as exc:
                    _log.debug('MCP client disconnected (%s)', type(exc).__name__)
            if not keep:
                client.sock.close()
                if client in self.clients:
                    self.clients.remove(client)
            if client.output is not None or self.dispatch is None:
                return True
        return bool(self.clients)
