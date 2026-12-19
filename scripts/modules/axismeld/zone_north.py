# SPDX-License-Identifier: GPL-2.0-or-later
"""North hotbox layouts. Only the fixed native operations below may change panes."""

ROWS = (
    ('single', 'N', 'Single Perspective', 'zone.north.single'),
    ('shader_render', 'NE', 'Material Shader / Render Result / Perspective', 'zone.north.shader_render'),
    ('shader', 'E', 'Material Shader / Perspective', 'zone.north.shader'),
    ('shader_outliner', 'SE', 'Material Shader / Outliner / Perspective', 'zone.north.shader_outliner'),
    ('outliner', 'S', 'Open Outliner', 'zone.north.outliner'),
    ('graph_outliner', 'SW', 'Perspective / Graph Editor / Outliner', 'zone.north.graph_outliner'),
    ('graph', 'W', 'Perspective / Graph Editor', 'zone.north.graph'),
    ('relationships', 'NW', 'Collection Membership / Perspective', 'zone.north.relationships'),
)

_LAYOUTS = {
    'zone.north.shader': 'axismeld_north_shader',
    'zone.north.shader_render': 'axismeld_north_shader_render',
    'zone.north.shader_outliner': 'axismeld_north_shader_outliner',
    'zone.north.graph': 'axismeld_north_graph',
    'zone.north.relationships': 'axismeld_north_relationships',
    'zone.north.graph_outliner': 'axismeld_north_graph_outliner',
}
_SINGLE = 'zone.north.single'
_OUTLINER = 'zone.north.outliner'
_CHANGED = 'The added panels or their history changed. Restore the original editors or close panels manually.'


def _choice(context, key):
    from bl_ui import space_axismeld_dock as dock
    from bl_ui import space_axismeld_workspaces as workspaces
    import bpy

    if key == _OUTLINER:
        from . import menubar_actions
        ok, reason = menubar_actions.available(context, 'editor.outliner', hotbox=True)
        return ('open', None) if ok else (None, reason)
    if key != _SINGLE and key not in _LAYOUTS:
        return None, 'Unknown layout'
    if (not dock.hotbox_panel_available(context) or context.mode != 'OBJECT' or
            context.window.as_pointer() in workspaces._pending or not context.region_data):
        return None, 'Use an unlocked 3D viewport in Object Mode.'
    view = context.space_data
    region = context.region_data
    if (view.local_view or view.lock_camera or region.view_perspective == 'CAMERA' or
            getattr(view, 'mirror_xr_session', False)):
        return None, 'Leave Local View, camera view or XR before changing the panel layout'
    ops = bpy.ops.view3d
    if ops.axismeld_north_pending.poll():
        if (key == _SINGLE and region.view_perspective == 'PERSP' and
                ops.axismeld_previous_arrangement.poll()):
            return 'restore', None
        if not ops.axismeld_previous_arrangement.poll():
            return None, _CHANGED
        return None, 'Return to Single Perspective from the source perspective pane first.'
    if sum(area.type == 'VIEW_3D' for area in context.screen.areas) != 1:
        return None, 'Requires one free 3D viewport in an unlocked main window in Object Mode.'
    if key == _SINGLE:
        if view.region_quadviews:
            from . import viewport_actions
            if region.view_perspective != 'PERSP':
                return None, 'Open the North menu over the perspective quadrant.'
            ok, reason = viewport_actions.available(context, 'panel.single_pane')
            return ('quad', None) if ok else (None, reason)
        if region.view_perspective == 'PERSP':
            return None, 'This panel layout is already active'
        return ('perspective', None) if ops.axismeld_view.poll() else (None, 'Requires a 3D viewport')
    if view.region_quadviews or region.view_perspective != 'PERSP':
        return None, 'Start from a single perspective view.'
    target = None
    if key in {'zone.north.shader', 'zone.north.shader_outliner', 'zone.north.shader_render'}:
        target = dock.panel_target_id(context, 'ShaderNodeTree')
        if target is None:
            return None, 'Requires an active material and an available material shader editor.'
    if key == 'zone.north.shader_render':
        result = dock.panel_target_id(context, 'RENDER_RESULT')
        if result is None or any(s.type == 'IMAGE_EDITOR' for s in context.area.spaces):
            return None, 'Requires an existing Render Result and no image editor in the source panel history.'
        target = (target, result, bpy.data.images['Render Result'].render_slots.active_index)
    if not getattr(ops, _LAYOUTS[key]).poll():
        if key == 'zone.north.shader_render':
            return None, 'Requires a finished render in the current slot and enough space for three panels.'
        return None, 'Requires enough space and no conflicting editor in the source panel history.'
    return _LAYOUTS[key], target


def available(context, key):
    action, detail = _choice(context, key)
    return (True, '') if action else (False, detail)


def run(context, key):
    import bpy
    from bl_ui import space_axismeld_dock as dock

    chosen = _choice(context, key)
    if not chosen[0]:
        return {'CANCELLED'}

    def released(ctx, _token):
        if _choice(ctx, key) != chosen:
            return {'CANCELLED'}
        action = chosen[0]
        if action == 'open':
            from . import menubar_actions
            return menubar_actions.run(ctx, 'editor.outliner', hotbox=True)
        if action == 'restore':
            return bpy.ops.view3d.axismeld_previous_arrangement('EXEC_DEFAULT', False)
        if action == 'quad':
            from . import viewport_actions
            return viewport_actions.run(ctx, 'panel.single_pane')
        if action == 'perspective':
            from . import adapter
            return adapter.run(ctx, 'view.perspective', invoke=False)
        return getattr(bpy.ops.view3d, _LAYOUTS[key])('EXEC_DEFAULT', False)

    return dock._after_hotbox_release(context, released, defer=True)
