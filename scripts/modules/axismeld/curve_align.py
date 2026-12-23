# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Translate the first curve to the start of the active curve, optionally matching G1."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, FloatProperty
from mathutils import Vector


def _spline(obj):
    if (obj.type != 'CURVE' or obj.mode != 'OBJECT' or obj.instance_type != 'NONE' or
            obj.modifiers or obj.parent or obj.constraints or obj.animation_data):
        return None
    data = obj.data
    if (len(data.splines) != 1 or data.animation_data or data.shape_keys or data.bevel_object or
            data.taper_object or data.bevel_depth or data.extrude or data.offset or
            data.bevel_factor_start != 0 or data.bevel_factor_end != 1):
        return None
    row = data.splines[0]
    if row.use_cyclic_u or row.hide:
        return None
    if row.type == 'BEZIER' and 2 <= len(row.bezier_points) <= 4096:
        return row
    if (row.type == 'NURBS' and row.point_count_v == 1 and row.use_endpoint_u and
            not row.use_bezier_u and 2 <= row.order_u <= len(row.points) <= 4096):
        return row
    return None


def _pair(context):
    if (context.mode != 'OBJECT' or getattr(context.area, 'type', '') != 'VIEW_3D' or
            context.space_data.local_view or not context.scene.is_editable or
            not context.collection or not context.collection.is_editable or
            not context.view_layer.active_layer_collection.is_visible):
        return None
    selected = context.selected_objects
    active = context.view_layer.objects.active
    if (len(selected) != 2 or active != context.active_object or active not in selected or
            selected[0].data == selected[1].data or
            not all(_spline(o) is not None and o.visible_get(view_layer=context.view_layer,
                                                            viewport=context.space_data)
                    for o in selected)):
        return None
    return next(o for o in selected if o != active), active


def _available(context):
    return _pair(context) is not None


COMMAND_POLLS = {'curve.align': _available, 'curve.align.options': _available}


def _controls(obj):
    row = _spline(obj)
    matrix = obj.matrix_world
    bezier = row.type == 'BEZIER'
    points = row.bezier_points if bezier else row.points
    coords, weights = [], []
    for point in points:
        if point.hide:
            raise ValueError('Unhide all control points before aligning curves')
        if bezier:
            coords.extend(tuple(matrix @ v) for v in (point.handle_left, point.co, point.handle_right))
        else:
            if not isfinite(point.weight) or point.weight <= 0:
                raise ValueError('Use positive NURBS weights')
            weights.append(point.weight)
            coords.append(tuple(matrix @ Vector(point.co[:3])))
    if not all(isfinite(x) for p in coords for x in p):
        raise ValueError('Invalid curve coordinates')
    return (row.type, 0 if bezier else row.order_u, row.resolution_u, tuple(coords), tuple(weights))


def _snapshot(context, pair):
    return (context.window.as_pointer(), context.area.as_pointer(), context.space_data.as_pointer(),
            context.scene.session_uid, context.view_layer.as_pointer(), context.collection.session_uid,
            tuple((o.session_uid, o.data.session_uid, _controls(o)) for o in pair))


def _aligned(first, second, tangent, scale):
    # Flattened Bezier triples have their anchors in the middle.
    end = -2 if first[0] == 'BEZIER' else -1
    start = 1 if second[0] == 'BEZIER' else 0
    joint = Vector(second[3][start])
    origin = Vector(first[3][end])
    coords = [Vector(p) - origin for p in first[3]]
    if tangent:
        incoming = -coords[end - 1]
        outgoing = Vector(second[3][start + 1]) - joint
        if not all(isfinite(v.length) and v.length > 1e-10 for v in (incoming, outgoing)):
            raise ValueError('Both end tangents must have a nonzero length')
        coords[end - 1] = -outgoing.normalized() * (incoming.length * scale)
        if first[0] == 'NURBS' and len(coords) > 2 and coords[end - 1] == coords[end - 2]:
            raise ValueError('Tangent alignment collapsed adjacent controls')
    if not all(isfinite(x) for p in coords for x in p):
        raise ValueError('Invalid aligned coordinates')
    return joint, coords


def _build(data, first, coords):
    kind, order, resolution, _, weights = first
    data.dimensions = '3D'
    data.resolution_u = resolution
    row = data.splines.new(kind)
    if kind == 'NURBS':
        row.points.add(len(coords) - 1)
        row.order_u, row.use_endpoint_u = order, True
        for p, co, weight in zip(row.points, coords, weights):
            p.co[:3], p.weight = co, weight
    else:
        row.bezier_points.add(len(coords) // 3 - 1)
        for i, p in enumerate(row.bezier_points):
            p.handle_left_type = p.handle_right_type = 'FREE'
            left, center, right = coords[3 * i:3 * i + 3]
            p.co = center
            p.handle_left, p.handle_right = left, right
    row.resolution_u = resolution


class CURVE_OT_axismeld_align_curve_copy(bpy.types.Operator):
    bl_idname = 'curve.axismeld_align_curve_copy'
    bl_label = 'Align Curve Copy'
    bl_description = 'Match the end of a new curve copy to the start of the active curve'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    tangent: BoolProperty(name='Match Tangent', default=True, options={'SKIP_SAVE'})
    scale: FloatProperty(name='Tangent Scale', default=1.0, min=0.01, max=10.0, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _available(context)

    def draw(self, context):
        self.layout.label(text='The active curve is the reference. Both originals are kept.')
        self.layout.prop(self, 'tangent')
        row = self.layout.row()
        row.enabled = self.tangent
        row.prop(self, 'scale')

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        pair = _pair(context)
        if not pair:
            return {'CANCELLED'}
        try:
            self._initial = _snapshot(context, pair)
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=390)

    def execute(self, context):
        pair = _pair(context)
        if not pair:
            return {'CANCELLED'}
        layer = context.view_layer
        obj = data = None
        try:
            snapshot = _snapshot(context, pair)
            if self.show_options and snapshot != getattr(self, '_initial', None):
                raise ValueError('The source curves or destination changed. Reopen the options.')
            first, second = (entry[2] for entry in snapshot[-1])
            joint, coords = _aligned(first, second, self.tangent, self.scale)
            data = bpy.data.curves.new('Aligned', 'CURVE')
            _build(data, first, coords)
            obj = bpy.data.objects.new(data.name, data)
            obj.location = joint
            context.collection.objects.link(obj)
            layer.update()
            if not obj.visible_get(view_layer=layer, viewport=context.space_data):
                raise RuntimeError('The aligned copy is not visible')
            obj.select_set(True, view_layer=layer)
            if not obj.select_get(view_layer=layer):
                raise RuntimeError('Cannot select the aligned copy')
            for item in pair:
                item.select_set(False, view_layer=layer)
            layer.objects.active = obj
            if layer.objects.active != obj:
                raise RuntimeError('Cannot activate the aligned copy')
        except Exception as error:
            try:
                if obj is not None:
                    bpy.data.objects.remove(obj, do_unlink=True)
                    for item in pair:
                        item.select_set(True, view_layer=layer)
                    layer.objects.active = pair[1]
                if data is not None and not data.users:
                    bpy.data.curves.remove(data)
            except Exception as cleanup:
                self.report({'WARNING'}, f'Curve cleanup incomplete, undo required: {cleanup}')
                return {'FINISHED'}
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (CURVE_OT_axismeld_align_curve_copy,)
