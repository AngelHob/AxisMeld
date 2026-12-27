# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Transform generated keymap data. No mutation of Blender/addon user state."""
from copy import deepcopy

from . import interaction_keys
from .context_hotbox import COMPONENT_HOTBOX
from .context_conversion_hotbox import CONVERSION_HOTBOX
from .tool_hotbox import CURRENT_TOOL_HOTBOX, TOOL_ROOTS
from .soft_selection import TOGGLE as SOFT_SELECT
from .creation_hotbox import CREATE_HOTBOX
from .context_modeling_hotbox import MODEL_HOTBOX
from .object_modeling_hotbox import OBJECT_BOUND_COMMANDS
from .commands import (COMMANDS, MENU_SET_COMMANDS, PANEL_DISPLAY_COMMANDS, PRESET_NAME,
                       baseline_bindings, binding_events, RESERVED_KEYS, VIEW_MODE_KEYS, VIEW_STEP_KEYS)
from .profiles import KEY_TYPES, MODIFIERS
from .modeling_registry import SPECS as MODELING_SPECS, keymap_targets
from .modeling_mesh import SMOOTH_KEYS

CONTEXT_TARGETS = {COMPONENT_HOTBOX: ('Object Mode', 'Mesh', 'Curve', 'Lattice'),
                   CONVERSION_HOTBOX: ('Object Mode', 'Mesh'),
                   CURRENT_TOOL_HOTBOX: ('Object Mode', 'Mesh', 'Curve', 'Lattice'),
                   CREATE_HOTBOX: ('Object Mode',), MODEL_HOTBOX: ('Object Mode', 'Mesh', 'Curve')}
CONTEXT_HOTBOXES = frozenset(CONTEXT_TARGETS)
HELD_GESTURES = {
    interaction_keys.VIRTUAL_TIME: 'anim.axismeld_virtual_time',
    interaction_keys.CAMERA_FRAME: 'anim.axismeld_camera_frame_drag',
    SOFT_SELECT: 'view3d.axismeld_soft_selection',
    'transform.edit_pivot': 'view3d.axismeld_pivot',
    interaction_keys.TOGGLE_PIVOT: 'view3d.axismeld_pivot',
}
PIVOT_KEYS = frozenset({'transform.edit_pivot', interaction_keys.TOGGLE_PIVOT})
COMPONENT_PIVOT = 'view3d.axismeld_component_pivot'
_GESTURE_COMMANDS = {value: key for key, value in HELD_GESTURES.items() if key != interaction_keys.TOGGLE_PIVOT}
_GESTURE_COMMANDS[COMPONENT_PIVOT] = 'transform.edit_pivot'
MASK_TOGGLE = 'selection.toggle_component'
MASK_RETURN = 'view3d.axismeld_mask_return'
CONTROL_MAPS = {'EDIT_CURVE': 'Curve', 'EDIT_SURFACE': 'Curve', 'EDIT_LATTICE': 'Lattice'}
CONTROL_CLEAR = 'view3d.axismeld_control_clear'
CONTROL_SELECT = 'view3d.axismeld_control_select'
BONE_INVERT = 'pose.axismeld_bone_invert'
OBJECT_MESH_ENTRY = 'object.axismeld_object_mesh_entry'
MESH_ENTRY_KEYS = ('tool.mesh_poly_build', 'tool.mesh_knife')
CONTROL_SELECTION = {
    'Curve': ('selection.select_all', 'selection.grow', 'selection.shrink'),
    'Lattice': ('selection.select_all',),
}
CONTROL_DESELECT = {'Curve': 'curve.select_all', 'Lattice': 'lattice.select_all'}
MASK_MAPS = {'EDIT_ARMATURE': 'Armature', 'PARTICLE': 'Particle', **CONTROL_MAPS}
BONE_MAPS = ('Armature', 'Pose')
PLAYBACK = 'time.play_pause'
PLAYBACK_FALLBACK = 'anim.axismeld_playback_fallback'
# Only primary content-region modes outside the modeling and Pose operators.
PLAYBACK_MAPS = {
    'EDIT_ARMATURE': 'Armature', 'EDIT_CURVES': 'Curves', 'EDIT_METABALL': 'Metaball',
    'EDIT_POINTCLOUD': 'Point Cloud', 'PARTICLE': 'Particle', 'SCULPT': 'Sculpt',
    'SCULPT_CURVES': 'Sculpt Curves', 'PAINT_WEIGHT': 'Weight Paint',
    'PAINT_VERTEX': 'Vertex Paint', 'PAINT_TEXTURE': 'Image Paint',
    'EDIT_GREASE_PENCIL': 'Grease Pencil Edit Mode', 'PAINT_GREASE_PENCIL': 'Grease Pencil Draw Mode',
    'SCULPT_GREASE_PENCIL': 'Grease Pencil Sculpt Mode', 'WEIGHT_GREASE_PENCIL': 'Grease Pencil Weight Paint',
    'VERTEX_GREASE_PENCIL': 'Grease Pencil Vertex Paint',
}
SELECTION_MAPS = ('Object Mode', 'Mesh', *BONE_MAPS)
RING_FALLBACKS = {'UP_ARROW': 'mesh.select_more', 'DOWN_ARROW': 'mesh.select_less'}
SELECTION_COMMANDS = frozenset({'view.swap_attribute_channel', 'selection.select_all'})
DRAG_SELECTION_OPERATORS = {
    '3D View Tool: ' + tool + suffix: operator
    for tool, operator in (('Select Box', 'view3d.select_box'), ('Select Lasso', 'view3d.select_lasso'))
    for suffix in ('', ' (fallback)')
}


def gesture_command(item):
    """D and Insert use different modes of the same operator, including after remapping."""
    command = _GESTURE_COMMANDS.get(item.idname)
    if command == interaction_keys.CAMERA_FRAME and not getattr(item.properties, 'held', False):
        return None
    if command == 'transform.edit_pivot' and getattr(getattr(item, 'properties', None), 'toggle', False):
        return interaction_keys.TOGGLE_PIVOT
    return command


def command_operator(command, keymap):
    if command in MESH_ENTRY_KEYS and keymap == 'Object Mode':
        return OBJECT_MESH_ENTRY
    if command == MASK_TOGGLE and keymap in MASK_MAPS.values():
        return MASK_RETURN
    if command == 'selection.clear' and keymap in CONTROL_MAPS.values():
        return CONTROL_CLEAR
    if command == 'selection.invert' and keymap in BONE_MAPS:
        return BONE_INVERT
    if command in CONTROL_SELECTION.get(keymap, ()):
        return CONTROL_SELECT
    if command in PIVOT_KEYS and keymap == 'Mesh':
        return COMPONENT_PIVOT
    if command in HELD_GESTURES:
        return HELD_GESTURES[command]
    if command in PANEL_DISPLAY_COMMANDS:
        return 'view3d.axismeld_panel_display'
    if command in MENU_SET_COMMANDS:
        return 'wm.axismeld_menu_set'
    if command == 'view.swap_attribute_channel':
        return 'ui.axismeld_swap_attribute_channel'
    if command in interaction_keys.VIEW_TIME and keymap == 'Pose':
        return 'pose.axismeld_bone_command'
    if command in interaction_keys.BONE_COMMANDS and keymap in BONE_MAPS:
        return 'pose.axismeld_bone_command'
    if command == 'selection.select_all' and keymap in BONE_MAPS:
        return 'pose.axismeld_select_all_bones'
    return 'wm.axismeld_command'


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
    if command == interaction_keys.VIRTUAL_TIME:
        return (*SELECTION_MAPS, 'Curve', 'Lattice')
    if command == interaction_keys.CYCLE_RIG:
        return ('Pose',)
    if command in interaction_keys.VIEW_TIME:
        return ('3D View', 'Pose')
    if command == 'hotbox.open':
        return ('AxisMeld Hotbox',)
    if command in MESH_ENTRY_KEYS:
        return ('Mesh', 'Object Mode')
    if command in MODELING_SPECS:
        return keymap_targets(command)
    if command == interaction_keys.mask_menu.COMPONENT:
        return ('Object Mode', 'Mesh', 'Curve')
    if command in TOOL_ROOTS or command in {SOFT_SELECT, interaction_keys.RECENT_TOOL}:
        # Control point tools retain their native keymap as a fallback outside Maya panels.
        return ('Object Mode', 'Mesh', 'Curve', 'Lattice')
    if command in interaction_keys.VIEW:
        return ('3D View',)
    if command in PIVOT_KEYS:
        return ('Object Mode', 'Mesh')
    if command in OBJECT_BOUND_COMMANDS or command in interaction_keys.OBJECT:
        return ('Object Mode',)
    if command in CONTEXT_TARGETS:
        return CONTEXT_TARGETS[command]
    return ('3D View',) if command.startswith('view.') else ('Object Mode', 'Mesh')


