# SPDX-License-Identifier: GPL-2.0-or-later
"""Align one contacted endpoint of a curve copy to an exact surface tangent."""

from math import isfinite, pi

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from mathutils import Quaternion, Vector

from . import curve_align


def _pair(context):
    view = context.space_data
    active = context.view_layer.objects.active
    selected = tuple(context.selected_objects)
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            not view.show_object_viewport_curve or not view.show_object_select_curve or
            not context.scene.is_editable or not context.collection or not context.collection.is_editable or
            not context.view_layer.active_layer_collection.is_visible or len(selected) != 2 or
            active not in selected or active != context.active_object or
            any(o.hide_select or o.library or o.data is None or o.data.library or o.override_library or
                o.data.override_library or not o.visible_get(view_layer=context.view_layer, viewport=view)
                for o in selected)):
        return None
    curve = curve_align._spline(active)
    if not curve or curve.type != 'NURBS' or len(curve.points) < 4:
        return None
    surface = next(o for o in selected if o != active)
    if (surface.type != 'SURFACE' or surface.mode != 'OBJECT' or surface.is_instancer or
            surface.modifiers or surface.parent or surface.constraints or surface.animation_data or
            surface.data.animation_data or surface.data.shape_keys or len(surface.data.splines) != 1):
        return None
    s = surface.data.splines[0]
    if (s.type != 'NURBS' or s.hide or s.use_cyclic_u or s.use_cyclic_v or
            s.use_bezier_u or s.use_bezier_v or not s.use_endpoint_u or not s.use_endpoint_v or
            not 2 <= s.order_u <= min(s.point_count_u, 6) or
            not 2 <= s.order_v <= min(s.point_count_v, 6) or max(s.point_count_u, s.point_count_v) > 64):
        return None
    return surface, active


def _snapshot(context):
    pair = _pair(context)
    if not pair:
        raise ValueError('Select one clamped surface, then an active open NURBS curve with at least four points')
    surface, curve = pair
    s = surface.data.splines[0]
    grid = tuple((tuple(surface.matrix_world @ Vector(p.co[:3])), p.weight) for p in s.points)
    if any(p.hide for p in s.points) or any(
            not all(map(isfinite, co)) or not 1e-6 <= w <= 1e6 for co, w in grid):
        raise ValueError('Use visible, finite controls with positive weights')
    controls = curve_align._controls(curve)
    if any(not 1e-6 <= w <= 1e6 for w in controls[-1]) or controls[3][0] == controls[3][-1]:
        raise ValueError('Use distinct curve endpoints and positive weights')
    return (context.scene.session_uid, context.view_layer.as_pointer(), context.collection.session_uid,
            context.view_layer.active_layer_collection.as_pointer(),
            surface.session_uid, surface.data.session_uid, curve.session_uid, curve.data.session_uid,
            s.order_u, s.order_v, s.point_count_u, s.point_count_v, grid, controls)


def _frame(u, v):
    if not all(isfinite(d.length) and d.length > 1e-10 for d in (u, v)):
        raise ValueError('Degenerate surface tangent')
    x, y = u.normalized(), v.normalized()
    n = x.cross(y)
    if not n.length > 1e-5:
        raise ValueError('Surface tangents are parallel')
    return x, y, n.normalized()


def _contact(point, grid, nu, nv):
    # Positive rational endpoint derivatives have the directions of the incident control edges.
    p = [Vector(co) for co, _ in grid]
    hits = []
    for i, du in ((0, 1), (nu - 1, -1)):
        for j, dv in ((0, 1), (nv - 1, -1)):
            k = j * nu + i
            u = (p[k + du] - p[k]) * du
            v = (p[k + dv * nu] - p[k]) * dv
            if (point - p[k]).length <= 1e-6 * min(u.length, v.length):
                hits.append((p[k], _frame(u, v)))
    if len(hits) > 1:
        raise ValueError('Multiple surface corners at one endpoint')
    if hits:
        return hits[0]
    if nu != 2 or nv != 2 or any(w != 1 for _, w in grid):
        return None
    a, b, c, d = p
    u, v = b - a, c - a
    if tuple(d - c) != tuple(u) or tuple(d - b) != tuple(v):
        return None
    x, y, n = _frame(u, v)
    r = point - a
    area = x.cross(y).dot(n)
    s = r.cross(y).dot(n) / (u.length * area)
    t = x.cross(r).dot(n) / (v.length * area)
    if not (-1e-6 <= s <= 1 + 1e-6 and -1e-6 <= t <= 1 + 1e-6):
        return None
    joint = a + u * min(1, max(0, s)) + v * min(1, max(0, t))
    if (point - joint).length <= 1e-6 * min(u.length, v.length):
        return joint, (x, y, n)
    return None


