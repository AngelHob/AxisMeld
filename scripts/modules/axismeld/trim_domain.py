# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Select the current managed trim interface on its intact edit mesh."""

import bmesh
import bpy

from . import subdiv_hole, surface_trim
from .commands import PRESET_NAME
from .make_hole_copy import _text


KEY = 'selection.mask_trim'


def _binding(context):
    from bl_ui.space_axismeld_layout import is_maya

    view = context.space_data
    obj = context.edit_object
    if (context.mode != 'EDIT_MESH' or not obj or obj.type != 'MESH' or
            not view or view.type != 'VIEW_3D' or not is_maya(context) or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME or
            obj != context.active_object or obj != context.view_layer.objects.active or
            tuple(context.objects_in_mode) != (obj,) or
            tuple(context.tool_settings.mesh_select_mode) != (False, True, False) or
            view.local_view or view.use_local_collections or view.axismeld_isolate_session or
            not view.show_object_viewport_mesh or not view.show_object_select_mesh or obj.hide_select or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            not subdiv_hole._local(obj) or not subdiv_hole._local(obj.data) or
            obj.data.users != 1 or obj.animation_data or obj.data.animation_data or
            len(obj.modifiers) != 1):
        return None
    mod = obj.modifiers[0]
    if mod.type != 'NODES' or not mod.show_viewport or mod.show_in_editmode:
        return None
    name = subdiv_hole.delete_mask_name(mod.node_group, surface_trim._PREFIX)
    attr = obj.data.attributes.get(name) if name else None
    if attr and attr.domain == 'FACE' and attr.data_type == 'BOOLEAN':
        return obj, name
    return None


def available(context):
    if not _binding(context):
        return False, 'Use edge mode on one active trim mesh copy outside isolation'
    return True, 'Select the trim mask boundary on the mesh copy, not NURBS surface edges'


def _boundary(bm, name):
    # The complete cage is visible in edit mode. Open perimeter edges have no other side.
    mask = bm.faces.layers.bool.get(name)
    if (mask is None or bm.select_mode != {'EDGE'} or
            any(f.hide or len(f.verts) != 3 for f in bm.faces) or
            any(v.hide or not v.is_manifold for v in bm.verts)):
        return None

    edges = set()
    neighbors = {}
    for edge in bm.edges:
        if edge.hide:
            return None
        if edge.is_boundary:
            continue
        if not edge.is_manifold or not edge.is_contiguous:
            return None
        a, b = edge.link_faces
        if a[mask] == b[mask]:
            continue
        u, v = edge.verts
        if u.is_boundary or v.is_boundary:
            return None
        edges.add(edge)
        neighbors.setdefault(u, []).append(v)
        neighbors.setdefault(v, []).append(u)

    # The trim creator accepts one simple closed contour strictly inside the patch.
    if len(edges) < 3 or any(len(adjacent) != 2 for adjacent in neighbors.values()):
        return None
    todo = [next(iter(neighbors))]
    while todo:
        todo.extend(neighbors.pop(todo.pop(), ()))
    return None if neighbors else edges


class MESH_OT_axismeld_select_trim_boundary(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_select_trim_boundary'
    bl_label = 'Select Trim Copy Boundary'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return bool(_binding(context))

    def execute(self, context):
        binding = _binding(context)
        if not binding:
            return {'CANCELLED'}
        obj, name = binding
        bm = bmesh.from_edit_mesh(obj.data)
        edges = _boundary(bm, name) if len(obj.users_scene) == 1 else None
        if not edges:
            self.report({'WARNING'}, _text(
                context, 'Use a single-scene trim copy with one intact loop and all components visible',
                '请使用仅属于一个场景的修剪副本，显示所有组件并保留单个完整修剪环'))
            return {'CANCELLED'}
        previous = {e for e in bm.edges if e.select}
        if previous == edges:
            return {'CANCELLED'}

        history = tuple(bm.select_history)

        def select(wanted):
            bm.select_history.clear()
            for edge in bm.edges:
                if edge.select and edge not in wanted:
                    edge.select_set(False)
            for edge in wanted:
                edge.select_set(True)
            bm.select_flush_mode(flush_down=True)
            for item in history:
                if item.select:
                    bm.select_history.add(item)
            bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)

        try:
            select(edges)
        except (RuntimeError, ValueError, ReferenceError):
            try:
                select(previous)
            except (RuntimeError, ValueError, ReferenceError):
                self.report({'ERROR'}, _text(context, 'Selection restore failed. Use Undo',
                                             '选择恢复失败，请撤销'))
                return {'FINISHED'}
            return {'CANCELLED'}
        return {'FINISHED'}


def run(context):
    if not _binding(context):
        return {'CANCELLED'}
    return bpy.ops.mesh.axismeld_select_trim_boundary('EXEC_DEFAULT', True)


classes = (MESH_OT_axismeld_select_trim_boundary,)
