# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fingerprints for native scene references. Only the host inspects native paths."""

import hashlib
import json
import os
from pathlib import Path
import stat


_INVALID = 'Invalid external reference record / 外部引用记录无效，请重新导入'
_CHANGED = 'External references changed. Reimport the source / 外部引用已变，请重新导入原件'
_UNVERIFIED = ('Cannot verify external references. Check paths and reload the source / '
               '无法核实外部引用，请检查路径后重新导入')
COPY_WARNING = ('Exact copy only. Check external dependencies in the destination folder / '
                '仅逐字节复制原件，未重验外部依赖，请在目标目录核对引用')


def validate(stamp, host=None):
    if not (isinstance(stamp, dict) and
            stamp.keys() == {'version', 'host', 'count', 'loaded', 'verified', 'digest'} and
            type(stamp['version']) is int and stamp['version'] == 1 and
            stamp['host'] in ('MAYA', 'MAX') and (host is None or stamp['host'] == host) and
            type(stamp['count']) is int and type(stamp['loaded']) is int and
            0 <= stamp['loaded'] <= stamp['count'] and stamp['count'] > 0 and
            type(stamp['verified']) is bool and isinstance(stamp['digest'], str) and
            len(stamp['digest']) == 64 and all(c in '0123456789abcdef' for c in stamp['digest'])):
        raise ValueError(_INVALID)
    return stamp


def require_verified(stamp):
    if not validate(stamp)['verified']:
        raise ValueError(_UNVERIFIED)


def verify(expected, actual):
    """For a geometry or set patch, absence on one side never implies an empty reference list."""
    if expected is not None:
        validate(expected)
    if actual is not None:
        validate(actual)
    if expected != actual:
        raise ValueError(_CHANGED)
    if actual is not None:
        require_verified(actual)


def _hash(value):
    text = json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(',', ':'))
    return hashlib.sha256(text.encode('ascii')).hexdigest()


def _digest_file(path):
    """Read a regular file only, without searching for a missing asset or following an alias."""
    if os.name == 'nt':
        import ctypes
        if (path.drive.startswith('\\\\') or len(path.drive) != 2 or
                ctypes.windll.kernel32.GetDriveTypeW(path.anchor) != 3):
            return None
    current = Path(path.anchor)
    for part in path.parts[1:]:
        if (part in ('.', '..') or part.endswith((' ', '.')) or ':' in part or
                (os.name == 'nt' and (os.path.isreserved(part) if hasattr(os.path, 'isreserved')
                                     else Path(part).is_reserved()))):
            return None
        current /= part
        info = current.stat(follow_symlinks=False)
        if stat.S_ISLNK(info.st_mode) or (os.name == 'nt' and
                                       info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            return None
    if not stat.S_ISREG(info.st_mode) or not info.st_size:
        return None
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
        after = os.fstat(stream.fileno())
    if ((info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns) !=
            (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)):
        return None
    return h.hexdigest()


def collect(host, entries):
    """Host-only input: (absolute scene filename, loaded, native evidence or None).

    A repeated reference is a separate instance. Only the file read is shared.
    Discard names, absolute paths and edit strings before leaving the private worker.
    """
    cache, rows = {}, []
    loaded, verified = 0, True
    formats = ('.max',) if host == 'MAX' else ('.ma', '.mb')
    for filename, active, evidence in entries:
        loaded += int(active is True)
        path = Path(filename)
        key = os.path.normcase(str(path))
        if key not in cache:
            value = None
            if (path.is_absolute() and path.suffix.lower() in formats and
                    not any(c in filename for c in '$%;<>*?|"\x00') and '..' not in path.parts):
                try:
                    value = _digest_file(path)
                except (ValueError, OSError, OverflowError):
                    pass
            cache[key] = value
        if cache[key] is None or evidence is None or type(active) is not bool:
            verified = False
        rows.append(_hash([key, cache[key], active, evidence]))
    if not rows:
        return None
    return validate(dict(version=1, host=host, count=len(rows), loaded=loaded,
                         verified=verified, digest=_hash(sorted(rows))))


def read_warning(stamp):
    if not stamp['verified']:
        return _UNVERIFIED
    return (f"External references loaded {stamp['loaded']}/{stamp['count']}. Edit local objects only / "
            f"外部引用已加载 {stamp['loaded']}/{stamp['count']}，仅可回写本地对象")
