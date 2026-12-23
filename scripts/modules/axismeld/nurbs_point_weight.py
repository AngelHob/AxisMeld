# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Edit rational weights of selected visible legacy NURBS controls."""

from math import isfinite

import bpy
from bpy.props import FloatProperty

from .curve_edit_options import _target
from .custom_axis import text


def _row(context):
    edit = context.preferences.edit
    if (context.mode not in {'EDIT_CURVE', 'EDIT_SURFACE'} or not edit.use_global_undo or
            not edit.undo_steps or context.screen.is_animation_playing):
        return None
    row = _target(context, context.mode[5:])
    if (not row or row.type != 'NURBS' or len(row.points) != row.point_count_u * row.point_count_v or
            not 2 <= row.order_u <= row.point_count_u or
            (row.point_count_v > 1 and not 2 <= row.order_v <= row.point_count_v)):
        return None
    return row if any(p.select and not p.hide for p in row.points) else None


def _snapshot(context, row):
    from .menubar_runtime import source_token

    token = source_token(context)
    if not token or not row:
        return None
    obj = context.edit_object
    points = tuple((p.select, p.hide, p.weight, tuple(p.co[:3])) for p in row.points)
    if any(not isfinite(w) or w <= 0 or not all(map(isfinite, xyz)) for _, _, w, xyz in points):
        return None
    return (token, obj.session_uid, obj.data.session_uid, row.as_pointer(),
            row.point_count_u, row.point_count_v, row.order_u, row.order_v, points)


class CURVE_OT_axismeld_nurbs_point_weight(bpy.types.Operator):
    bl_idname = 'curve.axismeld_nurbs_point_weight'
    bl_label = 'Set NURBS Control Point Weight'
    bl_options = {'INTERNAL', 'UNDO'}

    weight: FloatProperty(name='Weight', min=0.001, max=1000.0, default=1.0,
                          precision=4, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _row(context) is not None

    def invoke(self, context, event):
        self._source = _snapshot(context, _row(context))
        if not self._source:
            self.report({'WARNING'}, text(context, 'Use finite points and positive NURBS weights.',
                                          '控制点坐标须有限，NURBS 权重须为有限正数。'))
            return {'CANCELLED'}
        self._name = context.edit_object.name
        return context.window_manager.invoke_props_dialog(
            self, width=400, title=text(context, 'Set NURBS Control Point Weight', '设置 NURBS 控制点权重'),
            translate=False)

    def draw(self, context):
        count = sum(selected and not hidden for selected, hidden, _, _ in self._source[-1])
        self.layout.label(text=self._name + text(context, '  /  Visible selected points: ',
                                                '  /  已选可见点数：') + str(count), translate=False)
        self.layout.prop(self, 'weight', text=text(context, 'NURBS Weight', 'NURBS 权重'), translate=False)
        self.layout.label(text=text(context, 'Changes shape. Soft body goal weights stay unchanged.',
                                    '会改变形状，保留软体目标权重。'), icon='INFO', translate=False)

    def execute(self, context):
        source = getattr(self, '_source', None)
        self._source = None
        row = _row(context)
        if not source or not isfinite(self.weight) or self.weight <= 0 or source != _snapshot(context, row):
            self.report({'WARNING'}, text(context, 'Reopen after changing the source or selection.',
                                          '来源或选择已改变，请重新打开。'))
            return {'CANCELLED'}
        changes = [(i, w) for i, (selected, hidden, w, _) in enumerate(source[-1])
                   if selected and not hidden and w != self.weight]
        if not changes:
            return {'CANCELLED'}
        try:
            for i, _ in changes:
                row.points[i].weight = self.weight
                if row.points[i].weight != self.weight:
                    raise ValueError(text(context, 'Weight was not applied.', '未能设置权重。'))
        except (RuntimeError, ValueError, TypeError, AttributeError, ReferenceError) as error:
            try:
                for i, original in changes:
                    row.points[i].weight = original
            except (RuntimeError, ValueError, TypeError, AttributeError, ReferenceError):
                self.report({'ERROR'}, text(context, 'Restore failed. Undo this operation.',
                                            '恢复失败，请立即撤销本次操作。'))
                return {'FINISHED'}
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (CURVE_OT_axismeld_nurbs_point_weight,)
