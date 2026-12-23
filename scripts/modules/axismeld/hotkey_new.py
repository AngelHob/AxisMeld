# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Add an absent ordinary command to one existing merged keymap."""

from . import hotkey_row, interaction_keys, keymap
from .commands import COMMANDS
from .creation_hotbox import CREATE_OPERATORS


_OPERATOR = 'wm.axismeld_command'
_SPECIAL = frozenset({
    *keymap.HELD_GESTURES, *keymap.CONTEXT_HOTBOXES, *keymap.TOOL_ROOTS,
    *interaction_keys.PERSONAL, *interaction_keys.TOOL_OPTION_KEYS,
    interaction_keys.mask_menu.COMPONENT, interaction_keys.mask_menu.POLYGON,
    'hotbox.open', 'view.frame_all', 'view.orbit', 'view.pan', 'view.dolly',
})


def targets(command_id):
    """Static search filter. Never enumerate the user's keymaps here."""
    if type(command_id) is not str:
        return ()
    entry = COMMANDS.get(command_id)
    if (not entry or entry.status not in {'adapted', 'blender'} or command_id in _SPECIAL or
            command_id.endswith(('.options', '_options'))):
        return ()

    names = dict.fromkeys(keymap.command_targets(command_id))
    if command_id in CREATE_OPERATORS or command_id == 'tool.empty_poly_build':
        names = (name for name in names if name == 'Object Mode')
    elif command_id in {'selection.grow', 'selection.shrink', 'mode.object'}:
        names = (name for name in names if name == 'Mesh')
    modes = keymap._command_modes(command_id)
    return tuple(name for name in names
                 if (name in modes or (name == '3D View' and modes)) and
                 keymap.command_operator(command_id, name) == _OPERATOR)


def _candidate(context, command, name):
    from .hotkey_keyboard import binding_command

    if type(name) is not str or name not in targets(command):
        return None
    wm = context.window_manager
    scope = hotkey_row._scope(wm)
    if not scope:
        return None
    space = 'VIEW_3D' if name == '3D View' else 'EMPTY'
    base = wm.keyconfigs.user.keymaps.find(name, space_type=space, region_type='WINDOW')
    if not base:
        return None
    km = base.active()
    if (not km or km.as_pointer() != base.as_pointer() or km.name != name or
            keymap._map_modes(km).isdisjoint(keymap._command_modes(command))):
        return None
    for item in km.keymap_items:
        # An inactive row, NONE template, mouse binding or non-press event still
        # belongs to the user. Never make a second row to work around one.
        bound = binding_command(km, item)
        if bound and bound.id == command:
            return None
    return km, (command, km.name, km.space_type, km.region_type, scope, km.as_pointer())


def maps(context, command):
    """Return the still-unassigned subset of the declared maps, in declaration order."""
    return tuple(name for name in targets(command) if stamp(context, command, name))


def stamp(context, command, name):
    try:
        candidate = _candidate(context, command, name)
        return candidate[1] if candidate else None
    except hotkey_row._RNA_ERRORS:
        return None


def resolve(context, token):
    if type(token) is not tuple or len(token) != 6:
        return None
    try:
        candidate = _candidate(context, token[0], token[1])
        if candidate and candidate[1] == token:
            return candidate[0], None
    except hotkey_row._RNA_ERRORS:
        pass
    return None


def apply(context, token, key, modifiers):
    """Append only after a fresh occupancy query. No file saves or keymap rebuilds."""
    from .hotkey_occupancy import conflicts

    if (not hotkey_row._keyboard(key) or type(modifiers) is not tuple or len(modifiers) != 3 or
            any(type(flag) not in (bool, int) or flag not in (0, 1) for flag in modifiers)):
        return False
    pair = resolve(context, token)
    if not pair:
        return False
    command = token[0]
    flags = tuple(bool(flag) for flag in modifiers)
    try:
        if conflicts(context, pair[0], None, command, key, flags):
            return False
    except hotkey_row._RNA_ERRORS:
        return False
    pair = resolve(context, token)
    if not pair:
        return False
    km = pair[0]
    repeat = command in interaction_keys.REPEAT
    item = None
    try:
        item = km.keymap_items.new(_OPERATOR, key, 'PRESS', ctrl=int(flags[0]), shift=int(flags[1]),
                                   alt=int(flags[2]), repeat=repeat)
        item.properties.command = command
        row = hotkey_row._stamp(context.window_manager, km, item, command)
        if (row and row[-1] == (key, *flags, True) and item.is_user_defined and item.id < 0 and
                item.repeat == repeat and km.keymap_items.from_id(item.id) == item):
            context.preferences.is_dirty = True
            return True
    except hotkey_row._RNA_ERRORS:
        pass
    if item is not None:
        # Only remove this exact RNA item, never look for a replacement by name.
        try:
            km.keymap_items.remove(item)
        except hotkey_row._RNA_ERRORS:
            pass
    return False
