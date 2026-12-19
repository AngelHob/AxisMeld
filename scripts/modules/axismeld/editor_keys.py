# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Supplementary editor-local keys for the Maya preset. No bpy dependency."""

PREVIOUS = 'axismeld.previous_render_slot'
NEXT = 'axismeld.next_render_slot'
NODE_KEYS = {
    'COLLAPSE': 'ONE', 'CONNECTED': 'TWO', 'ALL': 'THREE',
    'UPSTREAM': 'COMMA', 'DOWNSTREAM': 'PERIOD', 'BOTH': 'SLASH',
    'ZOOM_IN': 'EQUAL', 'ZOOM_OUT': 'MINUS', 'LINK': 'C',
}
NODE_OPS = {name: 'axismeld.node_' + name.lower() for name in NODE_KEYS}
_SHARED = {'Window', 'Screen', 'Screen Editing', 'Frames', 'Animation', 'User Interface'}
_REGIONS = {'Image': 'IMAGE_EDITOR', 'Node Editor': 'NODE_EDITOR'}


def _applicable(owner, name, space, region):
    if region != 'WINDOW':
        return False
    if space == 'EMPTY':
        return name in _SHARED or (owner == 'Node Editor' and name == 'View2D')
    if space != _REGIONS[owner]:
        return False
    if owner == 'Image':
        return name in {'Image', 'Image Generic'}
    return name in {'Node Editor', 'Node Generic'} or name.startswith('Node Tool:')


def _entries(owner):
    if owner == 'Image':
        for op, arrow in ((PREVIOUS, 'LEFT_ARROW'), (NEXT, 'RIGHT_ARROW')):
            yield op, {'type': arrow, 'value': 'PRESS', 'ctrl': True}
    else:
        for name, key in NODE_KEYS.items():
            event = {'type': key, 'value': 'PRESS'}
            if name.startswith('ZOOM_'):
                event['repeat'] = True
            yield NODE_OPS[name], event


def add_keymaps(base):
    from .keymap import overlaps

    for owner in _REGIONS:
        maps = [(name, content['items']) for name, args, content in base
                if not args.get('modal') and _applicable(
                    owner, name, args.get('space_type', 'EMPTY'), args.get('region_type', 'WINDOW'))]
        items = next((group for name, group in maps if name == owner), None)
        if items is None:
            continue
        for operator, chord in _entries(owner):
            if any(item[0] == operator for item in items):
                continue
            occupied = any((data or {}).get('active', True) and overlaps(event, chord)
                           for _, group in maps for _, event, data in group)
            items.append((operator, chord, {'active': False} if occupied else None))


def owns_event(context, operator, event):
    """Yield to existing shortcuts, including release-only claims and late add-ons."""
    from .commands import PRESET_NAME
    configs = context.window_manager.keyconfigs
    if (not configs.user or getattr(configs.active, 'name', '') != PRESET_NAME or
            event.value != 'PRESS' or context.window.modal_operators or
            not context.region or context.region.type != 'WINDOW'):
        return False
    owner = 'Image' if operator in {PREVIOUS, NEXT} else 'Node Editor'
    bound = False
    for km in configs.user.keymaps:
        if km.is_modal or not _applicable(owner, km.name, km.space_type, km.region_type):
            continue
        for item in km.keymap_items:
            if not item.active or item.type != event.type or item.key_modifier != 'NONE':
                continue
            if not item.any and any(getattr(item, mod) not in {-1, int(getattr(event, mod))}
                                    for mod in ('shift', 'ctrl', 'alt', 'oskey', 'hyper')):
                continue
            if item.idname != operator:
                return False
            if km.name == owner and item.value in {'PRESS', 'ANY'} and item.map_type == 'KEYBOARD':
                bound = True
    return bound
