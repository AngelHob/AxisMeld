# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Supplementary editor-local keys for the Maya preset. No bpy dependency."""

PREVIOUS = 'render.axismeld_previous_render_slot'
NEXT = 'render.axismeld_next_render_slot'
NODE_KEYS = {
    'COLLAPSE': 'ONE', 'CONNECTED': 'TWO', 'ALL': 'THREE',
    'UPSTREAM': 'COMMA', 'DOWNSTREAM': 'PERIOD', 'BOTH': 'SLASH',
    'ZOOM_IN': 'EQUAL', 'ZOOM_OUT': 'MINUS', 'LINK': 'C',
}
NODE_OPS = {name: 'node.axismeld_node_' + name.lower() for name in NODE_KEYS}
_SHARED = {'Window', 'Screen', 'Screen Editing', 'Frames', 'Animation', 'User Interface'}
_REGIONS = {'Image': 'IMAGE_EDITOR', 'Node Editor': 'NODE_EDITOR',
            'Graph Editor': 'GRAPH_EDITOR', 'Dopesheet': 'DOPESHEET_EDITOR'}
KEY_MARK = 'anim.axismeld_key_mark_menu'
_GRAPH_INSERT = 'graph.axismeld_graph_insert'
_SCRUB = 'anim.axismeld_editor_scrub'
_UI_KEYS = {
    'I': {'ui.eyedropper_color', 'ui.eyedropper_colorramp', 'ui.eyedropper_id',
          'ui.eyedropper_depth', 'ui.eyedropper_bone'},
    'K': {'anim.keyingset_button_add'},
}
_COLUMN = ('action.select_column', {'type': 'K', 'value': 'PRESS'}, {'properties': [('mode', 'KEYS')]})
_MODS = ('shift', 'ctrl', 'alt', 'oskey', 'hyper')


def _applicable(owner, name, space, region):
    if region != 'WINDOW':
        return False
    if space == 'EMPTY':
        if name == 'Time Scrub':
            return owner in {'Graph Editor', 'Dopesheet'}
        return name in _SHARED or (owner != 'Image' and name == 'View2D')
    if space != _REGIONS[owner]:
        return False
    if owner == 'Image':
        return name in {'Image', 'Image Generic'}
    if owner == 'Node Editor':
        return name in {'Node Editor', 'Node Generic'} or name.startswith('Node Tool:')
    return name in {owner, owner + ' Generic'}


def _entries(owner, bindings):
    if owner == 'Image':
        for op, arrow in ((PREVIOUS, 'LEFT_ARROW'), (NEXT, 'RIGHT_ARROW')):
            yield op, {'type': arrow, 'value': 'PRESS', 'ctrl': True}
    elif owner == 'Node Editor':
        for name, key in NODE_KEYS.items():
            event = {'type': key, 'value': 'PRESS'}
            if name.startswith('ZOOM_'):
                event['repeat'] = True
            yield NODE_OPS[name], event
    else:
        from .interaction_keys import VIRTUAL_TIME
        if owner == 'Graph Editor':
            yield _GRAPH_INSERT, {'type': 'I', 'value': 'PRESS'}
            yield KEY_MARK, {'type': 'S', 'value': 'PRESS', 'shift': True}
        if event := bindings.get(VIRTUAL_TIME):
            yield _SCRUB, dict(event)


def _original_button(name, operator, key):
    # Standard button handlers are conditional on the hovered UI element.
    return name == 'User Interface' and operator in _UI_KEYS.get(key, ())


def add_keymaps(base, bindings):
    from .keymap import overlaps

    for owner in _REGIONS:
        maps = [(name, content['items']) for name, args, content in base
                if not args.get('modal') and _applicable(
                    owner, name, args.get('space_type', 'EMPTY'), args.get('region_type', 'WINDOW'))]
        items = next((group for name, group in maps if name == owner), None)
        if items is None:
            continue
        for operator, chord in _entries(owner, bindings):
            if any(item[0] == operator for item in items):
                continue
            hits = []
            for name, group in maps:
                for item in group:
                    op, evt, data = item
                    if not (data or {}).get('active', True) or not overlaps(evt, chord):
                        continue
                    if (_original_button(name, op, chord['type']) and data is None and
                            evt == {'type': chord['type'], 'value': 'PRESS'}):
                        continue
                    hits.append((name, item))
            if owner == 'Dopesheet' and operator == _SCRUB and hits == [(owner, _COLUMN)]:
                items.insert(items.index(_COLUMN), (operator, chord, None))
            else:
                items.append((operator, chord, {'active': False} if hits else None))


def _claims(context, operator, event):
    from .commands import PRESET_NAME
    configs = context.window_manager.keyconfigs
    if (not configs.user or getattr(configs.active, 'name', '') != PRESET_NAME or
            not context.area or not context.region or context.region.type != 'WINDOW'):
        return False, False
    owner = next((name for name, space in _REGIONS.items() if space == context.area.type), None)
    if not owner:
        return False, False
    bound, tap = 0, 0
    for km in configs.user.keymaps:
        if km.is_modal or not _applicable(owner, km.name, km.space_type, km.region_type):
            continue
        for item in km.keymap_items:
            if not item.active or item.type != event.type or item.key_modifier != 'NONE':
                continue
            if not item.any and any(getattr(item, mod) not in {-1, int(getattr(event, mod))} for mod in _MODS):
                continue
            if (km.name == owner and item.idname == operator and item.value in {'PRESS', 'ANY'} and
                    item.map_type == 'KEYBOARD'):
                bound += 1
                continue
            original = (not item.any and not item.repeat and item.value == 'PRESS' and item.id > 0 and
                        not item.is_user_defined and not item.is_user_modified and
                        all(getattr(item, mod) == 0 for mod in _MODS))
            if original and _original_button(km.name, item.idname, event.type):
                continue
            if (original and owner == km.name == 'Dopesheet' and operator == _SCRUB and
                    event.type == 'K' and item.idname == _COLUMN[0] and item.properties.mode == 'KEYS'):
                tap += 1
                continue
            return False, False
    return bound == 1 and tap <= 1, tap == 1


def owns_event(context, operator, event):
    """Yield even to release-only claims and late add-on registrations."""
    return (event.value == 'PRESS' and not context.window.modal_operators and
            _claims(context, operator, event)[0])


def column_tap(context, event):
    return _claims(context, _SCRUB, event) == (True, True)
