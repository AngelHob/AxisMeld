# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Static NURBS parameter-space paths. No topology writes to either input."""

from math import ceil, isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from mathutils import Vector

from .make_hole_copy import _text
from .surface_seams import _Issue

_ERRORS = (ValueError, ReferenceError, TypeError, RuntimeError, AttributeError, ArithmeticError, IndexError)
_ACTIONS = {
    'OFFSET': ('Offset on Surface — Parameter Copy', '曲面上偏移 · 参数副本'),
    'EXTEND': ('Extend on Surface — Parameter Copy', '曲面上延伸 · 参数副本'),
}


def pair(context, action):
    view = context.space_data
    if (context.mode != 'OBJECT' or not view or view.type != 'VIEW_3D' or view.local_view or
            view.use_local_collections or not view.show_object_viewport_curve or
            not view.show_object_select_curve or not view.show_object_viewport_surf or
            not view.show_object_select_surf or not context.scene.is_editable or
            (action == 'TRIM' and (not view.show_object_viewport_mesh or not view.show_object_select_mesh))):
        return None
    items = tuple(context.selected_objects)
    dest = context.collection
    if (len(items) != 2 or {ob.type for ob in items} != {'SURFACE', 'CURVE'} or
            context.active_object not in items or not dest or not dest.is_editable or
            dest.library or dest.override_library or dest.hide_select or
            dest != context.view_layer.active_layer_collection.collection or
            not context.view_layer.active_layer_collection.visible_get()):
        return None
    for ob in items:
        if (not ob.is_editable or ob.hide_select or ob.library or ob.override_library or
                ob.mode != 'OBJECT' or ob.modifiers or ob.animation_data or ob.data.animation_data or
                not ob.visible_get(view_layer=context.view_layer, viewport=view) or len(ob.data.splines) != 1):
            return None
    surface, line = items if items[0].type == 'SURFACE' else items[::-1]
    spline = line.data.splines[0]
    if (spline.type != 'POLY' or not 2 <= len(spline.points) <= 512 or
            (action == 'EXTEND' and spline.use_cyclic_u) or
            (action == 'TRIM' and not spline.use_cyclic_u)):
        return None
    return surface, line


def read_pair(context, action):
    from . import surface_project
    sources = pair(context, action)
    if not sources:
        raise _Issue('Select the source NURBS patch and one matching projected curve',
                     '请选择原 NURBS 曲面与其对应的一条投影曲线')
    surface, line = sources
    uv = surface_project.parameters(surface, line)
    if not uv:
        raise _Issue('Use an unchanged projected curve from this session',
                     '请使用本会话生成且未改动的曲面曲线')
    state = (context.scene.session_uid, context.collection.session_uid, context.active_object.session_uid,
             surface.session_uid, surface.data.session_uid, line.session_uid, line.data.session_uid,
             line.data.splines[0].use_cyclic_u, tuple(uv))
    return surface, line, tuple(Vector(p) for p in uv), state


def _direction(a, b):
    v = b - a
    if not v.length > 1e-6:
        raise _Issue('Very short span in the parameter path', '参数曲线存在过短的分段')
    return v.normalized()


def _normal(v):
    return Vector((-v.y, v.x))


def _offset(points, cyclic, distance):
    if not 1e-6 < abs(distance) <= 1.0:
        raise _Issue('Choose a nonzero offset', '请选择非零偏移量')
    directions = [_direction(a, b) for a, b in zip(points, points[1:])]
    if cyclic:
        directions.append(_direction(points[-1], points[0]))
    path = []
    for i, point in enumerate(points):
        if not cyclic and (i == 0 or i == len(points) - 1):
            move = _normal(directions[0 if i == 0 else -1])
        else:
            left, right = directions[i - 1], directions[i]
            # The intersection of the offset lines lies on the angle bisector.
            if left.dot(right) < -0.875:
                raise _Issue('Acute turn would give an excessive miter', '折返角过尖，交点偏移过大')
            move = _normal(left + right) / (1.0 + left.dot(right))
        path.append(point + move * distance)
    for i, direction in enumerate(directions):
        if (path[(i + 1) % len(path)] - path[i]).dot(direction) < 1e-6:
            raise _Issue('Offset reverses a segment. Reduce its magnitude.', '偏移后出现反向分段，请减小偏移量')
    return path


