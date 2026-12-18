# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Extract one native cubic fillet from two straight, touching Poly splines."""
from math import isfinite

import bpy
from bpy.props import FloatProperty
from mathutils import Vector


def _segment(obj):
    if obj.type != 'CURVE' or obj.mode != 'OBJECT' or obj.modifiers or obj.instance_type != 'NONE':
        return None
    data = obj.data
    if (len(data.splines) != 1 or data.shape_keys or data.animation_data or data.bevel_object
            or data.taper_object or data.bevel_depth or data.extrude or data.offset
            or data.bevel_factor_start != 0 or data.bevel_factor_end != 1):
        return None
    row = data.splines[0]
    if row.type != 'POLY' or row.hide or row.use_cyclic_u or len(row.points) != 2:
        return None
    points = tuple(tuple(obj.matrix_world @ Vector(p.co[:3])) for p in row.points)
    if points[0] != points[1] and all(isfinite(x) for co in points for x in co):
        return points


def _corner(context):
    if (context.mode != 'OBJECT' or not context.scene.is_editable or not context.area
            or context.area.type != 'VIEW_3D' or context.space_data.local_view
            or not context.collection or not context.collection.is_editable):
        return None
    layer = context.view_layer
    selected, a = context.selected_objects, layer.objects.active
    if (len(selected) != 2 or a != context.active_object or a not in selected
            or not all(obj.visible_get(view_layer=layer, viewport=context.space_data) for obj in selected)):
        return None
    b = next(obj for obj in selected if obj != a)
    first, second = _segment(a), _segment(b)
    if not first or not second or a.data == b.data:
        return None
    common = set(first).intersection(second)
    if len(common) != 1:
        return None
    joint, = common
    ends = tuple(Vector(line[1 - line.index(joint)]) - Vector(joint) for line in (first, second))
    if (all(isfinite(v.length) and v.length > 0 for v in ends)
            and ends[0].normalized().cross(ends[1].normalized()).length > 1e-4):
        return (a, b), joint, ends


COMMAND_POLLS = {'curve.fillet_segments': lambda context: _corner(context) is not None}


def _arc(context, obj, group, radius, ends):
    group.is_modifier = True
    for side in ('INPUT', 'OUTPUT'):
        group.interface.new_socket(name='Geometry', in_out=side, socket_type='NodeSocketGeometry')
    src = group.nodes.new('NodeGroupInput')
    node = group.nodes.new('GeometryNodeFilletCurve')  # Native default is Bézier.
    dst = group.nodes.new('NodeGroupOutput')
    dst.is_active_output = True
    node.inputs['Radius'].default_value = radius
    node.inputs['Limit Radius'].default_value = False
    group.links.new(src.outputs[0], node.inputs['Curve'])
    group.links.new(node.outputs['Curve'], dst.inputs[0])
    obj.modifiers.new('Fillet', 'NODES').node_group = group
    context.view_layer.update()
    geometry = obj.evaluated_get(context.evaluated_depsgraph_get()).evaluated_geometry()
    curves = geometry.curves
    if curves is None or len(curves.curves) != 1 or len(curves.points) != 4:
        raise ValueError('Expected one four-point fillet curve')
    # Copy all coordinates while the evaluated geometry is alive.
    positions, left, right = (
        tuple(Vector(p.vector) for p in curves.attributes[key].data)
        for key in ('position', 'handle_left', 'handle_right'))
    if not all(isfinite(x) for arr in (positions, left, right) for v in arr for x in v):
        raise ValueError('Invalid fillet coordinates')
    for end, outer, i, handle in ((ends[0], 0, 1, right[1]), (ends[1], 3, 2, left[2])):
        unit, eps = end.normalized(), end.length * 1e-6
        co = positions[i]
        if ((positions[outer] - end).length > eps or co.cross(unit).length > eps
                or not eps < co.dot(unit) < end.length - eps):
            raise ValueError('Fillet radius must place both tangent points inside the segments')
        if (handle - co).normalized().dot(unit) > -0.99999:
            raise ValueError('Expected tangent Bézier handles')
    if positions[1] == positions[2]:
        raise ValueError('Collapsed fillet')
    return tuple((positions[i], left[i], right[i]) for i in (1, 2))


