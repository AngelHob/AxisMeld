# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed desktop menu entries for commands also available in a pane or marking menu."""

import logging

from . import (
    commands, custom_axis, hotbox_generate, mask_menu, menubar_visibility,
    pane_renderer, tool_actions, tool_hotbox, viewport_actions as view,
)


# These operate on the selected object, never a pointer UID. The other Object
# hotbox actions already resolve through modeling_adapter or modifier presets.
_OBJECT_MESH = ('object.modeling_fill_holes', 'object.modeling_extrude', 'object.modeling_remesh_options')
_OBJECT_SHADING = ('object.modeling_edge_display', 'object.modeling_harden_edges',
                   'object.modeling_soften_edges', 'object.modeling_edge_angle',
                   'object.modeling_edge_angle_options')
_OBJECT_TOOLS = ('tool.object_mesh_loopcut', 'tool.object_mesh_offset_loop')
_TRANSFORM_PIES = ('view.orientations_pie', 'view.pivot_pie')

# This is deliberately smaller than commands.COMMANDS. A keyboard hold, a native
# hotbox release or a pointer target cannot be reconstructed from a TOPBAR click.
_ADAPTER = frozenset({
    *_OBJECT_MESH, *_OBJECT_SHADING, *_OBJECT_TOOLS, *_TRANSFORM_PIES,
    'view.walk', 'mode.object', 'tool.select', 'tool.recent', 'tool.empty_poly_build', 'tool.empty_poly_build.options',
    'view.tool_settings', 'view.search_commands', 'view.manipulator_larger', 'view.manipulator_smaller',
    'view.focus_selected', 'view.frame_all', 'view.perspective', 'view.side', 'view.front', 'view.top',
    'view.left', 'view.back', 'view.bottom', 'view.toggle_quad', 'view.material_preview',
    'view.wireframe', 'view.shaded', 'view.cycle_background', 'display.displacement_preview',
    'display.isolate_selected', 'selection.walk_up', 'selection.walk_down', 'selection.walk_left',
    'selection.walk_right', 'material.assign_new', 'time.select_prev_key', 'time.select_next_key',
    'hotbox.display_rows', *tool_hotbox.ORIENTATIONS, *tool_hotbox.SELECTION_TOOLS, *mask_menu.COMMANDS,
})
_PANELS = frozenset({
    'panel.single_pane', 'panel.four_panes', view.EDIT_LAYOUTS, view.REFERENCE_PANEL,
    view.LOOK_THROUGH, view.LOOK_OPTIONS, view.BOOKMARK_OPTIONS, *view.NEW_CAMERAS,
    *view.LISTS, *view.PANEL_NAMES,
})
_SWAP = 'view.swap_attribute_channel'
_PANEL_DISPLAY = commands.PANEL_DISPLAY_COMMANDS
COMMANDS = frozenset({
    *_ADAPTER, *_PANELS, *_PANEL_DISPLAY, _SWAP, tool_hotbox.ANGLE_OPTIONS,
    *tool_actions.COMMANDS, *custom_axis.COMMANDS, *hotbox_generate.COMMANDS,
    *menubar_visibility.COMMANDS, *view.NAVIGATION_OPTIONS, *pane_renderer.COMMANDS,
})


def _provider(key):
    if key in tool_actions.COMMANDS:
        return tool_actions
    if key in custom_axis.COMMANDS:
        return custom_axis
    if key in hotbox_generate.COMMANDS:
        return hotbox_generate
    if key in menubar_visibility.COMMANDS:
        return menubar_visibility
    if key in view.NAVIGATION_OPTIONS:
        from . import navigation_options
        return navigation_options
    if key in pane_renderer.COMMANDS:
        return pane_renderer
    if key in _PANELS:
        return view
    if key == tool_hotbox.ANGLE_OPTIONS:
        from . import pick_angle
        return pick_angle
    if key in _ADAPTER:
        from . import adapter
        return adapter
    return None


_QUERY_ERRORS = (AttributeError, ReferenceError, RuntimeError, ValueError, TypeError, KeyError, IndexError)


def available(context, key):
    try:
        return _available(context, key)
    except _QUERY_ERRORS:
        logging.getLogger(__name__).exception('Cannot query application action %s', key)
        return False, 'Native operation is unavailable'