def _original_frames_space_play(name, args, operator, event, data):
    return (name == 'Frames' and args == {'space_type': 'EMPTY', 'region_type': 'WINDOW'} and
            operator == 'screen.animation_play' and
            event == {'type': 'SPACE', 'value': 'PRESS'} and data is None)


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
                    if (command == 'hotbox.open' and owned == baseline_bindings()[command] and
                            _original_frames_space_play(name, args, operator, event, data)):
                        continue
                    raise ValueError(f'global input conflict: {command} with {name}/{operator}')

    # The shared 3D View handler runs after mode maps. A remap must not silently
    # dispatch e.g. object.delete in place of the requested menu set.
    defaults = baseline_bindings()
    remaps = [(command, event) for command, event in bindings.items()
              if (command in MENU_SET_COMMANDS or command in VIEW_STEP_KEYS or
                  command == interaction_keys.VIRTUAL_TIME or command in interaction_keys.STRICT_FALLBACKS)
              and event and event != defaults.get(command)]
    if not remaps:
        return
    # Check surviving handlers only. Generation can retire a former default
    # when a tool is rebound in the same profile. Leave the view's own map alone.
    keys = {event['type'] for _, event in remaps}
    earlier = []
    for name, args, content in base:
        if args.get('modal') or args.get('region_type', 'WINDOW') != 'WINDOW':
            continue
        if name in {'3D View Generic', '3D View'}:
            if args.get('space_type') != 'VIEW_3D':
                continue
        elif ((name not in _VIEW_MODES and name != 'Object Non-modal') or
              args.get('space_type', 'EMPTY') != 'EMPTY'):
            continue
        if any(event['type'] in keys for _, event, _ in content['items']):
            earlier.append((name, args, content))
    for name, _, content in generate_keymaps(earlier, bindings):
        for operator, event, data in content['items']:
            if ((data and not data.get('active', True)) or event.get('value') not in {'PRESS', 'ANY'} or
                    event.get('key_modifier', 'NONE') != 'NONE' or event.get('hyper') == 1):
                continue
            for command, owned in remaps:
                if command in {interaction_keys.VIRTUAL_TIME, interaction_keys.CAMERA_FRAME}:
                    if (name not in (*command_targets(command), 'Object Non-modal', '3D View Generic', '3D View')
                            or operator == HELD_GESTURES[command]):
                        continue
                elif command in VIEW_STEP_KEYS or command in interaction_keys.STRICT_FALLBACKS:
                    if (command in interaction_keys.OPTIONAL_OBJECT_KEYS or
                            command in interaction_keys.OBJECT_CHORDS) and name == 'Mesh':
                        continue
                    if name not in {'Object Mode', 'Mesh', 'Object Non-modal', '3D View Generic', '3D View'}:
                        continue
                    if operator == 'wm.axismeld_command' and data and ('command', command) in data.get('properties', ()):
                        continue
                elif name == '3D View':
                    continue
                if overlaps(event, owned):
                    shortcut = '+'.join([m.upper() for m in MODIFIERS if owned.get(m)] + [owned['type']])
                    raise ValueError(f'input conflict: {command} ({shortcut}) with {name}/{operator}')


def _bookmark_bindings(items, keymaps):
    # Never retire an existing shortcut, including a binding in a shared editor map.
    shared = {'Time Scrub', 'Dopesheet', 'Dopesheet Generic', 'Animation', 'Frames',
              'Markers', 'View2D', 'Screen', 'Screen Editing', 'Window'}
    occupied = [event for name, args, content in keymaps
                if not args.get('modal') and (name in shared or args.get('space_type') == 'DOPESHEET_EDITOR')
                for _, event, _ in content['items']]
    for operator, key, modifiers, properties in (
            ('add', 'T', {'alt': True}, [('quick', False)]),
            ('add', 'T', {'alt': True, 'shift': True}, [('quick', True)]),
            ('jump', 'SEMI_COLON', {}, [('direction', 'PREVIOUS')]),
            ('jump', 'QUOTE', {}, [('direction', 'NEXT')]),
            ('frame', 'BACK_SLASH', {'shift': True}, [('relative', 'CURRENT')]),
            ('frame', 'SEMI_COLON', {'shift': True}, [('relative', 'PREVIOUS')]),
            ('frame', 'QUOTE', {'shift': True}, [('relative', 'NEXT')])):
        gesture = {'type': key, 'value': 'PRESS', **modifiers}
        if not any(overlaps(event, gesture) for event in occupied):
            items.append(('action.axismeld_' + operator + '_bookmark', gesture, {'properties': properties}))


def _timeline_bindings(name, args, items, bindings):
    if args.get('modal') or args.get('region_type') != 'WINDOW':
        return
    if name == 'Time Scrub' and args.get('space_type') == 'EMPTY':
        # Blender polls this map only on the ruler, before Dopesheet click-select.
        # The plain-click observer always passes the event on to native scrubbing.
        plain = {'type': 'LEFTMOUSE', 'value': 'PRESS'}
        for index, (operator, event, _) in enumerate(items):
            if (operator == 'anim.change_frame' and event == plain and
                    not any(op == 'action.axismeld_clear_time_selection' for op, _, _ in items)):
                items.insert(index, ('action.axismeld_clear_time_selection', plain, None))
                break
        for alt in (False, True):
            gesture = dict(plain, shift=True)
            if alt:
                gesture['alt'] = True
            if not any(overlaps(event, gesture) for _, event, _ in items):
                items.append(('action.axismeld_select_time', gesture, None))
    elif name == 'Dopesheet' and args.get('space_type') == 'DOPESHEET_EDITOR':
        reset = {'type': 'BACK_SLASH', 'value': 'PRESS', 'alt': True}
        if not any(overlaps(event, reset) for _, event, _ in items):
            items.append(('action.axismeld_reset_playback_range', reset, None))
        for command, key, modifiers in (
                ('PREV_KEY', 'COMMA', {'repeat': True}),
                ('NEXT_KEY', 'PERIOD', {'repeat': True}),
                ('PREV_FRAME', 'COMMA', {'alt': True, 'repeat': True}),
                ('NEXT_FRAME', 'PERIOD', {'alt': True, 'repeat': True}),
                ('PLAY', 'V', {'alt': True}),
                ('START', 'V', {'alt': True, 'shift': True})):
            gesture = {'type': key, 'value': 'PRESS', **modifiers}
            if command == 'PLAY' and PLAYBACK in bindings:
                if not bindings[PLAYBACK]:
                    continue
                gesture = {key: value for key, value in bindings[PLAYBACK].items() if value is not False}
            if not any(overlaps(event, gesture) for _, event, _ in items):
                items.append(('action.axismeld_time_navigation', gesture, {'properties': [('command', command)]}))


