# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Blend complete compatible patch edges or two open sets of registered surface curves."""

from itertools import product
from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty
from mathutils import Matrix, Vector

from . import surface_loft, surface_project, surface_rails, surface_seams
from .make_hole_copy import _text
from .surface_handle_field import _combine, _weights
from .surface_seams import _Issue

_EDGES = surface_seams._EDGES
_FAILURES = (ArithmeticError, ReferenceError, RuntimeError, TypeError, ValueError, AttributeError)


def _line_targets(context):
    view = context.space_data
    if (context.mode != 'OBJECT' or not view or view.type != 'VIEW_3D' or
            view.local_view or view.use_local_collections or not view.show_object_viewport_surf or
            not view.show_object_select_surf or not view.show_object_viewport_curve or
            not context.collection or not context.collection.is_editable or
            context.collection.library or context.collection.override_library or
            not context.view_layer.active_layer_collection.visible_get()):
        return ()
    lines = tuple(context.selected_objects)
    active = context.active_object
    if (not 2 <= len(lines) <= 8 or active not in lines or
            any(o.type != 'CURVE' or len(o.data.splines) != 1 or o.data.splines[0].use_cyclic_u or
                not o.visible_get(view_layer=context.view_layer, viewport=view) for o in lines)):
        return ()
    ordered = (active, *sorted((o for o in lines if o != active), key=lambda o: o.session_uid))
    groups = {}
    for line in ordered:
        uid = surface_project.registered_owner_uid(line)
        if uid is None:
            return ()
        groups.setdefault(uid, []).append(line)
    if len(groups) != 2 or max(map(len, groups.values())) > 4:
        return ()
    return ordered


def _read(context, projected):
    if not projected:
        objects, stamp = surface_seams._read(context, 'EDGE')
        if context.space_data.use_local_collections:
            raise _Issue('Use a view without local collections', '请关闭当前视图的局部集合')
        return objects, stamp, tuple(o.name for o in objects), None
    lines = _line_targets(context)
    if not lines:
        raise _Issue('Select open projected paths on two surfaces (one to four paths per surface)',
                     '请选择两张曲面上的开放投影曲线，每组一到四条')
    groups = {}
    for line in lines:
        groups.setdefault(surface_project.registered_owner_uid(line), []).append(line)
    owners = {ob.session_uid: ob for ob in context.view_layer.objects if ob.session_uid in groups}
    stamp = [context.scene.session_uid, context.collection.session_uid,
             context.view_layer.active_layer_collection.as_pointer()]
    paths = []
    labels = []
    for uid, items in groups.items():
        obj = owners.get(uid)
        if not obj or not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data):
            raise _Issue('Make the two source surfaces visible', '请显示两张原始曲面')
        parts = []
        for line in items:
            uv = surface_project.parameters(obj, line)
            if not uv:
                raise _Issue('The projected curves or patch changed. Project again.',
                             '投影曲线或曲面已改动，请重新投影')
            stamp.append((line.session_uid, line.data.session_uid, uid, obj.data.session_uid, uv))
            parts.append(tuple(Vector(p) for p in uv))
        labels.append(f'{obj.name}  ({len(parts)})')
        paths.append((obj, _chain(parts)))
    return lines, tuple(stamp), tuple(labels), tuple(paths)


def _chain(parts):
    if sum(len(part) for part in parts) > 512:
        raise _Issue('Limit each chain to 512 samples', '每组曲线总计最多 512 个采样点')
    path = parts.pop(0)
    while parts:
        candidates = []
        for i, section in enumerate(parts):
            for left, reverse in product((False, True), repeat=2):
                row = section[::-1] if reverse else section
                gap = (row[-1] - path[0]).length if left else (row[0] - path[-1]).length
                if gap <= 1e-5:
                    candidates.append((left, i, row))
        if not candidates or any(sum(end == side for end, *rest in candidates) > 1 for side in (True, False)):
            raise _Issue('Each set must form one open chain without forks or gaps',
                         '每组曲线需首尾相接，不能分叉或断开')
        left, index, row = candidates[0]
        path = row[:-1] + path if left else path + row[1:]
        parts.pop(index)
    if not surface_project._simple(path, False) or (path[0] - path[-1]).length < 1e-5:
        raise _Issue('Closed or intersecting chains are unavailable', '不能使用闭合或自交的曲线组')
    return path


def _control_edge(obj, side):
    s = obj.data.splines[0]
    world = tuple(obj.matrix_world @ Vector(p.co[:3]) for p in s.points)
    surface_seams._guard(s, world)
    order, indices = surface_seams._indices(s, side)
    inward = {'U0': 1, 'U1': -1, 'V0': s.point_count_u, 'V1': -s.point_count_u}[side]
    return (order, tuple(world[i] for i in indices),
            tuple(world[i] - world[i + inward] for i in indices))