def _available(context, key):
    if key == 'mode.object' and context.mode == 'OBJECT':
        return False, 'Object Mode is already active'
    if key in _PANEL_DISPLAY or key == _SWAP:
        import bpy
        if key == _SWAP:
            ready = bpy.ops.ui.axismeld_swap_attribute_channel.poll()
        else:
            ready = bpy.ops.view3d.axismeld_panel_display.poll() and bpy.ops.screen.screen_full_area.poll()
        return (True, '') if ready else (False, 'Requires an available Maya viewport')
    provider = _provider(key)
    return provider.available(context, key) if provider else (False, 'Unknown AxisMeld command')


def run(context, key):
    if key in _PANEL_DISPLAY or key == _SWAP:
        import bpy
        op = bpy.ops.ui.axismeld_swap_attribute_channel if key == _SWAP else bpy.ops.view3d.axismeld_panel_display
        return op('EXEC_DEFAULT', False, command=key) if available(context, key)[0] else {'CANCELLED'}
    provider = _provider(key)
    return provider.run(context, key) if provider else {'CANCELLED'}


def command_state(context, key):
    try:
        return _command_state(context, key)
    except _QUERY_ERRORS:
        logging.getLogger(__name__).exception('Cannot read application action state for %s', key)
        return None


def _command_state(context, key):
    if key in tool_hotbox.ORIENTATIONS:
        index, orientation = tool_hotbox.ORIENTATIONS[key]
        slots = context.scene.transform_orientation_slots
        slot = slots[index] if slots[index].use else slots[0]
        if context.mode == 'EDIT_SURFACE' and index in {1, 3}:
            surface = tool_actions.surface_axis
            if surface.state(context, surface.SCALE if index == 3 else surface.NORMAL) == ('radio', True):
                return 'radio', False
        return 'radio', slot.type == orientation and getattr(slot, 'custom_orientation', None) is None
    if key in mask_menu.PICK_FIELDS:
        return 'checkbox', getattr(context.space_data, mask_menu.PICK_FIELDS[key][0])
    if key == mask_menu.MISC:
        from . import adapter
        return 'checkbox', adapter.misc_pick_enabled(context.space_data)
    if key in {'view.shaded', 'view.wireframe'}:
        return 'radio', context.space_data.shading.type == ('SOLID' if key == 'view.shaded' else 'WIREFRAME')
    if key in _ADAPTER:
        return None
    provider = _provider(key)
    if provider in (tool_actions, custom_axis, hotbox_generate, menubar_visibility):
        return provider.state(context, key)
    return None


def _labels():
    # Read only immutable command metadata, never a user profile or a live hotbox.
    result = {k: commands.COMMANDS[k].label for k in _ADAPTER - mask_menu.COMMANDS}
    result.update((k, commands.COMMANDS[k].label) for k in (*_PANEL_DISPLAY, _SWAP))
    result.update((k, path[-1]) for k, (_, path, _) in view.COMMANDS.items())
    result.update((k, row[1]) for k, row in view.NEW_CAMERAS.items())
    result.update((k, row[1]) for k, row in view.LISTS.items())
    result.update((k, row[2]) for k, row in view.POPOVERS.items())
    result.update((k, row[0]) for k, row in custom_axis.COMMANDS.items())
    for key, provider in tool_actions.COMMANDS.items():
        if isinstance(provider.COMMANDS, dict):
            result[key] = provider.COMMANDS[key][0]

    def collect(_identifier, _kind, label, *, command='', **kwargs):
        if command in mask_menu.COMMANDS:
            result.setdefault(command, label)

    mask_menu.menus(collect)
    for key in hotbox_generate.ROWS.values():
        suffix = key.removeprefix('generate.').removesuffix('.options')
        title = hotbox_generate._ACTIONS[suffix][1]
        result[key] = title.rstrip('…') + ' Options…' if key.endswith('.options') else title
    for key in view.NAVIGATION_OPTIONS:
        body = key.removesuffix('.options')
        result[key] = view.DRAG_NAVIGATION.get(body, 'Walk Tool') + ' Options…'
    result.update({
        'object.modeling_edge_display': 'Soft/Hard Edges',
        'object.modeling_edge_angle': 'Soften/Harden Edges',
        'object.modeling_edge_angle_options': 'Soften/Harden Edges Options…',
        'object.modeling_remesh_options': 'Voxel Remesh Modifier Options…',
        'tool.object_mesh_loopcut': 'Insert Edge Loop',
        'tool.object_mesh_offset_loop': 'Offset Edge Loop',
        'orientation.move.surface_normal': 'Surface U/V/Normal (Single CV)',
        'orientation.move.update_triad': 'Update Triad',
        'orientation.scale.surface_normal': 'Surface U/V/Normal (Active CV)',
        'symmetry.object': 'Object', 'symmetry.world': 'World (Transform)', 'symmetry.topology': 'Topology',
        'symmetry.x': 'X Axis', 'symmetry.y': 'Y Axis', 'symmetry.z': 'Z Axis',
        'symmetry.options': 'Mirror Options…', tool_hotbox.ANGLE_OPTIONS: 'Angle Options…',
        'material.assign_new': 'Assign New Material to Selected Objects…',
        'view.material_preview': 'Material Preview Without Scene Lights',
        'panel.single_pane': 'Single Pane', 'panel.four_panes': 'Four Panes',
        view.REFERENCE_PANEL: 'Reference Editor', view.EDIT_LAYOUTS: 'Edit Layouts…',
        view.LOOK_THROUGH: 'Look Through Selected', view.LOOK_OPTIONS: 'Look Through Selected Options…',
        view.BOOKMARK_OPTIONS: 'Isolation Bookmark Options…',
        pane_renderer.MENU: 'Scene Renderer…', pane_renderer.OPTIONS: 'Render Properties…',
        'window.main_menubar': 'Show Main Menubar', 'window.model_bars': 'Show Model Editor Icon Bars',
        'window.pane_menubars': 'Show Pane Menubars',
    })
    return result


