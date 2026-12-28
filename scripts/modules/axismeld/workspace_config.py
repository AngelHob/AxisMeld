# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Personal workspace snapshots. Layout semantics belong to the UI, never the file name."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unicodedata

from _bpy_internal.filesystem.locking import mutex_lock_and_open


MAX_PROFILES = 64
MAX_NAME_BYTES = 60
MAX_LAYOUT_BYTES = 512 * 1024
MAX_BYTES = 8 * 1024 * 1024


class WorkspaceError(ValueError):
    """The workspace configuration could not be read, edited or saved safely."""


class _State(dict):
    # Keep the revision of the file we actually read out of the serialized data.
    revision = None
    saved_content = None


def session_for_release(layout, release):
    """Version only the automatic session. Named profiles must remain portable."""
    return dict(layout, layout_release=release)


def session_layout(session):
    return {key: value for key, value in session.items() if key != 'layout_release'}


def may_resume(session, release):
    if not session or not release:
        return False
    saved = session.get('layout_release')
    # These forward upgrades use the same window/area schema, including the portable split.
    compatible = ('0.1.19', '0.1.20', '0.1.21', '0.1.22')
    return (saved == release or
            (release in compatible and saved in compatible[:compatible.index(release)]))


def clean_name(name):
    if not isinstance(name, str) or any(unicodedata.category(c) in {'Cc', 'Cf', 'Cs', 'Zl', 'Zp'} for c in name):
        raise WorkspaceError('Invalid workspace name')
    name = unicodedata.normalize('NFC', name.strip())
    if not name or len(name.encode()) > MAX_NAME_BYTES:
        raise WorkspaceError('Workspace names must be 1 to 60 UTF-8 bytes')
    return name


def _unique_fields(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise WorkspaceError('Duplicate workspace field')
        result[key] = value
    return result


def _encode(value):
    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()
    except (ValueError, TypeError, RecursionError) as exc:
        raise WorkspaceError('Invalid workspace data') from exc


def _check_json(value, depth=0):
    # json.dumps would silently convert tuples and numeric keys on round trip.
    if depth > 32:
        raise WorkspaceError('Workspace layout nested too deeply')
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise WorkspaceError('Invalid workspace field name')
            _check_json(item, depth + 1)
    elif type(value) is list:
        for item in value:
            _check_json(item, depth + 1)
    elif value is not None and type(value) not in {int, float, bool, str}:
        raise WorkspaceError('Invalid workspace field type')


def _check_layout(layout):
    if type(layout) is not dict:
        raise WorkspaceError('Expected a workspace layout')
    _check_json(layout)
    if len(_encode(layout)) > MAX_LAYOUT_BYTES:
        raise WorkspaceError('Workspace layout exceeds 512 KiB')


def _validate(state):
    if (not isinstance(state, dict) or state.keys() != {'version', 'profiles', 'last', 'session'} or
            type(state['version']) is not int or state['version'] != 1):
        raise WorkspaceError('Unsupported workspace configuration')
    profiles = state['profiles']
    if type(profiles) is not dict or len(profiles) > MAX_PROFILES:
        raise WorkspaceError('Expected at most 64 workspace profiles')
    if state['last'] != '' and clean_name(state['last']) != state['last']:
        raise WorkspaceError('Invalid last workspace')
    names = set()
    for name, layout in profiles.items():
        if clean_name(name) != name or name.casefold() in names:
            raise WorkspaceError('Invalid or duplicate workspace name')
        names.add(name.casefold())
        _check_layout(layout)
    if state['session'] is not None:
        _check_layout(state['session'])


def _read(path):
    try:
        with path.open('rb') as stream:
            raw = stream.read(MAX_BYTES + 1)
    except FileNotFoundError:
        return None
    if len(raw) > MAX_BYTES:
        raise WorkspaceError('Workspace configuration exceeds 8 MiB')
    return raw


def _revision(raw):
    return hashlib.sha256(raw).digest() if raw is not None else None


def load(root):
    """Read a detached snapshot. A missing profile directory is not created on read."""
    try:
        raw = _read(Path(root) / 'workspaces.json')
        if raw is None:
            return _State(version=1, profiles={}, last='', session=None)
        data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_unique_fields)
        _validate(data)
    except WorkspaceError:
        raise
    except (OSError, ValueError, RecursionError) as exc:
        raise WorkspaceError('Cannot read workspace configuration') from exc
    state = _State(data)
    state.revision = _revision(raw)
    # A no-op save must also preserve hand-formatted or BOM-prefixed UTF-8 files.
    state.saved_content = _revision(_encode(state))
    return state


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