def _direction(a, b):
    return sum((p - q).length_squared for p, q in zip(a, b))


def _defaults(objects):
    sets = [{key: _control_edge(obj, key) for key, _, _ in _EDGES} for obj in objects]
    candidates = []
    for side_a, side_b in product(*sets):
        order, first, tangent_a = sets[0][side_a]
        other, second, tangent_b = sets[1][side_b]
        if order != other or len(first) != len(second):
            continue
        for reverse in (False, True):
            b = second[::-1] if reverse else second
            d = tangent_b[::-1] if reverse else tangent_b
            if any((q - p).dot(a_dir) <= 0 or (p - q).dot(b_dir) <= 0
                   for p, q, a_dir, b_dir in zip(first, b, tangent_a, d)):
                continue
            candidates.append((_direction(first, b) / len(b), side_a, side_b, reverse))
    if candidates:
        return min(candidates)[1:]
    return 'U1', 'U0', False


def _sample(surface, uv):
    spline = surface.data.splines[0]
    row = spline.axismeld_parameter_samples(mode='POINT', u=uv.x, v=uv.y)
    if len(row) != 5:
        raise _Issue('Could not sample a surface path', '无法对曲面路径采样')
    return surface.matrix_world @ Vector(row[:3])


def _stations(surface, path, count):
    points = tuple(_sample(surface, p) for p in path)
    cumulative = [0.0]
    for a, b in zip(points, points[1:]):
        step = (b - a).length
        if step < 1e-8 or not isfinite(step):
            raise _Issue('A path has a collapsed span', '曲面路径存在塌缩段')
        cumulative.append(cumulative[-1] + step)
    spline = surface.data.splines[0]
    matrix = surface.matrix_world.to_3x3()
    k = 0
    result = []
    for n in range(count):
        distance = cumulative[-1] * n / (count - 1)
        while k < len(path) - 2 and distance > cumulative[k + 1]:
            k += 1
        ratio = (distance - cumulative[k]) / (cumulative[k + 1] - cumulative[k])
        uv = path[k].lerp(path[k + 1], max(0, min(1, ratio)))
        weights = _weights(spline, uv.x, uv.y)
        controls = [Vector(spline.points[i].co[:3]) for i in weights]
        relative = [p - controls[0] for p in controls]
        u, v = (matrix @ _combine(relative, [triplet[d] for triplet in weights.values()])
                for d in (1, 2))
        normal = u.cross(v)
        if not normal.length > max(1e-16, 1e-6 * u.length * v.length):
            raise _Issue('A projected path touches a singularity', '投影路径经过曲面奇点')
        result.append((_sample(surface, uv), normal.normalized()))
    return result


def _across(stations, opposite):
    points = [p for p, normal in stations]
    directions = []
    side = None
    for i, ((p, normal), (q, _other)) in enumerate(zip(stations, opposite)):
        path = points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]
        axis = normal.cross(path).normalized()
        dot = axis.dot(q - p)
        if abs(dot) < max(1e-8, 1e-5 * (q - p).length) or (side is not None and (dot > 0) != side):
            raise _Issue('The paths are twisted or not transverse. Check direction.',
                         '路径扭曲或横向间隔过小，请检查方向')
        side = dot > 0
        directions.append(axis if side else -axis)
    return points, directions


def _handles(points, directions, gap, influence):
    extent = sum(v.length for v in directions) / len(directions)
    if not extent > 1e-9 or not isfinite(extent):
        raise _Issue('Invalid boundary tangent', '边界切线无效')
    return [p + d * (gap * influence / extent) for p, d in zip(points, directions)]


def _build(operator, context, objects, paths):
    if operator.projected:
        first, second = [_stations(obj, path, operator.stations) for obj, path in paths]
        reverse = operator.reverse
        if operator.auto_match:
            a, b = [[p for p, _n in stations] for stations in (first, second)]
            reverse = _direction(a, b[::-1]) < _direction(a, b)
        if reverse:
            second.reverse()
        a, da = _across(first, second)
        b, db = _across(second, first)
        order = 2
    else:
        order, a, da = _control_edge(objects[0], operator.first)
        other, b, db = _control_edge(objects[1], operator.second)
        if len(a) != len(b) or order != other:
            raise _Issue('Use boundaries with equal control counts and orders',
                         '两条边的控制点数和阶数必须相同')
        if operator.reverse:
            b, db = b[::-1], db[::-1]
    gap = sum((p - q).length for p, q in zip(a, b)) / len(a)
    if not 1e-6 <= gap <= 1e7:
        raise _Issue('Choose two separate boundaries', '请选择两条分开的边界')
    strength = operator.strength * (2 / 3)
    rows = [a, _handles(a, da, gap, strength * operator.bias),
            _handles(b, db, gap, strength * (1 - operator.bias)), b]
    if not surface_rails._regular(rows):
        raise _Issue('Cannot rule out a fold. Check edge directions or reduce the tangent scale.',
                     '无法排除折叠，请调整边界方向或减小切线强度')
    controls = tuple(tuple((tuple(p), 1.0) for p in row) for row in rows)
    name = (_text(context, 'Projected Curve Blend', '投影曲线混合面') if operator.projected else
            _text(context, 'Freeform Fillet', '自由圆角面'))
    return surface_loft.build_rows(operator, context, (objects, (order, True), controls), name,
                                   v_order=4, preview_matrix=Matrix.Identity(4))


