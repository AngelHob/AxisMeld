# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed native edits on one visible control polygon or surface grid."""

from math import isfinite

import bpy
from bpy.props import EnumProperty, IntProperty
from mathutils import Vector

from .custom_axis import text

_LIMIT = 16384
_TITLES = {
    'CURVE': ('Subdivide Control Points', '细分控制点'),
    'SURFACE': ('Subdivide Control Rows', '细分控制行列'),
    'SMOOTH': ('Smooth Control Points', '平滑控制点'),
    'SPIN': ('Spin Control Row', '旋转控制行成面'),
}


def _target(context, action):
    kind = 'SURFACE' if action in {'SURFACE', 'SPIN'} else 'CURVE'
    obj = context.edit_object
    if (context.mode != 'EDIT_' + kind or not obj or obj.type != kind or obj != context.active_object or
            getattr(context.space_data, 'type', '') != 'VIEW_3D' or not context.region_data or
            tuple(context.objects_in_mode) != (obj,) or obj.modifiers or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return None
    data = obj.data
    if (data.users != 1 or data.shape_keys or len(data.splines) != 1 or
            any(not item.is_editable or item.library or item.override_library or item.animation_data
                for item in (obj, data))):
        return None
    row = data.splines[0]
    u, v = row.point_count_u, row.point_count_v
    if row.hide or u < 2 or not 1 <= u * v <= _LIMIT or (kind == 'SURFACE' and row.type != 'NURBS'):
        return None
    if row.type == 'BEZIER':
        if not any(p.select_control_point for p in row.bezier_points):
            return None
    elif not any(p.select for p in row.points):
        return None
    if action == 'SURFACE':
        return row if v >= 2 else None
    if v != 1 or (action == 'SPIN' and (row.use_cyclic_u or not all(p.select for p in row.points))):
        return None
    return row


def _pairs(flags, cyclic=False):
    return sum(a and b for a, b in zip(flags, flags[1:])) + int(cyclic and flags[0] and flags[-1])


def _plan(row, action, selected):
    """Return added control rows/columns per cut, matching subdividenurb."""
    u, v = row.point_count_u, row.point_count_v
    if action == 'SMOOTH':
        return (0, 0) if u >= 3 and any(selected if row.use_cyclic_u else selected[1:-1]) else None
    if action == 'SPIN':
        return (0, 7) if all(selected) else None
    if action == 'CURVE':
        n = _pairs(selected, row.use_cyclic_u)
        return (n, 0) if n else None
    if all(selected):
        return u - 1, v - 1
    for horizontal in (True, False):
        lines = ([selected[i:i + u] for i in range(0, len(selected), u)] if horizontal else
                 [selected[i::u] for i in range(u)])
        if any(any(line) and not all(line) for line in lines):
            continue
        n = _pairs([all(line) for line in lines])
        if n:
            return (0, n) if horizontal else (n, 0)
    return None


def _capture(context, action):
    row = _target(context, action)
    if not row:
        return None
    bezier = row.type == 'BEZIER'
    points = row.bezier_points if bezier else row.points
    if len(points) != row.point_count_u * row.point_count_v:
        return None
    records = []
    for p in points:
        if p.hide:
            return None
        if bezier:
            if not p.select_control_point and (p.select_left_handle or p.select_right_handle):
                return None
            records.append((p.select_control_point, tuple(p.co), tuple(p.handle_left), tuple(p.handle_right),
                            p.handle_left_type, p.handle_right_type, p.select_left_handle, p.select_right_handle))
        else:
            records.append((p.select, tuple(p.co), p.weight))
    plan = _plan(row, action, [p[0] for p in records])
    if not plan:
        return None
    obj = context.edit_object
    spin = ()
    if action == 'SPIN':
        matrix = obj.matrix_world
        if abs(matrix.to_3x3().determinant()) < 1e-10:
            return None
        spin = (tuple(map(tuple, matrix)), tuple(context.region_data.view_rotation),
                tuple(context.scene.cursor.location))
    grid = (row.point_count_u, row.point_count_v, row.resolution_u, row.resolution_v)
    return (action, context.workspace.session_uid, context.space_data.as_pointer(), obj.session_uid,
            obj.data.session_uid, row.as_pointer(), row.type, row.use_cyclic_u, row.use_cyclic_v,
            row.order_u, row.order_v, row.use_endpoint_u, row.use_endpoint_v,
            row.use_bezier_u, row.use_bezier_v, records, spin, grid, plan)


def _size(snapshot, cuts):
    u, v, ru, rv = snapshot[-2]
    du, dv = snapshot[-1]
    u, v = u + du * cuts, v + dv * cuts
    if u * v > _LIMIT or u * v * max(1, ru) * (max(1, rv) if v > 1 else 1) > 1_000_000:
        return None
    return u, v


def _spin(context, center):
    obj = context.edit_object
    pivot = {'WORLD': Vector((0, 0, 0)), 'OBJECT': obj.matrix_world.translation,
             'CURSOR': context.scene.cursor.location}[center]
    axis = context.region_data.view_rotation @ Vector((0, 0, 1))
    if not all(map(isfinite, (*pivot, *axis))) or any(
            (obj.matrix_world @ Vector(p.co[:3]) - pivot).cross(axis).length <= 1e-7
            for p in obj.data.splines[0].points):
        return {'CANCELLED'}
    return bpy.ops.curve.spin('EXEC_DEFAULT', False, center=pivot, axis=axis)


class CURVE_OT_axismeld_curve_edit_options(bpy.types.Operator):
    bl_idname = 'curve.axismeld_curve_edit_options'
    bl_label = 'Control Point Options'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((key, label, '') for key, (label, _) in _TITLES.items()),
                         options={'HIDDEN', 'SKIP_SAVE'})
    number_cuts: IntProperty(default=1, min=1, max=32, options={'SKIP_SAVE'})
    passes: IntProperty(default=1, min=1, max=32, options={'SKIP_SAVE'})
    center: EnumProperty(items=(('WORLD', 'World Origin', ''), ('OBJECT', 'Object Origin', ''),
                                ('CURSOR', '3D Cursor', '')), options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        self._snapshot = _capture(context, self.action)
        if not self._source or not self._snapshot:
            hint = {
                'CURVE': ('Select adjacent control points.', '请选择相邻控制点。'),
                'SURFACE': ('Select adjacent complete rows or columns.', '请选择相邻的完整控制行或列。'),
                'SMOOTH': ('Select interior control points on an open curve or points on a loop.',
                           '请选择开放曲线的内部控制点或闭合曲线上的控制点。'),
                'SPIN': ('Select one entire open NURBS row.', '请完整选择一条开放的 NURBS 控制行。'),
            }
            self.report({'WARNING'}, text(context, *hint[self.action]))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=400, title=text(context, *_TITLES[self.action]), translate=False)

    def draw(self, context):
        layout = self.layout
        if self.action == 'SMOOTH':
            layout.prop(self, 'passes', text=text(context, 'Iterations', '平滑次数'), translate=False)
            layout.label(text=text(context, 'Open curve endpoints stay fixed. Handles may update.',
                                   '开放曲线端点保持不动，手柄可能随之调整。'), translate=False)
            return
        if self.action == 'SPIN':
            layout.label(text=text(context, 'Full turn about the view axis through',
                                   '绕穿过以下位置的视线轴旋转一周'), translate=False)
            row = layout.row(align=True)
            for key, en, zh in (('WORLD', 'World Origin', '世界原点'), ('OBJECT', 'Object Origin', '物体原点'),
                                ('CURSOR', '3D Cursor', '3D 游标')):
                row.prop_enum(self, 'center', key, text=text(context, en, zh), translate=False)
        else:
            layout.prop(self, 'number_cuts', text=text(context, 'Number of Cuts', '切割次数'), translate=False)
            layout.label(text=text(context, 'Control net subdivision may change the NURBS shape.',
                                   '细分控制网可能改变 NURBS 形状。'), translate=False, icon='INFO')
        size = _size(self._snapshot, 1 if self.action == 'SPIN' else self.number_cuts)
        if size:
            counts = ' × '.join(map(str, size)) if size[1] > 1 else str(size[0])
            layout.label(text=text(context, 'Control points  ', '控制点数  ') + counts, translate=False)
        else:
            layout.label(text=text(context, 'Too many control points or samples.',
                                   '控制点或采样点过多。'), icon='ERROR', translate=False)

    def execute(self, context):
        from . import menubar_runtime
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not owner:
            return {'CANCELLED'}
        with menubar_runtime._override(owner):
            ctx = bpy.context
            if self._snapshot != _capture(ctx, self.action):
                self.report({'WARNING'}, text(ctx, 'Source changed. Reopen the options.',
                                              '来源已改变，请重新打开选项。'))
                return {'CANCELLED'}
            if self.action == 'SMOOTH':
                for i in range(self.passes):
                    try:
                        if 'FINISHED' in bpy.ops.curve.smooth('EXEC_DEFAULT', False):
                            continue
                    except RuntimeError as error:
                        self.report({'WARNING'}, str(error))
                    if not i:
                        return {'CANCELLED'}
                    self.report({'WARNING'}, text(ctx, f'Completed {i} passes. Undo to restore.',
                                                  f'已执行 {i} 次平滑，可撤销恢复。'))
                    break
                return {'FINISHED'}
            if not _size(self._snapshot, 1 if self.action == 'SPIN' else self.number_cuts):
                self.report({'WARNING'}, text(ctx, 'Too many control points or samples.', '控制点或采样点过多。'))
                return {'CANCELLED'}
            if self.action == 'SPIN':
                result = _spin(ctx, self.center)
                if 'FINISHED' not in result:
                    self.report({'WARNING'}, text(ctx, 'Keep the profile away from the spin axis.',
                                                  '请让轮廓避开旋转轴。'))
                return result
            return bpy.ops.curve.subdivide('EXEC_DEFAULT', False, number_cuts=self.number_cuts)


COMMAND_POLLS = {
    'curve.subdivide.options': lambda c: _target(c, 'CURVE') is not None,
    'surface.subdivide.options': lambda c: _target(c, 'SURFACE') is not None,
    'curve.smooth.options': lambda c: _target(c, 'SMOOTH') is not None,
    'surface.revolve.options': lambda c: _target(c, 'SPIN') is not None,
}
classes = (CURVE_OT_axismeld_curve_edit_options,)
