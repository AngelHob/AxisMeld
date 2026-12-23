# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirm legacy curve point values before invoking the native operator."""

from math import isfinite

import bpy
from bpy.props import EnumProperty, FloatProperty

from .curve_edit_options import _target
from .custom_axis import text


def _points(row):
    return row.bezier_points if row.type == 'BEZIER' else row.points


def _selected(point, bezier):
    return point.select_control_point if bezier else point.select


def _eligible(context):
    edit = context.preferences.edit
    if not edit.use_global_undo or not edit.undo_steps or context.screen.is_animation_playing:
        return None
    row = _target(context, 'CURVE')
    if not row:
        return None
    bezier = row.type == 'BEZIER'
    for p in _points(row):
        if _selected(p, bezier):
            if p.hide:
                return None
        elif bezier and (p.select_left_handle or p.select_right_handle):
            return None
    return row


def _capture(context, action):
    from .menubar_runtime import source_token

    row = _eligible(context)
    token = source_token(context)
    if not row or not token:
        return None
    obj = context.edit_object
    bezier = row.type == 'BEZIER'
    records = tuple((p.hide, _selected(p, bezier), tuple(p.co[:3]), p.radius, p.weight_softbody,
                     (p.select_left_handle, p.select_right_handle) if bezier else p.weight)
                    for p in _points(row))
    return (action, token, context.workspace.session_uid, obj.session_uid, obj.data.session_uid,
            row.as_pointer(), row.type, records)


class CURVE_OT_axismeld_curve_value_options(bpy.types.Operator):
    bl_idname = 'curve.axismeld_curve_value_options'
    bl_label = 'Curve Point Value'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=(('RADIUS', 'Radius', ''), ('GOAL', 'Goal', '')),
                         options={'HIDDEN', 'SKIP_SAVE'})
    radius: FloatProperty(default=1.25, min=0.0, max=1.0e12, soft_max=10.0,
                          precision=4, options={'SKIP_SAVE'})
    weight: FloatProperty(default=0.75, min=0.0, max=1.0, subtype='FACTOR',
                          precision=4, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _eligible(context) is not None

    def invoke(self, context, event):
        self._source = _capture(context, self.action)
        if not self._source:
            return {'CANCELLED'}
        self._name = context.edit_object.name
        title = (text(context, 'Set Point Radius', '设置点半径') if self.action == 'RADIUS' else
                 text(context, 'Set Soft Body Goal Weight', '设置软体目标权重'))
        return context.window_manager.invoke_props_dialog(self, width=390, title=title, translate=False)

    def draw(self, context):
        count = sum(r[1] for r in self._source[-1])
        self.layout.label(text=self._name + text(context, '  /  Selected points: ', '  /  已选点数：') + str(count),
                          translate=False)
        if self.action == 'RADIUS':
            self.layout.prop(self, 'radius', text=text(context, 'Radius', '半径'), translate=False)
        else:
            self.layout.prop(self, 'weight', text=text(context, 'Goal Weight', '目标权重'), translate=False)
            self.layout.label(text=text(context, 'NURBS shape weights stay unchanged.', '保留 NURBS 有理权重。'),
                              translate=False)

    def execute(self, context):
        expected = getattr(self, '_source', None)
        self._source = None
        if not expected or expected != _capture(context, self.action):
            self.report({'WARNING'}, text(context, 'Reopen after changing the curve or selection.',
                                          '曲线或选择已改变，请重新打开。'))
            return {'CANCELLED'}
        radius = self.action == 'RADIUS'
        value = self.radius if radius else self.weight
        if not isfinite(value) or all(r[3 if radius else 4] == value for r in expected[-1] if r[1]):
            return {'CANCELLED'}
        if radius:
            return bpy.ops.curve.radius_set('EXEC_DEFAULT', False, radius=value)
        return bpy.ops.curve.spline_weight_set('EXEC_DEFAULT', False, weight=value)


classes = (CURVE_OT_axismeld_curve_value_options,)
