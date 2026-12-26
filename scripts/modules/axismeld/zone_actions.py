# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Immediate, built-in actions for user marking rings. Importable without Blender."""

from . import viewport_actions as _panel, viewport_hud as _hud


# Explicit terminal operations only. Do not implicitly expose future panel commands
# (some of them launch a dialog, alter the layout or create data).
_HUD_KEYS = (
    'animation_details', 'cache', 'camera_names', 'caps_lock', 'current_asset', 'current_frame',
    'evaluation', 'focal_length', 'frame_rate', 'hik_details', 'material_loading', 'object_details',
    'origin_axis', 'particle_count', 'poly_count', 'scene_timecode', 'select_details', 'symmetry',
    'view_axis', 'viewcube', 'viewport_renderer', 'xgen_info', 'in_view_messages', 'in_view_editors',
)
_PANEL_KEYS = (
    _panel.VIEWPORT_HUD, _panel.ISOLATION_PREVIOUS, _panel.PERSP_ORTHO, _panel.VIEW_HOME,
    _panel.VIEW_BACK, _panel.VIEW_FORWARD, _panel.FRAME_CHILDREN, _panel.CENTER_SELECTED,
    _panel.LOOK_AT_SELECTION, _panel.ALIGN_TO_FACE, _panel.CYCLE_CAMERAS, _panel.IGNORE_PAN_ZOOM,
    _panel.PREVIEW_MATERIAL, _panel.DEFAULT_MATERIAL, _panel.TEXTURES, _panel.XRAY_COMPONENTS,
    _panel.XRAY_JOINTS, _panel.FLAT_MESH, _panel.FLAT_SELECTION, _panel.SHADED_SELECTION,
    _panel.BOUNDS, _panel.FOG, _panel.TWO_SIDED, _panel.DEPTH_OF_FIELD, _panel.SCENE_WORLD,
    'view.default_lighting', 'view.flat_lighting', 'view.shadows', _panel.SCENE_LIGHTS,
    _panel.NO_SCENE_LIGHTS, _panel.SELECTED_LIGHTS, _panel.RESOLUTION_GATE, _panel.NO_GATE,
    _panel.GATE_MASK, _panel.FIELD_CHART, _panel.FILM_PIVOT, _panel.FILM_ORIGIN,
)
_VIEW_HANDLERS = {**{'display.hud_' + suffix: _hud for suffix in _HUD_KEYS},
                  **{command: _panel for command in _PANEL_KEYS}}


def _viewport_entries():
    for command, handler in _VIEW_HANDLERS.items():
        # Use the existing scoped HUD text, including global / shared camera labels.
        if handler is _hud:
            yield command.partition('.')[2], handler.COMMANDS[command][1], command
        else:
            label = handler.COMMANDS[command][1][-1]
            if command == _panel.VIEWPORT_HUD:
                label = _panel.VIEWPORT_HUD_LABEL
            yield 'panel_' + command.partition('.')[2], label, command


