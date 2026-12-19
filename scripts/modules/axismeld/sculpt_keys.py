# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Keep sculpt chords local to editable mesh sculpting and retain late keymap overrides."""

from .sculpt_switch import SHORTCUTS

_SIZE, _STRENGTH = 'axismeld.sculpt_size', 'axismeld.sculpt_strength'
_FRAME = 'axismeld.sculpt_frame'
_ASSET = 'VIEW3D_AST_brush_sculpt'
_B = ('wm.call_asset_shelf_popover', {'type': 'B', 'value': 'PRESS'}, {'properties': [('name', _ASSET)]})
_MODIFIERS = ('shift', 'ctrl', 'alt', 'oskey', 'hyper')
_SHARED = {'Window', 'Screen', 'Screen Editing', 'Frames', 'Animation', 'User Interface', 'Object Non-modal'}
_VIEW = {'3D View', '3D View Generic', 'AxisMeld Hotbox'}


def _maps(name, space, region):
    if region != 'WINDOW':
        return False
    if space == 'EMPTY':
        return name == 'Sculpt' or name in _SHARED
    if space != 'VIEW_3D':
        return False
    if name.startswith('3D View Tool:'):
        return ',' not in name or name.startswith('3D View Tool: Sculpt,')
    return name in _VIEW


def _defaults():
    yield _SIZE, dict(_B[1])
    yield _STRENGTH, {'type': 'M', 'value': 'PRESS'}
    for op, key in SHORTCUTS.items():
        event = {'type': key, 'value': 'PRESS'}
        if op != _FRAME:
            event['ctrl'] = True
        yield op, event


def install(base):
    from .keymap import overlaps

    maps = [(name, group['items']) for name, args, group in base if not args.get('modal')
            and _maps(name, args.get('space_type', 'EMPTY'), args.get('region_type', 'WINDOW'))]
    items = next((group for name, group in maps if name == 'Sculpt'), None)
    if items is None:
        return
    for operator, chord in _defaults():
        if any(item[0] == operator for item in items):
            continue
        hits = [(name, item) for name, group in maps for item in group
                if (item[2] or {}).get('active', True) and overlaps(item[1], chord)]
        if operator == _SIZE and hits == [('Sculpt', _B)]:
            items.insert(items.index(_B), (operator, chord, None))
            continue
        if operator == _FRAME and len(hits) == 1:
            name, (op, evt, props) = hits[0]
            if (name == '3D View' and op == 'axismeld.command' and evt['value'] == 'PRESS' and
                    not evt.get('any') and not evt.get('repeat') and
                    props == {'properties': [('command', 'view.focus_selected')]}):
                hits.clear()
        items.append((operator, chord, {'active': False} if hits else None))


def claim(context, event, operator):
    """Recognize only our own binding, a possible factory B button and the view's F fallback."""
    from .commands import PRESET_NAME

    configs = context.window_manager.keyconfigs
    if (context.mode != 'SCULPT' or not configs.user or getattr(configs.active, 'name', '') != PRESET_NAME or
            event.value != 'PRESS' or event.is_repeat or not context.area or context.area.type != 'VIEW_3D' or
            not context.region or context.region.type != 'WINDOW'):
        return False, False
    owned = assets = focus = 0
    for km in configs.user.keymaps:
        if km.is_modal or not _maps(km.name, km.space_type, km.region_type):
            continue
        for item in km.keymap_items:
            if not item.active or item.type != event.type or item.key_modifier != 'NONE':
                continue
            if not item.any and any(getattr(item, mod) not in {-1, int(getattr(event, mod))}
                                    for mod in _MODIFIERS):
                continue
            if (km.name == 'Sculpt' and item.idname == operator and item.map_type == 'KEYBOARD'
                    and item.value == 'PRESS'):
                owned += 1
                continue
            if (item.id <= 0 or item.is_user_defined or item.is_user_modified or item.value != 'PRESS' or
                    item.repeat or item.any or any(getattr(item, mod) for mod in _MODIFIERS)):
                return False, False
            if (operator == _SIZE and km.name == 'Sculpt' and item.idname == _B[0] and
                    item.type == 'B' and item.properties.name == _ASSET):
                assets += 1
            elif (operator == _FRAME and km.name == '3D View' and item.type == 'F' and
                  item.idname == 'axismeld.command' and item.properties.command == 'view.focus_selected'):
                focus += 1
            else:
                return False, False
    return owned == 1 and assets <= 1 and focus <= 1, assets == 1
