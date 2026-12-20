# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Personal, named object visibility filters. Never serialize scene or workspace data."""
import hashlib
import json
import unicodedata

from _bpy_internal.filesystem.locking import mutex_lock_and_open
from .viewport_roles import MASKS, VIEWPORT_ROLES, supported_mask
from .workspace_config import _atomic_write


_PREFIX = 'show_object_viewport_'
_MAX_BYTES = 1024 * 1024
_BUILTINS = {'all', 'none', '全部', '无'}
_active = {}
_IMAGE = '@images'
_ROLES = {'@role' + str(row[0].bit_length() - 1): row[0] for row in VIEWPORT_ROLES.values()}
_EXTRA = frozenset((_IMAGE, *_ROLES))
_PROFILE_GROUPS = tuple(frozenset({_IMAGE} | {key for key, bit in _ROLES.items() if bit & mask})
                        for mask in MASKS)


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


def capture(view):
    """A full Show snapshot. Keep snapshot() for callers managing native types only."""
    flags = snapshot(view)
    props = view.bl_rna.properties
    mask = supported_mask(view)
    if mask and 'axismeld_show_image_empties' in props and not props['axismeld_show_image_empties'].is_runtime:
        hidden = view.axismeld_hidden_roles
        flags[_IMAGE] = view.axismeld_show_image_empties
        flags.update((key, not (hidden & bit)) for key, bit in _ROLES.items() if bit & mask)
    return flags


def types_only(flags):
    return _IMAGE not in flags


def matches(flags, saved):
    return all(flags.get(key) == value for key, value in saved.items())


def matching_name(flags, profiles, active):
    if active in profiles and matches(flags, profiles[active]):
        return active
    exact = next((name for name, saved in profiles.items() if flags == saved), '')
    return exact or next((name for name, saved in profiles.items() if matches(flags, saved)), '')


def builtin(flags):
    return all(flags.values()) or not any(value for key, value in flags.items() if key not in _EXTRA)


def _validate(profiles, fields):
    native = fields - _EXTRA
    if not native or not isinstance(profiles, dict):
        raise PresetError('DATA')
    valid_fields = (native, *(native | group for group in _PROFILE_GROUPS))
    names = set()
    masks = set()
    for name, flags in profiles.items():
        if _name(name) != name or name.casefold() in names:
            raise PresetError('NAME')
        names.add(name.casefold())
        if (not isinstance(flags, dict) or
                flags.keys() not in valid_fields or
                any(type(value) is not bool for value in flags.values())):
            raise PresetError('DATA')
        shown = frozenset(flags.items())
        if builtin(flags) or shown in masks:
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
    """Project for legacy readers only, never for edits or the Show menu."""
    profiles, revision = load_full(path, flags)
    if types_only(flags):
        profiles = {name: {key: row[key] for key in flags} for name, row in profiles.items()}
    return profiles, revision


def load_full(path, flags):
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
        profiles, revision = load_full(path, flags)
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
    before = capture(view)
    _validate({'Preset': flags}, before.keys())
    if not flags.keys() <= before.keys():
        raise PresetError('DATA')
    changes = [(_PREFIX + key, value) for key, value in flags.items()
               if key not in _EXTRA and value != before[key]]
    if not types_only(flags):
        changes.append(('axismeld_show_image_empties', flags[_IMAGE]))
        # Legacy profiles have no opinion about later bits. Preserve those, even when hidden.
        hidden = view.axismeld_hidden_roles
        for key, bit in _ROLES.items():
            if key in flags:
                hidden = hidden & ~bit if flags[key] else hidden | bit
        changes.append(('axismeld_hidden_roles', hidden))
    done = []
    try:
        for prop, value in changes:
            old = getattr(view, prop)
            if old != value:
                setattr(view, prop, value)
                done.append((prop, old))
    except (AttributeError, RuntimeError, TypeError, ValueError):
        for prop, old in reversed(done):
            setattr(view, prop, old)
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
