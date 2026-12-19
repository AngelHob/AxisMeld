# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Copy selected edit-cage edges to a single independent legacy 3D Curve."""

from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, IntProperty

from .custom_axis import text

_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError)


def _allowed(context):
    try:
        obj, view, dest = context.edit_object, context.space_data, context.collection
        prefs = context.preferences.edit
        return bool(context.mode == 'EDIT_MESH' and obj and obj == context.active_object and
                    view.type == 'VIEW_3D' and context.region.type == 'WINDOW' and not view.local_view and
                    view.show_object_viewport_curve and tuple(context.objects_in_mode) == (obj,) and
                    tuple(context.tool_settings.mesh_select_mode) == (False, True, False) and
                    obj.visible_get(viewport=view) and 0 < obj.data.total_edge_sel <= 32768 and
                    context.scene.is_editable and dest and not dest.library and not dest.override_library and
                    not dest.hide_viewport and not dest.hide_select and not context.screen.is_animation_playing and
                    prefs.use_global_undo and prefs.undo_steps)
    except _ERRORS:
        return False


def _private_destination(context):
    # A shared ancestor would also expose the new object through another scene or instance.
    root = context.scene.collection
    stack = [root]
    while stack:
        collection = stack.pop()
        if collection != root and (collection.users != 1 or not collection.is_editable or
                                   collection.override_library or collection.hide_viewport or
                                   collection.hide_select):
            continue
        if collection == context.collection:
            return True
        stack.extend(collection.children)
    return False


def _paths(neighbors):
    seen = set()
    paths = []
    for degree in (1, 2):
        for start, adjacent in neighbors.items():
            if len(adjacent) != degree or start in seen:
                continue
            if len(paths) >= 256:
                raise ValueError
            path = []
            previous, current = None, start
            while current is not None and current not in seen:
                path.append(current)
                seen.add(current)
                head = neighbors[current]
                following = head[0] if head[0] != previous else (head[1] if len(head) == 2 else None)
                previous, current = current, following
            cyclic = current == start
            if (current is not None and not cyclic) or len(path) < (3 if cyclic else 2):
                raise ValueError
            paths.append((cyclic, tuple(path)))
    return tuple(paths)


def _capture(context):
    from .menubar_runtime import source_token

    if not _allowed(context) or not _private_destination(context):
        raise ValueError
    obj = context.edit_object
    bm = bmesh.from_edit_mesh(obj.data)
    matrix = obj.matrix_world
    linear = matrix.to_3x3()
    origin = tuple(matrix.translation)
    token = source_token(context)
    if not token or not all(map(isfinite, origin)):
        raise ValueError
    neighbors, coords = {}, {}
    for edge in bm.edges:
        if not edge.select:
            continue
        a, b = edge.verts
        if edge.hide or a.hide or b.hide:
            raise ValueError
        for point, other in ((a, b), (b, a)):
            if point not in neighbors:
                neighbors[point] = []
                coords[point] = tuple(linear @ point.co)
                if not all(map(isfinite, coords[point])):
                    raise ValueError
            if len(neighbors[point]) >= 2 or other in neighbors[point]:
                raise ValueError
            neighbors[point].append(other)
        if coords[a] == coords[b]:
            raise ValueError
    if not neighbors:
        raise ValueError
    stamp = (token, context.workspace.session_uid, context.space_data.as_pointer(),
             obj.session_uid, obj.data.session_uid, context.collection.as_pointer(),
             len(bm.verts), len(bm.edges), len(bm.faces))
    return stamp, origin, coords, _paths(neighbors)


def _create(context, captured, order):
    _, origin, coords, paths = captured
    name = text(context, 'Edge Curve', '选边曲线')
    curve = result = None
    try:
        curve = bpy.data.curves.new(name, 'CURVE')
        curve.dimensions = '3D'
        for cyclic, path in paths:
            spline = curve.splines.new('NURBS' if order else 'POLY')
            spline.points.add(len(path) - 1)
            for point, key in zip(spline.points, path):
                point.co[:3] = coords[key]
                point.weight = 1.0
            spline.use_cyclic_u = cyclic
            if order:
                spline.order_u = order
                spline.use_endpoint_u = not cyclic
        result = bpy.data.objects.new(curve.name, curve)
        result.location = origin
        context.collection.objects.link(result)
        context.view_layer.update()
        if not result.visible_get(view_layer=context.view_layer, viewport=context.space_data):
            raise ValueError
    except Exception:
        if result is not None:
            bpy.data.objects.remove(result, do_unlink=True)
        if curve is not None and curve.users == 0:
            bpy.data.curves.remove(curve)
        raise


class AXISMELD_OT_edges_to_curve(bpy.types.Operator):
    bl_idname = 'axismeld.edges_to_curve'
    bl_label = 'Polygon Edges to Curve'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    nurbs: BoolProperty(default=False, options={'SKIP_SAVE'})
    order: IntProperty(min=2, max=6, default=4, options={'SKIP_SAVE'})

    def _reject(self, context):
        self.report({'WARNING'}, text(context, 'Select visible unbranched edge paths and a local unshared collection.',
                                      '请选择可见且不分叉的边链或环，并使用本地非共享集合。'))
        return {'CANCELLED'}

    def invoke(self, context, event):
        if not self.show_options:
            return self.execute(context)
        try:
            self._captured = _capture(context)
        except _ERRORS:
            return self._reject(context)
        return context.window_manager.invoke_props_dialog(
            self, width=355, title=text(context, self.bl_label, '多边形边转曲线'), translate=False)

    def draw(self, context):
        paths = self._captured[3]
        n = len(paths)
        shortest = min(len(path) for _, path in paths)
        layout = self.layout
        layout.label(text=text(context, f'{n} splines · shortest has {shortest} points',
                               f'{n} 段样条 · 最短一段有 {shortest} 个点'), translate=False)
        layout.label(text=text(context, 'Copy edit cage edges. Preserve open paths and rings.',
                               '复制编辑笼选边，保留开放链与闭环。'), translate=False)
        layout.prop(self, 'nurbs', text=text(context, 'Use NURBS instead of exact polylines',
                                              '使用 NURBS 代替精确折线'), translate=False)
        if self.nurbs:
            layout.prop(self, 'order', text=text(context, 'Order (Degree + 1)', '阶数（次数 + 1）'),
                        translate=False)
            layout.label(text=text(context, 'Control points may lie off the curve.',
                                   '曲线不一定经过控制点。'), icon='INFO', translate=False)

    def execute(self, context):
        from . import menubar_runtime

        if not self.show_options:
            return self._apply(context, None)
        captured = getattr(self, '_captured', None)
        self._captured = None
        source = captured and menubar_runtime._from_token(context, captured[0][0], True)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            return self._apply(bpy.context, captured)

    def _apply(self, context, previous):
        try:
            captured = _capture(context)
            if previous and captured != previous:
                raise ValueError
        except _ERRORS:
            return self._reject(context)
        order = self.order if self.show_options and self.nurbs else 0
        if order and any(not order <= len(path) <= 2048 for _, path in captured[3]):
            self.report({'WARNING'}, text(context, 'Each NURBS spline needs at least its order and at most 2048 points.',
                                          '每段 NURBS 的点数不得少于阶数，且不得超过 2048。'))
            return {'CANCELLED'}
        try:
            _create(context, captured, order)
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'Cannot create a visible curve in this collection.',
                                          '无法在当前集合创建可见曲线。'))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {
    'object.convert_curve': lambda context: context.mode == 'OBJECT' or _allowed(context),
    'object.convert_curve.options': _allowed,
}
classes = (AXISMELD_OT_edges_to_curve,)
