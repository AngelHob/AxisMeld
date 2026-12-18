# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed-end smoothing and length-preserving straightening of a control polygon."""
from math import isfinite

import bpy
from bpy.props import EnumProperty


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


def _positions(coords, straighten):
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
    for _ in range(5):
        middle = [p.lerp(left.lerp(right, 0.5), 0.6)
                  for left, p, right in zip(coords, coords[1:], coords[2:])]
        coords = [coords[0], *middle, coords[-1]]
    return coords


class AXISMELD_OT_curve_span(bpy.types.Operator):
    bl_idname = 'axismeld.curve_span'
    bl_label = 'Edit Curve Control Points'
    bl_options = {'UNDO', 'INTERNAL'}

    action: EnumProperty(items=(('SMOOTH', 'Smooth', ''), ('STRAIGHTEN', 'Straighten', '')))

    @classmethod
    def poll(cls, context):
        return context.mode == 'EDIT_CURVE'

    def execute(self, context):
        straighten = self.action == 'STRAIGHTEN'
        span = _span(context, straighten)
        if not span:
            return {'CANCELLED'}
        points, start, stop = span
        original = [points[i].co.copy() for i in range(start, stop)]
        result = _positions([co.xyz for co in original], straighten)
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
    'curve.smooth_span': lambda context: _span(context, False) is not None,
    'curve.straighten': lambda context: _span(context, True) is not None,
}
classes = (AXISMELD_OT_curve_span,)
