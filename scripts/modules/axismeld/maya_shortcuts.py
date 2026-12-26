# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Final keyboard policy for the AxisMeld preset, before WM applies user/add-on diffs."""

# These native operators already implement the corresponding Maya gesture. Match
# map AND operator, not just the event. For example Ctrl+D is a driver in Outliner.
_NATIVE = {
    'Window': {
        'ctrl+N': 'wm.read_homefile', 'ctrl+O': 'wm.open_mainfile',
        'ctrl+S': 'wm.save_mainfile', 'ctrl+shift+S': 'wm.save_as_mainfile',
        'ctrl+alt+S': 'wm.save_mainfile', 'ctrl+Q': 'wm.quit_blender',
    },
    'Screen': {
        'G': 'screen.repeat_last', 'RET': 'file.execute', 'NUMPAD_ENTER': 'file.execute',
        'ESC': ('file.cancel', 'render.view_cancel'), 'ctrl+Z': ('asset.catalog_undo', 'ed.undo'),
    },
    'Frames': {'ESC': 'screen.animation_cancel'},
    'Outliner': {
        'RET': 'outliner.item_rename', 'F': 'outliner.show_active', 'DEL': 'outliner.delete',
        'ctrl+C': 'outliner.id_copy', 'ctrl+V': 'outliner.id_paste', 'S': 'anim.keyframe_insert',
    },
    'UV Editor': {'ctrl+C': 'uv.copy', 'ctrl+V': 'uv.paste'},
    'Image': {'A': 'image.view_all', 'F': 'image.view_selected'},
    'Node Editor': {
        'A': 'node.view_all', 'F': 'node.view_selected', 'Q': 'node.select_box',
        'ctrl+C': 'node.clipboard_copy', 'ctrl+V': 'node.clipboard_paste',
        'ctrl+X': 'node.delete_copy_reconnect', 'ctrl+D': 'node.duplicate_move',
        'DEL': 'node.delete', 'ESC': 'node.group_edit',
    },
    'Graph Editor': {
        'A': 'graph.view_all', 'F': 'graph.view_selected', 'Q': 'graph.select_box',
        'ctrl+C': 'graph.copy', 'ctrl+V': 'graph.paste', 'ctrl+D': 'graph.duplicate_move',
        'DEL': 'graph.delete', 'S': 'graph.keyframe_insert',
        'W': 'transform.translate', 'E': 'transform.rotate', 'R': 'transform.resize',
    },
    'Dopesheet': {
        'A': 'action.view_all', 'F': 'action.view_selected', 'Q': 'action.select_box',
        'ctrl+C': 'action.copy', 'ctrl+V': 'action.paste', 'ctrl+D': 'action.duplicate_move',
        'DEL': 'action.delete', 'S': 'action.keyframe_insert',
        'W': 'transform.transform', 'R': 'transform.transform',
    },
    'Mesh': {'ctrl+DEL': 'mesh.dissolve_mode', 'ctrl+H': 'mesh.hide'},
    'Curve': {'ctrl+H': 'curve.hide'},
    'Pose': {'ctrl+C': 'pose.copy', 'ctrl+V': 'pose.paste', 'ctrl+H': 'pose.hide'},
    'Armature': {
        'P': 'armature.parent_set', 'shift+P': 'armature.parent_clear',
        'ctrl+H': 'armature.hide', 'ctrl+D': 'armature.duplicate_move', 'DEL': 'wm.call_menu',
    },
}
_SET_KEY = {'S': 'LocRotScale', 'shift+W': 'Location', 'shift+E': 'Rotation', 'shift+R': 'Scaling'}
_TOOLS = {'Q': 'builtin.select_box', 'W': 'builtin.move', 'E': 'builtin.rotate', 'R': 'builtin.scale'}
# Keep text entry in its own focused editors. Do not inherit shortcuts to run scripts or open files.
_TEXT_CONTROLS = {
    'Text': frozenset({'text.' + name for name in (
        'move', 'move_select', 'delete', 'copy', 'cut', 'paste', 'line_break',
        'select_all', 'indent_or_autocomplete', 'unindent', 'overwrite_toggle')}),
    'Console': frozenset({'console.' + name for name in (
        'move', 'insert', 'delete', 'copy', 'paste', 'select_all', 'execute',
        'history_cycle', 'indent_or_autocomplete', 'unindent', 'clear_line')}),
    'Font': frozenset({'font.' + name for name in (
        'move', 'move_select', 'delete', 'text_copy', 'text_cut', 'text_paste', 'select_all', 'line_break')}),
}


