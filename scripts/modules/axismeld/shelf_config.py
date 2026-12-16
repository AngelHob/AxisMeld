# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ordered Maya shelf tabs containing only registered action identifiers."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unicodedata

from _bpy_internal.filesystem.locking import mutex_lock_and_open


MAX_TABS = 32
MAX_ITEMS = 160
MAX_NAME = 64
MAX_BYTES = 1024 * 1024


class ShelfChangedError(ValueError):
    """The on-disk profile no longer matches the shelf that was edited."""


class ShelfBusyError(OSError):
    """Another writer owns the lock or it cannot be created."""


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate shelf field')
        result[key] = value
    return result


def _validate(shelves, defaults, allowed):
    if not isinstance(shelves, dict) or not 1 <= len(shelves) <= MAX_TABS:
        raise ValueError('Expected 1 to 32 shelf tabs')
    if not defaults.keys() <= shelves.keys():
        raise ValueError('Missing built-in shelf')
    names = set()
    result = {}
    for tab, items in shelves.items():
        if (not isinstance(tab, str) or not 1 <= len(tab) <= MAX_NAME or tab.strip() != tab or
                any(unicodedata.category(char) in {'Cc', 'Cf', 'Cs', 'Zl', 'Zp'} for char in tab)):
            raise ValueError('Invalid shelf name')
        identity = unicodedata.normalize('NFC', tab).casefold()
        if identity in names:
            raise ValueError('Duplicate shelf name')
        names.add(identity)
        if not isinstance(items, list) or len(items) > MAX_ITEMS:
            raise ValueError('Expected a list of at most 160 shelf items')
        if any(not isinstance(item, str) or item not in allowed for item in items):
            raise ValueError('Unregistered shelf action')
        result[tab] = items.copy()
    return result


def _read(path, defaults, allowed):
    try:
        with path.open('rb') as stream:
            data = stream.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return None, None
    if len(data) > MAX_BYTES:
        raise ValueError('Shelf configuration exceeds 1 MiB')
    try:
        document = json.loads(data.decode('utf-8-sig'), object_pairs_hook=_unique_object)
    except RecursionError as exc:
        raise ValueError('Excessively nested shelf configuration') from exc
    if (not isinstance(document, dict) or document.keys() != {'schema_version', 'shelves'} or
            type(document['schema_version']) is not int or document['schema_version'] != 1):
        raise ValueError('Unsupported shelf configuration')
    return _validate(document['shelves'], defaults, allowed), data


def load_snapshot(path, defaults, allowed):
    """Return ordered tabs and a revision, distinguishing defaults from a missing file."""
    shelves, raw = _read(Path(path), defaults, allowed)
    if raw is None:
        return _validate(defaults, defaults, allowed), None
    return shelves, hashlib.sha256(raw).digest()


def load(path, defaults, allowed):
    """Return independent ordered tabs. Missing profiles use defaults without writing anything."""
    return load_snapshot(path, defaults, allowed)[0]


def _atomic_write(path, data):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.' + path.name + '.',
                                         suffix='.tmp', delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def save(path, shelves, defaults, allowed, *, expected=...):
    """Check the caller's revision under the write lock and return the saved revision.
    Pass None when the file was missing. Omit expected for explicit, unconditional saves.
    """
    path = Path(path)
    value = _validate(shelves, defaults, allowed)
    data = (json.dumps({'schema_version': 1, 'shelves': value}, ensure_ascii=False, indent=2) + '\n').encode()
    if len(data) > MAX_BYTES:
        raise ValueError('Shelf configuration exceeds 1 MiB')
    path.parent.mkdir(parents=True, exist_ok=True)
    # Lock a persistent sibling. Replacing the profile must not drop the lock.
    lock, release = mutex_lock_and_open(path.with_name(path.name + '.lock'), 'ab')
    if lock is None:
        raise ShelfBusyError('Shelf configuration is busy or read-only')
    try:
        previous, raw = _read(path, defaults, allowed)
        revision = hashlib.sha256(raw).digest() if raw is not None else None
        if expected is not ... and revision != expected:
            raise ShelfChangedError('File changed. Reload shelves first.')
        if previous is not None and list(previous.items()) == list(value.items()):
            return revision
        if raw is not None:
            backup = path.with_name(path.name + '.bak')
            # Do not rotate a valid backup when the primary file is read-only.
            for target in (path, backup):
                if target.exists() and not target.stat().st_mode & 0o222:
                    raise PermissionError('Read-only shelf configuration')
            _atomic_write(backup, raw)
        _atomic_write(path, data)
        return hashlib.sha256(data).digest()
    finally:
        release(lock)


def position_tab(shelves, tab, index):
    """Move a whole shelf to its final zero-based position, keeping all items."""
    if (not isinstance(tab, str) or tab not in shelves or type(index) is not int or
            not 0 <= index < len(shelves)):
        raise ValueError('Invalid shelf position')
    names = list(shelves)
    names.remove(tab)
    names.insert(index, tab)
    return {name: shelves[name].copy() for name in names}


def insert(shelves, tab, index, key, source=None):
    """Copy or move to a gap in the original target list, including len(items) for append."""
    if (not isinstance(tab, str) or tab not in shelves or type(index) is not int or
            not 0 <= index <= len(shelves[tab]) or not isinstance(key, str) or not key):
        raise ValueError('Invalid shelf drop')
    result = {name: items.copy() for name, items in shelves.items()}
    if source is not None:
        if not isinstance(source, tuple) or len(source) != 2:
            raise ValueError('Invalid shelf drag source')
        origin, position = source
        if (not isinstance(origin, str) or origin not in result or type(position) is not int or
                not 0 <= position < len(result[origin]) or result[origin][position] != key):
            raise ValueError('Shelf item changed during drag')
        result[origin].pop(position)
        if origin == tab and position < index:
            index -= 1
    if len(result[tab]) >= MAX_ITEMS:
        raise ValueError('Shelf is full')
    result[tab].insert(index, key)
    return result
