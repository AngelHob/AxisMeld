# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed, single native edits of one open control polygon or patch."""

from math import isfinite

import bpy
from bpy.props import EnumProperty, FloatProperty
from mathutils import Vector

from . import curve_edit_options, menubar_runtime
from .custom_axis import text

_TITLES = {
    'EXTEND': ('Extend End Control Edge', '延伸端部控制边'),
    'CURVE': ('Detach Curve Segment', '拆分曲线端段'),
    'SURFACE': ('Detach Surface Strip', '拆分曲面端带'),
}


def _end_band(flags, order):
    count = sum(flags)
    if count < order or len(flags) - count + 1 < order:
        return False
    return all(flags[:count]) or all(flags[-count:])


def _plan(row, action, selected):
    u, v = row.point_count_u, row.point_count_v
    order = row.order_u if row.type == 'NURBS' else 2
    if action == 'EXTEND':
        if (row.type not in {'POLY', 'NURBS'} or sum(selected) != 1 or
                u < order or u >= curve_edit_options._LIMIT or (u + 1) * row.resolution_u > 1_000_000):
            return False
        return selected[0] or selected[-1]
    if action == 'CURVE':
        return _end_band(selected, order)
    # adduplicateflagNurb counts selected points per column in a char.
    if max(u, v) > 127 or u < order or v < row.order_v:
        return False
    rows = [all(selected[i:i + u]) for i in range(0, len(selected), u)]
    cols = [all(selected[i::u]) for i in range(u)]
    return ((sum(rows) * u == sum(selected) and _end_band(rows, row.order_v)) or
            (sum(cols) * v == sum(selected) and _end_band(cols, order)))


def _target(context, action):
    row = curve_edit_options._target(context, 'SURFACE' if action == 'SURFACE' else 'CURVE')
    if (not row or row.use_cyclic_u or (action == 'SURFACE' and row.use_cyclic_v) or
            (row.type == 'NURBS' and (row.use_bezier_u or (action == 'SURFACE' and row.use_bezier_v)))):
        return None
    obj = context.edit_object
    if obj.parent or obj.constraints:
        return None
    matrix = obj.matrix_world
    if not all(isfinite(x) for axis in matrix for x in axis) or abs(matrix.determinant()) < 1e-10:
        return None
    bezier = row.type == 'BEZIER'
    points = row.bezier_points if bezier else row.points
    if len(points) != row.point_count_u * row.point_count_v:
        return None
    selected = []
    for p in points:
        if p.hide or (bezier and not p.select_control_point and (p.select_left_handle or p.select_right_handle)):
            return None
        selected.append(p.select_control_point if bezier else p.select)
    return row if _plan(row, action, selected) else None


def _capture(context, action):
    row = _target(context, action)
    if not row:
        return None
    obj = context.edit_object
    bezier = row.type == 'BEZIER'
    points = row.bezier_points if bezier else row.points
    records = []
    for p in points:
        if bezier:
            controls = (*p.co, *p.handle_left, *p.handle_right)
            info = (p.select_left_handle, p.select_right_handle, p.handle_left_type, p.handle_right_type)
        else:
            controls = (*p.co, p.weight)
            info = ()
        if not all(map(isfinite, (*controls, p.tilt, p.radius, p.weight_softbody))):
            return None
        records.append((p.select_control_point if bezier else p.select, controls, info,
                        p.tilt, p.radius, p.weight_softbody))
    return (action, context.workspace.session_uid, context.space_data.as_pointer(), obj.session_uid,
            obj.data.session_uid, obj.data.dimensions, tuple(map(tuple, obj.matrix_world)), row.as_pointer(),
            row.type, row.point_count_u, row.point_count_v, row.order_u, row.order_v,
            row.use_endpoint_u, row.use_endpoint_v, row.resolution_u, row.resolution_v,
            row.material_index, records)


