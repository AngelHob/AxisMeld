# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Viewport-local origin lines, knot intersections and parametric patch centers."""

from math import isfinite

import bpy
from bpy.app.handlers import persistent

from .polygon_display import in_maya

COMMAND = 'display.surface_origin'
POINT_COMMANDS = {
    'display.surface_edit_points': False,
    'display.surface_patch_centers': True,
}
_views = set()
_boundaries = set()
guide_presets = {}  # Mode -> six optional switches. No scene or view references.
_point_views = {centers: set() for centers in POINT_COMMANDS.values()}
_cache = {}
_handle = None


def _key(context):
    return (context.screen.session_uid, context.space_data.as_pointer(),
            context.scene.session_uid, context.view_layer.as_pointer())


def _target(context):
    space = context.space_data
    obj = context.active_object
    if (context.mode not in {'OBJECT', 'EDIT_SURFACE'} or space.local_view or
            not space.overlay.show_overlays or not space.show_object_viewport_surf or
            not obj or obj.type != 'SURFACE' or obj.modifiers or obj.display_type == 'BOUNDS' or
            not obj.select_get(view_layer=context.view_layer) or
            not obj.visible_get(view_layer=context.view_layer, viewport=space) or
            len(obj.data.splines) != 1):
        return None
    s = obj.data.splines[0]
    u, v = s.point_count_u * s.resolution_u, s.point_count_v * s.resolution_v
    if (s.type != 'NURBS' or s.hide or s.point_count_u < max(2, s.order_u) or
            s.point_count_v < max(2, s.order_v) or u + v > 4096 or u * v > 262144):
        return None
    return obj, (u, v, s.use_cyclic_u, s.use_cyclic_v)


def _point_spline(obj):
    data = obj.data
    s = data.splines[0]
    if (data.shape_keys or data.animation_data or s.use_cyclic_u or s.use_cyclic_v or
            s.use_bezier_u or s.use_bezier_v or not 2 <= s.order_u <= 6 or not 2 <= s.order_v <= 6 or
            max(s.point_count_u, s.point_count_v) > 256 or s.point_count_u * s.point_count_v > 4096 or
            not hasattr(s, 'axismeld_surface_samples')):
        return None
    return s


def _can_sample(context):
    target = _target(context)
    return target is not None and _point_spline(target[0]) is not None


def point_allowed(context, centers):
    return in_maya(context) and (_key(context) in _point_views[centers] or _can_sample(context))


def _positions(spline, centers):
    values = spline.axismeld_surface_samples(patch_centers=centers)
    return tuple(values[i:i + 3] for i in range(0, len(values), 5))


def state(context, command=COMMAND):
    if command in POINT_COMMANDS and in_maya(context):
        return 'checkbox', _key(context) in _point_views[POINT_COMMANDS[command]]
    if command == COMMAND and in_maya(context):
        return 'checkbox', _key(context) in _views
    return None


def allowed(context):
    return in_maya(context) and (_key(context) in _views or _target(context) is not None)


def _lines(obj, evaluated, u, v, close_u, close_v, *, boundary=False, skip_origins=False):
    if obj.mode == 'EDIT' and any(p.hide for p in obj.data.splines[0].points):
        return ()
    geometry = evaluated.evaluated_geometry()
    mesh = geometry.mesh
    if mesh is None or len(mesh.vertices) != u * v:
        return ()
    lines = []
    # DL_SURF stores all V samples for one U before advancing to the next U.
    for n, step, cyclic, closed_across, last in (
            (u, v, close_u, close_v, v - 1), (v, 1, close_v, close_u, (u - 1) * v)):
        if boundary and closed_across:
            continue
        starts = (0,) if not boundary else ((last,) if skip_origins else (0, last))
        for start in starts:
            row = [tuple(mesh.vertices[start + i * step].co) for i in range(n)]
            if not all(isfinite(x) for point in row for x in point):
                return ()
            if cyclic:
                row.append(row[0])
            lines.append(row)
    return lines


