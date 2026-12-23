# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Round one shared straight NURBS boundary on a disposable sampled mesh."""

from itertools import product
from math import acos, cos, isfinite, pi, radians, sin, tan

import bmesh
import bpy
from bpy.props import FloatProperty, IntProperty
from mathutils import Vector

from . import subdiv_copy, surface_seams
from .surface_seams import _Issue


def _allowed(context):
    objects = surface_seams._targets(context, 'EDGE')
    view = context.space_data
    return bool(objects and view.show_object_viewport_mesh and view.show_object_select_mesh and
                all(hasattr(o.data.splines[0], 'axismeld_parameter_samples') and
                    o.matrix_world.to_3x3().determinant() > 1e-12 for o in objects))


def _boundary(net, indices, eps):
    line = net[indices[-1]] - net[indices[0]]
    axis = line.normalized()
    if (line.length <= 100 * eps or
            any((net[i] - net[indices[0]]).cross(axis).length > eps for i in indices) or
            any((net[j] - net[i]).dot(axis) <= eps for i, j in zip(indices, indices[1:]))):
        raise _Issue('The complete shared edge must be straight and ordered', '公共边必须完整、笔直且无折返')
    return axis


def _source(context):
    if not _allowed(context):
        raise _Issue('Select two static open NURBS patches without mirrored transforms',
                     '请选择两张非镜像的静态开放 NURBS 曲面，并允许显示及选择网格')
    objects, stamp = surface_seams._read(context, 'EDGE')
    patches = [o.data.splines[0] for o in objects]
    nets = [[o.matrix_world @ Vector(p.co[:3]) for p in s.points]
            for o, s in zip(objects, patches)]
    for s, net in zip(patches, nets):
        surface_seams._guard(s, net)
    coords = nets[0] + nets[1]
    extents = [max(axis) - min(axis) for axis in zip(*coords)]
    scale = max(extents)
    if not 1e-5 <= scale <= 1e7 or not all(isfinite(x) for p in coords for x in p):
        raise _Issue('Invalid world dimensions', '曲面世界尺寸无效')
    eps = scale * 2e-6
    matches = []
    for side_a, side_b in product(('U0', 'U1', 'V0', 'V1'), repeat=2):
        ka, ia = surface_seams._indices(patches[0], side_a)
        kb, ib = surface_seams._indices(patches[1], side_b)
        if ka != kb or len(ia) != len(ib):
            continue
        for reverse in (False, True):
            other = ib[::-1] if reverse else ib
            if all((nets[0][x] - nets[1][y]).length <= eps for x, y in zip(ia, other)):
                _boundary(nets[0], ia, eps)
                _boundary(nets[1], other, eps)
                matches.append((side_a, side_b, reverse))
    if len(matches) != 1:
        raise _Issue('Require exactly one shared straight edge with matching order and controls',
                     '须恰有一条阶数、控制点均匹配的公共直边')
    return objects, stamp, matches[0], eps, scale, extents[0]


def _strip(obj, side, reverse, steps, origin, eps):
    points, faces = subdiv_copy._cage(obj, steps)
    points = [obj.matrix_world @ p - origin for p in points]
    width = steps + 1
    start, step, inward = {
        'U0': (0, width, 1), 'U1': (steps, width, -1),
        'V0': (0, 1, width), 'V1': (steps * width, 1, -width),
    }[side]
    indices = [start + i * step for i in range(width)]
    if reverse:
        indices.reverse()
    axis = _boundary(points, indices, eps)
    delta = [points[i + inward] - points[i] for i in indices]
    direction = delta[0].normalized()
    if (abs(axis.dot(direction)) > 1e-5 or
            any(d.length <= 10 * eps or (d.normalized() - direction).length > 1e-5 for d in delta)):
        raise _Issue('The first sampled strip must meet the seam squarely with a constant direction',
                     '首排采样横边必须垂直接缝且方向一致')
    interior = [points[i + j * inward] for i in indices for j in range(1, width)]
    forward = (side in {'U0', 'V1'}) != reverse
    return points, faces, indices, interior, direction, forward


