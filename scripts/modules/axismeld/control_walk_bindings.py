# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Mode-local Pick Walk shortcuts. The same Curve map applies to NURBS surfaces."""

DIRECTIONS = {
    'LEFT': ('LEFT_ARROW', 'Walk Control Points Left'),
    'RIGHT': ('RIGHT_ARROW', 'Walk Control Points Right'),
    'UP': ('UP_ARROW', 'Walk Control Points Up'),
    'DOWN': ('DOWN_ARROW', 'Walk Control Points Down'),
    'IN': ('PAGE_UP', 'Walk Lattice Points In'),
    'OUT': ('PAGE_DOWN', 'Walk Lattice Points Out'),
}
OPS = {key: 'view3d.axismeld_walk_control_' + key.lower() for key in DIRECTIONS}
_FALLBACKS = {'UP': 'select_more', 'DOWN': 'select_less'}


def install(base, bindings):
    from . import interaction_keys, keymap
    from .commands import binding_events

    for name, args, content in base:
        if (name not in {'Curve', 'Lattice'} or args.get('space_type', 'EMPTY') != 'EMPTY' or
                args.get('region_type', 'WINDOW') != 'WINDOW' or args.get('modal')):
            continue
        items = content['items']
        for direction, (key, _) in DIRECTIONS.items():
            if any(item[0] == OPS[direction] for item in items):
                continue
            event = {'type': key, 'value': 'PRESS', 'repeat': True}
            if direction in {'IN', 'OUT'}:
                if name == 'Lattice':
                    # Screen owns Ctrl PageUp/Down until the user explicitly remaps them.
                    items.append((OPS[direction], dict(event, ctrl=True), {'active': False}))
                continue
            if any(evt and command not in interaction_keys.WALK and keymap.overlaps(evt, event)
                   for command, evt in binding_events(bindings)):
                continue
            hits = [i for i, item in enumerate(items) if keymap.overlaps(item[1], event)]
            if direction in _FALLBACKS:
                original = (name.lower() + '.' + _FALLBACKS[direction], event, None)
                if len(hits) != 1 or items[hits[0]] != original:
                    continue
            elif hits:
                continue
            items.insert(hits[0] if hits else len(items), (OPS[direction], dict(event), None))


def owns_event(context, direction, event):
    from . import keymap

    configs = context.window_manager.keyconfigs
    mode = keymap.CONTROL_MAPS.get(context.mode)
    if (not mode or not configs.user or event.value != 'PRESS' or event.hyper or
            event.type not in keymap.KEY_TYPES or event.type.endswith('MOUSE') or
            context.window.modal_operators):
        return False
    mods = (*keymap.MODIFIERS, 'hyper')
    fallback = (direction in _FALLBACKS and event.type == DIRECTIONS[direction][0] and
                not any(getattr(event, mod) for mod in mods))
    own, native = 0, 0
    for km in configs.user.keymaps:
        if mode not in keymap._map_modes(km):
            continue
        for item in km.keymap_items:
            if not item.active or item.type != event.type or item.key_modifier != 'NONE':
                continue
            if not item.any and any(getattr(item, mod) not in {-1, int(getattr(event, mod))} for mod in mods):
                continue
            if (km.name == mode and item.idname == OPS[direction] and
                    item.value in {'PRESS', 'ANY'} and item.map_type == 'KEYBOARD'):
                own += 1
            elif (fallback and km.name == mode and item.idname == mode.lower() + '.' + _FALLBACKS[direction] and
                  item.value == 'PRESS' and item.repeat and not item.any and item.id > 0 and
                  not item.is_user_modified and not item.is_user_defined and
                  all(getattr(item, mod) == 0 for mod in mods)):
                native += 1
            else:
                return False
    return own == 1 and native == int(fallback)