def _history_replaces_parent_key(item, keys):
    # Only retire the exact unmodified Industry Object Mode defaults.
    operator, event, data = item
    key = event.get('type')
    if operator != 'object.select_hierarchy' or key not in keys:
        return False
    direction = 'PARENT' if key == 'LEFT_BRACKET' else 'CHILD'
    return (event == {'type': key, 'value': 'PRESS', 'repeat': True} and
            data == {'properties': [('direction', direction), ('extend', False)]})


def _component_pivot_available(items, command, event):
    # Recognize the Industry anchor. The final preset removes it even if D is unbound.
    matches = [item for item in items if overlaps(item[1], event)]
    if not matches:
        return True
    annotate = ('wm.tool_set_by_id', {'type': 'D', 'value': 'PRESS'},
                {'properties': [('name', 'builtin.annotate'), ('cycle', True)]})
    return (command == 'transform.edit_pivot' and event == baseline_bindings()[command]
            and matches == [annotate])


def _cut_shortcuts(items):
    # Industry owns Ctrl+arrows. Refresh only our exact opt-in rows, never user bindings.
    for direction, arrow in (('previous', 'LEFT_ARROW'), ('next', 'RIGHT_ARROW')):
        operator = 'anim.axismeld_' + direction + '_camera_cut'
        default = (operator, {'type': arrow, 'value': 'PRESS', 'ctrl': True}, {'active': False})
        # Older presets could contain several copies after multiple regenerations.
        items[:] = [row for row in items if row != default]
        if not any(item[0] == operator for item in items):
            items.append(default)


def _insert_missing(items, index, rows):
    """Insert factory gestures only once, preserving custom variants and native fallbacks."""
    items[index:index] = [row for row in rows if row not in items]


def _add_face_shell_pick(items):
    # Preserve the Industry row as the native fallback outside pure face selection.
    gesture = {'type': 'LEFTMOUSE', 'value': 'DOUBLE_CLICK'}
    native = ('mesh.loop_select', gesture, {'properties': [('extend', False), ('deselect', False),
                                                         ('toggle', False)]})
    hits = [row for row in items if row[1].get('value') in {'DOUBLE_CLICK', 'ANY'} and overlaps(row[1], gesture)]
    if hits == [native]:
        items.insert(items.index(native), ('mesh.axismeld_select_face_shell', gesture, None))


