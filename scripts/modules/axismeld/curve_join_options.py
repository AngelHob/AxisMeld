# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Join copies of two complete splines or set sampling on a newly generated curve."""

from functools import partial
from math import isfinite

import bpy
from bpy.props import EnumProperty, FloatProperty, FloatVectorProperty, IntProperty
from mathutils import Vector

from . import curve_fillet, menubar_runtime
from .custom_axis import text


_CURVE = 'curve.attach_segments'
_PATCH = 'surface.attach_segments'
_FILLET = 'curve.fillet_segments'
_FIT = 'curve.fit_bspline'
_TITLES = {
    _CURVE: ('Connect Endpoint Copies', '连接端点副本'),
    _PATCH: ('Connect Boundary Copies', '连接曲面边界副本'),
    _FILLET: ('Fillet Two Touching Segments', '相接线段圆角'),
    _FIT: ('Fit B-spline', '拟合 B 样条'),
}


def _style(row, patch):
    return (row.type, row.material_index, row.use_smooth, row.resolution_u,
            row.order_u if row.type == 'NURBS' else None, row.use_endpoint_u,
            (row.order_v, row.use_endpoint_v, row.resolution_v) if patch else None)


def _join_rows(context, patch):
    obj = context.edit_object
    kind = 'SURFACE' if patch else 'CURVE'
    if (context.mode != 'EDIT_' + kind or not obj or obj.type != kind or obj != context.active_object or
            tuple(context.objects_in_mode) != (obj,) or obj.modifiers or obj.data.shape_keys or
            obj.data.users != 1 or obj.data.dimensions != '3D' or
            any(not x.is_editable or x.library or x.override_library or x.animation_data for x in (obj, obj.data)) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return None
    rows = obj.data.splines
    if len(rows) != 2:
        return None
    a, b = rows
    if _style(a, patch) != _style(b, patch) or a.point_count_v != b.point_count_v:
        return None
    total, v = a.point_count_u + b.point_count_u, a.point_count_v
    if ((not patch and v != 1) or (patch and not 3 <= v <= 127) or total * v > 16384 or
            total * v * max(1, a.resolution_u) * (max(1, a.resolution_v) if patch else 1) > 1_000_000):
        return None
    edges = []
    for row in rows:
        u = row.point_count_u
        if (row.hide or u < 2 or row.use_cyclic_u or len(row.points) != u * v or
                row.type not in {'POLY', 'NURBS'} or
                (row.type == 'NURBS' and (row.use_bezier_u or not 2 <= row.order_u <= u)) or
                (patch and (row.type != 'NURBS' or row.use_cyclic_v or row.use_bezier_v or
                            not 2 <= row.order_v <= v))):
            return None
        points = row.points
        column = 0 if points[0].select else u - 1
        if any(p.hide or p.select != (i % u == column) for i, p in enumerate(points)):
            return None
        edges.append([Vector(points[i].co[:3]) for i in range(column, u * v, u)])
    left, right = edges
    direct = [(p - q).length for p, q in zip(left, right)]
    if patch:
        reverse = [(p - q).length for p, q in zip(left, reversed(right))]
        first, second = sum(direct), sum(reverse)
        if abs(first - second) <= 1e-5 * max(first, second):
            return None
        if second < first:
            direct = reverse
    return rows if all(isfinite(d) and d > 0 for d in direct) else None


def _points(row):
    return tuple((*p.co[:3], p.weight, p.radius, p.tilt, p.weight_softbody) for p in row.points)


def _capture(context, action):
    if getattr(context.space_data, 'type', '') != 'VIEW_3D' or not context.region_data:
        return None
    if action == _FILLET:
        corner = curve_fillet._corner(context)
        return curve_fillet._inputs(context, corner) if corner else None
    if action == _FIT:
        from .modeling_shapes_ops import _fit_target
        if not bpy.ops.curve.axismeld_fit_bspline.poll():
            return None
        obj = context.active_object
        data = obj.data
        if (obj.parent or obj.animation_data or obj.constraints or obj.modifiers or data.shape_keys or
                data.use_path or data.animation_data or obj.library or obj.override_library or
                data.library or data.override_library or data.bevel_object or data.taper_object or
                data.extrude or data.offset or data.bevel_depth or len(data.splines) != 1):
            return None
        row = data.splines[0]
        if (row.hide or (row.type == 'NURBS' and (row.order_u != 2 or row.use_bezier_u or
                not 3 <= len(row.points) <= 512 or any(p.weight != row.points[0].weight for p in row.points)))):
            return None
        return _fit_target(context)
    patch = action == _PATCH
    rows = _join_rows(context, patch)
    if rows is None:
        return None
    values = tuple(_points(r) for r in rows)
    for row, points in zip(rows, values):
        if any(not all(map(isfinite, p)) or (row.type == 'NURBS' and p[3] <= 0) for p in points):
            return None
    obj = context.edit_object
    return (obj.session_uid, obj.data.session_uid, tuple(map(tuple, obj.matrix_world)), _style(rows[0], patch),
            tuple((r.as_pointer(), r.point_count_u, r.point_count_v) for r in rows), values,
            tuple(tuple(p.select for p in r.points) for r in rows))


def _select(row, flags):
    for point, flag in zip(row.points, flags):
        point.select = flag


def _join(op, context):
    data = context.edit_object.data
    rows = data.splines
    originals, coords, flags = op._snapshot[-3:]
    active = rows.active
    copies = set()
    delta = Vector(op.offset)
    if not all(map(isfinite, delta)):
        return {'CANCELLED'}

    def intact():
        return (len(rows) >= 2 and all(rows[i].as_pointer() == ptr and _points(rows[i]) == coords[i]
                                      for i, (ptr, _, _) in enumerate(originals)))

    try:
        for row in rows:
            _select(row, [True] * len(row.points))
        status = bpy.ops.curve.duplicate('EXEC_DEFAULT', False)
        if 'FINISHED' not in status or len(rows) != 4 or not intact():
            raise RuntimeError
        copies = {rows[i].as_pointer() for i in (2, 3)}
        for i in range(2):
            if _points(rows[i + 2]) != coords[i] or any(p.select for p in rows[i].points):
                raise RuntimeError
            _select(rows[i + 2], flags[i])
        if 'FINISHED' not in bpy.ops.curve.make_segment('EXEC_DEFAULT', False):
            raise RuntimeError
        if len(rows) != 3 or rows[2].as_pointer() not in copies or not intact():
            raise RuntimeError
        result = rows[2]
        if (result.point_count_u != sum(s[1] for s in originals) or
                result.point_count_v != originals[0][2]):
            raise RuntimeError
        if any(delta):
            moved = [Vector(p.co[:3]) + delta for p in result.points]
            if not all(isfinite(x) for point in moved for x in point):
                raise ValueError
            for p, point in zip(result.points, moved):
                p.co[:3] = point
        _select(result, [True] * len(result.points))
        rows.active = result
        data.update_tag()
        return {'FINISHED'}
    except (RuntimeError, ValueError, TypeError, OverflowError, ReferenceError):
        # Only the appended copies can be removed. Use the editor's key/index bookkeeping.
        try:
            if intact() and all(rows[i].as_pointer() in copies for i in range(2, len(rows))):
                if len(rows) > 2:
                    for i, row in enumerate(rows):
                        _select(row, [i >= 2] * len(row.points))
                    if any(p.select != (i >= 2) for i, row in enumerate(rows) for p in row.points):
                        raise RuntimeError
                    bpy.ops.curve.delete('EXEC_DEFAULT', False, type='VERT')
                if len(rows) == 2 and intact():
                    for row, selected in zip(rows, flags):
                        _select(row, selected)
                    rows.active = active
                    data.update_tag()
                    op.report({'WARNING'}, text(context, 'Cannot join these boundaries.', '无法连接这些边界。'))
                    return {'CANCELLED'}
        except (RuntimeError, TypeError, ValueError, ReferenceError):
            pass
        op.report({'WARNING'}, text(context, 'Incomplete join. Use Undo to restore.', '连接未完成，请撤销恢复。'))
        return {'FINISHED'}


def _generate(op, context):
    # An inner operator may report FINISHED on partial cleanup. Never write to an existing ID.
    known = {data.session_uid for data in bpy.data.curves}
    if op.action == _FIT:
        status = bpy.ops.curve.axismeld_fit_bspline('EXEC_DEFAULT', False, tolerance=op.tolerance)
        expected = 'NURBS'
    else:
        status = bpy.ops.curve.axismeld_curve_fillet_segments('EXEC_DEFAULT', False, radius=op.radius)
        expected = 'BEZIER'
    if 'FINISHED' not in status:
        return status
    obj = context.view_layer.objects.active
    if (not obj or obj.type != 'CURVE' or obj.data.session_uid in known or obj.data.users != 1 or
            obj.modifiers or len(obj.data.splines) != 1 or obj.data.splines[0].type != expected):
        op.report({'WARNING'}, text(context, 'Unexpected curve output. Use Undo.', '曲线输出异常，请撤销。'))
        return {'FINISHED'}
    obj.data.resolution_u = op.resolution
    obj.data.splines[0].resolution_u = op.resolution
    return {'FINISHED'}


class CURVE_OT_axismeld_curve_join_options(bpy.types.Operator):
    bl_idname = 'curve.axismeld_curve_join_options'
    bl_label = 'Curve Join and Output Options'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((k, label, '') for k, (label, _) in _TITLES.items()),
                         options={'SKIP_SAVE', 'HIDDEN'})
    offset: FloatVectorProperty(size=3, subtype='TRANSLATION', default=(1, 0, 0), options={'SKIP_SAVE'})
    resolution: IntProperty(min=1, max=64, default=12, options={'SKIP_SAVE'})
    radius: FloatProperty(min=1e-6, default=0.1, subtype='DISTANCE', precision=6, options={'SKIP_SAVE'})
    tolerance: FloatProperty(min=1e-6, max=1e6, default=0.01, subtype='DISTANCE', precision=6, options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        self._snapshot = _capture(context, self.action)
        if not self._source or not self._snapshot:
            return {'CANCELLED'}
        if self.action == _FILLET:
            if not self.properties.is_property_set('radius'):
                self.radius = min(0.1, min(v.length for v in curve_fillet._corner(context)[2]) * 0.1)
            if not self.properties.is_property_set('resolution'):
                self.resolution = 32
        return context.window_manager.invoke_props_dialog(
            self, width=420, title=text(context, *_TITLES[self.action]), translate=False)

    def draw(self, context):
        ui = self.layout
        if self.action in {_CURVE, _PATCH}:
            ui.prop(self, 'offset', text=text(context, 'Local Offset', '局部偏移'), translate=False)
            ui.label(text=text(context, 'Keep both sources. Zero offset overlaps the originals.',
                               '保留两个原件，零偏移会与原件重叠。'), icon='INFO', translate=False)
            ui.label(text=text(context, 'Connect copies in this object. Shape may change.',
                               '在当前物体内连接副本，形状可能改变。'), translate=False)
            return
        if self.action == _FIT:
            ui.prop(self, 'tolerance', text=text(context, 'Local Fit Tolerance', '局部拟合容差'), translate=False)
        else:
            ui.prop(self, 'radius', text=text(context, 'Radius', '半径'), translate=False)
        ui.prop(self, 'resolution', text=text(context, 'Result Resolution U', '结果 U 采样'), translate=False)
        ui.label(text=text(context, 'Keep sources. Render inherits sampling when set to zero.',
                           '保留原件。渲染采样为零时沿用此值。'), icon='INFO', translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            if not self._snapshot or self._snapshot != _capture(ctx, self.action):
                self.report({'WARNING'}, text(ctx, 'Inputs changed. Reopen the options.', '输入已改变，请重新打开选项。'))
                return {'CANCELLED'}
            if self.action in {_CURVE, _PATCH}:
                return _join(self, ctx)
            if not isfinite(self.radius) or not isfinite(self.tolerance):
                return {'CANCELLED'}
            return _generate(self, ctx)


def _allowed(action, context):
    if action in {_CURVE, _PATCH}:
        return getattr(context.space_data, 'type', '') == 'VIEW_3D' and _join_rows(context, action == _PATCH) is not None
    return _capture(context, action) is not None


COMMAND_POLLS = {action + '.options': partial(_allowed, action) for action in _TITLES}
classes = (CURVE_OT_axismeld_curve_join_options,)
