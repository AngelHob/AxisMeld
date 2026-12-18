# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Start native Poly Build on an independent empty mesh in the creation viewport."""

from math import isfinite

import bpy
from bpy.props import BoolProperty

from . import modeling_tool_entries, property_navigation
from .commands import PRESET_NAME
from .translations import iface


_ENTRY = modeling_tool_entries.ENTRIES['tool.mesh_poly_build']


def allowed(context, *, show_options=False):
    view, collection = context.space_data, context.collection
    if not (context.mode == 'OBJECT' and context.window and context.workspace and
            context.area and context.area.type == 'VIEW_3D' and context.region and
            context.region.type == 'WINDOW' and context.region_data and view and
            view.type == 'VIEW_3D' and not view.local_view and not view.use_local_collections and
            view.show_object_viewport_mesh and view.show_object_select_mesh and
            not context.preferences.view.use_axismeld_blender_ui and
            getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME and
            context.scene and collection and not collection.hide_viewport and not collection.hide_select and
            all(item.is_editable and not item.library and not item.override_library
                for item in (context.scene, collection)) and
            all(map(isfinite, context.scene.cursor.location)) and not context.selected_objects):
        return False
    if show_options and not property_navigation.menu_panel(context, 'TOOL', hotbox=True)[0]:
        return False
    return not any(ob.select_get(view_layer=context.view_layer) for ob in context.view_layer.objects)


def _restore(context, layer, workspace, active, tools, obj, mesh, collection):
    from .object_modeling_ops import _restore_tool

    if context.view_layer != layer or context.workspace != workspace:
        raise RuntimeError('The active workspace or view layer changed')
    tool_error = None
    if context.mode == 'EDIT_MESH' and obj is not None and tuple(context.objects_in_mode) == (obj,):
        try:
            _restore_tool(context, tools['EDIT_MESH'])
        except Exception as exc:
            tool_error = exc
        bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT')
    if context.mode != 'OBJECT':
        raise RuntimeError('Cannot leave the current editing session safely')
    if obj is not None:
        if (obj.mode != 'OBJECT' or obj.data != mesh or mesh.is_editmode or mesh.users != 1 or
                obj.users > 1 or obj.users_collection not in ((), (collection,)) or
                len(mesh.vertices) or len(mesh.edges) or len(mesh.polygons) or
                obj.modifiers or obj.constraints or obj.animation_data or mesh.animation_data):
            raise RuntimeError('The new object is in use or has been edited')
        if layer.objects.active == obj:
            layer.objects.active = active
        bpy.data.objects.remove(obj, do_unlink=True)
    if mesh is not None and not mesh.users:
        bpy.data.meshes.remove(mesh, do_unlink=False)
    if layer.objects.active != active:
        layer.objects.active = active
    _restore_tool(context, tools['OBJECT'])
    if tool_error is not None:
        raise tool_error


class AXISMELD_OT_empty_poly_build(bpy.types.Operator):
    bl_idname = 'axismeld.empty_poly_build'
    bl_label = 'Poly Build on New Mesh'
    bl_description = 'Create an empty mesh at the 3D cursor and enter Edit Mode with Poly Build'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return allowed(context)

    def execute(self, context):
        from .object_modeling_ops import _tool

        if not allowed(context, show_options=self.show_options):
            return {'CANCELLED'}
        layer, workspace, collection = context.view_layer, context.workspace, context.collection
        active = layer.objects.active
        tools = {mode: _tool(context, mode) for mode in ('OBJECT', 'EDIT_MESH')}
        mesh = obj = None
        try:
            mesh = bpy.data.meshes.new('Poly Build')
            obj = bpy.data.objects.new('Poly Build', mesh)
            obj.location = context.scene.cursor.location
            collection.objects.link(obj)
            if (tuple(obj.users_scene) != (context.scene,) or obj not in context.selectable_objects or
                    not obj.visible_get(view_layer=layer, viewport=context.space_data)):
                raise RuntimeError('Use a visible, selectable collection exclusive to this scene')
            obj.select_set(True, view_layer=layer)
            layer.objects.active = obj
            if (layer.objects.active != obj or tuple(context.selected_objects) != (obj,) or
                    any(other != obj and other.select_get(view_layer=layer) for other in layer.objects)):
                raise RuntimeError('Cannot isolate the new mesh selection')

            # The existing object tool transaction owns mode entry and both persistent tool slots.
            result = bpy.ops.axismeld.object_modeling_tool(
                'EXEC_DEFAULT', False, command=_ENTRY.object_command, target_uid='')
            if (result != {'FINISHED'} or context.mode != 'EDIT_MESH' or
                    context.edit_object != obj or tuple(context.objects_in_mode) != (obj,) or
                    obj.data != mesh or _tool(context, 'EDIT_MESH') != _ENTRY.tool):
                raise RuntimeError('Poly Build did not activate on the new mesh')
        except Exception as exc:
            try:
                _restore(context, layer, workspace, active, tools, obj, mesh, collection)
            except Exception as rollback:
                # Preserve an undo step if a callback has adopted the ID or changed the context.
                self.report({'WARNING'}, f'Poly Build interrupted: {exc}. Undo to recover: {rollback}')
                return {'FINISHED'}
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}

        if self.show_options:
            ok, reason = property_navigation.menu_panel(context, 'TOOL', hotbox=True, show=True)
            if not ok:
                self.report({'WARNING'}, iface(reason or 'Tool active. Open Tool Settings in the sidebar.'))
        return {'FINISHED'}


classes = (AXISMELD_OT_empty_poly_build,)