def generate_keymaps(base, bindings):
    result = deepcopy(base)
    history_keys = {event['type'] for key, event in bindings.items()
                    if key in VIEW_STEP_KEYS and event and event['type'] in VIEW_STEP_KEYS.values()
                    and not any(event.get(mod) for mod in MODIFIERS)}
    # Context sessions must retain the native fallback for rejected contexts and rebinds.
    scoped = CONTEXT_HOTBOXES.union(MODELING_SPECS, OBJECT_BOUND_COMMANDS, MENU_SET_COMMANDS, interaction_keys.KEYS,
                                    SELECTION_COMMANDS, PANEL_DISPLAY_COMMANDS, VIEW_MODE_KEYS, HELD_GESTURES)
    owned = [event for layer in (baseline_bindings(), bindings) for key, event in layer.items()
             if event and key not in scoped]
    # Preserve the old Maya exclusions even with a disabled shortcut or no preview
    # for this mode (notably Object Mode TWO would otherwise enter Edge mode).
    owned.extend({'type': key} for key in (*RESERVED_KEYS, *SMOOTH_KEYS.values()))
    for name, args, content in result:
        if name == 'Frames':
            # Keep the original row and ID so Blender can apply saved user edits over this preset.
            for i, (operator, event, data) in enumerate(content['items']):
                if _original_frames_space_play(name, args, operator, event, data):
                    content['items'][i] = (operator, event, {'active': False})
                    break
        if name in {'Time Scrub', 'Dopesheet'}:
            _timeline_bindings(name, args, content['items'], bindings)
        if (name in {'Outliner', 'View2D Buttons List'} and args.get('region_type') == 'WINDOW'
                and not args.get('modal')):
            pan = {'type': 'MIDDLEMOUSE', 'value': 'PRESS', 'ctrl': True, 'alt': True}
            if not any(overlaps(event, pan) for _, event, _ in content['items']):
                content['items'].append(('view2d.axismeld_fast_pan', pan, None))
        if (name == 'Outliner' and args.get('space_type') == 'OUTLINER' and
                args.get('region_type') == 'WINDOW' and not args.get('modal')):
            # Keep Period and explicit show_active calls native. Replace only Industry's exact F row.
            for i, (operator, event, data) in enumerate(content['items']):
                if (operator == 'outliner.show_active' and event == {'type': 'F', 'value': 'PRESS'}
                        and data is None):
                    content['items'][i] = (operator, event, {'properties': [('axismeld_reveal', True)]})
                    break
            # Only a real, selected object row claims this gesture. Preserve Alt+MMB pan.
            drag = {'type': 'MIDDLEMOUSE', 'value': 'CLICK_DRAG'}
            if not any(event.get('value') in {'PRESS', 'CLICK_DRAG', 'ANY'} and overlaps(event, drag)
                       for _, event, _ in content['items']):
                content['items'].append(('outliner.axismeld_hierarchy', drag, None))
        if (name == 'Dopesheet' and args.get('space_type') == 'DOPESHEET_EDITOR' and
                args.get('region_type') == 'WINDOW' and not args.get('modal')):
            _bookmark_bindings(content['items'], result)
            _cut_shortcuts(content['items'])
        if (name in {'3D View Tool: Edit Mesh, Loop Cut', '3D View Tool: Edit Mesh, Offset Edge Loop Cut'} and
                not args.get('modal') and
                args.get('space_type') == 'VIEW_3D' and args.get('region_type') == 'WINDOW'):
            # Native Slide passes through to the original macro. Leave MMB and Ctrl+R alone.
            offset = name == '3D View Tool: Edit Mesh, Offset Edge Loop Cut'
            macro = 'mesh.offset_edge_loops_slide' if offset else 'mesh.loopcut_slide'
            items = content['items']
            press = {'type': 'LEFTMOUSE', 'value': 'PRESS'}
            matches = [i for i, (_, event, _) in enumerate(items)
                       if event.get('value') in {'PRESS', 'ANY'} and overlaps(event, press)]
            if len(matches) == 1:
                index = matches[0]
                operator, event, data = items[index]
                if operator == macro and event == press and (data or {}).get('active', True):
                    props = [('axismeld_place', True)]
                    if offset:
                        props.append(('axismeld_offset', True))
                    items.insert(index, ('mesh.loopcut', press, {'properties': props}))
                    # Respect existing Shift clicks and drags too. The native invoke reads Shift once.
                    shift = dict(press, shift=True)
                    if not any(overlaps(other, shift) for _, other, _ in items):
                        items.insert(index + 1, ('mesh.loopcut', shift, {'properties': props.copy()}))
        if (name == '3D View Tool: Select Box' and not args.get('modal') and
                args.get('space_type') == 'VIEW_3D' and args.get('region_type', 'WINDOW') == 'WINDOW'):
            # Connect uses Select Box itself. Other tools keep their original mouse bindings.
            drag = {'type': 'MIDDLEMOUSE', 'value': 'CLICK_DRAG'}
            if not any(evt and overlaps(evt, drag) for _, evt in binding_events(bindings)):
                _insert_missing(content['items'], 0, [('mesh.axismeld_connect_drag', drag, None)])
        if (name == '3D View Tool: Edit Mesh, Knife' and not args.get('modal') and
                args.get('space_type') == 'VIEW_3D' and args.get('region_type') == 'WINDOW'):
            # The running Knife keeps its own modal map. These gestures are for an idle tool.
            items = content['items']
            for mode, button, extra in (('POINTER', 'LEFTMOUSE', {}),
                                        ('CENTER', 'MIDDLEMOUSE', {}),
                                        ('STEP', 'LEFTMOUSE', {'shift': True})):
                event = {'type': button, 'value': 'PRESS', 'ctrl': True, **extra}
                if not any(existing == event for _, existing, _ in items):
                    items.append(('mesh.knife_tool', event, {
                        'properties': [('wait_for_input', False), ('axismeld_insert_loop', mode)]}))
            drag = {'type': 'MIDDLEMOUSE', 'value': 'CLICK_DRAG'}
            if not any(event == drag for _, event, _ in items):
                items.append(('mesh.knife_tool', drag, {
                    'properties': [('wait_for_input', True), ('axismeld_quick_slice', True)]}))
            shift_drag = {'type': 'LEFTMOUSE', 'value': 'CLICK_DRAG', 'shift': True}
            if not any(overlaps(event, shift_drag) for _, event, _ in items):
                items.append(('mesh.knife_tool', shift_drag, {
                    'properties': [('wait_for_input', True), ('axismeld_shift_slice', True)]}))
            # Only the idle Knife gets first refusal. Keep both Mesh fallbacks intact.
            for key in ('BACK_SPACE', 'DEL'):
                press = {'type': key, 'value': 'PRESS'}
                if key == 'DEL' and bindings.get('edit.delete') != baseline_bindings()['edit.delete']:
                    continue
                if any(overlaps(event, press) for _, event, _ in items):
                    continue
                if any(event and overlaps(event, press) and (key != 'DEL' or command != 'edit.delete') and
                       any(target in {'Mesh', '3D View', '3D View Generic', 'Object Non-modal', 'AxisMeld Hotbox'}
                           for target in command_targets(command))
                       for command, event in binding_events(bindings)):
                    continue
                items.append(('mesh.axismeld_knife_dissolve', press, None))
        if (name == '3D View Tool: Edit Mesh, Bisect' and not args.get('modal') and
                args.get('space_type') == 'VIEW_3D' and args.get('region_type') == 'WINDOW'):
            # Only interactive Bisect. Poll one native selection gesture or fall through to the cut.
            drag = {'type': 'LEFTMOUSE', 'value': 'CLICK_DRAG'}
            items = content['items']
            if items and items[0] == ('mesh.bisect', drag, None):
                items[0:0] = [
                    ('mesh.axismeld_empty_tool_select', drag, None),
                    ('mesh.axismeld_empty_tool_lasso', dict(drag), None),
                ]
        if name == '3D View' and args == {'space_type': 'VIEW_3D', 'region_type': 'WINDOW'}:
            # Only the factory Shift click. Keep center picks and press/drag tools independent.
            click = {'type': 'LEFTMOUSE', 'value': 'CLICK', 'shift': True}
            for operator, event, settings in content['items']:
                if (operator == 'view3d.select' and event == click and
                        settings == {'properties': [('toggle', True)]}):
                    settings['properties'].append(('axismeld_shift_toggle', True))
                    break
        select_operator = DRAG_SELECTION_OPERATORS.get(name)
        if (select_operator and not args.get('modal') and
                args.get('space_type') == 'VIEW_3D' and args.get('region_type', 'WINDOW') == 'WINDOW'):
            if select_operator == 'view3d.select_box':
                # Both the primary tool and WM's active fallback precede the ordinary Tab search.
                tab = {'type': 'TAB', 'value': 'PRESS'}
                if (not any(evt and overlaps(evt, tab) for evt in bindings.values()) and
                        not any(overlaps(evt, tab) for _, evt, _ in content['items'])):
                    content['items'].append(('screen.axismeld_tab_stroke', tab, None))
            # Box and lasso toggle with Shift and add with Ctrl+Shift in Maya.
            # Plain drag still uses the tool's mode, including Intersect.
            drag = {'type': 'LEFTMOUSE', 'value': 'CLICK_DRAG', 'shift': True}
            for operator, event, settings in content['items']:
                if operator != select_operator or not settings:
                    continue
                if event == drag and settings.get('properties') == [('mode', 'ADD')]:
                    settings['properties'] = [('mode', 'XOR')]
                elif event == dict(drag, ctrl=True) and settings.get('properties') == [('mode', 'AND')]:
                    settings['properties'] = [('mode', 'ADD')]
        # Native operators poll the Maya preset, modeling context and highlighted/armed
        # transform gizmo. Other gizmos and unconstrained drags fall through unchanged.
        if name == 'Generic Gizmo Maybe Drag':
            # Axis/plane constraints only claim highlighted W/E/R handles in mesh edit mode.
            _insert_missing(content['items'], 0, [
                ('transform.axismeld_axis_select', {'type': 'LEFTMOUSE', 'value': 'CLICK'}, None),
                ('transform.axismeld_shift_drag', {'type': 'LEFTMOUSE', 'value': 'CLICK_DRAG', 'shift': True}, None),
                ('transform.axismeld_move_surface_slide', {'type': 'LEFTMOUSE', 'value': 'CLICK_DRAG'}, None),
                ('transform.axismeld_move_surface_slide', {'type': 'LEFTMOUSE', 'value': 'CLICK_DRAG',
                                                  'ctrl': True, 'shift': True}, None),
            ])
        legacy_map = modeling_keymap(name, args)
        mode_map = (name in SELECTION_MAPS and not args.get('modal') and
                    args.get('space_type', 'EMPTY') == 'EMPTY' and args.get('region_type', 'WINDOW') == 'WINDOW')
        extra_map = mode_map or (name in {'Curve', 'Lattice'} and not args.get('modal', False))
        if not legacy_map and not extra_map:
            continue
        local_owned = list(owned) if legacy_map else []
        # M3 shortcuts have explicit targets. Control tools are inserted in front of,
        # and never delete, the bundled Curve / Lattice primary tool bindings.
        local_owned.extend(event for layer in (baseline_bindings(), bindings)
                           for identifier, event in binding_events(layer)
                           if event and identifier in MODELING_SPECS and identifier not in interaction_keys.MODELING and
                           not (identifier in interaction_keys.PROXY_KEYS and event['type'] == 'ACCENT_GRAVE') and
                           name in keymap_targets(identifier))
        if name == 'Object Mode':
            if mode_map and history_keys:
                content['items'] = [item for item in content['items']
                                    if not _history_replaces_parent_key(item, history_keys)]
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
                             if item[0] not in {*_GESTURE_COMMANDS, 'wm.axismeld_menu_set', 'ui.axismeld_swap_attribute_channel',
                                                'pose.axismeld_select_all_bones', 'pose.axismeld_bone_command',
                                                'view3d.axismeld_panel_display', OBJECT_MESH_ENTRY}
                             and not (item[0] == 'wm.axismeld_command' and item[2] and
                                     any(('command', command) in item[2].get('properties', ())
                                         for command in (*CONTEXT_HOTBOXES, *OBJECT_BOUND_COMMANDS,
                                                         *VIEW_MODE_KEYS, *interaction_keys.KEYS, 'selection.select_all')))
                            and ((name in {'3D View Tool: Move', '3D View Tool: Rotate', '3D View Tool: Scale'} and
                                  item[0] in {'transform.axismeld_axis_drag', 'transform.axismeld_edge_drag', 'transform.axismeld_axis_clear'}) or
                                 (name == 'Object Non-modal' and item[0] in {'transform.axismeld_tweak_hold', 'transform.axismeld_tweak_move'}) or
                                 # Preserve wildcard bindings that also own the plain double-click.
                                 # Explicit Alt gestures still follow the preset's navigation rules.
                                 (mode_map and name == 'Mesh' and item[1].get('value') == 'DOUBLE_CLICK' and
                                  overlaps(item[1], {'type': 'LEFTMOUSE'})) or
                                 not any(overlaps(item[1], event) for event in local_owned))]
        for command, event in binding_events(bindings):
            if command == 'hotbox.open' or ((command in MENU_SET_COMMANDS or command in VIEW_MODE_KEYS)
                                            and not menu_set_map):
                continue
            if command in {interaction_keys.RECENT_TOOL, interaction_keys.mask_menu.COMPONENT,
                           interaction_keys.VIRTUAL_TIME}:
                if (not mode_map and (name not in {'Curve', 'Lattice'} or
                                      args.get('space_type', 'EMPTY') != 'EMPTY' or
                                      args.get('region_type', 'WINDOW') != 'WINDOW')):
                    continue
            elif command in interaction_keys.VIEW_TIME:
                if not menu_set_map and not (mode_map and name == 'Pose'):
                    continue
            elif command in interaction_keys.KEYS and not (menu_set_map if command in interaction_keys.VIEW else mode_map):
                continue
            if command in SELECTION_COMMANDS and not mode_map:
                continue
            if command in PANEL_DISPLAY_COMMANDS and (args.get('space_type') != 'VIEW_3D' or
                                                       args.get('region_type', 'WINDOW') != 'WINDOW'):
                continue
            target = command_targets(command)
            if name in target and event is not None:
                operator = command_operator(command, name)
                if operator == OBJECT_MESH_ENTRY:
                    # Never retire a native Object shortcut on behalf of an Edit Mesh tool.
                    if (not mode_map or event['type'].endswith('MOUSE') or
                            any(overlaps(existing, event) for _, existing, _ in content['items'])):
                        continue
                # Held gestures must see the real key PRESS, including user remaps.
                if command in HELD_GESTURES:
                    if mode_map or (command in {SOFT_SELECT, interaction_keys.VIRTUAL_TIME} and name in {'Curve', 'Lattice'} and
                                    args.get('space_type', 'EMPTY') == 'EMPTY' and
                                    args.get('region_type', 'WINDOW') == 'WINDOW'):
                        if operator == COMPONENT_PIVOT and not _component_pivot_available(
                                content['items'], command, event):
                            continue
                        args_held = ({'properties': [('toggle', True)]}
                                     if command == interaction_keys.TOGGLE_PIVOT else None)
                        if command == interaction_keys.CAMERA_FRAME:
                            args_held = {'properties': [('held', True)]}
                        if (command == interaction_keys.VIRTUAL_TIME and name == 'Mesh' and
                                event['type'] == 'K' and not any(event.get(mod) for mod in MODIFIERS)):
                            knife = ('wm.tool_set_by_id', {'type': 'K', 'value': 'PRESS'},
                                     {'properties': [('name', 'builtin.knife'), ('cycle', True)]})
                            if knife not in content['items']:
                                continue
                            args_held = {'properties': [('fallback', 'KNIFE')]}
                        content['items'].insert(0, (operator, dict(event), args_held))
                    continue
                key_event = dict(event)
                if command in interaction_keys.REPEAT:
                    key_event['repeat'] = True
                item = (operator, key_event, {'properties': [('command', command)]})
                # These chords intentionally coexist with native fallbacks, so the
                # event-based cleanup above leaves the old generated rows in place.
                if ((name in {'Curve', 'Lattice'} and command in TOOL_ROOTS) or
                        (command in interaction_keys.PROXY_KEYS and event['type'] == 'ACCENT_GRAVE')):
                    if item in content['items']:
                        content['items'].remove(item)
                # Generic also serves non-content regions. Keep the native asset shelf after our poll.
                if (command in CONTEXT_HOTBOXES or command in interaction_keys.KEYS or
                        command in PANEL_DISPLAY_COMMANDS or name == 'Pose'
                        or (name in {'Curve', 'Lattice'} and command in TOOL_ROOTS)):
                    content['items'].insert(0, item)
                else:
                    content['items'].append(item)
        if menu_set_map and not args.get('modal'):
            # These menu actions have no default chord. An explicit profile disable wins too.
            for command in (*interaction_keys.TOOL_OPTION_KEYS, *interaction_keys.PERSONAL):
                if command not in bindings:
                    content['items'].append(('wm.axismeld_command', {'type': 'NONE', 'value': 'PRESS'},
                                             {'active': False, 'properties': [('command', command)]}))
        if mode_map and name == 'Object Mode':
            # Show both actions in Preferences without taking Shift+[ / Shift+] from Select Hierarchy.
            for command, (bracket, _, _) in interaction_keys.ARRANGEMENTS.items():
                if command not in bindings:
                    content['items'].append(('wm.axismeld_command',
                                             {'type': bracket, 'value': 'PRESS', 'shift': True},
                                             {'active': False, 'properties': [('command', command)]}))
            # No Maya default for these menu actions. Keep the keyboard recorder blank.
            for command in interaction_keys.CAMERA_ACTIONS:
                if command not in bindings:
                    content['items'].append(('wm.axismeld_command', {'type': 'NONE', 'value': 'PRESS'},
                                             {'active': False, 'properties': [('command', command)]}))
        if (name in {'Curve', 'Lattice'} and not args.get('modal') and
                args.get('space_type', 'EMPTY') == 'EMPTY' and args.get('region_type', 'WINDOW') == 'WINDOW'):
            from . import control_walk_bindings as walk
            tails = [(walk.OPS[direction], {'type': walk.DIRECTIONS[direction][0],
                                            'value': 'PRESS', 'repeat': True}, None)
                     for direction in ('LEFT', 'RIGHT')]
            if name == 'Curve':
                tails.append(('transform.axismeld_hold_hull_length', {'type': 'L', 'value': 'PRESS'}, None))
            else:
                tails.extend((walk.OPS[direction], {'type': walk.DIRECTIONS[direction][0],
                                                    'value': 'PRESS', 'repeat': True, 'ctrl': True},
                              {'active': False}) for direction in ('IN', 'OUT'))
            content['items'][:] = [row for row in content['items'] if row not in tails]
        if (name == 'Curve' and not args.get('modal') and args.get('space_type', 'EMPTY') == 'EMPTY' and
                args.get('region_type', 'WINDOW') == 'WINDOW'):
            # Ctrl+L keeps Select Linked. Defer to custom profile bindings even in later maps.
            gesture = {'type': 'L', 'value': 'PRESS'}
            if not any(overlaps(event, gesture) for _, event, _ in content['items']) and not any(
                    event and overlaps(event, gesture) for _, event in binding_events(bindings)):
                content['items'].append(('transform.axismeld_hold_hull_length', gesture, None))
        if mode_map and name == 'Mesh':
            _add_face_shell_pick(content['items'])
            # Rebuild only the exact generated tails after the profile bindings.
            tails = [('mesh.axismeld_connect_tool_commit', {'type': key, 'value': 'PRESS'}, None)
                     for key in ('RET', 'NUMPAD_ENTER')]
            tails.extend(('mesh.axismeld_pick_walk_loop', {'type': key, 'value': 'PRESS'}, None)
                         for key in ('LEFT_ARROW', 'RIGHT_ARROW'))
            content['items'][:] = [row for row in content['items'] if row not in tails]
            for key in ('RET', 'NUMPAD_ENTER'):
                gesture = {'type': key, 'value': 'PRESS'}
                if not any(overlaps(event, gesture) for _, event, _ in content['items']) and not any(
                        event and overlaps(event, gesture) for _, event in binding_events(bindings)):
                    content['items'].append(('mesh.axismeld_connect_tool_commit', gesture, None))
            # Keep the original Grow / Shrink item as the native fallback, including repeat.
            items = content['items']
            for arrow, fallback in RING_FALLBACKS.items():
                gesture = {'type': arrow, 'value': 'PRESS', 'repeat': True}
                original = (fallback, gesture, None)
                if (original in items and sum(overlaps(evt, gesture) for _, evt, _ in items) == 1 and
                        not any(evt and key not in interaction_keys.WALK and overlaps(evt, gesture)
                                for key, evt in binding_events(bindings))):
                    items.insert(items.index(original), ('mesh.axismeld_pick_walk_loop', dict(gesture), None))
            for arrow in ('LEFT_ARROW', 'RIGHT_ARROW'):
                gesture = {'type': arrow, 'value': 'PRESS'}
                if not any(overlaps(event, gesture) for _, event, _ in content['items']) and not any(
                        event and command not in interaction_keys.WALK and overlaps(event, gesture)
                        for command, event in binding_events(bindings)):
                    content['items'].append(('mesh.axismeld_pick_walk_loop', gesture, None))
        if (name == '3D View' and args.get('space_type') == 'VIEW_3D' and
                args.get('region_type', 'WINDOW') == 'WINDOW'):
            gesture = {'type': 'MIDDLEMOUSE', 'value': 'CLICK_DRAG'}
            items = content['items']
            scrub = ('anim.axismeld_channel_scrub', gesture, None)
            # Keep the generated tail after the per-profile commands on repeated generation.
            if scrub in items:
                items.remove(scrub)
            if not any(op == scrub[0] or overlaps(event, gesture) for op, event, _ in items):
                items.append(scrub)
            if not args.get('modal'):
                _cut_shortcuts(content['items'])
                # The primary mapping remains authoritative. Keep the fallback behind native actions.
                items[:] = [item for item in items if item[0] != PLAYBACK_FALLBACK]
                if bindings.get(PLAYBACK):
                    items.append((PLAYBACK_FALLBACK, dict(bindings[PLAYBACK]), None))
        if name == 'Object Non-modal' and not args.get('modal'):
            # Keep Transfer Mode intact over another object. Only extend its default key.
            grave = {'type': 'ACCENT_GRAVE', 'value': 'PRESS'}
            for index, (operator, event, data) in enumerate(content['items']):
                if operator == 'object.transfer_mode' and event == grave and data is None:
                    _insert_missing(content['items'], index, [
                        ('transform.axismeld_tweak_hold', dict(grave), None),
                        ('transform.axismeld_tweak_move', {'type': 'MIDDLEMOUSE', 'value': 'CLICK_DRAG',
                                                  'key_modifier': 'ACCENT_GRAVE'}, None),
                    ])
                    break
        if name in {'3D View Tool: Move', '3D View Tool: Rotate', '3D View Tool: Scale'}:
            _insert_missing(content['items'], 0, [
                ('transform.axismeld_axis_drag', {'type': 'MIDDLEMOUSE', 'value': 'PRESS'}, None),
                ('transform.axismeld_edge_drag', {'type': 'MIDDLEMOUSE', 'value': 'PRESS',
                                         'ctrl': True, 'shift': True}, None),
                ('transform.axismeld_axis_clear', {'type': 'ESC', 'value': 'PRESS'}, None),
            ])
    # Each workspace tool owns its gestures. Leave Industry Poly Build unchanged.
    append_map = '3D View Tool: Edit Mesh, Append to Polygon'
    if not any(name == append_map for name, _args, _content in result):
        result.append((append_map, {'space_type': 'VIEW_3D', 'region_type': 'WINDOW'},
                       {'items': [
                           ('mesh.axismeld_append_polygon', {'type': 'LEFTMOUSE', 'value': 'PRESS'}, None),
                           ('mesh.axismeld_append_hover', {'type': 'MOUSEMOVE', 'value': 'ANY', 'any': True}, None),
                       ]}))
    quad_map = '3D View Tool: Edit Mesh, Quad Draw'
    if not any(name == quad_map for name, _args, _content in result):
        quad_items = [('mesh.axismeld_quad_draw', {'type': button, 'value': 'PRESS', **mods}, None)
                      for button in ('LEFTMOUSE', 'MIDDLEMOUSE')
                      for mods in ({}, {'shift': True}, {'ctrl': True}, {'ctrl': True, 'shift': True})]
        tab = {'type': 'TAB', 'value': 'PRESS'}
        if not any(evt and overlaps(evt, tab) for evt in bindings.values()):
            quad_items.append(('mesh.axismeld_quad_draw', tab, None))
        quad_items.extend(('mesh.axismeld_quad_hover', {'type': key, 'value': 'ANY', 'any': True}, None)
                          for key in ('MOUSEMOVE', 'LEFT_SHIFT', 'RIGHT_SHIFT', 'LEFT_CTRL',
                                      'RIGHT_CTRL', 'LEFT_ALT', 'RIGHT_ALT'))
        result.append((quad_map, {'space_type': 'VIEW_3D', 'region_type': 'WINDOW'},
                       {'items': quad_items}))
    hotbox_items = []
    hotbox_event = bindings.get('hotbox.open')
    if hotbox_event is not None:
        hotbox_items.append(('wm.axismeld_command', dict(hotbox_event),
                             {'properties': [('command', 'hotbox.open')]}))
    hotbox_maps = [entry for entry in result if entry[0] == 'AxisMeld Hotbox']
    if hotbox_maps:
        hotbox_maps[0][2]['items'] = hotbox_items
        result[:] = [entry for entry in result
                     if entry[0] != 'AxisMeld Hotbox' or entry is hotbox_maps[0]]
    elif hotbox_items:
        result.append(('AxisMeld Hotbox', {'space_type': 'VIEW_3D', 'region_type': 'WINDOW'},
                       {'items': hotbox_items}))
    from . import control_walk_bindings, editor_keys, paint_return_keys
    editor_keys.add_keymaps(result, bindings)
    # A click with the key held opens the marking menu. Keep the exact factory key
    # as the direct fallback in other layouts, when disabled or after a user edit.
    for name, args, content in result:
        if name != 'Object Mode' or args.get('modal') or args.get('space_type') != 'EMPTY':
            continue
        chord = {'type': 'S', 'value': 'PRESS', 'shift': True}
        original = ('anim.keyframe_insert', chord, None)
        items = content['items']
        if [item for item in items if overlaps(item[1], chord)] == [original]:
            items.insert(items.index(original), (editor_keys.KEY_MARK, dict(chord), None))
    control_walk_bindings.install(result, bindings)
    paint_return_keys.install(result, bindings)
    # Supplemental bindings never displace native controls or invalidate a mesh profile.
    for name, args, content in result:
        if ((name not in MASK_MAPS.values() and name not in BONE_MAPS) or
                args.get('modal') or args.get('space_type') != 'EMPTY' or
                args.get('region_type', 'WINDOW') != 'WINDOW'):
            continue
        items = content['items']
        items[:] = [item for item in items if item[0] not in {MASK_RETURN, CONTROL_CLEAR, CONTROL_SELECT, BONE_INVERT}]
        commands = (MASK_TOGGLE,) if name in MASK_MAPS.values() else ()
        if name in BONE_MAPS:
            commands += ('selection.invert',)
        if name in CONTROL_SELECTION:
            commands += ('selection.clear', *CONTROL_SELECTION[name])
        for command in commands:
            event = bindings.get(command)
            if not event or event['type'].endswith('MOUSE'):
                continue
            hits = [i for i, item in enumerate(items) if overlaps(item[1], event)]
            if hits:
                # Retain Industry's exact Ctrl+Shift+A clear as the native fallback.
                if (command != 'selection.select_all' or len(hits) != 1 or
                        items[hits[0]] != (CONTROL_DESELECT[name],
                                           {'type': 'A', 'value': 'PRESS', 'ctrl': True, 'shift': True},
                                           {'properties': [('action', 'DESELECT')]})):
                    continue
            item = (command_operator(command, name), dict(event), {'properties': [('command', command)]})
            items.insert(hits[0] if hits else len(items), item)
    return result