def _round(bm, objects, match, eps, steps, radius, segments):
    a, b, reverse = match
    origin = objects[0].matrix_world.translation.copy()
    first = _strip(objects[0], a, False, steps, origin, eps)
    second = _strip(objects[1], b, reverse, steps, origin, eps)
    pa, _, ia, _, da, forward = first
    pb, _, ib, _, db, _ = second
    if any((pa[i] - pb[j]).length > eps for i, j in zip(ia, ib)):
        raise _Issue('The sampled edges do not coincide', '两侧整条采样边未重合')
    angle = acos(max(-1.0, min(1.0, da.dot(db))))
    if not radians(10) <= angle <= radians(170):
        raise _Issue('The two strips need an included angle of 10 to 170 degrees',
                     '接缝两侧采样带夹角须为 10 至 170 度')
    offset = radius / tan(angle / 2)
    anchor = pa[ia[0]]
    axis = (pa[ia[-1]] - anchor).normalized()
    split = (da - db).normalized()
    if not isfinite(radius) or min(offset, radius) <= 10 * eps:
        raise _Issue('Increase the radius relative to the patch size', '相对曲面尺寸，倒圆半径过小')
    for strip, normal in ((first, split), (second, -split)):
        interior, direction = strip[3:5]
        if any((p - anchor).dot(normal) <= eps for p in interior):
            raise _Issue('Patches must stay on opposite sides of the seam bisector',
                         '曲面须分别位于接缝角平分面的两侧')
        limit = 0.45 * min((p - anchor).dot(direction) for p in interior)
        if not offset < limit:
            raise _Issue('Reduce the radius or the number of surface steps',
                         '倒圆带空间不足，请减小半径或曲面采样段数')

    borders = []
    for points, faces, indices, _, _, orientation in (first, second):
        verts = [bm.verts.new(p) for p in points]
        flip = bool(borders) and orientation == forward
        for face in faces:
            bm.faces.new(tuple(verts[i] for i in (face[::-1] if flip else face)))
        borders.append([verts[i] for i in indices])
    bmesh.ops.weld_verts(bm, targetmap=dict(zip(borders[1], borders[0])))
    bm.normal_update()
    seam = [bm.edges.get((x, y)) for x, y in zip(borders[0], borders[0][1:])]
    if any(not e or not e.is_manifold or not e.is_contiguous for e in seam):
        raise _Issue('Could not weld a single contiguous seam', '无法焊接为一条方向连续的接缝')
    bmesh.ops.bevel(bm, geom=seam, offset_type='OFFSET', offset=offset, segments=segments,
                    profile_type='SUPERELLIPSE', profile=0.5, affect='EDGES', material=-1,
                    clamp_overlap=False, loop_slide=False)
    bm.normal_update()
    if (len(bm.faces) != steps * (2 * steps + segments) or
            len(bm.verts) != (steps + 1) * (2 * steps + segments + 1) or
            sum(e.is_boundary for e in bm.edges) != 6 * steps + 2 * segments or
            any(not e.is_boundary and not (e.is_manifold and e.is_contiguous) for e in bm.edges) or
            any(len(f.verts) != 4 or not f.calc_area() > eps * eps for f in bm.faces)):
        raise _Issue('Invalid rounded strip. Adjust sampling or radius', '圆角网格退化，请调整采样或半径')
    # BMesh maps a circular profile to a sheared ellipse at non-right angles.
    # Use the native strip connectivity, then place its interior on the cylinder.
    band = [v for v in bm.verts if max((v.co - anchor).dot(da), (v.co - anchor).dot(db))
            <= offset + 4 * eps]
    failure = _Issue('The bevel did not produce a regular complete strip', '公共边未生成规则完整的圆角带')
    if len(band) != (steps + 1) * (segments + 1):
        raise failure
    band.sort(key=lambda v: (v.co - anchor).dot(axis))
    toward = (da + db).normalized()
    center_delta = toward * (radius / sin(angle / 2))
    previous = None
    for j, index in enumerate(ia):
        row = band[j * (segments + 1):(j + 1) * (segments + 1)]
        row.sort(key=lambda v: (v.co - anchor).dot(split), reverse=True)
        base = pa[index]
        if (any(abs((v.co - base).dot(axis)) > 4 * eps for v in row) or
                any(bm.edges.get(pair) is None for pair in zip(row, row[1:])) or
                (previous and any(bm.edges.get(pair) is None for pair in zip(previous, row))) or
                (row[0].co - base - da * offset).length > 4 * eps or
                (row[-1].co - base - db * offset).length > 4 * eps):
            raise failure
        for k, vert in enumerate(row[1:-1], 1):
            theta = (pi - angle) * (0.5 - k / segments)
            vert.co = base + center_delta + (split * sin(theta) - toward * cos(theta)) * radius
        if any(not abs((v.co - base - center_delta).length - radius) <= max(6 * eps, radius * 1e-4)
               for v in row):
            raise failure
        previous = row
    bm.normal_update()
    if (any(not edge.calc_length() > eps for edge in bm.edges) or
            any(not f.calc_area() > eps * eps for f in bm.faces)):
        raise failure
    return origin


