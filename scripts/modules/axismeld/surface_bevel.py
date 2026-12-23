# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Symmetric bevelled walls from one closed planar profile."""

from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty
from mathutils import Vector

from . import surface_planar
from .translations import iface


def _source(context):
    obj = surface_planar._source(context)
    if (not obj or not context.space_data.show_object_select_mesh or
            obj.data.bevel_mode != 'ROUND' or obj.data.bevel_factor_start != 0 or
            obj.data.bevel_factor_end != 1 or context.collection.hide_select):
        return None
    return obj


def _snapshot(context, obj):
    data = obj.data
    row = data.splines[0]
    points = row.bezier_points if row.type == 'BEZIER' else row.points
    return (obj.session_uid, data.session_uid, context.collection.session_uid,
            tuple(map(tuple, obj.matrix_world)), data.dimensions, data.resolution_u,
            row.type, row.resolution_u, row.order_u, row.use_endpoint_u, row.use_bezier_u,
            tuple(tuple(v) for v in surface_planar._controls(row)),
            tuple((p.radius, p.weight if row.type == 'NURBS' else 1.0) for p in points))


def _count(obj):
    row = obj.data.splines[0]
    points = row.bezier_points if row.type == 'BEZIER' else row.points
    controls = list(surface_planar._controls(row))
    if any(p.radius != 1 for p in points) or any(p.z != 0 for p in controls):
        raise ValueError('Use a local XY outline with unit point radii')
    coords = surface_planar._sample(obj)
    surface_planar._triangles(coords, controls)
    turns = [(p - coords[i - 1]).cross(coords[(i + 1) % len(coords)] - p).z
             for i, p in enumerate(coords)]
    if min(turns) < 0 < max(turns):
        raise ValueError('Select one convex closed outline')
    return len(coords)


def _walls(bm, obj, op):
    count = _count(obj)
    data = obj.data.copy()
    temp = None
    try:
        data.dimensions = '2D'
        # BOTH yields an outside half-profile. NONE would also generate an inner wall.
        data.fill_mode = 'BOTH'
        data.extrude = op.height / 2
        data.bevel_depth = op.width
        data.bevel_resolution = op.segments - 1
        temp = bpy.data.objects.new('Bevel Profile', data)
        mesh = temp.to_mesh()
        if not mesh:
            raise ValueError('Cannot evaluate the bevel profile')
        vertices = {}
        for polygon in mesh.polygons:
            ids = tuple(polygon.vertices)
            if len({mesh.vertices[i].co.z for i in ids}) == 1:
                continue
            if len(ids) != 4:
                raise ValueError('Unexpected bevel topology')
            for i in ids:
                if i not in vertices:
                    co = mesh.vertices[i].co.copy()
                    height = abs(co.z)
                    extra = max(0.0, height - data.extrude)
                    co.z = (1 if co.z > 0 else -1) * (min(height, data.extrude) + extra * op.depth / data.bevel_depth)
                    vertices[i] = bm.verts.new(co)
            bm.faces.new([vertices[i] for i in ids])
    finally:
        if temp is not None:
            temp.to_mesh_clear()
            bpy.data.objects.remove(temp, do_unlink=True)
        bpy.data.curves.remove(data, do_unlink=True)

    edges = [e for e in bm.edges if e.is_boundary]
    end = op.height / 2 + op.depth
    if (len(bm.faces) != count * (2 * op.segments + 1) or len(edges) != 2 * count or
            any(abs(abs(v.co.z) - end) > end * 1e-5 for e in edges for v in e.verts)):
        raise ValueError('Unexpected bevel topology')
    if op.capped:
        caps = bmesh.ops.holes_fill(bm, edges=edges, sides=0)['faces']
        if len(caps) != 2 or any(len(f.verts) != count for f in caps):
            raise ValueError('Unexpected bevel topology')
    basis = obj.matrix_world.to_3x3()
    bm.transform(basis)
    bm.normal_update()
    if (any(not all(map(isfinite, v.co)) for v in bm.verts) or
            any(not f.calc_area() > 0 for f in bm.faces) or
            any(not e.is_manifold and (op.capped or not e.is_boundary) for e in bm.edges)):
        raise ValueError('Degenerate bevel surface')
    if op.capped:
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.normal_update()
        if not bm.calc_volume(signed=True) > 0:
            raise ValueError('Degenerate bevel surface')
    else:
        # Orient the connected wall using a side normal and the interior center.
        center = sum((v.co for v in bm.verts), Vector()) / len(bm.verts)
        face = next(iter(bm.faces))
        if face.normal.dot(face.calc_center_median() - center) < 0:
            bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
            bm.normal_update()


