# SPDX-License-Identifier: GPL-2.0-or-later
"""One proper 3D crossing of two open Poly curves, with independent outputs."""
from math import isfinite

import bpy
from bpy.props import EnumProperty
from mathutils import Vector, geometry

_REQUIRED = 'Select two static open 3D Poly curves with 2 to 65 points each'
_AMBIGUOUS = 'Use one clear interior crossing without endpoint contacts or near-parallel overlaps'


def _plain(obj):
    if (obj.type != 'CURVE' or obj.mode != 'OBJECT' or obj.instance_type != 'NONE' or
            obj.parent or obj.constraints or obj.modifiers or obj.animation_data or obj.library or
            obj.override_library or obj.hide_select):
        return False
    data = obj.data
    if (data.dimensions != '3D' or data.shape_keys or data.animation_data or data.library or
            data.override_library or data.bevel_object or data.taper_object or data.bevel_depth or
            data.extrude or data.offset or data.bevel_factor_start != 0 or data.bevel_factor_end != 1 or
            len(data.splines) != 1):
        return False
    row = data.splines[0]
    return (row.type == 'POLY' and not row.hide and not row.use_cyclic_u and
            2 <= len(row.points) <= 65 and not any(point.hide for point in row.points))


def _sources(ctx, cut):
    view = ctx.space_data
    if (ctx.mode != 'OBJECT' or not view or view.type != 'VIEW_3D' or view.local_view or
            not ctx.collection or not ctx.collection.is_editable or not ctx.scene.is_editable or
            not view.show_object_viewport_curve or not view.show_object_select_curve or
            (not cut and not (view.show_object_viewport_empty and view.show_object_select_empty))):
        return None
    pair = tuple(ctx.selected_objects)
    active = ctx.view_layer.objects.active
    if (len(pair) == 2 and active == ctx.active_object and active in pair and
            all(_plain(obj) and obj.visible_get(view_layer=ctx.view_layer, viewport=view) for obj in pair)):
        return (active, pair[0] if pair[1] == active else pair[1])


COMMAND_POLLS = {
    'curve.intersect_poly': lambda c: bool(_sources(c, False)),
    'curve.cut_poly': lambda c: bool(_sources(c, True)),
}


def _segments(obj):
    matrix = obj.matrix_world
    if not isfinite(matrix.to_3x3().determinant()) or not matrix.to_3x3().determinant():
        raise ValueError(_REQUIRED)
    coords = [matrix @ Vector(p.co[:3]) for p in obj.data.splines[0].points]
    for start, end in zip(coords, coords[1:]):
        length = (end - start).length
        if not isfinite(length) or not length:
            raise ValueError(_REQUIRED)
        yield start, end, length


def _crossing(first, second):
    hit = None
    other = tuple(_segments(second))
    for i, (a, b, ab) in enumerate(_segments(first)):
        for j, (c, d, cd) in enumerate(other):
            eps = 1e-6 * min(ab, cd, 10.0)
            if any(max(min(x, y), min(z, w)) > min(max(x, y), max(z, w)) + eps
                   for x, y, z, w in zip(a, b, c, d)):
                continue
            # Translate and scale before the native closest-line and projection queries.
            scale = max(ab, cd)
            origin = Vector((0, 0, 0))
            u, v, w = (b - a) / scale, (c - a) / scale, (d - a) / scale
            if u.normalized().cross((w - v).normalized()).length < 1e-4:
                raise ValueError(_AMBIGUOUS)
            pair = geometry.intersect_line_line(origin, u, v, w)
            if pair is None:
                raise ValueError(_AMBIGUOUS)
            p, s = geometry.intersect_point_line(pair[0], origin, u)
            q, t = geometry.intersect_point_line(pair[1], v, w)
            distance = (p - q).length * scale
            if not all(map(isfinite, (s, t, distance))):
                raise ValueError(_AMBIGUOUS)
            if distance > eps or min(s, t, 1 - s, 1 - t) < -1e-6:
                continue
            if hit or min(s, t, 1 - s, 1 - t) <= 1e-6:
                raise ValueError(_AMBIGUOUS)
            left, right = a.lerp(b, s), c.lerp(d, t)
            point = left.lerp(right, 0.5)
            if not all(map(isfinite, point)) or (left - right).length > eps or point in (a, b, c, d):
                raise ValueError(_AMBIGUOUS)
            hit = point, ((i, s), (j, t)), eps
    if not hit:
        raise ValueError('No interior 3D intersection found')
    return hit