def _tip(a, b, amount, boundary):
    direction = _direction(a, b)
    limit = min(((1.0 if d > 0.0 else 0.0) - p) / d for p, d in zip(b, direction) if abs(d) > 1e-8)
    if limit < 1e-6 or (not boundary and (amount <= 1e-6 or amount > limit + 1e-6)):
        raise _Issue('Extension must end inside the patch. Use To Boundary or shorten it.',
                     '延伸需位于曲面范围内。请选择延伸到边界或减小长度')
    return b + direction * (limit if boundary else amount)


def _path(operator, points, cyclic):
    if operator.action == 'OFFSET':
        path = _offset(points, cyclic, operator.distance)
    else:
        path = list(points)
        if operator.end in {'START', 'BOTH'}:
            path.insert(0, _tip(points[1], points[0], operator.amount, operator.to_boundary))
        if operator.end in {'END', 'BOTH'}:
            path.append(_tip(points[-2], points[-1], operator.amount, operator.to_boundary))
    if any(not isfinite(x) or x < -1e-6 or x > 1.000001 for p in path for x in p):
        raise _Issue('Path leaves the surface. Reduce the offset.', '结果超出曲面范围，请减小偏移量')
    # Densify long chords before evaluating the NURBS. The result remains a static polyline.
    out = []
    for i, point in enumerate(path):
        out.append(point)
        if not cyclic and i == len(path) - 1:
            break
        following = path[(i + 1) % len(path)]
        count = max(1, ceil((following - point).length * 32))
        out.extend(point.lerp(following, k / count) for k in range(1, count))
    if len(out) > 512:
        raise _Issue('More than 512 points. Reduce projection resolution.', '结果超过 512 点，请降低投影分辨率')
    return tuple(tuple(max(0.0, min(1.0, value)) for value in point) for point in out)


def publish(operator, context, surface, line, name, build, register=None):
    """Only link after preparing independent data. Restore the original active pair on failure."""
    original = context.active_object
    layer = context.view_layer
    result = data = tree = None
    try:
        data, tree, result = build(name)
        result.hide_render = True
        context.collection.objects.link(result)
        layer.update()
        if (not result.visible_get(view_layer=layer, viewport=context.space_data) or
                tuple(result.users_scene) != (context.scene,)):
            raise _Issue('Use a visible collection exclusive to this scene', '请使用仅供当前场景使用的可见集合')
        for ob in (surface, line):
            ob.select_set(False, view_layer=layer)
        result.select_set(True, view_layer=layer)
        layer.objects.active = result
        if not result.select_get(view_layer=layer) or layer.objects.active != result:
            raise _Issue('Cannot activate the result', '无法激活生成的副本')
        if register:
            register(result)
    except Exception:
        try:
            cleanup(data, tree, result)
            for ob in (surface, line):
                ob.select_set(True, view_layer=layer)
            layer.objects.active = original
        except Exception as exc:
            operator.report({'WARNING'}, _text(context, 'Incomplete cleanup. Undo to restore.',
                                               '未能完整清理，请撤销以恢复。') + ' ' + str(exc))
            return {'FINISHED'}
        raise
    return {'FINISHED'}


def cleanup(data, tree, result):
    if result:
        bpy.data.objects.remove(result, do_unlink=True)
    if data and not data.users:
        collection = bpy.data.meshes if isinstance(data, bpy.types.Mesh) else bpy.data.curves
        collection.remove(data)
    if tree and not tree.users:
        bpy.data.node_groups.remove(tree)


