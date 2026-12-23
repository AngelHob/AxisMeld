# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Hide the edit selection or reveal hidden components without selecting them."""

import bmesh
import bpy


def allowed(context):
    view = context.space_data
    obj = context.edit_object
    if (context.mode != 'EDIT_MESH' or not context.window or not context.area or
            context.area.type != 'VIEW_3D' or not view or view != context.area.spaces.active or
            not context.region or context.region.type != 'WINDOW' or
            view.local_view is not None or view.use_local_collections or
            not obj or obj != context.active_object or obj.type != 'MESH' or
            not obj.data.is_editmode or tuple(context.objects_in_mode) != (obj,) or
            any(op.bl_idname != 'VIEW3D_OT_axismeld_hotbox' for op in context.window.modal_operators)):
        return False
    return (all(item.is_editable and not item.library and not item.override_library
                for item in (obj, obj.data)) and
            obj.visible_get(view_layer=context.view_layer, viewport=view) and
            bpy.ops.mesh.hide.poll() and bpy.ops.mesh.reveal.poll())


class MESH_OT_axismeld_toggle_component_visibility(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_toggle_component_visibility'
    bl_label = 'Toggle Component Visibility'
    bl_description = 'Hide selected components or, with no selection, reveal all without selecting'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return allowed(context)

    def execute(self, context):
        mesh = context.edit_object.data
        if mesh.total_vert_sel or mesh.total_edge_sel or mesh.total_face_sel:
            return bpy.ops.mesh.hide('EXEC_DEFAULT', False, unselected=False)

        # Native reveal reports FINISHED even when it has nothing to reveal.
        bm = bmesh.from_edit_mesh(mesh)
        if not any(elem.hide for domain in (bm.verts, bm.edges, bm.faces) for elem in domain):
            return {'CANCELLED'}
        return bpy.ops.mesh.reveal('EXEC_DEFAULT', False, select=False)


classes = (MESH_OT_axismeld_toggle_component_visibility,)