def _fragments(obj, index, factor, created):
    row = obj.data.splines[0]
    values = [(Vector(p.co[:3]), p.weight, p.radius, p.tilt) for p in row.points]
    a, b = values[index:index + 2]
    mid = (a[0].lerp(b[0], factor), *(x + (y - x) * factor for x, y in zip(a[1:], b[1:])))
    for half in (values[:index + 1] + [mid], [mid] + values[index + 1:]):
        data = bpy.data.curves.new(obj.name + ' Cut', 'CURVE')
        created.append(data)
        data.dimensions = '3D'
        if row.material_index < len(obj.material_slots):
            material = obj.material_slots[row.material_index].material
            if material:
                data.materials.append(material)
        piece = data.splines.new('POLY')
        piece.points.add(len(half) - 1)
        for p, (co, weight, radius, tilt) in zip(piece.points, half):
            p.co[:3], p.weight, p.radius, p.tilt = co, weight, radius, tilt
        yield data


class AXISMELD_OT_poly_crossing(bpy.types.Operator):
    bl_idname = 'axismeld.poly_crossing'
    bl_label = 'Poly Curve Intersection'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=(('MARK', 'Mark Intersection', ''), ('CUT', 'Cut Copies', '')),
                         default='MARK', options={'SKIP_SAVE'})
    active_only: bpy.props.BoolProperty(options={'SKIP_SAVE'})
    marker: EnumProperty(items=(('PLAIN_AXES', 'Plain Axes', ''), ('SPHERE', 'Sphere', ''),
                                ('CUBE', 'Cube', '')), options={'SKIP_SAVE'})
    size: bpy.props.FloatProperty(default=1.0, min=0.001, max=1000, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and getattr(context.space_data, 'type', '') == 'VIEW_3D'

    def execute(self, context):
        cut = self.action == 'CUT'
        sources = _sources(context, cut)
        if not sources:
            return {'CANCELLED'}
        layer = context.view_layer
        objects, created = [], []
        try:
            point, params, eps = _crossing(*sources)
            if cut:
                for source, (index, factor) in zip(sources[:1] if self.active_only else sources, params):
                    for data in _fragments(source, index, factor, created):
                        obj = bpy.data.objects.new(data.name, data)
                        objects.append(obj)
                        context.collection.objects.link(obj)
                        obj.matrix_world = source.matrix_world.copy()
            else:
                obj = bpy.data.objects.new('Static Intersection', None)
                objects.append(obj)
                context.collection.objects.link(obj)
                obj.location = point
                obj.empty_display_type = self.marker
                if self.properties.is_property_set('size'):
                    obj.empty_display_size = self.size
            layer.update()
            if not set(objects).issubset(context.selectable_objects):
                raise ValueError('Create results in a visible selectable collection')
            if cut:
                for obj, index in zip(objects, (-1, 0, -1, 0)):
                    endpoint = obj.matrix_world @ Vector(obj.data.splines[0].points[index].co[:3])
                    if not (endpoint - point).length <= eps:
                        raise ValueError(_AMBIGUOUS)
            for obj in sources:
                obj.select_set(False, view_layer=layer)
            for obj in objects:
                obj.select_set(True, view_layer=layer)
            layer.objects.active = objects[0]
            if layer.objects.active != objects[0] or set(context.selected_objects) != set(objects):
                raise RuntimeError('Cannot select the new results')
        except Exception as error:
            if objects or created:
                try:
                    for obj in objects:
                        bpy.data.objects.remove(obj, do_unlink=True)
                    for data in created:
                        if not data.users:
                            bpy.data.curves.remove(data)
                    for obj in sources:
                        obj.select_set(True, view_layer=layer)
                    layer.objects.active = sources[0]
                except Exception as cleanup:
                    self.report({'WARNING'}, f'Intersection cleanup incomplete, undo required: {cleanup}')
                    return {'FINISHED'}
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (AXISMELD_OT_poly_crossing,)