def keyboard_chord(event):
    if event.get('key_modifier', 'NONE') != 'NONE':
        return True
    key = event['type']
    return not ('MOUSE' in key or key.startswith((
        'TRACKPAD', 'NDOF', 'PEN', 'TIMER', 'WINDOW', 'EVT_', 'ACTIONZONE', 'WHEEL',
        'ERASER', 'BUTTON', 'TEXTINPUT', 'XR_')))


def _native_binding(scope, operator, event, data):
    if operator in _TEXT_CONTROLS.get(scope, ()):
        return True
    if (event['value'] != 'PRESS' or event.get('any') or event.get('oskey') or
            event.get('hyper') or event.get('key_modifier', 'NONE') != 'NONE'):
        return False
    mods = ('ctrl', 'alt', 'shift')
    if any(event.get(m) not in (None, True, False) for m in mods):
        return False
    key = ''.join(m + '+' for m in mods if event.get(m)) + event['type']
    props = dict((data or {}).get('properties', ()))
    if operator == 'wm.tool_set_by_id' and scope in {'UV Editor', 'Pose', 'Armature', 'Metaball', 'Curves'}:
        return key in _TOOLS and props.get('name') == _TOOLS[key]
    if operator == 'anim.keyframe_insert_by_name' and scope in {'Object Mode', 'Pose'}:
        return key in _SET_KEY and props.get('type') == _SET_KEY[key]
    expected = _NATIVE.get(scope, {}).get(key, ())
    if operator not in ((expected,) if isinstance(expected, str) else expected):
        return False
    if operator == 'wm.save_mainfile':
        return bool(props.get('incremental')) == (key == 'ctrl+alt+S')
    if operator == 'wm.call_menu':
        return props.get('name') == 'VIEW3D_MT_edit_armature_delete'
    if operator == 'transform.transform':
        return props.get('mode') == {'W': 'TIME_TRANSLATE', 'R': 'TIME_SCALE'}[key]
    if operator.endswith('.hide'):
        return not props.get('unselected')
    return True


def _additions(scope):
    if scope == 'Screen':
        for operator in ('asset.catalog_redo', 'ed.redo'):
            yield operator, {'type': 'Y', 'ctrl': True, 'value': 'PRESS'}, None
    elif scope == 'Window':
        yield 'wm.splash', {'type': 'HOME', 'value': 'PRESS', 'alt': True}, None
        yield 'wm.url_open_preset', {'type': 'F1', 'value': 'PRESS'}, {'properties': [('type', 'MANUAL')]}
    elif scope == 'Graph Editor':
        yield 'graph.handle_type', {'type': 'D', 'value': 'PRESS'}, {'properties': [('type', 'AUTO')]}
        for key, normalized in (('ONE', False), ('THREE', True)):
            yield 'wm.context_set_boolean', {'type': key, 'value': 'PRESS'}, {
                'properties': [('data_path', 'space_data.use_normalization'), ('value', normalized)]}
    elif scope == 'Mesh':
        yield 'mesh.dissolve_mode', {'type': 'BACK_SPACE', 'ctrl': True, 'value': 'PRESS'}, None
    if scope in {'Mesh', 'Curve'}:
        yield scope.lower() + '.hide', {'type': 'H', 'value': 'PRESS', 'alt': True}, {
            'properties': [('unselected', True)]}
    if scope in {'Graph Editor', 'Dopesheet'}:
        yield 'anim.scene_range_frame', {'type': 'G', 'value': 'PRESS'}, None
        yield ('graph' if scope == 'Graph Editor' else 'action') + '.view_frame', {'type': 'T', 'value': 'PRESS'}, None
        for key, suffix in (('H', 'enable'), ('J', 'disable')):
            yield 'anim.channels_setting_' + suffix, {'type': key, 'value': 'PRESS'}, {
                'properties': [('type', 'PROTECT')]}
    for name, op in (('Graph Editor', 'graph'), ('Dopesheet', 'action'), ('Node Editor', 'node'),
                     ('Outliner', 'outliner')):
        if scope == name:
            for key, mods, action in (('A', {'ctrl': True, 'shift': True}, 'SELECT'),
                                      ('D', {'alt': True}, 'DESELECT'),
                                      ('I', {'ctrl': True, 'shift': True}, 'INVERT')):
                yield op + '.select_all', {'type': key, 'value': 'PRESS', **mods}, {'properties': [('action', action)]}


