# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Current Grease Pencil centerline to an editable open NURBS tube."""

from functools import partial
from math import isfinite, sqrt

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty
from mathutils import Matrix, Vector

from . import menubar_runtime, surface_loft
from .cleanup_selection import _text
from .curve_smoothing import _initial, _transport
from .stroke_convert import _allowed, _read, _ERRORS
from .stroke_convert_entries import NURBS


# Blender's primitive NURBS circle (editcurve_add.cc). Match native float weights.
_CIRCLE = ((0, -1), (-1, -1), (-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1))
_DIAGONAL = Vector((sqrt(0.5), 0, 0)).x


def _rows(coords, radius):
    points = tuple(map(Vector, coords))
    tolerance = max(1e-7, max(abs(x) for p in coords for x in p) * 1e-6)
    if not isfinite(radius) or radius <= tolerance or (points[-1] - points[0]).length <= tolerance:
        raise ValueError
    spans = [b - a for a, b in zip(points, points[1:])]
    if any(not isfinite(d.length) or d.length <= tolerance for d in spans):
        raise ValueError
    directions = [d.normalized() for d in spans]
    rows = [[] for _ in _CIRCLE]
    normal = _initial(directions[0])
    previous_reach = 0.0
    for i, point in enumerate(points):
        incoming = directions[max(0, i - 1)]
        outgoing = directions[i] if i < len(spans) else incoming
        bisector = incoming + outgoing
        denominator = incoming.dot(bisector)
        if denominator < 0.01:
            raise ValueError
        # Both end cuts must fit inside the length of the same cylinder.
        reach = radius * incoming.cross(outgoing).length / denominator
        if i and previous_reach + reach + tolerance >= spans[i - 1].length:
            raise ValueError
        previous_reach = reach
        side = incoming.cross(normal).normalized()
        for j, (x, y) in enumerate(_CIRCLE):
            offset = (normal * x + side * y) * radius
            # Project parallel to the incoming cylinder axis onto the common miter plane.
            co = point + (offset - incoming * (offset.dot(bisector) / denominator))
            if not all(map(isfinite, co)):
                raise ValueError
            rows[j].append((tuple(co), _DIAGONAL if j % 2 else 1.0))
        normal = _transport(incoming, outgoing, normal)
    return rows


def _build(op, ctx, stamp):
    origin, _, ((_, _, _, coords),) = stamp[-3:]
    location = Vector(origin)
    location.x += op.offset_x
    if not all(map(isfinite, location)):
        raise ValueError
    rows = _rows(coords, op.radius)
    source, layer = ctx.active_object, ctx.view_layer
    existing = set()
    for obj in layer.objects:
        if obj.type == 'SURFACE':
            if obj.select_get(view_layer=layer):
                raise ValueError(_text(ctx, 'Deselect other surfaces first.', '请先取消选择其它曲面。'))
            existing.add(obj.session_uid)
    status = surface_loft.build_rows(
        op, ctx, ((source,), (2, True), rows), 'Stroke Tube', v_order=3,
        preview_matrix=Matrix.Translation(location))
    # build_rows returns FINISHED for incomplete cleanup too, preserving the undo step.
    result = layer.objects.active
    if (status != {'FINISHED'} or not result or result.type != 'SURFACE' or
            result.mode != 'OBJECT' or result.session_uid in existing):
        return status
    data = result.data
    try:
        spline, = data.splines
        spline.use_cyclic_v = True
        spline.use_bezier_v = True
        spline.use_smooth = True
        data.resolution_u = spline.resolution_u = 1
        data.resolution_v = spline.resolution_v = op.resolution
        layer.update()
        if (not spline.use_cyclic_v or not spline.use_bezier_v or not spline.use_endpoint_v or
                spline.order_v != 3 or result.matrix_world.translation != location or
                tuple(result.users_scene) != (ctx.scene,) or tuple(ctx.selected_objects) != (result,)):
            raise ValueError
    except Exception:
        try:
            bpy.data.objects.remove(result, do_unlink=True)
            if not data.users:
                bpy.data.curves.remove(data)
            source.select_set(True, view_layer=layer)
            layer.objects.active = source
        except Exception:
            op.report({'WARNING'}, _text(ctx, 'Incomplete cleanup. Undo this operation.',
                                         '未能完整清理，请撤销本次操作。'))
            return {'FINISHED'}
        raise ValueError
    return {'FINISHED'}


class AXISMELD_OT_stroke_nurbs(bpy.types.Operator):
    bl_idname = 'axismeld.stroke_nurbs'
    bl_label = 'Grease Pencil Stroke to NURBS Tube'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    radius: FloatProperty(default=0.01, min=1e-6, max=1000, precision=6,
                          subtype='DISTANCE', unit='LENGTH', options={'SKIP_SAVE'})
    offset_x: FloatProperty(default=0, subtype='DISTANCE', unit='LENGTH', options={'SKIP_SAVE'})
    resolution: IntProperty(default=4, min=1, max=12, options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._stamp = _read(context, 'SURFACE')
        except _ERRORS:
            return self._invalid(context)
        return context.window_manager.invoke_props_dialog(
            self, width=430, translate=False,
            title=_text(context, self.bl_label, '蜡笔笔画转 NURBS 管面'))

    def draw(self, context):
        ui = self.layout
        ui.label(text=_text(context, 'Active layer · current frame · one open polyline',
                            '活动层 · 当前帧 · 一条开放折线'), translate=False)
        ui.prop(self, 'radius', text=_text(context, 'World Radius', '世界半径'), translate=False)
        ui.prop(self, 'resolution', text=_text(context, 'Circle Resolution', '圆周分辨率'), translate=False)
        ui.prop(self, 'offset_x', text=_text(context, 'World X Offset', '世界 X 偏移'), translate=False)
        ui.label(text=_text(context, 'Open ends. No brush or animation. Keep source.',
                            '两端开放，不复制笔刷或动画，保留原件。'), translate=False)
        ui.label(text=_text(context, 'Copy excluded from renders. Zero offset may overlap.',
                            '副本不参与渲染，零偏移可能重叠。'), translate=False)

    def _invalid(self, ctx):
        self.report({'WARNING'}, _text(ctx, 'Use one visible open solid polyline (2–2048 points) on the active layer.',
                                      '活动层需要一条可见的开放实线折线（2 至 2048 点）。'))
        return {'CANCELLED'}

    def _convert(self, ctx, previous=None):
        try:
            current = _read(ctx, 'SURFACE')
        except _ERRORS:
            return self._invalid(ctx)
        if previous is not None and current != previous:
            self.report({'WARNING'}, _text(ctx, 'Inputs changed. Reopen the options.', '输入已改变，请重新打开选项。'))
            return {'CANCELLED'}
        try:
            return _build(self, ctx, current)
        except _ERRORS as error:
            self.report({'WARNING'}, str(error) or _text(
                ctx, 'Cannot build tube. Check segment lengths, sharp bends and radius.',
                '无法构造管面，请检查段长、折返和半径。'))
            return {'CANCELLED'}

    def execute(self, context):
        if not self.show_options:
            return self._convert(context)
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            return self._convert(bpy.context, self._stamp)


COMMAND_POLLS = {NURBS + suffix: partial(_allowed, target='SURFACE') for suffix in ('', '.options')}
classes = (AXISMELD_OT_stroke_nurbs,)