def _can_free(context):
    view = context.space_data
    return (getattr(view, 'type', None) == 'VIEW_3D' and not view.use_local_collections and
            bool(surface_seams._targets(context, 'EDGE')))


def _can_paths(context):
    return bool(_line_targets(context))


class AXISMELD_OT_surface_blend(bpy.types.Operator):
    bl_idname = 'axismeld.surface_blend'
    bl_label = 'Blend Surface Boundaries'
    bl_options = {'INTERNAL', 'UNDO'}

    projected: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    first: EnumProperty(items=_EDGES, default='U1', options={'SKIP_SAVE'})
    second: EnumProperty(items=_EDGES, default='U0', options={'SKIP_SAVE'})
    auto_match: BoolProperty(default=True, options={'SKIP_SAVE'})
    reverse: BoolProperty(default=False, options={'SKIP_SAVE'})
    strength: FloatProperty(default=1.0, min=0.05, max=3.0, precision=3, options={'SKIP_SAVE'})
    bias: FloatProperty(default=0.5, min=0.05, max=0.95, precision=3, options={'SKIP_SAVE'})
    stations: IntProperty(min=3, max=64, default=20, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.space_data and context.space_data.type == 'VIEW_3D' and (
            _can_free(context) or _can_paths(context))

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            objects, self._stamp, self._labels, _paths = _read(context, self.projected)
            if not self.projected:
                self.first, self.second, self.reverse = _defaults(objects)
        except _Issue as exc:
            self.report({'WARNING'}, _text(context, *exc.args))
            return {'CANCELLED'}
        except _FAILURES as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        title = (_text(context, 'Blend Projected Curve Sets', '混合两组投影曲线') if self.projected else
                 _text(context, 'Freeform Fillet Between Boundaries', '边界间自由圆角'))
        return context.window_manager.invoke_props_dialog(self, title=title, width=420, translate=False)

    def draw(self, context):
        layout = self.layout
        for i, label in enumerate(self._labels):
            layout.label(text=('A   ' if i == 0 else 'B   ') + label, translate=False)
            if not self.projected:
                row = layout.row(align=True)
                row.prop(self, 'second' if i else 'first', expand=True)
        if self.projected:
            layout.prop(self, 'stations', text=_text(context, 'Samples per Path', '每组采样数'), translate=False)
            layout.prop(self, 'auto_match', text=_text(context, 'Match Endpoints', '自动匹配端点'), translate=False)
        if not self.projected or not self.auto_match:
            layout.prop(self, 'reverse', text=_text(context, 'Reverse B', '反向 B'), translate=False)
        layout.prop(self, 'bias', text=_text(context, 'Bias toward A', '偏向 A'), slider=True, translate=False)
        layout.prop(self, 'strength', text=_text(context, 'Tangent Scale', '切线强度'), translate=False)
        message = (('Linear between samples, cubic across the gap.', '沿曲线采样点间线性连接，跨面为三次。')
                   if self.projected else
                   ('Complete edges with matching orders and control counts.',
                    '使用控制点数、阶数相同的完整边界。'))
        layout.label(text=_text(context, *message), translate=False)
        layout.label(text=_text(context, 'New static NURBS patch. No trimming or rendering.',
                                '新建独立 NURBS 曲面，不修剪原件，副本不参与渲染。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            ctx = bpy.context
            try:
                objects, stamp, _labels, paths = _read(ctx, self.projected)
                if stamp != getattr(self, '_stamp', None):
                    raise _Issue('Boundaries changed. Reopen the command.', '边界已改变，请重新打开命令')
                return _build(self, ctx, objects, paths)
            except _Issue as exc:
                self.report({'WARNING'}, _text(ctx, *exc.args))
            except _FAILURES as exc:
                self.report({'WARNING'}, str(exc))
        return {'CANCELLED'}


classes = (AXISMELD_OT_surface_blend,)
COMMAND_POLLS = {name + suffix: poll for name, poll in (('surface.freeform_fillet', _can_free),
                                                        ('surface.fillet_blend', _can_paths))
                 for suffix in ('', '.options')}
