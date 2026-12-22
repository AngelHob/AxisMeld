# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Transfer and mirror normals per face corner, independent of mesh connectivity."""
from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty
from idprop.types import IDPropertyGroup
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform, closest_point_on_tri
from mathutils.kdtree import KDTree

from .normal_corner_data import read_normals, write_normals
from .normal_menu import TRANSFER_ACTIONS as ACTIONS
from .vertex_normal import _text

HISTORY = '_axismeld_normal_transfer'
_RECORD = 'AxisMeld/NormalTransfer/1'
_SPACE = {'UV', 'WORLD'}
# Probe the inside of each incident triangle to disambiguate a point on a UV seam
# or a hard edge. The actual interpolation uses the original, unshifted corner.
_PROBE = 1.0e-4
_UV_EPS = 2.0e-6


def _editable(obj):
    if not obj or obj.type != 'MESH' or obj.data.users != 1 or any(
            item.library or item.override_library or not item.is_editable for item in (obj, obj.data)):
        raise ValueError('Select one local, single-user mesh as the destination')


def _record(obj):
    if HISTORY not in obj:
        return None
    history = obj[HISTORY]
    if (not isinstance(history, IDPropertyGroup) or history.get('format') != _RECORD or
            set(history.keys()) != {'format', 'source', 'space'} or
            not isinstance(history['space'], str) or history['space'] not in _SPACE or
            not isinstance(history['source'], (bpy.types.Object, type(None)))):
        raise ValueError('A different custom property uses the normal transfer history name')
    return history


def clear_history(obj):
    _editable(obj)
    if _record(obj) is None:
        raise ValueError('No normal transfer history on this object')
    del obj[HISTORY]


def _targets(context, space):
    if context.mode != 'OBJECT' or space not in _SPACE:
        raise ValueError('Use Object Mode for normal transfer')
    dst = context.active_object
    _editable(dst)
    history = _record(dst)
    selection = context.selected_objects or ()
    src = None
    if dst in selection and len(selection) == 2:
        src = next(o for o in selection if o != dst)
    elif len(selection) == 1 and selection[0] == dst and history and history['space'] == space:
        src = history['source']
    if (not isinstance(src, bpy.types.Object) or src.type != 'MESH' or src.mode != 'OBJECT'
            or src == dst or src.data == dst.data or context.view_layer.objects.get(src.name) != src):
        raise ValueError('Select a source mesh, then make a different destination mesh active')
    if space == 'UV' and not (src.data.uv_layers.active and dst.data.uv_layers.active):
        raise ValueError('Both meshes need an active UV map')
    return src, dst, history


def _points(obj, space):
    mesh = obj.data
    if space == 'UV':
        points = [Vector((*item.vector, 0.0)) for item in mesh.uv_layers.active.uv]
    else:
        matrix = obj.matrix_world
        world = [matrix @ v.co for v in mesh.vertices]
        points = [world[loop.vertex_index] for loop in mesh.loops]
    if not points or len(points) != len(mesh.loops) or any(not all(map(isfinite, p)) for p in points):
        raise ValueError('Invalid or missing mesh corner coordinates')
    return points


def _normal_basis(obj):
    linear = obj.matrix_world.to_3x3()
    if not all(isfinite(x) for row in linear for x in row) or not linear.determinant():
        raise ValueError('Use finite transforms with non-zero scale')
    return linear.transposed()


def _triangles(mesh, points):
    mesh.calc_loop_triangles()
    for tri in mesh.loop_triangles:
        indices = tuple(tri.loops)
        a, b, c = (points[i] for i in indices)
        if (b - a).cross(c - a).length_squared > 0:
            yield indices


