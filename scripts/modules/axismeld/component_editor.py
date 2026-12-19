# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open the native active-vertex weight controls in the resolved source view."""

KEY = 'window.component_editor'
classes = ()


def available(context):
    import bmesh
    import bpy
    from bl_ui.space_axismeld_dock import is_maya

    try:
        view = context.space_data
        if (not context.area or context.area.type != 'VIEW_3D' or
                not context.region or context.region.type != 'WINDOW' or
                view != context.area.spaces.active or not is_maya(context) or
                context.screen.is_animation_playing or view.local_view or
                view.axismeld_isolate_session or not bpy.ops.wm.call_panel.poll()):
            return False, 'Requires a Maya 3D view outside playback and isolation'

        obj = context.edit_object
        if (context.mode != 'EDIT_MESH' or not obj or context.active_object != obj or
                obj.type != 'MESH' or tuple(context.objects_in_mode) != (obj,) or
                tuple(context.tool_settings.mesh_select_mode) != (True, False, False) or
                not obj.visible_get(view_layer=context.view_layer, viewport=view) or
                obj.data.users != 1 or any(not item.is_editable or item.library or item.override_library
                                           for item in (context.scene, obj, obj.data))):
            return False, 'Edit one local single-user mesh in Vertex Select mode'

        # Match the native active dvert lookup. Never create a deform layer or
        # infer an active vertex from an arbitrary selection iteration order.
        bm = bmesh.from_edit_mesh(obj.data)
        vert = bm.select_history.active
        if not isinstance(vert, bmesh.types.BMVert) or vert.hide or not vert.select:
            return False, 'Click a visible vertex to make it active'
        layer = bm.verts.layers.deform.active
        count = len(obj.vertex_groups)
        if layer is None or not count or not any(0 <= i < count for i in vert[layer].keys()):
            return False, 'The active vertex has no vertex group weights'
        return True, ''
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return False, 'Source window is unavailable'


def run(context):
    import bpy
    if not available(context)[0]:
        return {'CANCELLED'}
    try:
        result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False,
                                       name='VIEW3D_PT_axismeld_vertex_weights', keep_open=True)
    except RuntimeError:
        return {'CANCELLED'}
    return {'FINISHED'} if 'INTERFACE' in result else result