def _destination(obj, distance):
    points = obj.data.splines[0].points
    end, neighbor = (0, 1) if points[0].select else (-1, -2)
    matrix = obj.matrix_world
    point = Vector(points[end].co[:3])
    edge = matrix.to_3x3() @ (point - Vector(points[neighbor].co[:3]))
    if edge.length < 1e-8 or not isfinite(distance) or distance <= 0:
        return None
    delta = edge.normalized() * distance
    location = matrix @ point + delta
    prop = bpy.ops.curve.vertex_add.get_rna_type().properties['location']
    if not all(isfinite(x) and prop.hard_min <= x <= prop.hard_max for x in location):
        return None
    try:
        local = matrix.inverted() @ location - point
    except ValueError:
        return None
    if obj.data.dimensions == '2D':
        local.z = 0
    # Reject a rounded-away displacement before invoking the native extrusion.
    error = (matrix.to_3x3() @ local - delta).length
    return location if error <= distance * .001 else None


def _can_separate(context):
    return (context.preferences.edit.use_global_undo and not context.space_data.local_view and
            not context.space_data.use_local_collections and bpy.ops.curve.separate.poll() and
            all(c.is_editable and not c.library and not c.override_library
                for c in context.edit_object.users_collection))


class CURVE_OT_axismeld_curve_endpoint_options(bpy.types.Operator):
    bl_idname = 'curve.axismeld_curve_endpoint_options'
    bl_label = 'Curve and Surface Endpoint Options'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((key, title, '') for key, (title, _) in _TITLES.items()),
                         options={'HIDDEN', 'SKIP_SAVE'})
    distance: FloatProperty(default=1, min=.000001, subtype='DISTANCE', unit='LENGTH', options={'SKIP_SAVE'})
    output: EnumProperty(items=(('SPLIT', 'Same Object', ''), ('SEPARATE', 'New Object', '')),
                         options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        self._snapshot = _capture(context, self.action)
        if not self._source or not self._snapshot:
            return {'CANCELLED'}
        self._separate = self.action != 'EXTEND' and _can_separate(context)
        return context.window_manager.invoke_props_dialog(self, width=390,
                                                         title=text(context, *_TITLES[self.action]))

    def draw(self, context):
        layout = self.layout
        if self.action == 'EXTEND':
            layout.prop(self, 'distance', text=text(context, 'World Distance', '世界空间距离'), translate=False)
            layout.label(text=text(context, 'Continue the last control edge in a straight line.',
                                   '沿端部控制边的直线方向延伸。'), translate=False)
            layout.label(text=text(context, 'NURBS length and tangency are not preserved.',
                                   'NURBS 不保证曲线延长量或切线连续。'), icon='INFO', translate=False)
        else:
            row = layout.row(align=True)
            row.prop_enum(self, 'output', 'SPLIT', text=text(context, 'Same Object', '同一物体'), translate=False)
            sub = row.row(align=True)
            sub.enabled = self._separate
            sub.prop_enum(self, 'output', 'SEPARATE', text=text(context, 'New Object', '新物体'), translate=False)
            layout.label(text=text(context, 'Both sides retain the boundary. Shape may change.',
                                   '两侧各保留分界控制点，形状可能改变。'), icon='INFO', translate=False)
            if not self._separate:
                layout.label(text=text(context, 'Requires global undo, editable collections and a non-local view.',
                                       '新物体需要全局撤销、可编辑集合和非局部视图。'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            if self._snapshot != _capture(ctx, self.action):
                self.report({'WARNING'}, text(ctx, 'Source changed. Reopen the options.', '来源已改变，请重新打开选项。'))
                return {'CANCELLED'}
            if self.action == 'EXTEND':
                location = _destination(ctx.edit_object, self.distance)
                if location is None or not bpy.ops.curve.vertex_add.poll():
                    self.report({'WARNING'}, text(ctx, 'Invalid end edge or distance.', '端部控制边或距离无效。'))
                    return {'CANCELLED'}
                return bpy.ops.curve.vertex_add('EXEC_DEFAULT', False, location=location)
            if self.output == 'SEPARATE':
                if not self._separate or not _can_separate(ctx):
                    return {'CANCELLED'}
                return bpy.ops.curve.separate('EXEC_DEFAULT', False)
            return bpy.ops.curve.split('EXEC_DEFAULT', False)


COMMAND_POLLS = {
    'curve.extrude.options': lambda c: _target(c, 'EXTEND') is not None,
    'curve.detach.options': lambda c: _target(c, 'CURVE') is not None,
    'surface.detach.options': lambda c: _target(c, 'SURFACE') is not None,
}
classes = (CURVE_OT_axismeld_curve_endpoint_options,)