def _sample(src, dst, space):
    basis = _normal_basis(src).inverted()
    to_target = _normal_basis(dst)
    src_coords, dst_coords = _points(src, space), _points(dst, space)
    triangles = list(_triangles(src.data, src_coords))
    if not triangles:
        raise ValueError('Source has no non-degenerate triangles in the chosen space')
    tree = BVHTree.FromPolygons(src_coords, triangles, all_triangles=True)
    normals, _ = read_normals(src)
    src_normals = [(basis @ normals[f.index, j]).normalized()
                   for f in src.data.polygons for j in range(f.loop_total)]
    result = {}
    handled = set()
    for tri in _triangles(dst.data, dst_coords):
        a, b, c = (dst_coords[i] for i in tri)
        center = (a + b + c) / 3
        for index in tri:
            if index in handled:
                continue
            handled.add(index)
            point = dst_coords[index]
            _, _, hit, _ = tree.find_nearest(point.lerp(center, _PROBE))
            if hit is None:
                continue
            ids = triangles[hit]
            vertices = tuple(src_coords[i] for i in ids)
            location = closest_point_on_tri(point, *vertices)
            if space == 'UV' and (location - point).length > _UV_EPS:
                continue
            direction = barycentric_transform(location, *vertices, *(src_normals[i] for i in ids))
            if direction.length_squared < 1e-12:
                continue
            result[index] = to_target @ direction
    if not result:
        raise ValueError('No matching corners in the chosen space')
    return {(f.index, j): result[i] for f in dst.data.polygons for j, i in enumerate(f.loop_indices)
            if i in result}


def transfer(context, space):
    src, dst, history = _targets(context, space)
    directions = _sample(src, dst, space)
    previous = history.to_dict() if history else None
    dst[HISTORY] = {'format': _RECORD, 'space': space, 'source': src}
    try:
        write_normals(dst, directions)
    except Exception:
        if previous is None:
            del dst[HISTORY]
        else:
            dst[HISTORY] = previous
        raise
    return len(directions), len(dst.data.loops)


def _mirror_points(context, obj):
    if context.mode == 'EDIT_MESH':
        if tuple(context.objects_in_mode) != (obj,):
            raise ValueError('Edit one mesh at a time')
        from .normal_toolkit import selected_keys
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.index_update()
        corners = {(f.index, j): loop for f in bm.faces if not f.hide for j, loop in enumerate(f.loops)}
        selected = selected_keys(context, corners)
        for f in bm.faces:
            if not f.hide:
                center = f.calc_center_median()
                for j, loop in enumerate(f.loops):
                    key = f.index, j
                    yield key, loop.vert.co.copy(), center, key in selected
    elif context.mode == 'OBJECT' and obj.select_get():
        mesh = obj.data
        for f in mesh.polygons:
            center = f.center.copy()
            for j, vi in enumerate(f.vertices):
                yield (f.index, j), mesh.vertices[vi].co.copy(), center, True
    else:
        raise ValueError('Select or edit a mesh to mirror locked normals')


def _flip(vector, axis):
    flipped = vector.copy()
    flipped[axis] *= -1
    return flipped


def mirror(context, axis, reverse):
    obj = context.active_object
    _editable(obj)
    if axis not in ('X', 'Y', 'Z'):
        raise ValueError('Select a mirror axis')
    axis_index = 'XYZ'.index(axis)
    values, locked = read_normals(obj)
    if not locked:
        raise ValueError('Lock the source face normals first')
    corners = list(_mirror_points(context, obj))
    if not corners or any(not all(map(isfinite, p)) for _, p, _, _ in corners):
        raise ValueError('No valid mesh corners')
    # One position can belong to many faces. Match an interior point as well
    # as the actual vertex and face center. Never choose between coincident faces.
    tree = KDTree(len(corners))
    sources = []
    tolerance = max(1.0e-8, max(p.length for _, p, _, _ in corners) * 1.0e-6)
    for index, (key, p, center, selected) in enumerate(corners):
        point = p.lerp(center, .25)
        tree.insert(point, index)
        if selected and key in locked and abs(point[axis_index]) > tolerance:
            sources.append((index, point))
    tree.balance()
    if not sources:
        raise ValueError('Select locked corners away from the mirror plane')
    sides = {point[axis_index] > 0 for _, point in sources}
    updates = {}
    for index, point in sources:
        if len(sides) == 2 and (point[axis_index] > 0) == reverse:
            continue
        key, origin, face, _ = corners[index]
        mirrored = _flip(point, axis_index)
        target = _flip(origin, axis_index)
        center = _flip(face, axis_index)
        matches = [corners[i][0] for _, i, _ in tree.find_range(mirrored, tolerance)
                   if (corners[i][1] - target).length <= tolerance and
                   (corners[i][2] - center).length <= tolerance]
        if len(matches) != 1:
            continue
        if matches[0] in updates:
            raise ValueError('Ambiguous mirrored face corners')
        updates[matches[0]] = _flip(values[key], axis_index)
    if not updates:
        raise ValueError('No matching face corners across the selected mirror plane')
    write_normals(obj, updates)
    return len(updates)


