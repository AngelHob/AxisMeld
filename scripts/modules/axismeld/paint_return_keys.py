# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Conditional return keys. The operator owns the session, never the keymap."""

from .commands import PRESET_NAME
from .profiles import KEY_TYPES, MODIFIERS
from .tool_hotbox import TOOL_ROOTS


_DRAW = 'Grease Pencil Draw Mode'
_MAPS = {'SCULPT': 'Sculpt', 'PAINT_VERTEX': 'Vertex Paint', 'PAINT_WEIGHT': 'Weight Paint',
         'PAINT_GREASE_PENCIL': _DRAW}
_TOOLS = {'Q': 'builtin.select_box', 'W': 'builtin.move', 'E': 'builtin.rotate', 'R': 'builtin.scale'}
_OP = 'view3d.axismeld_return_tool'
_MODS = (*MODIFIERS, 'hyper')


def _tool(name, key):
    if name == _DRAW:
        return None
    if name == 'Sculpt' and key == 'Q':
        return 'builtin.box_mask'
    return _TOOLS.get(key)


def install(maps, bindings):
    """Only edit the fresh preset data, never the merged or user keymaps."""
    for name, args, content in maps:
        if (name not in _MAPS.values() or args.get('modal') or args.get('space_type') != 'EMPTY' or
                args.get('region_type', 'WINDOW') != 'WINDOW'):
            continue
        items = content['items']
        # The inherited Draw brush popup runs before the viewport hotbox. Keep the
        # native row and picker available without overriding a remap or other shelf.
        hotbox = bindings.get('hotbox.open')
        if (name == _DRAW and hotbox and hotbox.get('type') == 'SPACE' and
                hotbox.get('value') == 'PRESS' and not any(hotbox.get(mod) for mod in _MODS)):
            popup = ('wm.call_asset_shelf_popover', {'type': 'SPACE', 'value': 'PRESS'},
                     {'properties': [('name', 'VIEW3D_AST_brush_gpencil_paint')]})
            if popup in items:
                items[items.index(popup)] = (*popup[:2], dict(popup[2], active=False))
        items[:] = [row for row in items if row[0] != _OP]
        for command in TOOL_ROOTS:
            event = bindings.get(command)
            if not event or event.get('value') != 'PRESS':
                continue
            key = event['type']
            if key not in KEY_TYPES or key == 'SPACE' or key.endswith('MOUSE'):
                continue
            item = (_OP, dict(event), {'properties': [('command', command)]})
            # Never move ahead of a brush or a different native action.
            if name == _DRAW and key == 'R' and not any(event.get(mod) for mod in _MODS):
                # Industry Compatible inherits Blender's native Draw Mode R, not a tool cycle.
                rotate = ('transform.rotate', {'type': 'R', 'value': 'PRESS'}, None)
                if rotate in items:
                    items.insert(items.index(rotate), item)
                    continue
            if _tool(name, key) and not any(event.get(mod) for mod in _MODS):
                fallback = ('wm.tool_set_by_id', {'type': key, 'value': 'PRESS'},
                            {'properties': [('name', _tool(name, key)), ('cycle', True)]})
                if fallback in items:
                    items.insert(items.index(fallback), item)
                    continue
            items.append(item)


def _overlap(item, event):
    return item.type == event.type and (item.any or all(
        getattr(item, mod) in (-1, int(getattr(event, mod))) for mod in _MODS))


def _exact(item, event):
    return (item.active and item.map_type == 'KEYBOARD' and item.value == 'PRESS' and
            item.key_modifier == 'NONE' and not item.any and item.type == event.type and
            all(getattr(item, mod) == int(getattr(event, mod)) for mod in _MODS))


def _owner(item, name, event, command):
    if not _exact(item, event):
        return None
    if name == 'Object Mode':
        if item.idname == 'wm.axismeld_command' and getattr(item.properties, 'command', '') == command:
            return 'object'
        return None
    if (name in _MAPS.values() and item.idname == _OP and
            getattr(item.properties, 'command', '') == command):
        return 'return'
    if (name == _DRAW and item.idname == 'transform.rotate' and event.type == 'R' and
            not any(getattr(event, mod) for mod in _MODS) and not dict(item.properties.items())):
        return 'fallback'
    if (item.idname == 'wm.tool_set_by_id' and
            not any(getattr(event, mod) for mod in _MODS) and _tool(name, event.type) and
            item.properties.name == _tool(name, event.type) and item.properties.cycle):
        return 'fallback'
    return None


def _matches(configs, mode, event, command):
    from .keymap import _map_modes

    guarded = {mode, 'Object Mode'}
    if mode == 'Weight Paint':
        guarded.add('Pose')
    elif mode == _DRAW:
        # Both of these handlers also run in Draw Mode, after its mode map.
        guarded.update({'Grease Pencil Brush Stroke', 'Grease Pencil Fill Tool'})
    # Add-ons may receive positive IDs when merged, including in a tool fallback.
    for km in getattr(configs.addon, 'keymaps', ()):
        scopes = _map_modes(km)
        if scopes and (km.name in guarded or mode in scopes):
            if any(item.active and _overlap(item, event) for item in km.keymap_items):
                return False
    found = set()
    for km in configs.user.keymaps:
        scopes = _map_modes(km)
        if not scopes or (km.name not in guarded and mode not in scopes):
            continue
        live = [item for item in km.keymap_items if item.active and _overlap(item, event)]
        if km.name not in guarded:
            # Generic tool maps include inactive tools. Only yield to overrides there.
            if live and (not km.name.startswith('3D View Tool:') or any(
                    k.is_user_modified or k.is_user_defined or k.id <= 0 for k in live)):
                return False
            continue
        preset = configs.active.keymaps.get(km.name)
        if not preset:
            return False
        original = {k.id: k for k in preset.keymap_items if k.active and _overlap(k, event)}
        if len(original) != len(live):
            return False
        for item in live:
            base = original.get(item.id)
            role = _owner(item, km.name, event, command)
            if (not role or not base or item.id <= 0 or item.is_user_defined or item.is_user_modified or
                    base.idname != item.idname or _owner(base, km.name, event, command) != role or
                    base.repeat != item.repeat or dict(base.properties.items()) != dict(item.properties.items())):
                return False
            if role != 'fallback':
                if role in found:
                    return False
                found.add(role)
    return found == {'object', 'return'}


def accepts(context, event, command):
    """Call only after checking the paint session. False requires PASS_THROUGH."""
    from bl_ui.space_axismeld_layout import is_maya_panel
    try:
        mode = _MAPS.get(context.mode)
        configs = context.window_manager.keyconfigs
        if (not mode or command not in TOOL_ROOTS or not configs.user or configs.active.name != PRESET_NAME or
                context.area.type != 'VIEW_3D' or context.region.type != 'WINDOW' or
                context.window.modal_operators or not is_maya_panel(context) or
                event.value != 'PRESS' or event.is_repeat or event.type not in KEY_TYPES or
                event.type == 'SPACE' or event.type.endswith('MOUSE') or event.hyper):
            return False
        return _matches(configs, mode, event, command)
    except (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError):
        return False
