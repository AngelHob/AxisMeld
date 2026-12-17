# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Personal, named object visibility filters. Never serialize scene or workspace data."""
import hashlib
import json
import unicodedata

from _bpy_internal.filesystem.locking import mutex_lock_and_open
from .workspace_config import _atomic_write


_PREFIX = 'show_object_viewport_'
_MAX_BYTES = 1024 * 1024
_BUILTINS = {'all', 'none', '全部', '无'}
_active = {}


class PresetError(ValueError):
    """A configuration or validation error, translated by the panel."""


def _name(value):
    if not isinstance(value, str):
        raise PresetError('NAME')
    name = unicodedata.normalize('NFC', value.strip())
    if not name or not name.isprintable() or len(name) > 64 or name.casefold() in _BUILTINS:
        raise PresetError('NAME')
    return name


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PresetError('DATA')
        result[key] = value
    return result


def snapshot(view):
    return {key[len(_PREFIX):]: getattr(view, key) for key, prop in view.bl_rna.properties.items()
            if key.startswith(_PREFIX) and not prop.is_runtime}


def _validate(profiles, fields):
    if not isinstance(profiles, dict):
        raise PresetError('DATA')
    names = set()
    masks = set()
    for name, flags in profiles.items():
        if _name(name) != name or name.casefold() in names:
            raise PresetError('NAME')
        names.add(name.casefold())
        if (not isinstance(flags, dict) or flags.keys() != fields or
                any(type(value) is not bool for value in flags.values())):
            raise PresetError('DATA')
        shown = frozenset(key for key, value in flags.items() if value)
        if not shown or len(shown) == len(fields) or shown in masks:
            raise PresetError('DUPLICATE')
        masks.add(shown)


def _read(path):
    try:
        with path.open('rb') as stream:
            raw = stream.read(_MAX_BYTES + 1)
    except FileNotFoundError:
        return None
    if len(raw) > _MAX_BYTES:
        raise PresetError('DATA')
    return raw


def _revision(raw):
    return hashlib.sha256(raw).hexdigest() if raw is not None else '-'


def load(path, flags):
    raw = _read(path)
    if raw is None:
        return {}, _revision(None)
    try:
        data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_unique)
        if (not isinstance(data, dict) or data.keys() != {'version', 'presets'} or
                type(data['version']) is not int or data['version'] != 1):
            raise ValueError
        _validate(data['presets'], flags.keys())
    except (ValueError, RecursionError) as error:
        raise PresetError('DATA') from error
    return data['presets'], _revision(raw)


def edit(path, flags, name, expected, *, delete=False):
    """Mutate a fresh revision under a persistent sibling lock. Never overwrite a stale menu."""
    name = _name(name)
    if not delete:
        _validate({name: flags}, flags.keys())
    path.parent.mkdir(parents=True, exist_ok=True)
    lock, release = mutex_lock_and_open(path.with_name(path.name + '.lock'), 'ab')
    if lock is None:
        raise PresetError('BUSY')
    try:
        profiles, revision = load(path, flags)
        if expected != revision:
            raise PresetError('CHANGED')
        if delete:
            if name not in profiles:
                raise PresetError('CHANGED')
            del profiles[name]
        else:
            if any(item.casefold() == name.casefold() for item in profiles):
                raise PresetError('EXISTS')
            profiles[name] = flags
        _validate(profiles, flags.keys())
        raw = (json.dumps({'version': 1, 'presets': profiles}, ensure_ascii=False, indent=2) + '\n').encode()
        if len(raw) > _MAX_BYTES:
            raise PresetError('DATA')
        old = _read(path)
        if _revision(old) != expected:
            raise PresetError('CHANGED')
        if old is not None:
            backup = path.with_name(path.name + '.bak')
            for target in (path, backup):
                if target.exists() and not target.stat().st_mode & 0o222:
                    raise PresetError('BUSY')
            _atomic_write(backup, old)
        _atomic_write(path, raw)
    finally:
        release(lock)
    return name


def apply(view, flags):
    before = snapshot(view)
    _validate({'Preset': flags}, before.keys())
    done = []
    try:
        for key, old in before.items():
            if flags[key] != old:
                setattr(view, _PREFIX + key, flags[key])
                done.append(key)
    except (AttributeError, RuntimeError, TypeError, ValueError):
        for key in reversed(done):
            setattr(view, _PREFIX + key, before[key])
        raise


def remember(view, name):
    key = (view.id_data.session_uid, view.as_pointer())
    _active.pop(key, None)
    if len(_active) >= 128:
        _active.pop(next(iter(_active)))
    _active[key] = name


def current(view):
    return _active.get((view.id_data.session_uid, view.as_pointer()), '')


def forget(name=None):
    if name is None:
        _active.clear()
    else:
        for key, value in tuple(_active.items()):
            if value == name:
                del _active[key]