# Match the content-region handlers in space_view3d.cc. A mode handler can
# shadow shared shortcuts even when AxisMeld installs nothing on that map.
_MODEL_MODES = frozenset({'Object Mode', 'Mesh', 'Curve', 'Lattice'})
_VIEW_MODES = _MODEL_MODES.union(BONE_MAPS, {
    'Curves', 'Metaball', 'Particle', 'Point Cloud', 'Font', 'Sculpt', 'Sculpt Curves',
    'Weight Paint', 'Vertex Paint', 'Image Paint', 'Paint Curve',
    'Paint Face Mask (Weight, Vertex, Texture)', 'Paint Vertex Selection (Weight, Vertex)',
    'Grease Pencil Selection', 'Grease Pencil Edit Mode', 'Grease Pencil Draw Mode',
    'Grease Pencil Sculpt Mode', 'Grease Pencil Weight Paint', 'Grease Pencil Vertex Paint',
    'Grease Pencil Brush Stroke', 'Grease Pencil Fill Tool',
})
_TOOL_MODES = {'Object': 'Object Mode', 'Edit Curve': 'Curve', 'Edit Surface': 'Curve',
               'Edit Text': 'Font', 'Paint Weight': 'Weight Paint', 'Paint Vertex': 'Vertex Paint',
               'Paint Texture': 'Image Paint', 'Paint Grease Pencil': 'Grease Pencil Draw Mode',
               'Edit Grease Pencil': 'Grease Pencil Edit Mode'}