def reason(context, action):
    obj = context.active_object
    try:
        if action == 'MIRROR':
            _editable(obj)
            if context.mode not in {'OBJECT', 'EDIT_MESH'}:
                return 'Select or edit a mesh to mirror locked normals'
        elif action == 'CLEAR':
            _editable(obj)
            if context.mode != 'OBJECT' or not obj.select_get() or not _record(obj):
                return 'Select a mesh with normal transfer history in Object Mode'
        else:
            _targets(context, action)
    except ValueError as error:
        return str(error)
    return ''


class AXISMELD_OT_normal_transfer(bpy.types.Operator):
    bl_idname = 'axismeld.normal_transfer'
    bl_label = 'Transfer Normals'
    bl_options = {'REGISTER', 'UNDO', 'INTERNAL'}

    action: EnumProperty(items=tuple((key, en, '') for key, en, _ in ACTIONS), options={'HIDDEN', 'SKIP_SAVE'})
    axis: EnumProperty(name='Axis', items=tuple((k, k, '') for k in 'XYZ'), default='X')
    reverse: BoolProperty(name='Negative to Positive', default=False)

    @classmethod
    def description(cls, context, properties):
        from .translations import tip
        warning = reason(context, properties.action)
        if warning:
            return tip(warning)
        if properties.action == 'MIRROR':
            return _text(context, 'Mirror locked face corners around the local origin',
                         '以物体原点为中心，镜像锁定的顶点面法线')
        if properties.action == 'CLEAR':
            return _text(context, 'Keep the normals and forget the previous source',
                         '保留法线结果，仅清除上次传递的来源')
        return _text(context, 'Select the source first and the destination last. Select only the destination to repeat',
                     '先选择源网格，最后选择目标网格。仅选目标可再次传递')

    def draw(self, _context):
        if self.action == 'MIRROR':
            self.layout.prop(self, 'axis', expand=True)
            self.layout.prop(self, 'reverse')

    def execute(self, context):
        from .translations import tip
        try:
            warning = reason(context, self.action)
            if warning:
                raise ValueError(warning)
            if self.action == 'MIRROR':
                mirror(context, self.axis, self.reverse)
            elif self.action == 'CLEAR':
                clear_history(context.active_object)
            else:
                count, total = transfer(context, self.action)
                if count != total:
                    self.report({'WARNING'}, _text(context, 'Matched face corners', '已匹配的面角') + f' {count}/{total}')
        except (AttributeError, IndexError, ValueError, RuntimeError, ReferenceError, TypeError, ArithmeticError) as error:
            self.report({'WARNING'}, tip(str(error)))
            return {'CANCELLED'}
        return {'FINISHED'}


def draw(layout, context):
    column = layout.column(align=True)
    column.operator_context = 'INVOKE_REGION_WIN'
    for key, en, zh in ACTIONS:
        row = column.row()
        row.enabled = not reason(context, key)
        row.operator('axismeld.normal_transfer', text=_text(context, en, zh), translate=False).action = key


classes = (AXISMELD_OT_normal_transfer,)