def _geometry(op, state):
    nu, nv, grid, controls = state[-4:]
    points = tuple(map(Vector, controls[3]))
    ends = (0, -1) if op.end == 'AUTO' else (0,) if op.end == 'START' else (-1,)
    hits = [(i, _contact(points[i], grid, nu, nv)) for i in ends]
    hits = [(i, contact) for i, contact in hits if contact]
    if not hits:
        raise ValueError('The selected end must touch a surface corner or a 2 by 2 parallelogram')
    if len(hits) != 1:
        raise ValueError('Both ends touch the surface. Choose Start or End in the options')
    index, (joint, (u, v, normal)) = hits[0]
    sign = 1 if index == 0 else -1
    neighbor = index + sign
    length = (points[neighbor] - points[index]).length
    if not isfinite(length) or length <= 1e-10:
        raise ValueError('The curve endpoint tangent has zero length')
    direction = Quaternion(normal, op.angle) @ (u if op.axis == 'U' else v)
    coords = [p - joint for p in points]
    coords[index] = Vector((0, 0, 0))
    coords[neighbor] = direction * (sign * length * op.scale * (-1 if op.reverse else 1))
    if (not all(all(map(isfinite, p)) for p in coords) or
            (coords[neighbor] - coords[neighbor + sign]).length <= 1e-10 or
            tuple(joint + coords[neighbor]) == tuple(joint)):
        raise ValueError('Projected tangent would collapse control points')
    return joint, coords


class CURVE_OT_axismeld_surface_tangent(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_tangent'
    bl_label = 'Align Curve Copy to Surface Tangent'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    end: EnumProperty(items=(('AUTO', 'Auto', ''), ('START', 'Start', ''), ('END', 'End', '')),
                      default='AUTO', options={'SKIP_SAVE'})
    axis: EnumProperty(items=(('U', 'U', ''), ('V', 'V', '')), default='U', options={'SKIP_SAVE'})
    reverse: BoolProperty(options={'SKIP_SAVE'})
    scale: FloatProperty(default=1, min=0.01, max=10.0, options={'SKIP_SAVE'})
    angle: FloatProperty(subtype='ANGLE', default=0, min=-pi, max=pi, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _pair(context) is not None

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.prop(self, 'end', text=_t(context, 'Curve End', '曲线端点'), translate=False)
        layout.prop(self, 'axis', expand=True, text='')
        layout.prop(self, 'reverse', text=_t(context, 'Reverse Tangent', '反转切向'), translate=False)
        layout.prop(self, 'angle', text=_t(context, 'Tangent Rotation', '切向旋转'), translate=False)
        layout.prop(self, 'scale', text=_t(context, 'Tangent Scale', '切向比例'), translate=False)
        layout.label(text=_t(context, 'Surface corner or 2 × 2 parallelogram only',
                             '仅限曲面角点或 2 × 2 平行四边形'), translate=False)
        layout.label(text=_t(context, 'Keep both sources. No curvature matching.',
                             '保留两个原件，不匹配曲率。'), translate=False)

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        from . import menubar_runtime as runtime
        from bl_ui.space_axismeld_layout import _t
        self._source = runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._state = _snapshot(context)
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=365, title=_t(context, self.bl_label, '曲线副本对齐曲面切向'), translate=False)

    def execute(self, context):
        if not self.show_options:
            return self._create(context)
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            return self._create(bpy.context)

    def _create(self, context):
        layer = context.view_layer
        data = result = None
        try:
            state = _snapshot(context)
            if self.show_options and state != getattr(self, '_state', None):
                raise ValueError('Curve, surface or destination changed. Reopen the options')
            pair = _pair(context)
            joint, coords = _geometry(self, state)
            data = bpy.data.curves.new('Surface Tangent', 'CURVE')
            curve_align._build(data, state[-1], coords)
            result = bpy.data.objects.new(data.name, data)
            result.location = joint
            context.collection.objects.link(result)
            layer.update()
            if not result.visible_get(view_layer=layer, viewport=context.space_data):
                raise RuntimeError('The new curve would be hidden')
            result.select_set(True, view_layer=layer)
            if not result.select_get(view_layer=layer):
                raise RuntimeError('The new curve is not selectable')
            for obj in pair:
                obj.select_set(False, view_layer=layer)
            layer.objects.active = result
            if layer.objects.active != result:
                raise RuntimeError('Cannot activate the new curve')
        except Exception as error:
            try:
                if result is not None:
                    bpy.data.objects.remove(result, do_unlink=True)
                    for obj in pair:
                        obj.select_set(True, view_layer=layer)
                    layer.objects.active = pair[1]
                if data is not None and not data.users:
                    bpy.data.curves.remove(data)
            except Exception as cleanup:
                self.report({'WARNING'}, f'Curve cleanup incomplete, undo required: {cleanup}')
                return {'FINISHED'}
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {key: CURVE_OT_axismeld_surface_tangent.poll
                 for key in ('curve.project_tangent', 'curve.project_tangent.options')}
classes = (CURVE_OT_axismeld_surface_tangent,)
