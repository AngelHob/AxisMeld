# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Start Quad Draw on an independent empty mesh in the creation viewport."""

from math import isfinite

import bpy
from bpy.props import BoolProperty

from . import modeling_tool_entries, property_navigation, quad_references
from .commands import PRESET_NAME
from .translations import iface


_ENTRY = modeling_tool_entries.ENTRIES['tool.mesh_poly_build']


def _references(reference):
    if reference is None:
        return ()
    return reference if isinstance(reference, tuple) else (reference,)


def _registration(context):
    refs, _ = quad_references.resolve(context, validate=True)
    if refs is None:
        return None
    return tuple((ob.session_uid, ob.data.session_uid) for ob in refs)


def allowed(context, *, show_options=False, reference=None):
    view, collection = context.space_data, context.collection
    if not (context.mode == 'OBJECT' and context.window and context.workspace and
            context.area and context.area.type == 'VIEW_3D' and context.region and
            context.region.type == 'WINDOW' and context.region_data and view and
            view.type == 'VIEW_3D' and not view.local_view and not view.use_local_collections and
            view.show_object_viewport_mesh and view.show_object_select_mesh and
            modeling_tool_entries.maya_tools_visible(context) and
            getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME and
            context.scene and collection and not collection.hide_viewport and not collection.hide_select and
            all(item.is_editable and not item.library and not item.override_library
                for item in (context.scene, collection)) and
            all(map(isfinite, context.scene.cursor.location))):
        return False
    if show_options and not property_navigation.menu_panel(context, 'TOOL', hotbox=True)[0]:
        return False
    expected = set(_references(reference))
    if set(context.selected_objects) != expected:
        return False
    if expected:
        selectable = set(context.selectable_objects)
        if any(ref.mode != 'OBJECT' or ref not in selectable or
               not ref.visible_get(view_layer=context.view_layer, viewport=view) for ref in expected):
            return False
    return {ob for ob in context.view_layer.objects if ob.select_get(view_layer=context.view_layer)} == expected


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


class MESH_OT_axismeld_empty_poly_build(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_empty_poly_build'
    bl_label = 'Quad Draw on New Mesh'
    bl_description = 'Create an empty mesh at the 3D cursor and enter Edit Mode with Quad Draw'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return allowed(context)

    def execute(self, context):
        return self.start(context, self, show_options=self.show_options)

    @staticmethod
    def start(context, operator, *, show_options=False, reference=None):
        """Share the caller's undo boundary without widening the empty-selection operator."""
        from .object_modeling_ops import _tool

        if not allowed(context, show_options=show_options, reference=reference):
            return {'CANCELLED'}
        selected_refs = _references(reference)
        registration = _registration(context)
        if registration is None or any((ob.session_uid, ob.data.session_uid) not in registration
                                       for ob in selected_refs):
            return {'CANCELLED'}
        layer, workspace, collection = context.view_layer, context.workspace, context.collection
        active = layer.objects.active
        deselected = False
        tools = {mode: _tool(context, mode) for mode in ('OBJECT', 'EDIT_MESH')}
        mesh = obj = None
        try:
            mesh = bpy.data.meshes.new('Quad Draw')
            obj = bpy.data.objects.new('Quad Draw', mesh)
            obj.location = context.scene.cursor.location
            collection.objects.link(obj)
            # Refresh collection membership before checking selection and the live registration.
            context.evaluated_depsgraph_get()
            if (tuple(obj.users_scene) != (context.scene,) or obj not in context.selectable_objects or
                    not obj.visible_get(view_layer=layer, viewport=context.space_data)):
                raise RuntimeError('Use a visible, selectable collection exclusive to this scene')
            if reference is not None:
                if (context.view_layer != layer or context.workspace != workspace or
                        layer.objects.active != active or _registration(context) != registration or
                        not allowed(context, reference=reference)):
                    raise RuntimeError('The Quad Draw reference or selection changed')
                deselected = True
                for ref in selected_refs:
                    ref.select_set(False, view_layer=layer)
            obj.select_set(True, view_layer=layer)
            layer.objects.active = obj
            if (layer.objects.active != obj or tuple(context.selected_objects) != (obj,) or
                    any(other != obj and other.select_get(view_layer=layer) for other in layer.objects)):
                raise RuntimeError('Cannot isolate the new mesh selection')
            if _registration(context) != registration:
                raise RuntimeError('The Quad Draw reference or selection changed')

            # The existing object tool transaction owns mode entry and both persistent tool slots.
            result = bpy.ops.object.axismeld_object_modeling_tool(
                'EXEC_DEFAULT', False, command=_ENTRY.object_command, target_uid='')
            if (result != {'FINISHED'} or context.mode != 'EDIT_MESH' or
                    context.edit_object != obj or tuple(context.objects_in_mode) != (obj,) or
                    obj.data != mesh or _tool(context, 'EDIT_MESH') != _ENTRY.tool):
                raise RuntimeError('Quad Draw did not activate on the new mesh')
        except Exception as exc:
            try:
                try:
                    _restore(context, layer, workspace, active, tools, obj, mesh, collection)
                finally:
                    if deselected and context.mode == 'OBJECT' and context.view_layer == layer:
                        for ref in selected_refs:
                            ref.select_set(True, view_layer=layer)
                        layer.objects.active = active
                        if (any(not ref.select_get(view_layer=layer) for ref in selected_refs) or
                                layer.objects.active != active):
                            raise RuntimeError('Cannot restore the Quad Draw reference selection')
            except Exception as rollback:
                # Preserve an undo step if a callback has adopted the ID or changed the context.
                operator.report({'WARNING'}, f'Quad Draw interrupted: {exc}. Undo to recover: {rollback}')
                return {'FINISHED'}
            operator.report({'WARNING'}, str(exc))
            return {'CANCELLED'}

        if show_options:
            ok, reason = property_navigation.menu_panel(context, 'TOOL', hotbox=True, show=True)
            if not ok:
                operator.report({'WARNING'}, iface(reason or 'Tool active. Open Tool Settings in the sidebar.'))
        return {'FINISHED'}


classes = (MESH_OT_axismeld_empty_poly_build,)