def preset_keymaps(base, bindings):
    """Materialize only the shortcuts supported by the AxisMeld preset."""
    from .maya_shortcuts import filter_factory_maps
    return filter_factory_maps(generate_keymaps(base, bindings))


def _map_modes(keymap):
    if keymap.is_modal or getattr(keymap, 'region_type', 'WINDOW') != 'WINDOW':
        return frozenset()
    name = keymap.name
    tool = name.startswith('3D View Tool:')
    space = 'VIEW_3D' if tool or name in {'3D View', '3D View Generic', 'AxisMeld Hotbox'} else 'EMPTY'
    if getattr(keymap, 'space_type', space) != space:
        return frozenset()
    if tool and ',' in name:
        mode = name.partition(': ')[2].partition(',')[0]
        name = _TOOL_MODES.get(mode, mode.removeprefix('Edit '))
    elif tool or name in {'Window', 'Screen', 'Frames', 'Object Non-modal',
                          '3D View', '3D View Generic', 'AxisMeld Hotbox'}:
        return _VIEW_MODES
    return frozenset({name}) if name in _VIEW_MODES else frozenset()


def connect_key_free(keyconfigs, key):
    """Yield to customized or conflicting assignments. Keep the preset's Rename path intact."""
    if (key not in {'RET', 'NUMPAD_ENTER'} or getattr(keyconfigs.active, 'name', '') != PRESET_NAME
            or not keyconfigs.user):
        return False
    has_commit = False
    for km in keyconfigs.user.keymaps:
        if 'Mesh' not in _map_modes(km):
            continue
        if km.name.startswith('3D View Tool:') and km.name != '3D View Tool: Select Box':
            continue
        for item in km.keymap_items:
            if not item.active or item.type != key or item.key_modifier != 'NONE':
                continue
            if not item.any and (item.hyper == 1 or any(getattr(item, m) == 1 for m in MODIFIERS)):
                continue
            if km.name == 'Mesh' and item.idname == 'mesh.axismeld_connect_tool_commit':
                has_commit = True
                continue
            if item.is_user_defined or item.is_user_modified or item.id <= 0:
                return False
            if km.name == 'Screen' and item.idname == 'file.execute':
                continue
            if (key == 'RET' and km.name == '3D View' and item.idname == 'wm.call_panel' and
                    item.value == 'PRESS' and not item.any and
                    getattr(item.properties, 'name', None) == 'TOPBAR_PT_name' and
                    not item.properties.keep_open):
                base = keyconfigs.active.keymaps.get(km.name)
                original = next((k for k in base.keymap_items if k.id == item.id), None) if base else None
                if (original and original.type == key and original.idname == item.idname and
                        original.value == item.value and dict(original.properties.items()) == dict(item.properties.items())):
                    continue
            return False
    return has_commit