class CURVE_OT_axismeld_surface_bevel(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_bevel'
    bl_label = 'Bevel Surface from Closed Curve'
    bl_options = {'INTERNAL', 'UNDO'}

    capped: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    width: FloatProperty(default=0.1, min=0.0001, max=10000, subtype='DISTANCE', options={'SKIP_SAVE'})
    depth: FloatProperty(default=0.1, min=0.0001, max=10000, subtype='DISTANCE', options={'SKIP_SAVE'})
    height: FloatProperty(default=1, min=0.0001, max=10000, subtype='DISTANCE', options={'SKIP_SAVE'})
    segments: IntProperty(default=3, min=1, max=8, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _source(context) is not None

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        from . import menubar_runtime
        from bl_ui.space_axismeld_layout import _t
        try:
            self._initial = _snapshot(context, _source(context))
        except (ValueError, AttributeError):
            return {'CANCELLED'}
        self._origin = menubar_runtime.source_token(context)
        title = ('Bevel Plus', '增强倒角') if self.capped else ('Bevel', '倒角')
        return context.window_manager.invoke_props_dialog(self, title=_t(context, *title), translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        for key, en, zh in (('width', 'Bevel Width', '倒角宽度'), ('depth', 'Bevel Depth', '倒角深度'),
                            ('height', 'Extrude Height', '挤出高度'), ('segments', 'Bevel Segments', '倒角分段')):
            self.layout.prop(self, key, text=_t(context, en, zh), translate=False)

    def execute(self, context):
        if not self.show_options:
            return self._create(context)
        from . import menubar_runtime
        origin = menubar_runtime._from_token(context, getattr(self, '_origin', None), True)
        if not origin:
            return {'CANCELLED'}
        with menubar_runtime._override(origin):
            return self._create(bpy.context)

    def _create(self, context):
        obj = _source(context)
        if not obj:
            return {'CANCELLED'}
        name = 'Bevel Plus' if self.capped else 'Bevel'
        layer = context.view_layer
        mesh = result = None
        bm = bmesh.new()
        try:
            if self.show_options and _snapshot(context, obj) != self._initial:
                return {'CANCELLED'}
            matrix = obj.matrix_world.copy()
            if (not all(isfinite(n) for row in matrix for n in row) or
                    abs(matrix.to_3x3().determinant()) < 1e-12):
                raise ValueError('Invalid profile coordinates')
            _walls(bm, obj, self)
            mesh = bpy.data.meshes.new(name)
            bm.to_mesh(mesh)
            if mesh.validate(verbose=False):
                raise ValueError('Unexpected bevel topology')
            result = bpy.data.objects.new(name, mesh)
            result.location = matrix.translation
            context.collection.objects.link(result)
            layer.update()
            if (tuple(result.users_scene) != (context.scene,) or
                    not result.visible_get(view_layer=layer, viewport=context.space_data)):
                raise ValueError('Cannot display the new mesh in this collection')
            result.select_set(True, view_layer=layer)
            layer.objects.active = result
            obj.select_set(False, view_layer=layer)
            if not result.select_get(view_layer=layer) or layer.objects.active != result:
                raise ValueError('Cannot select the new mesh')
        except Exception as error:
            try:
                if result is not None:
                    bpy.data.objects.remove(result, do_unlink=True)
                if mesh is not None and not mesh.users:
                    bpy.data.meshes.remove(mesh)
                obj.select_set(True, view_layer=layer)
                layer.objects.active = obj
            except Exception:
                self.report({'WARNING'}, iface('Bevel cleanup incomplete. Undo to restore.'))
                return {'FINISHED'}
            self.report({'WARNING'}, iface(str(error)))
            return {'CANCELLED'}
        finally:
            bm.free()
        return {'FINISHED'}


classes = (CURVE_OT_axismeld_surface_bevel,)
COMMAND_POLLS = {key: CURVE_OT_axismeld_surface_bevel.poll
                 for key in ('surface.bevel', 'surface.bevel.options', 'surface.bevel_plus', 'surface.bevel_plus.options')}