# Only the first column is persisted. The target is never supplied by a profile.
_ROWS = (
    ('select', 'Select Tool', 'tool.select'),
    ('move', 'Move Tool', 'transform.move'),
    ('rotate', 'Rotate Tool', 'transform.rotate'),
    ('scale', 'Scale Tool', 'transform.scale'),
    ('object', 'Object Mode', 'mode.object'),
    ('vertex', 'Vertex', 'selection.vertex_mode'),
    ('edge', 'Edge', 'selection.edge_mode'),
    ('face', 'Face', 'selection.face_mode'),
    ('select_all', 'Select All', 'selection.select_all'),
    ('deselect_all', 'Clear Selection', 'selection.clear'),
    ('invert_selection', 'Invert Selection', 'selection.invert'),
    ('grow', 'Grow Selection', 'selection.grow'),
    ('shrink', 'Shrink Selection', 'selection.shrink'),
    ('hierarchy', 'Select Hierarchy', 'selection.hierarchy'),
    ('soft_select', 'Soft Select', 'selection.soft'),
    ('frame_all', 'Frame All', 'view.frame_all'),
    ('frame_selected', 'Frame Selected', 'view.focus_selected'),
    ('perspective', 'Perspective View', 'view.perspective'),
    ('front', 'Front View', 'view.front'),
    ('side', 'Side View', 'view.side'),
    ('top', 'Top View', 'view.top'),
    ('left', 'Left View', 'view.left'),
    ('back', 'Back View', 'view.back'),
    ('bottom', 'Bottom View', 'view.bottom'),
    ('wireframe', 'Wireframe', 'view.wireframe'),
    ('shaded', 'Shaded', 'view.shaded'),
    ('xray', 'X-Ray', 'display.xray'),
    ('grid', 'Grid', 'display.grid'),
    ('overlays', 'Overlays', 'display.overlays'),
    ('wire_overlay', 'Wireframe Overlay', 'display.wire_overlay'),
    ('face_orientation', 'Face Orientation', 'display.face_orientation'),
    ('origins', 'Object Origins', 'display.origins'),
    ('snap', 'Enable Snapping', 'snap.enabled'),
    ('snap_grid', 'Absolute Grid (Shared)', 'tool_snap.grid'),
    ('snap_vertex', 'Vertex (Shared)', 'tool_snap.vertex'),
    ('snap_face_center', 'Face Center (Shared)', 'tool_snap.face_center'),
    ('snap_increment', 'Relative Increment (Shared)', 'tool_snap.increment'),
    ('step_move', 'Move Step Snap (This View)', 'tool_snap.move_step'),
    ('step_rotate', 'Rotate Step Snap (This View)', 'tool_snap.rotate_step'),
    ('step_scale', 'Scale Step Snap (This View)', 'tool_snap.scale_step'),
    ('snap_view_grid', 'Current View · Snap to Grid', 'tool_snap.view_grid'),
    ('snap_view_curve', 'Current View · Snap to Curves', 'tool_snap.view_curve'),
    ('snap_view_vertex', 'Current View · Snap to Points', 'tool_snap.view_vertex'),
    ('snap_view_center', 'Current View · Projected Center (Move)', 'tool_snap.view_center'),
    ('cursor_selected', 'Cursor to Selected', 'snap.cursor_to_selected'),
    ('cursor_active', 'Cursor to Active', 'snap.cursor_to_active'),
    ('cursor_origin', 'Cursor to Origin', 'snap.cursor_to_center'),
    ('pivot_median', 'Median Point', 'pivot.median'),
    ('pivot_individual', 'Individual Origins', 'pivot.individual'),
    ('pivot_active', 'Active Element', 'pivot.active'),
    ('pivot_bounds', 'Bounding Box Center', 'pivot.bounds'),
    ('pivot_cursor', '3D Cursor', 'pivot.cursor'),
    ('isolate', 'Isolate Select', 'display.isolate'),
    ('isolate_load', 'Load Selected Objects', 'display.isolate_load'),
    ('isolate_add', 'Add Selected Objects', 'display.isolate_add'),
    ('isolate_subtract', 'Remove Selected Objects', 'display.isolate_subtract'),
    ('toggle_visibility', 'Toggle Show/Hide', 'display.toggle_visibility'),
    ('hide_selected', 'Hide Selected', 'display.hide_selected'),
    ('hide_unselected', 'Hide Unselected', 'display.hide_unselected'),
    ('show_selected', 'Show Selected', 'display.show_selected'),
    ('show_last_hidden', 'Show Last Hidden', 'display.show_last_hidden'),
    ('lasso', 'Lasso Select', 'selection.lasso'),
    ('paint_select', 'Paint Selection', 'selection.paint'),
    ('edge_loop', 'Edge Loop', 'selection.edge_loop'),
    ('edge_ring', 'Edge Ring', 'selection.edge_ring'),
    ('boundary', 'Selection Boundary (Current Type)', 'selection.component_boundary'),
    ('shell', 'Connected Shell', 'selection.linked_mesh'),
    ('convert_vertex', 'Convert to Vertices', 'selection.convert_vert'),
    ('convert_edge', 'Convert to Edges', 'selection.convert_edge'),
    ('convert_face', 'Convert to Faces', 'selection.convert_face'),
    ('knife', 'Multi-Cut', 'tool.mesh_knife'),
    ('poly_build', 'Quad Draw', 'tool.mesh_poly_build'),
    ('loopcut', 'Insert Edge Loop', 'tool.mesh_loopcut'),
    ('offset_loop', 'Offset Edge Loop', 'tool.mesh_offset_loop'),
    ('edge_slide', 'Slide Edge Tool', 'tool.mesh_edge_slide'),
    ('connect', 'Connect Tool', 'tool.mesh_connect'),
    ('target_weld', 'Target Weld', 'tool.mesh_target_weld'),
    ('crease', 'Crease Tool', 'tool.mesh_crease'),
    ('extrude', 'Extrude Region Tool', 'tool.mesh_extrude'),
    ('bevel', 'Bevel Tool', 'tool.mesh_bevel'),
    ('smart_extrude', 'Smart Extrude', 'mesh.smart_extrude'),
    ('smart_bevel', 'Smart Bevel', 'mesh.smart_bevel'),
    ('smart_bevel_sharp', 'Smart Bevel by Sharp Edges', 'mesh.smart_bevel_sharp'),
    ('smart_bevel_angle', 'Smart Bevel by Angle', 'mesh.smart_bevel_angle'),
    *_viewport_entries(),
)

ACTIONS = {'zone.action.' + suffix: label for suffix, label, _ in _ROWS}
_TARGETS = {'zone.action.' + suffix: target for suffix, _, target in _ROWS}


