# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Transform generated keymap data. No mutation of Blender/addon user state."""
from copy import deepcopy

from .context_hotbox import COMPONENT_HOTBOX
from .context_conversion_hotbox import CONVERSION_HOTBOX
from .tool_hotbox import CURRENT_TOOL_HOTBOX
from .creation_hotbox import CREATE_HOTBOX
from .context_modeling_hotbox import MODEL_HOTBOX
from .object_modeling_hotbox import OBJECT_BOUND_COMMANDS
from .commands import MENU_SET_COMMANDS, PANEL_DISPLAY_COMMANDS, baseline_bindings, binding_events, RESERVED_KEYS
from .profiles import MODIFIERS
from .modeling_registry import SPECS as MODELING_SPECS, keymap_targets

CONTEXT_TARGETS = {COMPONENT_HOTBOX: ('Object Mode', 'Mesh'),
                   CONVERSION_HOTBOX: ('Object Mode', 'Mesh'),
                   CURRENT_TOOL_HOTBOX: ('Object Mode', 'Mesh'),
                   CREATE_HOTBOX: ('Object Mode',), MODEL_HOTBOX: ('Object Mode', 'Mesh')}
CONTEXT_HOTBOXES = frozenset(CONTEXT_TARGETS)
BONE_MAPS = ('Armature', 'Pose')
SELECTION_MAPS = ('Object Mode', 'Mesh', *BONE_MAPS)
SELECTION_COMMANDS = frozenset({'view.swap_attribute_channel', 'selection.select_all'})


def command_operator(command, keymap):
    if command in PANEL_DISPLAY_COMMANDS:
        return 'axismeld.panel_display'
    if command in MENU_SET_COMMANDS:
        return 'axismeld.menu_set'
    if command == 'view.swap_attribute_channel':
        return 'axismeld.swap_attribute_channel'
    if command == 'selection.select_all' and keymap in BONE_MAPS:
        return 'axismeld.select_all_bones'
    return 'axismeld.command'


def overlaps(event, owned):
    if event.get('type') != owned['type']:
        return False
    return bool(event.get('any')) or all(
        event.get(key, False) == -1 or event.get(key, False) == owned.get(key, False)
        for key in MODIFIERS)


def modeling_keymap(name, args):
    return not args.get('modal', False) and (
        name in {'Object Mode', 'Mesh', 'Object Non-modal', '3D View', '3D View Generic',
                 'AxisMeld Hotbox'} or
        (name.startswith('3D View Tool:') and not name.startswith('3D View Tool: Paint Grease Pencil')))


def command_targets(command):
    """The declared maps are shared by generation and conflict diagnostics."""
    if command in PANEL_DISPLAY_COMMANDS:
        return ('3D View Generic',)
    if command in SELECTION_COMMANDS:
        return SELECTION_MAPS
    if command == 'hotbox.open':
        return ('AxisMeld Hotbox',)
    if command in MODELING_SPECS:
        return keymap_targets(command)
    if command in OBJECT_BOUND_COMMANDS:
        return ('Object Mode',)
    if command in CONTEXT_TARGETS:
        return CONTEXT_TARGETS[command]
    return ('3D View',) if command.startswith('view.') else ('Object Mode', 'Mesh')


def _original_frames_space_play(name, args, operator, event, data, command, owned):
    return (command == 'hotbox.open' and name == 'Frames' and
            args == {'space_type': 'EMPTY', 'region_type': 'WINDOW'} and
            operator == 'screen.animation_play' and
            event == {'type': 'SPACE', 'value': 'PRESS'} and data is None and
            owned == {'type': 'SPACE', 'value': 'PRESS', 'alt': False,
                      'ctrl': False, 'shift': False, 'oskey': False})


def validate_global_bindings(base, bindings):
    """Reject profile inputs intercepted by shared window/screen shortcuts."""
    for name, args, content in base:
        if args.get('modal') or name not in {'Window', 'Screen', 'Screen Editing', 'Frames'}:
            continue
        for operator, event, data in content['items']:
            for command, owned in binding_events(bindings):
                if owned is not None and overlaps(event, owned):
                    # Screen Editing is activated on area edges; keep its exact native RMB
                    # item. It does not intercept the 3D View WINDOW component gesture.
                    if (command == COMPONENT_HOTBOX and name == 'Screen Editing' and
                            args == {'space_type': 'EMPTY', 'region_type': 'WINDOW'} and
                            operator == 'screen.area_options' and data is None and
                            event == {'type': 'RIGHTMOUSE', 'value': 'PRESS'} and
                            owned == baseline_bindings()[COMPONENT_HOTBOX]):
                        continue
                    if _original_frames_space_play(
                            name, args, operator, event, data, command, owned):
                        continue
                    raise ValueError(f'global input conflict: {command} with {name}/{operator}')


