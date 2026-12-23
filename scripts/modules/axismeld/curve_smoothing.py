# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded edits on one open control polygon, with one native undo step."""
from math import cos, isfinite, pi, sin

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty


def _span(context, straighten):
    obj = context.active_object
    if (context.mode != 'EDIT_CURVE' or not obj or obj != context.edit_object or obj.type != 'CURVE'
            or len(context.objects_in_mode) != 1 or not obj.is_editable or obj.library or obj.override_library):
        return None
    data = obj.data
    if (not data.is_editable or data.library or data.override_library or data.users != 1
            or data.shape_keys or data.animation_data or len(data.splines) != 1):
        return None
    row = data.splines[0]
    if row.type not in {'POLY', 'NURBS'} or row.hide or row.use_cyclic_u or row.point_count_v != 1:
        return None
    points = row.points
    start = stop = 0
    for i, point in enumerate(points):
        if point.hide:
            return None
        if point.select:
            if not stop:
                start = i
            elif i != stop:
                return None
            stop = i + 1
    if stop - start < 3:
        return None
    if straighten and (stop != len(points) or not (points[start + 1].co.xyz - points[start].co.xyz).length):
        return None
    return points, start, stop


def _positions(coords, straighten, passes=5):
    if straighten:
        axis = (coords[1] - coords[0]).normalized()
        if not axis.length:
            return None
        result = coords[:2]
        distance = (coords[1] - coords[0]).length
        for i in range(2, len(coords)):
            distance += (coords[i] - coords[i - 1]).length
            result.append(coords[0] + axis * distance)
        return result
    for _ in range(passes):
        middle = [p.lerp(left.lerp(right, 0.5), 0.6)
                  for left, p, right in zip(coords, coords[1:], coords[2:])]
        coords = [coords[0], *middle, coords[-1]]
    return coords




def _unit(delta):
    if not delta.length > 1e-7:
        raise ValueError
    return delta.normalized()


def _initial(tangent):
    from mathutils import Vector
    normal = tangent.cross(Vector((0, 0, 1)))
    if normal.length < 1e-7:
        return Vector((-1, 0, 0))
    return normal.normalized()


def _transport(previous, tangent, normal):
    if previous.dot(tangent) <= -0.999999:
        raise ValueError
    moved = previous.rotation_difference(tangent) @ normal
    return _unit(moved - moved.dot(tangent) * tangent)


def _curl(coords, amount, frequency):
    if not amount or not frequency:
        return None
    guide = _positions(coords, False, 4)
    tangent = _unit(guide[1] - guide[0])
    normal = _initial(tangent)
    result = [coords[0]]
    for i, point in enumerate(coords[1:], 1):
        phase = i * frequency
        # The root uses the opposite cross axis to the subsequent transported frames.
        side = normal.cross(tangent) if i == 1 else tangent.cross(normal)
        radial = normal * cos(phase) + side * sin(phase)
        result.append(point + radial * (amount * min(1.0, phase / 2)))
        direction = _unit(guide[i] - guide[i - 1])
        normal = _transport(tangent, direction, normal)
        tangent = direction
    return result


def _turn(coords, op):
    from mathutils import Vector
    bend = op.action == 'BEND'
    if (bend and op.bend == 0) or (not bend and op.factor == 1):
        return None
    # Express each old segment in the preceding local basis, then reconstruct
    # with the new tangent. Both moving bases start on the original first edge.
    previous = current = _unit(coords[1] - coords[0])
    normal = rotated = _initial(previous)
    result = [coords[0]]
    for i, point in enumerate(coords[1:], 1):
        delta = point - coords[i - 1]
        direction = _unit(delta)
        side_sign = -1 if i == 1 else 1
        lateral = previous.cross(normal) * side_sign
        local = Vector((direction.dot(previous), direction.dot(lateral), direction.dot(normal)))
        if bend:
            strength = op.bend * min(i / 5, 1) / delta.length
            local.y += strength * op.twist
            local.z += strength * (1 - op.twist)
        elif i > 1:
            turn = min(2, max(0, 1 - local.x))
            target = min(turn * op.factor, 2 * op.limit)
            divisor = sin(turn * pi / 2)
            gain = sin(target * pi / 2) / divisor if divisor > 1e-6 else 1
            local = Vector((1 - target, local.y * gain, local.z * gain))
        axis = current.cross(rotated) * side_sign
        new = _unit(current * local.x + axis * local.y + rotated * local.z)
        result.append(result[-1] + new * delta.length)
        normal = _transport(previous, direction, normal)
        rotated = _transport(current, new, rotated)
        previous, current = direction, new
    return result


def _straight(coords, amount, preserve):
    if not amount:
        return None
    if not preserve:
        return [coords[0], *(p.lerp(coords[0].lerp(coords[-1], i / (len(coords) - 1)), amount)
                             for i, p in enumerate(coords[1:-1], 1)), coords[-1]]
    if amount == 1:
        return _positions(coords, True)
    axis = _unit(coords[1] - coords[0])
    result = coords[:2]
    for i in range(2, len(coords)):
        segment = coords[i] - coords[i - 1]
        direction = _unit(_unit(segment).lerp(axis, amount))
        result.append(result[-1] + direction * segment.length)
    return result