def _draw():
    import gpu
    from gpu_extras.batch import batch_for_shader

    context = bpy.context
    if not in_maya(context) or not context.region_data or context.region_data.use_clip_planes:
        return
    view = _key(context)
    draw_origin = view in _views
    draw_boundary = view in _boundaries
    markers = [centers for centers, views in _point_views.items() if view in views]
    if not draw_origin and not draw_boundary and not markers:
        return
    target = _target(context)
    graph = context.view_layer.depsgraph
    if not target or not graph:
        return
    obj, shape = target
    evaluated = obj.evaluated_get(graph)
    key = (view, obj.session_uid, obj.data.session_uid, obj.mode, shape)
    if key not in _cache:
        if len(_cache) >= 8:
            _cache.clear()
        _cache[key] = {}
    cache = _cache[key]
    if draw_origin and COMMAND not in cache:
        cache[COMMAND] = _lines(obj, evaluated, *shape)
    rows = cache.get(COMMAND, ()) if draw_origin else ()
    colors = ((1.0, 0.34, 0.05, 1.0), (0.02, 0.8, 1.0, 1.0)) if rows else ()
    if draw_boundary:
        boundary_key = ('boundary', bool(rows))
        if boundary_key not in cache:
            cache[boundary_key] = _lines(obj, evaluated, *shape, boundary=True, skip_origins=bool(rows))
        extra = cache[boundary_key]
        rows = (*rows, *extra)
        colors += ((0.2, 0.96, 0.6, 1.0),) * len(extra)
    dots = []
    spline = _point_spline(obj) if markers else None
    if spline is not None:
        for centers in markers:
            if centers not in cache:
                cache[centers] = _positions(spline, centers)
            if cache[centers]:
                dots.append((centers, cache[centers]))
    if not rows and not dots:
        return
    depth, mask = gpu.state.depth_test_get(), gpu.state.depth_mask_get()
    shading = context.space_data.shading
    xray = (shading.show_xray_wireframe if shading.type == 'WIREFRAME' else
            shading.show_xray if shading.type == 'SOLID' else False)
    try:
        gpu.state.depth_mask_set(False)
        gpu.state.depth_test_set('NONE' if xray else 'LESS_EQUAL')
        with gpu.matrix.push_pop_projection(), gpu.matrix.push_pop():
            projection = gpu.matrix.get_projection_matrix()
            for i in range(4):
                projection[2][i] -= 0.00001 * projection[3][i]
            gpu.matrix.load_projection_matrix(projection)
            gpu.matrix.multiply_matrix(evaluated.matrix_world)
            scale = context.preferences.system.ui_scale
            if rows:
                shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
                shader.bind()
                shader.uniform_float('viewportSize', gpu.state.viewport_get()[2:])
                shader.uniform_float('lineWidth', 2 * scale)
                for row, color in zip(rows, colors):
                    shader.uniform_float('color', color)
                    edges = [(i, i + 1) for i in range(len(row) - 1)]
                    batch_for_shader(shader, 'LINES', {'pos': row}, indices=edges).draw(shader)
            if dots:
                shader = gpu.shader.from_builtin('POINT_UNIFORM_COLOR')
                shader.bind()
                gpu.state.program_point_size_set(True)
                try:
                    for centers, points in dots:
                        color = (1.0, 0.35, 0.75, 1.0) if centers else (1.0, 0.92, 0.2, 1.0)
                        shader.uniform_float('color', color)
                        shader.uniform_float('size', (5 if centers else 7) * scale)
                        batch_for_shader(shader, 'POINTS', {'pos': points}).draw(shader)
                finally:
                    gpu.state.program_point_size_set(False)
    finally:
        gpu.state.depth_test_set(depth)
        gpu.state.depth_mask_set(mask)


@persistent
def _invalidate(_scene, graph=None):
    if _cache and (graph is None or any(update.is_updated_geometry for update in graph.updates)):
        _cache.clear()


def _listen():
    global _handle
    _cache.clear()
    active = bool(_views or _boundaries) or any(_point_views.values())
    if active and _handle is None:
        _handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), 'WINDOW', 'POST_VIEW')
    elif not active and _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        _handle = None


@persistent
def _reset(_unused):
    guide_presets.clear()
    _views.clear()
    _boundaries.clear()
    for views in _point_views.values():
        views.clear()
    _listen()


def _hooks():
    handlers = bpy.app.handlers
    return ((handlers.load_pre, _reset), (handlers.depsgraph_update_post, _invalidate),
            (handlers.undo_pre, _invalidate), (handlers.redo_pre, _invalidate))


class CURVE_OT_axismeld_surface_origin(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_origin'
    bl_label = 'Surface Origin Curves'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return allowed(context)

    @classmethod
    def register(cls):
        for hooks, fn in _hooks():
            if fn not in hooks:
                hooks.append(fn)

    @classmethod
    def unregister(cls):
        _reset(None)
        for hooks, fn in _hooks():
            if fn in hooks:
                hooks.remove(fn)

    def execute(self, context):
        _views.symmetric_difference_update({_key(context)})
        _listen()
        context.area.tag_redraw()
        return {'FINISHED'}


class CURVE_OT_axismeld_surface_points(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_points'
    bl_label = 'NURBS Surface Points'
    bl_options = {'INTERNAL'}

    patch_centers: bpy.props.BoolProperty(name='Patch Centers', default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return in_maya(context) and (
            any(_key(context) in views for views in _point_views.values()) or _can_sample(context))

    def execute(self, context):
        centers = self.patch_centers
        if not point_allowed(context, centers):
            return {'CANCELLED'}
        key = _key(context)
        views = _point_views[centers]
        if key in views:
            views.remove(key)
        else:
            spline = _point_spline(context.active_object)
            if not _positions(spline, centers):
                self.report({'WARNING'}, 'Requires a fully visible open NURBS surface with valid knots and weights')
                return {'CANCELLED'}
            views.add(key)
        _listen()
        context.area.tag_redraw()
        return {'FINISHED'}


classes = (CURVE_OT_axismeld_surface_origin, CURVE_OT_axismeld_surface_points)