def contributions():
    """Yield (owner, label, label_zh, entries) without inspecting Blender context."""
    labels = _labels()

    def group(owner, en, zh, *keys):
        return owner, en, zh, tuple(('command', key, labels[key]) for key in keys)

    select, modify = 'common.select', 'common.modify'
    display, windows = 'common.display', 'common.windows'
    camera = 'menubar.rendering.render'
    yield group('common.edit', 'Command Search', '命令搜索', 'view.search_commands')
    yield group(select, 'Selection Tools', '选择工具', 'mode.object', 'tool.select', *tool_hotbox.SELECTION_TOOLS,
                'selection.pick_asset', 'selection.camera_depth', 'selection.auto_depth', 'selection.drag_style',
                'selection.preselection', 'selection.preselection_backfaces', 'selection.preselection_closest')
    yield group(select, 'Selection Masks', '选择遮罩', *dict.fromkeys(
        key for key in mask_menu.ROWS.values() if key in mask_menu.COMMANDS))
    yield group(select, 'Selection Constraints', '选择约束', 'selection.constraint_off', 'selection.constraint_angle',
                tool_hotbox.ANGLE_OPTIONS, 'selection.constraint_border', 'selection.constraint_loop',
                'selection.constraint_ring', 'selection.constraint_shell')
    yield group(select, 'Pick Walk', '步进选择', 'selection.walk_up', 'selection.walk_down',
                'selection.walk_left', 'selection.walk_right')
    yield group(select, 'Soft Selection', '软选择', 'selection.soft', 'selection.soft_color',
                'selection.soft_object', 'selection.soft_volume', 'selection.soft_surface', 'selection.soft_global')
    yield group(modify, 'Transform Tools', '变换工具', 'tool.recent', 'view.tool_settings',
                'view.manipulator_larger', 'view.manipulator_smaller', *tool_actions.transform_gestures.COMMANDS)
    yield group(modify, 'Transform Constraints', '变换约束', 'transform.slide_off', 'transform.slide_edge',
                'transform.slide_surface', 'transform.slide_normals', 'transform.keep_spacing')
    yield group(modify, 'Snapping', '吸附', *tool_actions.tool_snap.COMMANDS)
    yield group(modify, 'Symmetry', '对称', 'symmetry.object', 'symmetry.world', 'symmetry.topology',
                'symmetry.x', 'symmetry.y', 'symmetry.z', 'symmetry.options')
    for tool, en, zh in (('move', 'Move Axis', '移动轴向'), ('rotate', 'Rotate Axis', '旋转轴向'),
                         ('scale', 'Scale Axis', '缩放轴向')):
        yield group(modify, en, zh, *(key for key in (*tool_hotbox.ORIENTATIONS, *tool_actions.surface_axis.COMMANDS,
                                                      *custom_axis.COMMANDS) if key.split('.')[1] == tool))

    yield group(display, 'View and Framing', '视角与取景', 'view.perspective', 'view.front', 'view.back',
                'view.left', 'view.side', 'view.top', 'view.bottom', 'view.default_view', 'view.frame_all',
                'view.focus_selected', view.FRAME_CHILDREN, view.CENTER_SELECTED, 'view.look_at_selection',
                'view.undoable_movement', 'view.undo_view_change', 'view.redo_view_change', 'view.walk')
    yield group(display, 'View Along Axis', '沿轴查看', *view.AXIS_VIEWS)
    yield group(display, 'Navigation Options', '导航选项', *view.NAVIGATION_OPTIONS)
    yield group(display, 'Isolate and Presets', '独立显示与预设', 'display.isolate_selected',
                'display.isolate_auto_new', 'display.isolate_auto_selected', 'display.isolation_previous',
                view.BOOKMARK, view.BOOKMARK_OPTIONS, *view.LISTS, 'display.preset_save', 'display.preset_reset',
                'display.preset_delete')
    yield group(display, 'Viewport Settings', '视窗设置', 'view.cycle_background', 'view.viewport_hud',
                *view.POPOVERS)
    for title, zh, extra in (('Shading', '着色', ('view.wireframe', 'view.shaded', 'view.material_preview',
                                              'display.displacement_preview')), ('Lighting', '照明', ())):
        yield group(display, 'Viewport ' + title, '视窗' + zh, *extra,
                    *(key for key, (_, path, _) in view.COMMANDS.items() if path[0] == title))
    filters = tuple(view.playblast_display.ROWS)
    split = filters.index('playblast.grid')
    yield group(display, 'Playblast Display', '预览录制显示', *filters[:split])
    yield group(display, 'Playblast Overlays and Effects', '预览录制叠加层与效果', *filters[split:])

    yield group(windows, 'Viewport Layout', '视窗布局', 'panel.single_pane', 'panel.four_panes', 'view.toggle_quad',
                'view.maximize_panel', 'view.focus_panel', _SWAP, view.REFERENCE_PANEL, view.EDIT_LAYOUTS)
    yield group(windows, 'Menu Visibility', '菜单可见性', 'window.main_menubar', 'window.pane_menubars',
                'window.model_bars', 'hotbox.display_rows')
    yield group('modeling.mesh_tools', 'Quad Draw on New Mesh', '新网格四边形绘制',
                'tool.empty_poly_build', 'tool.empty_poly_build.options')
    yield group('menubar.animation.key', 'Select Keys', '选择关键帧', 'time.select_prev_key', 'time.select_next_key')
    yield group('menubar.animation.playback', 'Camera Cuts', '相机切换', 'view.previous_camera_cut',
                'view.next_camera_cut', 'view.find_camera_cut', 'view.sequence_time')
    yield group('menubar.rendering.lighting_shading', 'Material Assignment', '指定材质', 'material.assign_new')
    yield group(camera, 'Scene Renderer', '场景渲染器', pane_renderer.MENU, pane_renderer.OPTIONS)
    yield group(camera, 'Create Camera', '创建相机', view.CREATE_CAMERA, *view.NEW_CAMERAS)
    yield group(camera, 'Camera Tools', '相机工具', view.SELECT_CAMERA, view.LOCK_CAMERA, view.CYCLE_CAMERAS,
                'view.find_perspective_camera', 'view.find_orthographic_camera', view.LOOK_THROUGH, view.LOOK_OPTIONS,
                'view.align_camera_to_polygon', 'view.camera_pan_zoom', 'view.camera_pan_zoom_values',
                'view.ignore_2d_pan_zoom', 'view.clip_range', 'view.persportho')
    yield group(camera, 'Camera Guides', '相机参考线', 'view.no_gate', 'view.resolution_gate', 'view.film_gate',
                'view.gate_mask', *view.FILM_FITS, 'view.field_chart', 'view.film_origin', 'view.film_pivot',
                'view.camera_thirds', 'view.camera_frame_center', 'view.safe_areas')
    for prefix, en, zh in (('', 'Grease Pencil', '蜡笔'), ('curve_utilities', 'Stroke Curves', '笔画曲线'),
                           ('brush_animation', 'Brush Animation', '笔刷动画'), ('auto_paint', 'Auto Paint', '自动绘制')):
        yield group('application.drawing', en, zh, *(key for key in hotbox_generate.ROWS.values()
                    if key.removeprefix('generate.').removesuffix('.options').rpartition('.')[0] == prefix))

    yield group('modeling.mesh', 'Object Mode', '物体模式', *_OBJECT_MESH)
    yield group('modeling.mesh_display', 'Object Mode', '物体模式', *_OBJECT_SHADING)
    yield group('modeling.mesh_tools', 'Object Mode', '物体模式', *_OBJECT_TOOLS)
    yield group(modify, 'Transform Pie Menus', '变换饼菜单', *_TRANSFORM_PIES)