def generate_keymaps(base, bindings):
    result = deepcopy(base)
    # Context sessions must retain the native fallback for rejected contexts and rebinds.
    scoped = CONTEXT_HOTBOXES.union(MODELING_SPECS, OBJECT_BOUND_COMMANDS, MENU_SET_COMMANDS,
                                    SELECTION_COMMANDS, PANEL_DISPLAY_COMMANDS)
    owned = [event for layer in (baseline_bindings(), bindings) for key, event in layer.items()
             if event and key not in scoped]
    owned.extend({'type': key} for key in RESERVED_KEYS)
    for name, args, content in result:
        # Native operators poll the Maya preset, modeling context and highlighted/armed
        # transform gizmo. Other gizmos and unconstrained drags fall through unchanged.
        if name == 'Generic Gizmo Maybe Drag':
            content['items'].insert(0, ('axismeld.axis_select',
                                       {'type': 'LEFTMOUSE', 'value': 'CLICK'}, None))
        legacy_map = modeling_keymap(name, args)
        mode_map = (name in SELECTION_MAPS and not args.get('modal') and
                    args.get('space_type', 'EMPTY') == 'EMPTY' and args.get('region_type', 'WINDOW') == 'WINDOW')
        extra_map = mode_map or (name in {'Curve', 'Lattice'} and not args.get('modal', False))
        if not legacy_map and not extra_map:
            continue
        local_owned = list(owned) if legacy_map else []
        # Curve/Lattice only gain explicitly declared M3 shortcuts; native QWER and
        # non-modeling editor maps remain intact. View-wide fallback bindings are retained.
        local_owned.extend(event for layer in (baseline_bindings(), bindings)
                           for identifier, event in binding_events(layer)
                           if event and identifier in MODELING_SPECS and
                           name in keymap_targets(identifier))
        if name == 'Object Mode':
            local_owned.extend(event for identifier, event in binding_events(bindings)
                               if event and identifier in OBJECT_BOUND_COMMANDS)
        # Rebinding or disabling a menu set gives its old key back to the native view.
        menu_set_map = (name == '3D View' and args.get('space_type') == 'VIEW_3D'
                        and args.get('region_type', 'WINDOW') == 'WINDOW')
        if menu_set_map:
            local_owned.extend(event for key, event in bindings.items() if event and key in MENU_SET_COMMANDS)
        # Weight Paint can also activate Pose. Keep every native Pose fallback behind the two operators.
        if mode_map and name != 'Pose':
            local_owned.extend(event for key, event in bindings.items() if event and key in SELECTION_COMMANDS)
        content['items'] = [item for item in content['items']
                             if item[0] not in {'axismeld.menu_set', 'axismeld.swap_attribute_channel',
                                                'axismeld.select_all_bones', 'axismeld.panel_display'}
                             and not (item[0] == 'axismeld.command' and item[2] and
                                     any(('command', command) in item[2].get('properties', ())
                                         for command in (*CONTEXT_HOTBOXES, *OBJECT_BOUND_COMMANDS, 'selection.select_all')))
                            and not any(overlaps(item[1], event) for event in local_owned)]
        for command, event in binding_events(bindings):
            if command == 'hotbox.open' or (command in MENU_SET_COMMANDS and not menu_set_map):
                continue
            if command in SELECTION_COMMANDS and not mode_map:
                continue
            if command in PANEL_DISPLAY_COMMANDS and (args.get('space_type') != 'VIEW_3D' or
                                                       args.get('region_type', 'WINDOW') != 'WINDOW'):
                continue
            target = command_targets(command)
            if name in target and event is not None:
                operator = command_operator(command, name)
                item = (operator, dict(event), {'properties': [('command', command)]})
                # Generic also serves non-content regions. Keep the native asset shelf after our poll.
                if command in CONTEXT_HOTBOXES or command in PANEL_DISPLAY_COMMANDS or name == 'Pose':
                    content['items'].insert(0, item)
                else:
                    content['items'].append(item)
        if name in {'3D View Tool: Move', '3D View Tool: Rotate', '3D View Tool: Scale'}:
            content['items'][0:0] = [
                ('axismeld.axis_drag', {'type': 'MIDDLEMOUSE', 'value': 'PRESS'}, None),
                ('axismeld.axis_clear', {'type': 'ESC', 'value': 'PRESS'}, None),
            ]
    hotbox_items = []
    hotbox_event = bindings.get('hotbox.open')
    if hotbox_event is not None:
        hotbox_items.append(('axismeld.command', dict(hotbox_event),
                             {'properties': [('command', 'hotbox.open')]}))
    hotbox_maps = [entry for entry in result if entry[0] == 'AxisMeld Hotbox']
    if hotbox_maps:
        hotbox_maps[0][2]['items'] = hotbox_items
        result[:] = [entry for entry in result
                     if entry[0] != 'AxisMeld Hotbox' or entry is hotbox_maps[0]]
    elif hotbox_items:
        result.append(('AxisMeld Hotbox', {'space_type': 'VIEW_3D', 'region_type': 'WINDOW'},
                       {'items': hotbox_items}))
    return result


def addon_conflicts(keyconfig, bindings):
    """Report possible overlaps, never disable a third-party item."""
    conflicts = []
    if keyconfig is None:
        return conflicts
    for keymap in keyconfig.keymaps:
        extra_map = keymap.name in {'Curve', 'Lattice', *BONE_MAPS} and not keymap.is_modal
        if not modeling_keymap(keymap.name, {'modal': keymap.is_modal}) and not extra_map:
            continue
        for item in keymap.keymap_items:
            if not item.active:
                continue
            event = {'type': item.type, 'any': item.any,
                     **{key: getattr(item, key) for key in MODIFIERS}}
            for command, owned in binding_events(bindings):
                targets = command_targets(command)
                if extra_map and keymap.name not in targets and '3D View Generic' not in targets:
                    continue
                # Mode maps cannot run together. Shared view/tool maps can still
                # overlap mode bindings, so do not filter all maps by exact name.
                if (keymap.name in {'Object Mode', 'Mesh'} and keymap.name not in targets and
                        not {'3D View', '3D View Generic', 'AxisMeld Hotbox'}.intersection(targets)):
                    continue
                if owned is not None and overlaps(event, owned):
                    conflicts.append(f'Addon {keymap.name}: {item.idname} overlaps {command}')
    return conflicts