_LABELS = {
    'SMOOTH': ('Smooth Selected Span', '平滑选中曲线段'),
    'STRAIGHTEN': ('Straighten', '拉直'),
    'BEND': ('Bend', '弯曲'),
    'CURL': ('Curl', '卷曲'),
    'CURVATURE': ('Scale Curvature', '缩放曲率'),
}


def _selection(context, action):
    span = _span(context, action != 'SMOOTH')
    if span and action not in {'SMOOTH', 'STRAIGHTEN'}:
        if context.edit_object.data.dimensions != '3D':
            return None
    return span


def _snapshot(context, span):
    points, start, stop = span
    obj = context.edit_object
    return (obj.session_uid, obj.data.session_uid, obj.data.dimensions, obj.data.splines[0].type,
            len(points), start, stop, tuple((tuple(points[i].co), points[i].weight) for i in range(start, stop)))


class CURVE_OT_axismeld_curve_span(bpy.types.Operator):
    bl_idname = 'curve.axismeld_curve_span'
    bl_label = 'Edit Curve Control Points'
    bl_options = {'UNDO', 'INTERNAL'}

    action: EnumProperty(items=tuple((key, label, '') for key, (label, _) in _LABELS.items()))
    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    smooth: IntProperty(default=4, min=1, max=100, options={'SKIP_SAVE'})
    straightness: FloatProperty(default=1, min=0, max=2, options={'SKIP_SAVE'})
    preserve: BoolProperty(default=True, options={'SKIP_SAVE'})
    bend: FloatProperty(default=0.2, min=-1, max=1, options={'SKIP_SAVE'})
    twist: FloatProperty(default=0, min=0, max=1, options={'SKIP_SAVE'})
    curl: FloatProperty(default=0.3, min=0, max=2, options={'SKIP_SAVE'})
    frequency: FloatProperty(default=1, min=0, max=10, options={'SKIP_SAVE'})
    factor: FloatProperty(default=1.1, min=0, max=2, options={'SKIP_SAVE'})
    limit: FloatProperty(default=0.8, min=0, max=1, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_CURVE'

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        from . import menubar_runtime
        from bl_ui.space_axismeld_layout import _t
        span = _selection(context, self.action)
        if not span:
            return {'CANCELLED'}
        self._source = menubar_runtime.source_token(context)
        self._initial = _snapshot(context, span)
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, *_LABELS[self.action]), translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        fields = {
            'SMOOTH': (('smooth', 'Smooth Factor', '平滑系数'),),
            'STRAIGHTEN': (('straightness', 'Straightness', '拉直程度'), ('preserve', 'Preserve Length', '保留段长')),
            'BEND': (('bend', 'Bend Amount', '弯曲量'), ('twist', 'Twist', '扭转')),
            'CURL': (('curl', 'Curl Amount', '卷曲量'), ('frequency', 'Frequency', '频率')),
            'CURVATURE': (('factor', 'Scale Factor', '缩放系数'), ('limit', 'Maximum Curvature', '最大曲率')),
        }
        for key, label, zh in fields[self.action]:
            self.layout.prop(self, key, text=_t(context, label, zh), translate=False)

    def execute(self, context):
        if not self.show_options:
            return self._apply_span(context)
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_source', None), True)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            return self._apply_span(bpy.context)

    def _apply_span(self, context):
        span = _selection(context, self.action)
        if not span or (self.show_options and self._initial != _snapshot(context, span)):
            return {'CANCELLED'}
        points, start, stop = span
        original = [points[i].co.copy() for i in range(start, stop)]
        coords = [co.xyz for co in original]
        try:
            if self.action == 'SMOOTH':
                result = _positions(coords, False, self.smooth + 1)
            elif self.action == 'STRAIGHTEN':
                result = _straight(coords, self.straightness, self.preserve)
            elif self.action == 'CURL':
                result = _curl(coords, self.curl, self.frequency)
            else:
                result = _turn(coords, self)
        except (ValueError, ArithmeticError):
            return {'CANCELLED'}
        if not result or not all(isfinite(x) for co in result for x in co):
            return {'CANCELLED'}
        changed = [i for i, co in enumerate(result) if tuple(co) != original[i][:3]]
        if not changed:
            return {'CANCELLED'}
        # Some hosts include the weight in co. Never interpolate it or use it for length.
        try:
            for i in changed:
                points[start + i].co = (*result[i], *original[i][3:])
        except (ValueError, RuntimeError, TypeError, OverflowError):
            for j in changed:
                if j >= i:
                    break
                points[start + j].co = original[j]
            raise
        return {'FINISHED'}


COMMAND_POLLS = {
    'curve.' + key + suffix: lambda context, action=action: _selection(context, action) is not None
    for key, action in (('smooth_span', 'SMOOTH'), ('straighten', 'STRAIGHTEN'),
                        ('bend', 'BEND'), ('curl', 'CURL'), ('scale_curvature', 'CURVATURE'))
    for suffix in ('', '.options')
}
classes = (CURVE_OT_axismeld_curve_span,)