def smooth_key_free(keyconfigs, mode, command):
    """Only claim an unmodified preview digit with no other effective owner."""
    if getattr(keyconfigs.active, 'name', '') != PRESET_NAME or not keyconfigs.user:
        return False
    key = SMOOTH_KEYS[command]
    scope = {'OBJECT': 'Object Mode', 'EDIT_MESH': 'Mesh'}.get(mode)
    if scope not in keymap_targets(command):
        return False
    # The merged map includes late add-ons and their user overrides. A disabled
    # item in this map must not block the shortcut just because its source exists.
    for km in keyconfigs.user.keymaps:
        if scope not in _map_modes(km):
            continue
        for item in km.keymap_items:
            if not item.active or item.type != key:
                continue
            if not item.any and (item.hyper == 1 or any(getattr(item, m) == 1 for m in MODIFIERS)):
                continue
            if item.idname == 'wm.axismeld_command' and getattr(item.properties, 'command', '') == command:
                continue
            return False
    return True


def playback_key_free(context, event):
    """Use only a live primary chord. A disabled or rebound primary must release its old key."""
    scope = PLAYBACK_MAPS.get(context.mode)
    configs = context.window_manager.keyconfigs
    if not scope or getattr(configs.active, 'name', '') != PRESET_NAME or not configs.user:
        return False
    primary = False
    # The merged map includes add-ons and their per-user disabled overrides.
    for km in configs.user.keymaps:
        if scope not in _map_modes(km):
            continue
        for item in km.keymap_items:
            if (not item.active or item.type != event.type or item.key_modifier != 'NONE' or
                    item.idname == PLAYBACK_FALLBACK):
                continue
            if not item.any and not all(getattr(item, key) in {-1, int(getattr(event, key))}
                                        for key in (*MODIFIERS, 'hyper')):
                continue
            if (km.name == '3D View' and item.idname == 'wm.axismeld_command' and
                    getattr(item.properties, 'command', '') == PLAYBACK):
                primary |= item.value in {'ANY', 'PRESS'}
            elif item.is_user_defined or item.is_user_modified or item.id <= 0 or km.name == scope:
                return False
    return primary


def interaction_mode(mode):
    return {'OBJECT': 'Object Mode', 'EDIT_MESH': 'Mesh', 'EDIT_CURVE': 'Curve',
            'EDIT_SURFACE': 'Curve', 'EDIT_LATTICE': 'Lattice', 'POSE': 'Pose',
            'EDIT_ARMATURE': 'Armature', 'SCULPT': 'Sculpt'}.get(mode)


def interaction_key_free(context, command, event):
    """Keep an effective custom binding ahead of an implicit Maya chord."""
    if (command in interaction_keys.OPTIONAL_OBJECT_KEYS or command in interaction_keys.OBJECT_CHORDS or
            command in interaction_keys.TOOL_OPTION_KEYS or command in interaction_keys.PERSONAL) and (
            event.type not in KEY_TYPES or event.type.endswith('MOUSE')):
        return False
    configs = context.window_manager.keyconfigs
    if getattr(configs.active, 'name', '') != PRESET_NAME or not configs.user:
        return False
    scope = interaction_mode(context.mode)
    if not scope or scope not in _command_modes(command):
        return False
    strict = command in interaction_keys.STRICT_FALLBACKS or command in interaction_keys.PROXY_KEYS
    for km in configs.user.keymaps:
        if scope not in _map_modes(km):
            continue
        for item in km.keymap_items:
            if not item.active or item.type != event.type:
                continue
            # View and layout shortcuts yield even to stock bindings or release-only shortcuts.
            if not strict and item.value not in {'ANY', 'PRESS'}:
                continue
            if (item.idname in {'wm.axismeld_command', 'pose.axismeld_bone_command'} and
                    getattr(item.properties, 'command', '') == command):
                continue
            if command in {interaction_keys.VIRTUAL_TIME, interaction_keys.CAMERA_FRAME} and gesture_command(item) == command:
                continue
            if not strict and not (
                    item.is_user_defined or item.is_user_modified or item.id <= 0):
                continue
            if item.key_modifier != 'NONE':
                continue
            if item.any or all(getattr(item, key) in {-1, int(getattr(event, key))}
                               for key in (*MODIFIERS, 'hyper')):
                return False
    return True


