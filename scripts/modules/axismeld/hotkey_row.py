# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Identify and rebind one existing row of the merged Maya keymap."""

from .commands import PRESET_NAME
from .profiles import KEY_TYPES


_FIELDS = ('type', 'ctrl', 'shift', 'alt', 'active')
_RNA_ERRORS = (AttributeError, KeyError, IndexError, TypeError, ValueError,
               ReferenceError, RuntimeError, OverflowError)


def _keyboard(key):
    from .hotkey_keyboard import _EVENTS
    return (type(key) is str and (key in _EVENTS or key in KEY_TYPES)
            and not key.endswith('MOUSE'))


def _scope(wm):
    configs = wm.keyconfigs
    active, user = configs.active, configs.user
    if not active or active.name != PRESET_NAME or not user:
        return None
    return wm.as_pointer(), active.as_pointer(), user.as_pointer()


def _stamp(wm, km, item, command):
    from .hotkey_keyboard import binding_command
    from .keymap import CONTEXT_HOTBOXES, gesture_command, interaction_keys

    if (type(command) is not str or not command or km.is_modal or
            item.map_type != 'KEYBOARD' or item.value != 'PRESS' or
            item.any or item.key_modifier != 'NONE' or item.oskey or item.hyper or
            any(value not in (0, 1) for value in (item.ctrl, item.shift, item.alt)) or
            not (_keyboard(item.type) if item.active else item.type == 'NONE')):
        return None
    if (command in CONTEXT_HOTBOXES or command in {'hotbox.open', interaction_keys.mask_menu.COMPONENT}
            or gesture_command(item) is not None):
        return None
    bound = binding_command(km, item)
    if bound is None or bound.id != command:
        return None
    scope = _scope(wm)
    if not scope:
        return None

    # OperatorProperties exposes the stored parameters through ID properties. Reading
    # all declared RNA fields here would evaluate context-dependent UI getters.
    props = item.properties
    arguments = []
    for name, value in props.items():
        if type(value) not in (str, bool, int, float):
            return None
        arguments.append((name, type(value).__name__, value))
    identity = (km.as_pointer(), item.as_pointer(), item.idname, props.as_pointer(),
                props.bl_rna.identifier, tuple(sorted(arguments)), item.direction, item.repeat,
                item.is_user_defined, item.is_user_modified)
    return (command, km.name, km.space_type, km.region_type, item.id, scope, identity,
            tuple(getattr(item, field) for field in _FIELDS))


def stamp(km, item, command):
    """Return a session-only token without retaining any RNA wrapper."""
    import bpy
    try:
        return _stamp(bpy.context.window_manager, km, item, command)
    except _RNA_ERRORS:
        return None


def resolve(context, token):
    """Reject stale rows even when a reload reused the keymap name and numeric ID."""
    if type(token) is not tuple or len(token) != 8:
        return None
    try:
        command, name, space, region, item_id, scope, _, _ = token
        wm = context.window_manager
        if not scope or _scope(wm) != scope:
            return None
        base = wm.keyconfigs.user.keymaps.find(name, space_type=space, region_type=region)
        if not base:
            return None
        km = base.active()
        item = km.keymap_items.from_id(item_id) if km else None
        if item and _stamp(wm, km, item, command) == token:
            return km, item
    except _RNA_ERRORS:
        pass
    return None


def apply(context, token, key, modifiers):
    """Apply one conflict-free keyboard chord without saving or rebuilding preferences."""
    from .hotkey_occupancy import conflicts

    if (not _keyboard(key) or type(modifiers) is not tuple or len(modifiers) != 3 or
            any(type(flag) not in (int, bool) or flag not in (0, 1) for flag in modifiers)):
        return False
    pair = resolve(context, token)
    if not pair:
        return False
    command = token[0]
    flags = tuple(bool(flag) for flag in modifiers)
    try:
        if conflicts(context, *pair, command, key, flags):
            return False
    except _RNA_ERRORS:
        return False
    pair = resolve(context, token)
    if not pair:
        return False
    _, item = pair
    old = token[-1]
    new = (key, *map(int, flags), True)
    if old == new:
        return False

    # The keyboard NONE slot accepts type directly. Changing map_type could
    # overwrite value. RNA defers the keyconfig rebuild until after this edit.
    changed = []
    try:
        for field, before, after in zip(_FIELDS, old, new):
            if before != after:
                changed.append((field, before))
                setattr(item, field, after)
        if resolve(context, (*token[:-1], new)):
            # Match the built-in keymap row operators. Preferences decide when to save.
            context.preferences.is_dirty = True
            return True
    except _RNA_ERRORS:
        pass
    for field, before in reversed(changed):
        try:
            setattr(item, field, before)
        except _RNA_ERRORS:
            # Do not redirect recovery to another row if the original was removed.
            continue
    return False
