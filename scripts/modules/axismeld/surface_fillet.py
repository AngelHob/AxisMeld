# SPDX-License-Identifier: GPL-2.0-or-later
"""Constant-radius NURBS fillet along a common straight boundary interval."""

from math import isfinite, sqrt

import bpy
from bpy.props import BoolProperty, FloatProperty
from mathutils import Vector

from . import surface_loft, surface_seams


def _can(context):
    return bool(surface_seams._targets(context, 'EDGE'))


COMMAND_POLLS = {'surface.circular_fillet': _can, 'surface.circular_fillet.options': _can}


def _rectangle(obj):
    s = obj.data.splines[0]
    points = [obj.matrix_world @ Vector(p.co[:3]) for p in s.points]
    n = s.point_count_u
    origin = points[0]
    x, y = points[n - 1] - origin, points[-n] - origin
    w, h = x.length, y.length
    eps = min(w, h) * 2e-6
    if (not all(isfinite(c) for p in points for c in p) or
            not 1e-8 < min(w, h) <= max(w, h) < 1e12 or
            abs(x.normalized().dot(y.normalized())) > 2e-6):
        return None
    a, b = x.normalized(), y.normalized()
    # Strictly increasing, separable control coordinates exclude folds and skew.
    u = [(p - origin).dot(a) for p in points[:n]]
    v = [(p - origin).dot(b) for p in points[::n]]
    if (any(t <= r + eps for axis in (u, v) for r, t in zip(axis, axis[1:])) or
            any(((p - origin) - a * u[i % n] - b * v[i // n]).length > eps
                for i, p in enumerate(points))):
        return None
    return ((origin, a, w, b, h), (points[-n], a, w, -b, h),
            (origin, b, h, a, w), (points[n - 1], b, h, -a, w))


def _read(context):
    sources, stamp = surface_seams._read(context, 'EDGE')
    first, second = map(_rectangle, sources)
    if not first or not second:
        raise surface_seams._Issue('Use two rectangular NURBS control grids',
                                   '请选择两张控制网为矩形的 NURBS 曲面')
    matches = []
    for p, axis, length, a, width in first:
        for q, other, span, b, depth in second:
            eps = min(length, span, width, depth) * 2e-6
            delta = q - p
            if (axis.cross(other).length > 2e-6 or delta.cross(axis).length > eps or
                    (delta + other * span).cross(axis).length > eps):
                continue
            lo, hi = sorted((delta.dot(axis), (delta + other * span).dot(axis)))
            start, end = max(0.0, lo), min(length, hi)
            if end - start > 8 * eps:
                matches.append((p + axis * start, p + axis * end, a, b, min(width, depth), eps))
    if len(matches) != 1:
        raise surface_seams._Issue('The two patches need one shared straight edge interval',
                                   '两张曲面需有且仅有一段公共直边')
    start, end, a, b, width, eps = matches[0]
    dot = a.dot(b)
    if not -0.9999 < dot < 0.9999 or (end - start).length <= 8 * eps:
        raise surface_seams._Issue('Degenerate interval or nearly parallel planes',
                                   '公共段退化或两平面接近平行')
    factor = sqrt((1 + dot) / (1 - dot))
    weight = Vector((sqrt((1 - dot) / 2), 0, 0)).x  # Same float precision as SplinePoint.
    return sources, stamp, (width / factor), ((start, end), a, b, factor, weight, eps)


class CURVE_OT_axismeld_surface_circular_fillet(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_circular_fillet'
    bl_label = 'Circular Fillet Between Rectangular Surfaces'
    bl_options = {'INTERNAL', 'UNDO'}

    radius: FloatProperty(name='Radius', subtype='DISTANCE', unit='LENGTH', default=0.1,
                          min=0.0, precision=5, options={'SKIP_SAVE'})
    flip: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _can(context)

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        from bl_ui.space_axismeld_layout import _t
        self._source = runtime.source_token(context)
        try:
            _, self._state, limit, _ = _read(context)
        except surface_seams._Issue as error:
            self.report({'WARNING'}, _t(context, *error.args))
            return {'CANCELLED'}
        if not self.properties.is_property_set('radius'):
            self.radius = limit / 4
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, 'Circular Fillet on a Shared Edge', '公共直边圆形圆角'),
            width=395, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.label(text=_t(context, 'New NURBS surface. Both originals stay untrimmed.',
                             '生成独立 NURBS 曲面，保留两张原面且不修剪。'), translate=False)
        layout.prop(self, 'radius', text=_t(context, 'World Radius', '世界空间半径'), translate=False)
        layout.prop(self, 'flip', text=_t(context, 'Reverse Surface Normal', '反转曲面法线'), translate=False)

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            return self._create(bpy.context)

    def _create(self, context):
        from bl_ui.space_axismeld_layout import _t
        try:
            sources, stamp, limit, geometry = _read(context)
            if stamp != self._state or any(
                    o.mode == 'EDIT' or (o.type == 'SURFACE' and o not in sources and
                                         o.select_get(view_layer=context.view_layer))
                    for o in context.view_layer.objects):
                raise surface_seams._Issue('Inputs changed or another surface is selected',
                                           '输入已变化或另有曲面被选中')
            ends, a, b, factor, weight, eps = geometry
            t = self.radius * factor
            if not 0 < self.radius < limit or t < 8 * eps:
                raise surface_seams._Issue('Choose a positive radius with both tangencies inside the patches',
                                           '请使用正半径，确保两个切点均在面内')
            rows = []
            for p in ends:
                x, y = p + a * t, p + b * t
                if (min((x - y).length, (x - p).length, (y - p).length) <= eps or
                        max(((x - p) - a * t).length, ((y - p) - b * t).length) > t * 1e-4):
                    raise surface_seams._Issue('Insufficient precision for this radius',
                                               '当前坐标精度不足，请调整半径或靠近原点')
                rows.append(((tuple(x), 1.0), (tuple(p), weight), (tuple(y), 1.0)))
        except surface_seams._Issue as error:
            self.report({'WARNING'}, _t(context, *error.args))
            return {'CANCELLED'}
        if self.flip:
            rows.reverse()
        return surface_loft.build_rows(self, context, (sources, (3, True), rows),
                                       'Circular Fillet', v_order=2)


classes = (CURVE_OT_axismeld_surface_circular_fillet,)