def _create(operator, context, objects, match, eps):
    layer = context.view_layer
    mesh = result = None
    try:
        bm = bmesh.new()
        try:
            location = _round(bm, objects, match, eps, operator.steps, operator.radius, operator.segments)
            mesh = bpy.data.meshes.new('Rounded Seam')
            bm.to_mesh(mesh)
        finally:
            bm.free()
        mesh.update()
        result = bpy.data.objects.new('Rounded Seam', mesh)
        result.location = location + Vector((operator.offset, 0, 0))
        result.hide_render = True
        context.collection.objects.link(result)
        layer.update()
        if (not result.hide_render or not result.visible_get(view_layer=layer, viewport=context.space_data)
                or result not in context.selectable_objects):
            raise _Issue('Destination must allow a selectable mesh', '目标集合须允许显示和选择新网格')
        result.select_set(True, view_layer=layer)
        for obj in objects:
            obj.select_set(False, view_layer=layer)
        layer.objects.active = result
        if not result.select_get(view_layer=layer) or layer.objects.active != result:
            raise _Issue('Cannot select the new mesh', '无法选中新网格')
    except Exception:
        try:
            if result is not None:
                bpy.data.objects.remove(result, do_unlink=True)
            if mesh is not None and not mesh.users:
                bpy.data.meshes.remove(mesh)
            for obj in objects:
                obj.select_set(True, view_layer=layer)
            layer.objects.active = objects[0]
        except Exception as error:
            operator.report({'WARNING'}, f'Cleanup incomplete. Undo required. {error}')
            return {'FINISHED'}
        raise
    return {'FINISHED'}


class CURVE_OT_axismeld_surface_round(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_round'
    bl_label = 'Round Shared Straight Edge (Static Mesh Copy)'
    bl_options = {'INTERNAL', 'UNDO'}

    radius: FloatProperty(min=1e-8, max=1e7, precision=6, subtype='DISTANCE', options={'SKIP_SAVE'})
    steps: IntProperty(min=2, max=64, default=8, options={'SKIP_SAVE'})
    segments: IntProperty(min=2, max=24, default=6, options={'SKIP_SAVE'})
    offset: FloatProperty(min=0, max=2e7, precision=6, subtype='DISTANCE', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and getattr(context.space_data, 'type', '') == 'VIEW_3D'

    def invoke(self, context, _event):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        self._token = runtime.source_token(context)
        if not self._token:
            return {'CANCELLED'}
        try:
            objects, self._stamp, match, _, scale, width = _source(context)
        except _Issue as error:
            self.report({'WARNING'}, _t(context, *error.args))
            return {'CANCELLED'}
        self._sides = tuple(f'{obj.name} ({side})' for obj, side in zip(objects, match[:2]))
        self.radius = scale * 0.015
        self.offset = width + scale * 0.1
        return context.window_manager.invoke_props_dialog(
            self, width=430, title=_t(context, self.bl_label, '公共直边倒圆（静态网格副本）'), translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        for side in self._sides:
            layout.label(text=side, icon='SURFACE_DATA', translate=False)
        for key, en, zh in (('radius', 'World Radius', '世界半径'),
                            ('segments', 'Round Segments', '倒圆段数'),
                            ('steps', 'Surface Steps per Axis', '曲面每向采样段数'),
                            ('offset', 'World +X Offset (0 In Place)', '世界 +X 偏移（0 原位）')):
            layout.prop(self, key, text=_t(context, en, zh), translate=False)
        layout.label(text=_t(context, 'One straight seam with perpendicular first strips.',
                             '仅一条公共直边，两侧首排横边须垂直接缝。'), translate=False)
        layout.label(text=_t(context, 'Keep originals. Static mesh approximation, render disabled.',
                             '保留原曲面，输出静态近似网格，不参与渲染。'), translate=False)

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            try:
                objects, stamp, match, eps, _, _ = _source(bpy.context)
                if stamp != getattr(self, '_stamp', None) or not isfinite(self.offset):
                    raise _Issue('Inputs changed. Reopen the command', '输入已变化，请重新打开命令')
                return _create(self, bpy.context, objects, match, eps)
            except _Issue as error:
                self.report({'WARNING'}, _t(bpy.context, *error.args))
            except (RuntimeError, TypeError, ArithmeticError, ValueError, ReferenceError, MemoryError) as error:
                self.report({'WARNING'}, str(error))
        return {'CANCELLED'}


COMMAND_POLLS = {'surface.round_seam': _allowed, 'surface.round_seam.options': _allowed}
classes = (CURVE_OT_axismeld_surface_round,)