def _additional_keys(scope):
    if scope == 'Graph Editor':
        for key, action in (('I', 'INSERT'), ('W', 'TRANSLATE'), ('E', 'ROTATE'), ('R', 'SCALE'),
                            ('ZERO', 'FORWARD'), ('NINE', 'BACKWARD')):
            mods = ({'alt': True} if key == 'I' else {'shift': True} if key in {'ZERO', 'NINE'}
                    else {'ctrl': True, 'shift': True})
            yield 'graph.axismeld_key_step', {'type': key, 'value': 'PRESS', **mods}, {
                'properties': [('action', action)]}

    # The Image Editor owns its own polled, configurable shortcuts. Never attach
    # these to Window or Screen Editing, which would also catch text and images.
    if scope in {'Object Mode', 'Mesh'}:
        for row, mods in (('context.components.uv.uv', {}),
                          ('context.components.uv.shell', {'alt': True}),
                          ('context.convert.uv.uv', {'ctrl': True})):
            if scope == 'Object Mode' and mods.get('ctrl'):
                continue
            yield 'uv.axismeld_uv_marking_selection', {'type': 'F12', 'value': 'PRESS', **mods}, {
                'properties': [('row', row)]}
    elif scope == 'Sculpt':
        yield 'paint.mask_flood_fill', {'type': 'U', 'value': 'PRESS', 'shift': True}, {
            'properties': [('mode', 'VALUE'), ('value', 0.0)]}
        yield 'paint.mask_flood_fill', {'type': 'I', 'value': 'PRESS', 'ctrl': True, 'shift': True}, {
            'properties': [('mode', 'INVERT')]}
        for key, brush in (('ZERO', 'Mask'), ('ONE', 'Draw'), ('TWO', 'Smooth'),
                           ('THREE', 'Relax Slide'), ('FOUR', 'Grab'), ('FIVE', 'Pinch/Magnify'),
                           ('SIX', 'Flatten/Contrast')):
            yield 'brush.asset_activate', {'type': key, 'value': 'PRESS', 'ctrl': True}, {
                'properties': [('asset_library_type', 'ESSENTIALS'),
                               ('relative_asset_identifier',
                                'brushes/essentials_brushes-mesh_sculpt.blend/Brush/' + brush),
                               ('use_toggle', False)]}


def filter_factory_maps(maps):
    """Filter a private copy, retaining empty keymaps to stop WM default fallback."""
    from .keymap import overlaps
    for scope, args, content in maps:
        # Modal items are state transitions for an already running tool (including
        # axis constraints, confirmation and cancellation), not operator shortcuts.
        if args.get('modal'):
            continue
        items = []
        for operator, event, data in content['items']:
            if (scope == 'Sculpt' and operator == 'wm.radial_control' and
                    event in ({'type': 'S', 'value': 'PRESS'}, {'type': 'U', 'value': 'PRESS'})):
                key, path = ('B', 'size') if event['type'] == 'S' else ('M', 'strength')
                props = data['properties']
                if dict(props).get('data_path_primary') == 'tool_settings.sculpt.brush.' + path:
                    items.append((operator, {'type': key, 'value': 'PRESS'}, {
                        'properties': [*props, ('release_confirm', True), ('axismeld_hold', True)]}))
                continue
            if (scope in {'3D View', 'Dopesheet'} and data == {'active': False} and
                    operator in {'anim.axismeld_previous_camera_cut', 'anim.axismeld_next_camera_cut'}):
                data = None
            if operator == 'anim.axismeld_virtual_time':
                # A rejected tap has no second owner. The knife remains available in its menu.
                data = None
            if ('.axismeld_' in operator or not keyboard_chord(event) or
                    _native_binding(scope, operator, event, data)):
                items.append((operator, event, data))
        items.extend(_additions(scope))
        for entry in _additional_keys(scope):
            if not any(overlaps(evt, entry[1]) and (data or {}).get('active', True)
                       for _, evt, data in items):
                items.append(entry)
        content['items'] = items
    return maps