def _create(operator, context, surface, line, points):
    from . import surface_project
    cyclic = line.data.splines[0].use_cyclic_u
    uv = _path(operator, points, cyclic)
    source = surface.data.splines[0]
    verts = []
    for u, v in uv:
        values = source.axismeld_parameter_samples(mode='POINT', u=u, v=v)
        if len(values) != 5:
            raise _Issue('Parameter evaluation failed', '无法计算曲面参数')
        verts.append(surface.matrix_world @ Vector(values[:3]))

    def build(name):
        data = result = None
        try:
            data = bpy.data.curves.new(name, 'CURVE')
            data.dimensions = '3D'
            spline = data.splines.new('POLY')
            spline.points.add(len(verts) - 1)
            for point, value in zip(spline.points, verts):
                point.co[:3] = value
                point.weight = 1.0
            spline.use_cyclic_u = cyclic
            result = bpy.data.objects.new(name, data)
            result.show_in_front = True
            return data, None, result
        except Exception:
            cleanup(data, None, result)
            raise

    name = _text(context, 'Surface Offset', '曲面偏移') if operator.action == 'OFFSET' else (
        _text(context, 'Surface Extension', '曲面延伸'))
    return publish(operator, context, surface, line, name, build,
                   lambda result: surface_project.register(surface, result, uv))


class CURVE_OT_axismeld_surface_curve_edit(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_curve_edit'
    bl_label = 'Edit Surface Curve on a Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=(('OFFSET', 'Offset', ''), ('EXTEND', 'Extend', '')),
                         options={'HIDDEN', 'SKIP_SAVE'})
    distance: FloatProperty(min=-1, max=1, default=0.03, precision=5, options={'SKIP_SAVE'})
    amount: FloatProperty(min=0.00001, max=1.41422, default=0.05, precision=5, options={'SKIP_SAVE'})
    end: EnumProperty(items=(('START', 'Start', ''), ('END', 'End', ''), ('BOTH', 'Both', '')),
                      default='END', options={'SKIP_SAVE'})
    to_boundary: BoolProperty(default=True, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return pair(context, 'OFFSET') is not None

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            surface, line, _points, self._stamp = read_pair(context, self.action)
            self._names = (surface.name, line.name)
        except _Issue as exc:
            self.report({'WARNING'}, _text(context, *exc.args))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, title=_text(context, *_ACTIONS[self.action]), width=410, translate=False)

    def draw(self, context):
        layout = self.layout
        for name in self._names:
            layout.label(text=name, translate=False)
        if self.action == 'OFFSET':
            layout.prop(self, 'distance', text=_text(context, 'Left Offset (+)', '左向偏移（正值）'), translate=False)
        else:
            row = layout.row(align=True)
            for value, en, zh in (('START', 'Start', '起点'), ('END', 'End', '终点'), ('BOTH', 'Both', '两端')):
                row.prop_enum(self, 'end', value, text=_text(context, en, zh), translate=False)
            layout.prop(self, 'to_boundary', text=_text(context, 'To Boundary', '延伸到边界'), translate=False)
            if not self.to_boundary:
                layout.prop(self, 'amount', text=_text(context, 'Length', '长度'), translate=False)
        layout.label(text=_text(context, 'Distance in normalized surface parameters (0–1), not scene units.',
                                 '按 0–1 曲面参数计算距离，与场景单位不同。'), translate=False)
        layout.label(text=_text(context, 'Independent polyline in front. Excluded from render.',
                                 '置前显示独立折线副本，不参与渲染。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            ctx = bpy.context
            try:
                surface, line, points, stamp = read_pair(ctx, self.action)
                if stamp != getattr(self, '_stamp', None):
                    raise _Issue('Selection changed. Reopen the command.', '选择已改变，请重新打开命令')
                return _create(self, ctx, surface, line, points)
            except _Issue as exc:
                self.report({'WARNING'}, _text(ctx, *exc.args))
            except _ERRORS as exc:
                self.report({'WARNING'}, str(exc))
        return {'CANCELLED'}


classes = (CURVE_OT_axismeld_surface_curve_edit,)
COMMAND_POLLS = {
    'curve.' + action.lower() + '_on_surface' + suffix:
        (lambda context, tag=action: pair(context, tag) is not None)
    for action in _ACTIONS for suffix in ('', '.options')
}