def available(context, key):
    target = _TARGETS.get(key) if isinstance(key, str) else None
    if not target:
        return False, 'Unknown marking menu action'
    window = getattr(context, 'window', None)
    if (not window or getattr(context.area, 'type', None) != 'VIEW_3D' or
            getattr(context.region, 'type', None) != 'WINDOW'):
        return False, 'Requires a 3D View window'
    # A personal ring cannot finish a modal edit or replay its release as a tool shortcut.
    if any(op.bl_idname not in {'VIEW3D_OT_axismeld_hotbox', 'view3d.axismeld_hotbox'}
           for op in window.modal_operators):
        return False, 'Finish the active operation first'
    if target in _VIEW_HANDLERS:
        return _VIEW_HANDLERS[target].available(context, target)
    if target.startswith('tool_snap.'):
        from . import tool_snap
        return tool_snap.available(context, target)
    from . import adapter
    if target.startswith('tool.mesh_'):
        # Skip adapters that enter Edit Mode or change the selection domain on release.
        if context.mode != 'EDIT_MESH':
            return False, 'Requires Mesh Edit Mode'
        call = adapter.modeling_adapter.resolve(context, target)
        if not call or call.operator != 'wm.tool_set_by_id':
            return False, 'Tool unavailable in this mode'
    if target in {'selection.edge_loop', 'selection.edge_ring', 'selection.component_boundary',
                  'selection.linked_mesh', 'selection.convert_vert', 'selection.convert_edge',
                  'selection.convert_face'}:
        if context.mode != 'EDIT_MESH':
            return False, 'Requires Mesh Edit Mode'
        edge_seed = target in {'selection.edge_loop', 'selection.edge_ring'}
        if not any((obj.data.total_edge_sel if edge_seed else obj.data.total_vert_sel)
                   for obj in context.objects_in_mode_unique_data if obj.type == 'MESH'):
            return False, 'Select at least one edge' if edge_seed else 'Select mesh components'
    if (target in adapter.TOOLS or target.startswith('tool.mesh_')) and not adapter.is_tool_target(context, target):
        return False, 'Tool unavailable in this mode'
    return adapter.available(context, target)


def _action_state(context, target):
    if target in _VIEW_HANDLERS:
        return _VIEW_HANDLERS[target].command_state(context, target)
    if target.startswith(('tool.mesh_', 'display.', 'pivot.')) or target == 'snap.enabled':
        from . import modeling_adapter
        return modeling_adapter.command_state(context, target)
    if target.startswith('tool_snap.'):
        from . import tool_snap
        # Custom and multi-target settings cannot be represented by the shared radio group.
        return tool_snap.state(context, target) if tool_snap.available(context, target)[0] else None
    if target == 'selection.soft':
        from . import soft_selection
        return soft_selection.state(context, target) if soft_selection.available(context, target)[0] else None

    if target in {'view.wireframe', 'view.shaded'}:
        from . import viewport_actions
        shading = context.space_data.shading.type
        if target == 'view.wireframe':
            return 'radio', shading == 'WIREFRAME'
        # Match the main Shading menu: several distinct display modes use SOLID.
        special = (viewport_actions.BOUNDS, viewport_actions.FLAT_MESH, *viewport_actions.SELECTION_LABELS)
        return 'radio', shading == 'SOLID' and not any(
            viewport_actions.command_state(context, action)[1] for action in special)

    from . import adapter
    if target in adapter.TOOLS:
        tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
        return ('radio', tool.idname == adapter.TOOLS[target]) if tool else None
    if target == 'mode.object':
        return 'radio', context.mode == 'OBJECT'
    if target in adapter.COMPONENTS and context.mode in {'OBJECT', 'EDIT_MESH'}:
        # The command replaces the domain. A mixed mask does not match any exclusive choice.
        expected = tuple(adapter.COMPONENTS[target] == domain for domain in ('VERT', 'EDGE', 'FACE'))
        return 'radio', context.mode == 'EDIT_MESH' and tuple(context.tool_settings.mesh_select_mode) == expected
    return None


def state(context, key):
    target = _TARGETS.get(key) if isinstance(key, str) else None
    if not target or context is None:
        return None
    try:
        return _action_state(context, target)
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        # An optional indicator must not change the action's availability in hotbox_zones.
        return None


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    target = _TARGETS[key]
    if target in _VIEW_HANDLERS:
        return _VIEW_HANDLERS[target].run(context, target)
    if target.startswith('tool_snap.'):
        from . import tool_snap
        return tool_snap.run(context, target)
    from . import adapter
    # Only these registered targets start an edit preview on release. Never execute
    # a topology operation with its defaults from an imported personal menu.
    return adapter.run(context, target, invoke=target in {
        'mesh.smart_extrude', 'mesh.smart_bevel', 'mesh.smart_bevel_sharp', 'mesh.smart_bevel_angle'})
