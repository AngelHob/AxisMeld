# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Mask gestures enter one domain without converting the old component selection."""

import bpy
from bpy.props import BoolProperty, EnumProperty

from .mask_menu import DOMAINS


def available(context):
    obj = getattr(context, 'active_object', None)
    if (context.mode not in {'OBJECT', 'EDIT_MESH'} or not obj or obj.type != 'MESH' or
            getattr(context.area, 'type', None) != 'VIEW_3D' or getattr(context.region, 'type', None) != 'WINDOW' or
            not obj.is_editable or not obj.data.is_editable or not obj.select_get(view_layer=context.view_layer) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return False, 'Select a visible, editable mesh first'
    if context.mode == 'OBJECT':
        if len(context.selected_objects) != 1 or not bpy.ops.object.mode_set.poll():
            return False, 'Select one editable mesh'
    elif (len(context.objects_in_mode) != 1 or context.edit_object != obj or
          not bpy.ops.mesh.select_mode.poll() or not bpy.ops.mesh.select_all.poll()):
        return False, 'Edit one mesh to change its picking mask'
    return True, 'Switch selection mode and clear selected components'


class VIEW3D_OT_axismeld_select_mask(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_select_mask'
    bl_label = 'Set Polygon Selection Mask'
    bl_options = {'INTERNAL', 'UNDO'}

    domain: EnumProperty(items=tuple((value, value.title(), '') for value in DOMAINS.values()),
                         options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def execute(self, context):
        if not self.properties.is_property_set('domain') or not available(context)[0]:
            return {'CANCELLED'}
        entered = context.mode == 'OBJECT'
        if entered and bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='EDIT') != {'FINISHED'}:
            return {'CANCELLED'}
        # Re-resolve after entering edit mode. Do not clear a multi-object session.
        if context.mode != 'EDIT_MESH' or not available(context)[0]:
            if entered and bpy.ops.object.mode_set.poll():
                bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT')
            return {'CANCELLED'}
        selected = tuple(self.domain == domain for domain in DOMAINS.values())
        if tuple(context.tool_settings.mesh_select_mode) != selected:
            if bpy.ops.mesh.select_mode('EXEC_DEFAULT', False, type=self.domain,
                                        use_extend=False, use_expand=False) != {'FINISHED'}:
                if entered:
                    bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT')
                return {'CANCELLED'}
        # The native operator also clears active selection history and flushes BMesh flags.
        bpy.ops.mesh.select_all('EXEC_DEFAULT', False, action='DESELECT')
        return {'FINISHED'}


def points_available(context):
    obj = getattr(context, 'active_object', None)
    reason = 'Select one visible editable mesh, curve, surface or lattice'
    if (context.mode not in {'OBJECT', 'EDIT_MESH'} or
            getattr(context.area, 'type', None) != 'VIEW_3D' or getattr(context.region, 'type', None) != 'WINDOW' or
            not obj or obj.type not in {'MESH', 'CURVE', 'SURFACE', 'LATTICE'} or
            not obj.is_editable or not obj.data.is_editable or obj.override_library or obj.data.override_library or
            not obj.select_get(view_layer=context.view_layer) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
            tuple(context.selected_objects) != (obj,)):
        return False, reason
    if context.mode == 'OBJECT':
        if getattr(obj.data, 'is_editmode', False) or not bpy.ops.object.mode_set.poll():
            return False, reason
    elif (context.edit_object != obj or tuple(context.objects_in_mode) != (obj,) or
          not bpy.ops.mesh.select_mode.poll()):
        return False, reason
    if context.space_data.local_view is not None and context.space_data.axismeld_isolate_counts():
        return False, 'Leave component isolation before changing point masks'
    return True, 'Edit points of the current type without clearing the selection'


def lattice_available(context):
    obj = getattr(context, 'active_object', None)
    if (context.mode != 'OBJECT' or not obj or obj.type != 'LATTICE' or
            obj.library or obj.data.library or obj.data.users != 1 or not obj.data.points or
            not points_available(context)[0]):
        return False, 'Select one editable local single-user lattice in Object Mode'

    from bl_ui.space_axismeld_layout import is_maya
    from .commands import PRESET_NAME
    view = context.space_data
    if (not is_maya(context) or context.screen.show_fullscreen or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME or
            not hasattr(view, 'axismeld_lattice_points') or not view.overlay.show_overlays):
        return False, 'Enable overlays in the main Maya viewport outside full screen'
    if (obj.hide_select or not view.show_object_viewport_lattice or
            not view.show_object_select_lattice or obj not in context.selectable_objects):
        return False, 'Allow lattice display and selection in this view'
    return True, 'Show lattice points in this view and edit without clearing the selection'


def _restore_vertices(mesh, selected):
    import bmesh
    bm = bmesh.from_edit_mesh(mesh)
    changed = False
    # Mode entry preserves vertex order. Restore only independent picks lost to downward flush.
    for vert, was_selected in zip(bm.verts, selected):
        if was_selected and not vert.select and not vert.hide:
            vert.select_set(True)
            changed = True
    if changed:
        bm.select_flush_mode()
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)


class VIEW3D_OT_axismeld_mask_points(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_mask_points'
    bl_label = 'Points (Current Type)'
    bl_options = {'INTERNAL', 'UNDO'}

    show_lattice: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return points_available(context)[0]

    def execute(self, context):
        check = lattice_available if self.show_lattice else points_available
        if not check(context)[0]:
            return {'CANCELLED'}
        obj = context.active_object
        entered = context.mode == 'OBJECT'
        points = None
        if entered:
            if obj.type == 'MESH' and not context.tool_settings.mesh_select_mode[0]:
                # EDBM_mesh_make flushes from the last scene domain before select_mode can run.
                points = bytearray(len(obj.data.vertices))
                obj.data.vertices.foreach_get('select', memoryview(points).cast('?'))
            if bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='EDIT') != {'FINISHED'}:
                return {'CANCELLED'}
        success = False
        try:
            if context.edit_object != obj or tuple(context.objects_in_mode) != (obj,):
                return {'CANCELLED'}
            if obj.type == 'MESH':
                if not points_available(context)[0]:
                    return {'CANCELLED'}
                if tuple(context.tool_settings.mesh_select_mode) != (True, False, False):
                    if bpy.ops.mesh.select_mode('EXEC_DEFAULT', False, type='VERT',
                                                use_extend=False, use_expand=False) != {'FINISHED'}:
                        return {'CANCELLED'}
                if points and 1 in points:
                    _restore_vertices(obj.data, points)
            elif self.show_lattice:
                if context.mode != 'EDIT_LATTICE':
                    return {'CANCELLED'}
                view = context.space_data
                if not view.axismeld_lattice_points:
                    view.axismeld_lattice_points = True
            success = True
            return {'FINISHED'}
        finally:
            if entered and not success and context.edit_object == obj and bpy.ops.object.mode_set.poll():
                bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT')


def lines_available(context):
    obj = getattr(context, 'active_object', None)
    if (not obj or obj.type != 'MESH' or obj.hide_select or obj.library or obj.data.library or
            not points_available(context)[0] or
            not context.space_data.show_object_select_mesh):
        return False, 'Select one editable mesh outside component isolation'
    return True, 'Keep selected edges and face boundaries. Independent selected points prevent switching.'


def _mesh_lines(mesh):
    """Capture before EDBM_mesh_make flushes through the previous scene domain."""
    import numpy as np

    def flags(items, prop):
        values = np.empty(len(items), dtype=np.bool_)
        if values.size:
            items.foreach_get(prop, values)
        return values

    edges = flags(mesh.edges, 'select')
    faces = flags(mesh.polygons, 'select')
    if faces.any():
        if (faces & flags(mesh.polygons, 'hide')).any():
            return None
        if not edges.all():
            starts = np.empty(len(faces) + 1, dtype=np.int32)
            mesh.polygons.foreach_get('loop_start', starts[:-1])
            starts[-1] = len(mesh.loops)
            corners = np.empty(len(mesh.loops), dtype=np.int32)
            mesh.loops.foreach_get('edge_index', corners)
            edges[corners[np.repeat(faces, np.diff(starts))]] = True
    if (edges & flags(mesh.edges, 'hide')).any():
        return None
    points = flags(mesh.vertices, 'select')
    if points.any():
        if not edges.any() or (points & flags(mesh.vertices, 'hide')).any():
            return None
        endpoints = np.empty((len(edges), 2), dtype=np.int32)
        mesh.edges.foreach_get('vertices', endpoints.ravel())
        points[endpoints[edges]] = False
        if points.any():
            return None
    return edges.tobytes()


class VIEW3D_OT_axismeld_mask_lines(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_mask_lines'
    bl_label = 'Mesh Edges (Keep Selection)'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return lines_available(context)[0]

    def execute(self, context):
        import bmesh
        from .translations import iface
        if not lines_available(context)[0]:
            return {'CANCELLED'}
        obj = context.active_object
        entered = context.mode == 'OBJECT'
        if entered:
            saved = _mesh_lines(obj.data)
            valid = saved is not None
        else:
            bm = bmesh.from_edit_mesh(obj.data)
            valid = not (any(v.select and (v.hide or not any(e.select for e in v.link_edges)) for v in bm.verts)
                         or any(e.select and e.hide for e in bm.edges)
                         or any(f.select and (f.hide or not all(e.select for e in f.edges)) for f in bm.faces))
        if not valid:
            self.report({'WARNING'}, iface('Resolve independent point or hidden selections before switching to edges'))
            return {'CANCELLED'}
        if entered and bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='EDIT') != {'FINISHED'}:
            return {'CANCELLED'}
        success = False
        try:
            if context.mode != 'EDIT_MESH' or context.edit_object != obj or not lines_available(context)[0]:
                return {'CANCELLED'}
            if entered and len(bmesh.from_edit_mesh(obj.data).edges) != len(saved):
                return {'CANCELLED'}
            if tuple(context.tool_settings.mesh_select_mode) != (False, True, False):
                if bpy.ops.mesh.select_mode('EXEC_DEFAULT', False, type='EDGE',
                                            use_extend=False, use_expand=False) != {'FINISHED'}:
                    return {'CANCELLED'}
            if entered:
                bm = bmesh.from_edit_mesh(obj.data)
                changed = False
                for edge, selected in zip(bm.edges, saved, strict=True):
                    if edge.select != selected:
                        edge.select_set(bool(selected))
                        changed = True
                if changed:
                    bm.select_flush_mode(flush_down=True)
                    bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
            success = True
            return {'FINISHED'}
        finally:
            if entered and not success and context.edit_object == obj and bpy.ops.object.mode_set.poll():
                bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT')


classes = (VIEW3D_OT_axismeld_select_mask, VIEW3D_OT_axismeld_mask_points, VIEW3D_OT_axismeld_mask_lines)