def _command_modes(command, *, pose_space=False):
    if command in interaction_keys.VIEW_FALLBACKS:
        return frozenset({'Object Mode', 'Mesh'})
    if command == PLAYBACK:
        return _MODEL_MODES.union({'Pose'}, PLAYBACK_MAPS.values())
    if command in interaction_keys.VIEW_TIME:
        return _MODEL_MODES.union({'Pose'})
    if command in interaction_keys.VIEW:
        return _MODEL_MODES
    if command in VIEW_STEP_KEYS:
        return frozenset({'Object Mode', 'Mesh'})
    if command in VIEW_MODE_KEYS:
        return _MODEL_MODES
    if command in MENU_SET_COMMANDS or command in PANEL_DISPLAY_COMMANDS:
        return _VIEW_MODES
    if command == 'hotbox.open':
        return (_MODEL_MODES.union({'Pose', 'Sculpt', 'Grease Pencil Edit Mode', 'Grease Pencil Draw Mode'})
                if pose_space else _MODEL_MODES)
    targets = command_targets(command)
    return frozenset({'Object Mode', 'Mesh'}) if '3D View' in targets else frozenset(targets)


def addon_conflicts(keyconfig, bindings):
    """Check a supplied profile before a merged user keymap is available."""
    conflicts = []
    if keyconfig is None:
        return conflicts
    by_key = {}
    for command, event in binding_events(bindings):
        if event:
            # This profile-only check assumes the preset Frames fallback is still intact.
            pose_space = command == 'hotbox.open' and event == baseline_bindings()[command]
            modes = _command_modes(command, pose_space=pose_space)
            by_key.setdefault(event['type'], []).append((command, event, modes))
    for keymap in keyconfig.keymaps:
        modes = _map_modes(keymap)
        if not modes:
            continue
        for item in keymap.keymap_items:
            if not item.active or getattr(item, 'value', 'PRESS') not in {'PRESS', 'ANY'}:
                continue
            if (not item.any and getattr(item, 'hyper', False) == 1 or
                    getattr(item, 'key_modifier', 'NONE') != 'NONE'):
                continue
            event = {'type': item.type, 'any': item.any,
                     **{key: getattr(item, key) for key in MODIFIERS}}
            for command, owned, targets in by_key.get(item.type, ()):
                if not modes.isdisjoint(targets) and overlaps(event, owned):
                    conflicts.append(f'Addon {keymap.name}: {item.idname} overlaps {command}')
    return conflicts


def _pose_space_owner(keyconfigs):
    """Mirror the shared gate in wm_axismeld_extended_hotbox, without polling."""
    def mapping(config, name):
        return next((km for km in config.keymaps if km.name == name and _map_modes(km)), None)

    def bare(item, enabled):
        return (item.active == enabled and item.type == 'SPACE' and item.value == 'PRESS' and not item.any
                and item.key_modifier == 'NONE' and not item.hyper
                and not any(getattr(item, mod) for mod in MODIFIERS))

    def original(name, operator, properties, *, enabled=True):
        base = mapping(keyconfigs.active, name)
        live = mapping(keyconfigs.user, name)
        if not base or not live:
            return None
        for item in live.keymap_items:
            if name == 'AxisMeld Hotbox':
                # Only the first matching entry is inspected by the WM hotbox gate.
                if (not item.active or item.type != 'SPACE' or item.value not in {'PRESS', 'ANY'}
                        or item.key_modifier != 'NONE' or (not item.any and item.hyper == 1)
                        or not (item.any or all(getattr(item, mod) != 1 for mod in MODIFIERS))):
                    continue
            if (item.id > 0 and not item.is_user_defined and not item.is_user_modified
                    and item.idname == operator and bare(item, enabled) and dict(item.properties.items()) == properties):
                preset = next((k for k in base.keymap_items if k.id == item.id), None)
                if (preset and preset.idname == operator and bare(preset, enabled)
                        and item.map_type == preset.map_type and item.repeat == preset.repeat
                        and dict(preset.properties.items()) == properties):
                    return item.id
            if name == 'AxisMeld Hotbox':
                break
        return None

    if original('Frames', 'screen.animation_play', {}, enabled=False) is not None:
        return original('AxisMeld Hotbox', 'wm.axismeld_command', {'command': 'hotbox.open'})
    return None


def binding_declaration(km, item):
    # KeyMapItem.compare tests event overlap. It rejects inactive items and
    # ignores operator parameters, so it cannot identify an add-on declaration.
    arguments = () if km.is_modal or item.properties is None else tuple(
        (name, repr(value)) for name, value in item.properties.items())
    return (km.name, km.space_type, km.region_type, km.is_modal, item.idname, item.propvalue,
            item.type, item.value, item.key_modifier, item.any, item.ctrl, item.shift, item.alt,
            item.oskey, item.hyper, item.direction, item.repeat, tuple(sorted(arguments)))


def conflict_row(km, item):
    """Within one effective keyconfig an item ID is local to its keymap."""
    return km.name, km.space_type, km.region_type, km.is_modal, item.id


def live_conflicts(keyconfigs, *, locations=None):
    """Read the effective maps, including disabled overrides and late add-ons.

    Report potential collisions only. A poll or PASS_THROUGH can still allow
    another handler. Never run an operator or cache RNA across keymap rebuilds.
    """
    if getattr(keyconfigs.active, 'name', '') != PRESET_NAME or not keyconfigs.user:
        return []
    addons = {}
    for km in getattr(keyconfigs.addon, 'keymaps', ()):
        if _map_modes(km):
            for item in km.keymap_items:
                if item.active:
                    addons.setdefault((km.name, item.idname, item.type), []).append(item)
    maps = [(km, modes) for km in keyconfigs.user.keymaps if (modes := _map_modes(km))]
    user_changes = any(km.is_user_modified for km, _ in maps)
    if not addons and not user_changes:
        return []

    addon_keys = {key for _, _, key in addons}
    pose_id = _pose_space_owner(keyconfigs) if user_changes or 'SPACE' in addon_keys else None
    owners = []
    by_key = {}
    for km, modes in maps:
        for item in km.keymap_items:
            if not item.active or (not user_changes and item.type not in addon_keys):
                continue
            command = None
            if item.idname in _GESTURE_COMMANDS:
                command = gesture_command(item)
            elif '.axismeld_' in item.idname:
                command = getattr(item.properties, 'command', None)
                if command not in COMMANDS or item.idname != command_operator(command, km.name):
                    continue
            changed = item.is_user_defined or item.is_user_modified
            # The same operator and key may be native on a different modifier.
            candidates = addons.get((km.name, item.idname, item.type))
            addon = bool(candidates and any(item.compare(raw) for raw in candidates))
            if command:
                pose_space = (pose_id is not None and km.name == 'AxisMeld Hotbox' and item.id == pose_id)
                scope = modes.intersection(_command_modes(command, pose_space=pose_space))
                if scope:
                    owners.append((km, item, command, scope, changed or addon))
            by_key.setdefault(item.type, []).append((km, modes, item, command, changed, addon))

    result = {}
    for owner, item, command, scope, changed in owners:
        for source, modes, peer, other, edited, addon in by_key[item.type]:
            # Built-in fallbacks and the two context-dependent menus are intentional.
            if not (changed or edited or addon) or scope.isdisjoint(modes) or command == other:
                continue
            if {command, other} == {CREATE_HOTBOX, MODEL_HOTBOX} or not item.compare(peer):
                continue
            shortcut = item.to_string() or item.type
            identity = other or peer.idname
            pair = shortcut, source.name, frozenset({command, identity})
            report = result.setdefault(pair, (shortcut, command, source.name, identity, addon, bool(other)))
            if locations is not None:
                rows = locations.setdefault(report, set())
                rows.add(conflict_row(owner, item))
                rows.add(conflict_row(source, peer))
    return list(result.values())
