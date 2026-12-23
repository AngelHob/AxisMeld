# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One closed legacy curve to an independent planar polygon mesh."""
from collections import Counter
from math import isfinite

import bpy
from mathutils import Vector, geometry

from .translations import iface

_LIMIT = 8192


def _source(context):
    obj = context.active_object
    if (context.mode != 'OBJECT' or not obj or obj.type != 'CURVE' or obj.mode != 'OBJECT'
            or obj != context.view_layer.objects.active or tuple(context.selected_objects) != (obj,)
            or not context.scene.is_editable or not context.collection or not context.collection.is_editable
            or not context.area or context.area.type != 'VIEW_3D' or context.space_data.local_view
            or not context.space_data.show_object_viewport_mesh
            or not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)
            or obj.instance_type != 'NONE' or obj.modifiers or obj.constraints):
        return None
    data = obj.data
    if (any(not x.is_editable or x.library or x.override_library or x.animation_data for x in (obj, data))
            or data.shape_keys or data.bevel_object or data.bevel_depth or data.taper_object
            or data.offset or data.extrude or len(data.splines) != 1):
        return None
    row = data.splines[0]
    if row.hide or not row.use_cyclic_u or row.type not in {'POLY', 'BEZIER', 'NURBS'}:
        return None
    size = len(row.bezier_points if row.type == 'BEZIER' else row.points)
    if not 3 <= size <= _LIMIT or (row.type == 'NURBS' and not 2 <= row.order_u <= size):
        return None
    if row.type != 'POLY' and size * max(1, row.resolution_u) > _LIMIT:
        return None
    return obj


def _controls(row):
    if row.type == 'BEZIER':
        for p in row.bezier_points:
            if p.hide:
                raise ValueError('Reveal all control points')
            yield from (p.handle_left, p.co, p.handle_right)
    else:
        for p in row.points:
            if p.hide or (row.type == 'NURBS' and not (isfinite(p.weight) and p.weight > 0)):
                raise ValueError('Use visible points and positive NURBS weights')
            yield Vector(p.co[:3])


def _boundary(size):
    return {tuple(sorted((i, (i + 1) % size))) for i in range(size)}


def _sample(source, resolution=0):
    # Never borrow or clear an existing temporary mesh on the source.
    data = source.data.copy()
    temp = None
    try:
        if resolution and data.splines[0].type != 'POLY':
            if resolution * data.splines[0].point_count_u > _LIMIT:
                raise ValueError('Lower the output resolution')
            data.resolution_u = data.splines[0].resolution_u = resolution
        if data.dimensions == '2D':
            data.fill_mode = 'NONE'
        temp = bpy.data.objects.new('Planar Profile', data)
        mesh = temp.to_mesh()
        size = len(mesh.vertices) if mesh else 0
        if (not 3 <= size <= _LIMIT or mesh.polygons or len(mesh.edges) != size
                or {tuple(sorted(e.vertices)) for e in mesh.edges} != _boundary(size)):
            raise ValueError('Expected a single evaluated closed outline')
        return [v.co.copy() for v in mesh.vertices]
    finally:
        if temp is not None:
            temp.to_mesh_clear()
            bpy.data.objects.remove(temp, do_unlink=True)
        bpy.data.curves.remove(data, do_unlink=True)


def _triangles(coords, controls):
    size = len(coords)
    if not all(isfinite(x) for p in coords for x in p):
        raise ValueError('Invalid curve coordinates')
    scale = max((p - coords[0]).length for p in coords)
    if not isfinite(scale) or scale <= 0:
        raise ValueError('Degenerate curve')
    unit = [(p - coords[0]) / scale for p in coords]
    normal = geometry.normal(unit)
    if (not normal.length or any(abs(p.dot(normal)) > 1e-5 for p in unit)
            or any(not all(map(isfinite, p)) or abs((p - coords[0]).dot(normal)) > scale * 1e-5
                   for p in controls)):
        raise ValueError('Select a non-degenerate planar curve')
    x = normal.orthogonal().normalized()
    y = normal.cross(x)
    projected = [Vector((p.dot(x), p.dot(y))) for p in unit]
    # Use the native solver only for connectivity, not its adjusted coordinates.
    _, _, faces, origins, _, _ = geometry.delaunay_2d_cdt(
        projected, [], [list(range(size))], 1, 1e-7, True)
    if (len(origins) != size or any(len(row) != 1 for row in origins)
            or {row[0] for row in origins} != set(range(size)) or len(faces) != size - 2):
        raise ValueError('Overlapping or intersecting outline')
    triangles = []
    counts = Counter()
    for face in faces:
        a, b, c = (origins[i][0] for i in face)
        if not (projected[b] - projected[a]).cross(projected[c] - projected[a]) > 0:
            raise ValueError('Degenerate triangle')
        triangles.append((a, b, c))
        counts.update(tuple(sorted(pair)) for pair in ((a, b), (b, c), (c, a)))
    if (any(n > 2 for n in counts.values())
            or {pair for pair, n in counts.items() if n == 1} != _boundary(size)):
        raise ValueError('Triangulation changed the curve boundary')
    return triangles


class CURVE_OT_axismeld_surface_planar_polygon(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_planar_polygon'
    bl_label = 'Planar Polygon from Closed Curve'
    bl_options = {'INTERNAL', 'UNDO'}

    resolution: bpy.props.IntProperty(default=0, min=0, max=1024, options={'HIDDEN', 'SKIP_SAVE'})
    flip_normals: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _source(context) is not None

    def execute(self, context):
        source = _source(context)
        if source is None:
            return {'CANCELLED'}
        layer = context.view_layer
        mesh = result = None
        try:
            matrix = source.matrix_world.copy()
            basis = matrix.to_3x3()
            controls = [basis @ p for p in _controls(source.data.splines[0])]
            if not all(isfinite(x) for p in controls for x in p) or not all(map(isfinite, matrix.translation)):
                raise ValueError('Invalid profile coordinates')
            coords = [basis @ p for p in _sample(source, self.resolution)]
            faces = _triangles(coords, controls)
            if self.flip_normals:
                faces = [(a, c, b) for a, b, c in faces]
            mesh = bpy.data.meshes.new('Planar')
            mesh.from_pydata(coords, [], faces)
            if mesh.validate(verbose=False):
                raise ValueError('Invalid planar mesh')
            result = bpy.data.objects.new('Planar', mesh)
            result.location = matrix.translation
            context.collection.objects.link(result)
            layer.update()
            if not result.visible_get(view_layer=layer, viewport=context.space_data):
                raise RuntimeError('Cannot display the new mesh in this collection')
            result.select_set(True, view_layer=layer)
            layer.objects.active = result
            source.select_set(False, view_layer=layer)
            if layer.objects.active != result or not result.select_get(view_layer=layer):
                raise RuntimeError('Cannot select the new planar mesh')
        except Exception as error:
            try:
                if result is not None:
                    bpy.data.objects.remove(result, do_unlink=True)
                if mesh is not None and not mesh.users:
                    bpy.data.meshes.remove(mesh)
                source.select_set(True, view_layer=layer)
                layer.objects.active = source
            except Exception as cleanup:
                self.report({'WARNING'}, f'Planar cleanup incomplete, undo required: {cleanup}')
                return {'FINISHED'}
            self.report({'WARNING'}, iface(str(error)))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {'surface.planar_polygon': CURVE_OT_axismeld_surface_planar_polygon.poll}
classes = (CURVE_OT_axismeld_surface_planar_polygon,)