def save(root, state):
    """Save a loaded state in place, rejecting stale writers and updating the revision on success."""
    if not isinstance(state, _State):
        raise WorkspaceError('Load the workspace configuration before saving')
    _validate(state)
    content = _encode(state)
    snapshot = _revision(content)
    # Re-encoding numbers can expand a valid file. A no-op retains the original bytes.
    if len(content) > MAX_BYTES and state.saved_content != snapshot:
        raise WorkspaceError('Workspace configuration exceeds 8 MiB')
    root = Path(root)
    path = root / 'workspaces.json'
    try:
        root.mkdir(parents=True, exist_ok=True)
        # The lock must survive replacing the configuration. Never unlink a shared lock file.
        lock, release = mutex_lock_and_open(root / 'workspaces.json.lock', 'ab')
        if lock is None:
            raise WorkspaceError('Workspace configuration is busy or read-only')
        try:
            previous = _read(path)
            if _revision(previous) != state.revision:
                raise WorkspaceError('Workspace configuration changed on disk. Reload before saving')
            if state.saved_content == snapshot:
                return
            data = content if len(content) == MAX_BYTES else content + b'\n'
            if previous is not None:
                backup = root / 'workspaces.json.bak'
                # On POSIX, os.replace can overwrite a read-only file. Check both before rotation.
                for target in (path, backup):
                    if target.exists() and not target.stat().st_mode & 0o222:
                        raise WorkspaceError('Read-only workspace configuration')
                _atomic_write(backup, previous)
            _atomic_write(path, data)
            state.revision = _revision(data)
            state.saved_content = snapshot
        finally:
            release(lock)
    except WorkspaceError:
        raise
    except (OSError, ValueError) as exc:
        raise WorkspaceError('Cannot save workspace configuration') from exc


def put(state, name, layout, *, replace=False):
    """Add or explicitly update a named snapshot, leaving the session independent."""
    name = clean_name(name)
    profiles = state['profiles']
    if replace:
        if name not in profiles:
            raise WorkspaceError('Unknown workspace')
    elif any(name.casefold() == key.casefold() for key in profiles):
        raise WorkspaceError('Duplicate workspace name')
    elif len(profiles) >= MAX_PROFILES:
        raise WorkspaceError('Too many workspaces')
    _check_layout(layout)
    profiles[name] = deepcopy(layout)
    state['last'] = name
    return name


def rename(state, old, new):
    """Rename a profile without moving it or changing the active layout."""
    old, new = clean_name(old), clean_name(new)
    profiles = state['profiles']
    if old not in profiles:
        raise WorkspaceError('Unknown workspace')
    if any(new.casefold() == key.casefold() for key in profiles if key != old):
        raise WorkspaceError('Duplicate workspace name')
    state['profiles'] = {(new if key == old else key): value for key, value in profiles.items()}
    if state['last'] == old:
        state['last'] = new
    return new


def remove(state, name):
    """Forget only the named profile. The current session is still recoverable."""
    name = clean_name(name)
    if name not in state['profiles']:
        raise WorkspaceError('Unknown workspace')
    del state['profiles'][name]
    if state['last'] == name:
        state['last'] = ''
