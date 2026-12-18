# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Draw the first two parameter lines of an active evaluated NURBS surface."""

from math import isfinite

import bpy
from bpy.app.handlers import persistent

from .polygon_display import in_maya

COMMAND = 'display.surface_origin'
_views = set()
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


def state(context, command=COMMAND):
    if command == COMMAND and in_maya(context):
        return 'checkbox', _key(context) in _views
    return None


def allowed(context):
    return in_maya(context) and (_key(context) in _views or _target(context) is not None)


def _lines(obj, evaluated, u, v, close_u, close_v):
    if obj.mode == 'EDIT' and any(p.hide for p in obj.data.splines[0].points):
        return ()
    geometry = evaluated.evaluated_geometry()
    mesh = geometry.mesh
    if mesh is None or len(mesh.vertices) != u * v:
        return ()
    lines = []
    # DL_SURF stores all V samples for one U before advancing to the next U.
    for n, step, cyclic in ((u, v, close_u), (v, 1, close_v)):
        row = [tuple(mesh.vertices[i * step].co) for i in range(n)]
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
    if (not in_maya(context) or _key(context) not in _views or not context.region_data or
            context.region_data.use_clip_planes):
        return
    target = _target(context)
    graph = context.view_layer.depsgraph
    if not target or not graph:
        return
    obj, shape = target
    evaluated = obj.evaluated_get(graph)
    key = (_key(context), obj.session_uid, obj.data.session_uid, obj.mode, shape)
    if key not in _cache:
        if len(_cache) >= 8:
            _cache.clear()
        _cache[key] = _lines(obj, evaluated, *shape)
    rows = _cache[key]
    if not rows:
        return
    shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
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
            shader.bind()
            shader.uniform_float('viewportSize', gpu.state.viewport_get()[2:])
            shader.uniform_float('lineWidth', 2 * context.preferences.system.ui_scale)
            for row, color in zip(rows, ((1.0, 0.34, 0.05, 1.0), (0.02, 0.8, 1.0, 1.0))):
                shader.uniform_float('color', color)
                edges = [(i, i + 1) for i in range(len(row) - 1)]
                batch_for_shader(shader, 'LINES', {'pos': row}, indices=edges).draw(shader)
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
    if _views and _handle is None:
        _handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), 'WINDOW', 'POST_VIEW')
    elif not _views and _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, 'WINDOW')
        _handle = None


@persistent
def _reset(_unused):
    _views.clear()
    _listen()


def _hooks():
    handlers = bpy.app.handlers
    return ((handlers.load_pre, _reset), (handlers.depsgraph_update_post, _invalidate),
            (handlers.undo_pre, _invalidate), (handlers.redo_pre, _invalidate))


class AXISMELD_OT_surface_origin(bpy.types.Operator):
    bl_idname = 'axismeld.surface_origin'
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


classes = (AXISMELD_OT_surface_origin,)