def _inputs(context, corner):
    sources, joint, ends = corner
    return (context.collection.session_uid, tuple((obj.session_uid, obj.data.session_uid) for obj in sources),
            joint, tuple(tuple(end) for end in ends))


class AXISMELD_OT_curve_fillet_segments(bpy.types.Operator):
    bl_idname = 'axismeld.curve_fillet_segments'
    bl_label = 'Fillet Two Touching Segments'
    bl_description = 'Create a separate cubic Bézier arc without trimming the two open Poly segments'
    bl_options = {'REGISTER', 'UNDO'}

    radius: FloatProperty(name='Radius', default=0.1, min=0.0, subtype='DISTANCE', unit='LENGTH',
                          precision=5, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _corner(context) is not None

    def invoke(self, context, _event):
        corner = _corner(context)
        if not corner:
            return {'CANCELLED'}
        self._inputs = _inputs(context, corner)
        if not self.properties.is_property_set('radius'):
            self.radius = min(0.1, min(v.length for v in corner[2]) * 0.1)
        return context.window_manager.invoke_props_dialog(self, width=300)

    def execute(self, context):
        corner = _corner(context)
        if not corner or not isfinite(self.radius) or self.radius <= 0:
            self.report({'WARNING'}, 'Select two touching Poly segments and use a positive radius')
            return {'CANCELLED'}
        if hasattr(self, '_inputs') and self._inputs != _inputs(context, corner):
            self.report({'WARNING'}, 'The input segments or target collection changed')
            return {'CANCELLED'}
        sources, joint, ends = corner
        layer = context.view_layer
        data = obj = group = None
        try:
            data = bpy.data.curves.new('Fillet', 'CURVE')
            data.dimensions = '3D'
            data.resolution_u = 32
            row = data.splines.new('BEZIER')
            row.bezier_points.add(2)
            for p, co in zip(row.bezier_points, (ends[0], (0, 0, 0), ends[1])):
                p.co = co
                p.handle_left_type = p.handle_right_type = 'VECTOR'
            obj = bpy.data.objects.new(data.name, data)
            obj.location = joint
            context.collection.objects.link(obj)
            group = bpy.data.node_groups.new('Fillet', 'GeometryNodeTree')
            arc = _arc(context, obj, group, self.radius, ends)
            obj.modifiers.remove(obj.modifiers[0])
            bpy.data.node_groups.remove(group)
            group = None
            data.splines.clear()
            row = data.splines.new('BEZIER')
            row.bezier_points.add(1)
            for p, (co, left, right) in zip(row.bezier_points, arc):
                p.handle_left_type = p.handle_right_type = 'FREE'
                p.co, p.handle_left, p.handle_right = co, left, right
            layer.update()
            if not obj.visible_get(view_layer=layer, viewport=context.space_data):
                raise RuntimeError('Fillet is not visible in the active collection')
            for source in sources:
                source.select_set(False, view_layer=layer)
            obj.select_set(True, view_layer=layer)
            layer.objects.active = obj
            if layer.objects.active != obj or not obj.select_get(view_layer=layer):
                raise RuntimeError('Cannot activate the fillet')
        except Exception as error:
            try:
                if obj is not None:
                    bpy.data.objects.remove(obj, do_unlink=True)
                if group is not None:
                    bpy.data.node_groups.remove(group)
                if data is not None and not data.users:
                    bpy.data.curves.remove(data)
                for source in sources:
                    source.select_set(True, view_layer=layer)
                layer.objects.active = sources[0]
            except Exception as cleanup:
                self.report({'WARNING'}, f'Fillet cleanup incomplete, undo required: {cleanup}')
                return {'FINISHED'}
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (AXISMELD_OT_curve_fillet_segments,)
