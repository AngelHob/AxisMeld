# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run synchronous QuadriFlow on a fresh geometry-only object before linking it."""
from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from bpy.types import Operator

from . import menubar_runtime, set_management
from .object_modeling_hotbox import object_modeling_targets, snapshot_targets


def _transform_ok(matrix):
    axes = tuple(matrix.to_3x3().col)
    lengths = tuple(axis.length for axis in axes)
    return (all(isfinite(x) for row in matrix for x in row) and min(lengths) > 1e-7 and
            max(lengths) <= min(lengths) * 1.00001 and matrix.to_3x3().determinant() > 0 and
            all(abs(axes[i].dot(axes[i - 1])) <= lengths[i] * lengths[i - 1] * 1e-5 for i in range(3)))


def allowed(context, obj):
    """Cheap menu gate. Full topology checks run only after confirmation."""
    view, collection = context.space_data, context.collection
    if (bpy.app.background or context.mode != 'OBJECT' or context.window_manager.is_interface_locked or
            getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or view.use_local_collections or
            not view.show_object_viewport_mesh or not view.show_object_select_mesh or
            not collection or not set_management.writable(collection) or not set_management.writable(context.scene) or
            collection.hide_select or collection.hide_viewport or
            (collection != context.scene.collection and not context.layer_collection.is_visible) or
            not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.is_evaluated or
            obj.modifiers or obj.hide_select or not set_management.writable(obj) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return False
    mesh = obj.data
    return bool(mesh and not mesh.is_editmode and not mesh.shape_keys and
                set_management.writable(mesh) and 3 <= len(mesh.vertices) <= 50000 and
                len(mesh.edges) <= 240000 and 0 < len(mesh.polygons) <= 80000 and len(mesh.loops) <= 240000 and
                0 < len(mesh.loops) - 2 * len(mesh.polygons) <= 80000 and _transform_ok(obj.matrix_world))


def can_start(context, *, cache=None):
    targets = snapshot_targets(context, cache)
    return len(targets) == 1 and allowed(context, targets[0])


def _capture(context, target_uid):
    from .modeling_mesh_ops import _surface_snapshot
    targets = object_modeling_targets(context, target_uid)
    if len(targets) != 1 or not allowed(context, targets[0]):
        raise ValueError('Use one visible base mesh with uniform positive scale and no modifiers or shape keys')
    obj = targets[0]
    active = context.view_layer.objects.active
    with context.temp_override(active_object=obj):
        state, _ = _surface_snapshot(context)
    if not state:
        raise ValueError('The source mesh exceeds the retopology limit')
    return obj, (state, target_uid, obj.name, active.session_uid if active else 0)


def _geometry(mesh, *, result=False):
    """Inspect a private BMesh. Only transport coordinates and polygon winding."""
    if result and (not mesh.polygons or len(mesh.polygons) > 80000 or len(mesh.vertices) > 160000 or
                   len(mesh.loops) != 4 * len(mesh.polygons)):
        raise ValueError('Unexpected QuadriFlow output size')
    bm = bmesh.new(use_operators=False)
    try:
        bm.from_mesh(mesh)
        if ((len(bm.verts), len(bm.edges), len(bm.faces)) !=
                (len(mesh.vertices), len(mesh.edges), len(mesh.polygons)) or
                any(v.hide or not v.is_manifold or not all(map(isfinite, v.co)) for v in bm.verts) or
                any(edge.hide or not (edge.is_boundary or edge.is_contiguous) or
                    not edge.calc_length() > 0 for edge in bm.edges) or
                any(f.hide or (result and len(f.verts) != 4) or not f.calc_area() > 0 for f in bm.faces)):
            raise ValueError('Use a visible manifold surface with consistent winding')
        if result:
            return
        bm.verts.index_update()
        for a, b, c in bm.calc_loop_triangles():
            area = (b.vert.co - a.vert.co).cross(c.vert.co - a.vert.co).length
            if not isfinite(area) or area <= 0:
                raise ValueError('Degenerate triangles cannot be remeshed')
        return [tuple(v.co) for v in bm.verts], [tuple(v.index for v in f.verts) for f in bm.faces]
    finally:
        bm.free()


def _create(context, op):
    obj, stamp = _capture(context, op.target_uid)
    if stamp != op._stamp:
        raise ValueError('The retopology target changed. Open the command again')
    coords, faces = _geometry(obj.data)
    matrix = obj.matrix_world.copy()
    mesh = bpy.data.meshes.new('Retopo - ' + obj.name)
    work = None
    published = False
    try:
        mesh.from_pydata(coords, [], faces, shade_flat=False)
        mesh.update()
        work = bpy.data.objects.new(mesh.name, mesh)
        work.hide_render = True
        work.display_type = 'WIRE'
        work.show_all_edges = True
        # EXEC_DEFAULT is deliberately blocking. INVOKE would leave work owned by a running job.
        with context.temp_override(object=work, active_object=work,
                                   selected_objects=[work], selected_editable_objects=[work]):
            native = bpy.ops.object.quadriflow_remesh
            if (context.object != work or context.active_object != work or work.data != mesh or
                    work.data == obj.data or work.users_collection or not native.poll()):
                raise ValueError('QuadriFlow cannot process the independent copy')
            status = native('EXEC_DEFAULT', False, mode='FACES', target_faces=op.target_faces,
                            use_mesh_symmetry=False, preserve_attributes=False, seed=op.seed,
                            use_preserve_sharp=op.preserve_sharp, use_preserve_boundary=op.preserve_boundary,
                            smooth_normals=op.smooth_normals)
        if status != {'FINISHED'} or work.data != mesh or work.users_collection:
            raise ValueError('QuadriFlow did not complete on the copy')
        _geometry(mesh, result=True)
        if _capture(context, op.target_uid)[1] != stamp:
            raise ValueError('The source changed during remeshing')
        work.matrix_world = matrix
        work.hide_render = True
        context.collection.objects.link(work)
        context.view_layer.update()
        if (tuple(work.users_scene) != (context.scene,) or
                not work.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                work.select_get(view_layer=context.view_layer) or work.data.users != 1 or
                any(abs(a - b) > max(1.0, abs(b)) * 1e-5
                    for new, old in zip(work.matrix_world, matrix) for a, b in zip(new, old)) or
                _capture(context, op.target_uid)[1] != stamp):
            raise ValueError('Cannot publish a visible independent wire copy in the active collection')
        published = True
        return len(mesh.polygons)
    finally:
        if not published:
            if work is not None:
                bpy.data.objects.remove(work, do_unlink=True)
            if not mesh.users:
                bpy.data.meshes.remove(mesh, do_unlink=False)


class OBJECT_OT_axismeld_object_retopology(Operator):
    bl_idname = 'object.axismeld_object_retopology'
    bl_label = 'Retopologize as Wire Copy'
    bl_description = 'Run QuadriFlow on an independent copy and keep the original object'
    bl_options = {'INTERNAL', 'UNDO'}

    target_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target_faces: IntProperty(name='Target Quad Count', default=2000, min=16, max=20000, options={'SKIP_SAVE'})
    preserve_sharp: BoolProperty(name='Preserve Sharp Features', default=True, options={'SKIP_SAVE'})
    preserve_boundary: BoolProperty(name='Preserve Boundary', default=True, options={'SKIP_SAVE'})
    smooth_normals: BoolProperty(name='Smooth Normals', default=False, options={'SKIP_SAVE'})
    seed: IntProperty(name='Seed', default=0, min=0, max=255, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (not bpy.app.background and context.mode == 'OBJECT' and
                getattr(context.space_data, 'type', '') == 'VIEW_3D')

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            obj, self._stamp = _capture(context, self.target_uid)
            self._target_name = obj.name
        except (AttributeError, ValueError, ReferenceError, RuntimeError, TypeError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=440, confirm_text='Retopologize Copy')

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._target_name, icon='MESH_DATA', translate=False)
        layout.prop(self, 'target_faces')
        if self.show_options:
            layout.prop(self, 'preserve_sharp')
            layout.prop(self, 'preserve_boundary')
            layout.prop(self, 'smooth_normals')
            layout.prop(self, 'seed')
        layout.label(text='Approximate quad count. Static wire copy, excluded from rendering.')
        layout.label(text='Geometry only. No materials, UVs or custom attributes transferred.')
        layout.label(text='QuadriFlow blocks interaction until it finishes.', icon='INFO')

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source or not getattr(self, '_stamp', None):
            self.report({'WARNING'}, 'Open the retopology dialog again')
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                count = _create(bpy.context, self)
        except (AttributeError, ValueError, ReferenceError, RuntimeError, TypeError,
                IndexError, ArithmeticError, MemoryError) as exc:
            self.report({'WARNING'}, str(exc) or 'Cannot create the QuadriFlow copy')
            return {'CANCELLED'}
        self.report({'INFO'}, 'QuadriFlow wire copy: %d quads' % count)
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_object_retopology,)
