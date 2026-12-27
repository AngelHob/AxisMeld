# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Transient Quad Draw feedback in the source WINDOW region only."""

from math import cos, isfinite, sin, tau

import bpy
from bpy.app.handlers import persistent
from mathutils import Vector

from .commands import PRESET_NAME
from .context_view import camera_hidden
from .parameter_draw import _line

_TOOL = 'builtin.axismeld_quad_draw'
_NAV = {'VIEW3D_OT_rotate', 'VIEW3D_OT_move', 'VIEW3D_OT_zoom', 'VIEW3D_OT_dolly',
        'VIEW3D_OT_view_roll', 'VIEW3D_OT_zoom_border', 'VIEW3D_OT_fly', 'VIEW3D_OT_walk',
        'VIEW3D_OT_navigate', 'VIEW3D_OT_axismeld_camera_tool'}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError, IndexError)
_views = {}
_handle = None


def _circle(n):
    return tuple((cos(i * tau / n), sin(i * tau / n)) for i in range(n + 1))


_DISC = _circle(12)
_BRUSH = _circle(64)


def _key(ctx):
    return (ctx.window.as_pointer(), ctx.area.as_pointer(), ctx.region.as_pointer())


def _source(ctx):
    from bl_ui.space_axismeld_layout import is_maya_panel
    view, rv, region = ctx.space_data, ctx.region_data, ctx.region
    if (ctx.mode != 'EDIT_MESH' or not rv or rv.use_clip_planes or region.type != 'WINDOW' or
            ctx.area.type != 'VIEW_3D' or view != ctx.area.spaces.active or
            not view.overlay.show_overlays or not view.show_object_viewport_mesh or
            not is_maya_panel(ctx) or ctx.window_manager.keyconfigs.active.name != PRESET_NAME or
            ctx.window_manager.is_interface_locked or ctx.screen.is_animation_playing or
            ctx.window.workspace != ctx.workspace or ctx.window.scene != ctx.scene or
            ctx.window.view_layer != ctx.view_layer or
            any(op.bl_idname in _NAV for op in ctx.window.modal_operators)):
        return None
    tool = ctx.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
    obj = ctx.edit_object
    if (not tool or tool.idname != _TOOL or not obj or obj.type != 'MESH' or
            obj != ctx.view_layer.objects.active or obj.mode != 'EDIT' or not obj.data.is_editmode or
            camera_hidden(ctx, obj) or not obj.visible_get(view_layer=ctx.view_layer, viewport=view) or
            tuple(ctx.objects_in_mode) != (obj,)):
        return None
    return (ctx.workspace.session_uid, ctx.screen.session_uid, ctx.scene.session_uid,
            ctx.view_layer.as_pointer(), view.as_pointer(), rv.as_pointer(), tool.as_pointer(),
            obj.session_uid, obj.data.session_uid, tuple(map(tuple, obj.matrix_world)),
            region.width, region.height, tuple(map(tuple, rv.perspective_matrix)))


def _project(ctx, dots, lines, faces, active, brush, square):
    matrix = ctx.region_data.perspective_matrix
    w, h = ctx.region.width * 0.5, ctx.region.height * 0.5

    def point(p):
        x, y, z, t = matrix @ Vector((p[0], p[1], p[2], 1.0))
        if t > 1e-7 and -t <= z <= t and isfinite(x) and isfinite(y) and isfinite(t):
            return (w * (1.0 + x / t), h * (1.0 + y / t), 0.0)
        return None

    def points(items):
        return tuple(pos for p in items if (pos := point(p)) is not None)

    edges, triangles = [], []
    for pair in lines:
        a, b = pair
        segment = points((a, b))
        if len(segment) == 2:
            edges.extend(segment)
    for face in faces:
        corners = tuple(face)
        if len(corners) not in (3, 4):
            continue
        polygon = points(corners)
        if len(polygon) == len(corners):
            triangles.extend(polygon[:3])
            if len(polygon) == 4:
                triangles.extend((polygon[0], polygon[2], polygon[3]))
    ring = ()
    if brush is not None:
        x, y, r = map(float, brush)
        if r > 0 and all(map(isfinite, (x, y, r))):
            ring = tuple((x + r * a, y + r * b, 0.0) for a, b in _BRUSH)
    if square is not None:
        x, y, size = map(float, square)
        radius = size * 0.5
        if size > 0 and all(map(isfinite, (x, y, size))):
            ring = tuple((x + a * radius, y + b * radius, 0.0)
                         for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1), (-1, -1)))
    return points(dots), edges, triangles, points(active), ring


def _fill(vertices, color):
    if vertices:
        import gpu
        from gpu_extras.batch import batch_for_shader
        shader = gpu.shader.from_builtin('UNIFORM_COLOR')
        batch = batch_for_shader(shader, 'TRIS', {'pos': vertices})
        shader.bind()
        shader.uniform_float('color', color)
        batch.draw(shader)


def _discs(points, radius, color):
    vertices = []
    for center in points:
        x, y, _ = center
        prev = (x + radius, y, 0.0)
        for a, b in _DISC[1:]:
            current = (x + radius * a, y + radius * b, 0.0)
            vertices.extend((center, prev, current))
            prev = current
    _fill(vertices, color)


def _paint(data, erase, scale, tri_fill=False):
    import gpu
    dots, edges, triangles, active, ring = data
    rgb = (1.0, 0.09, 0.045) if erase else (0.13, 1.0, 0.32)
    if tri_fill and not erase:
        rgb = (0.68, 0.24, 1.0)
    color = (*rgb, 1.0)
    hot = (1.0, 0.40, 0.26, 1.0) if erase else (1.0, 0.80, 0.18, 1.0)
    blend = gpu.state.blend_get()
    depth = gpu.state.depth_test_get()
    write = gpu.state.depth_mask_get()
    try:
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_mask_set(False)
        gpu.state.depth_test_set('NONE')
        _fill(triangles, (*rgb, 0.29))
        _line(edges, color, 1.8 * scale, 'LINES')
        _discs(dots, 3.5 * scale, color)
        _discs(active, 5.0 * scale, hot)
        _line(ring, color, 1.5 * scale)
    finally:
        gpu.state.depth_test_set(depth)
        gpu.state.depth_mask_set(write)
        gpu.state.blend_set(blend)

def _detach_if_empty():
    global _handle
    if not _views and _handle is not None:
        handle, _handle = _handle, None
        try:
            bpy.types.WindowManager.draw_cursor_remove(handle)
        except _ERRORS:
            pass


def _draw(xy):
    # WM draws cursors only over the active region. Observe region changes
    # even when the Quad Draw keymap no longer receives mouse motion.
    ctx = bpy.context
    try:
        key = _key(ctx)
    except _ERRORS:
        return
    for old in tuple(_views):
        if old[0] == key[0] and old != key:
            del _views[old]
    entry = _views.get(key)
    if entry is not None:
        source, data, erase, tri_fill = entry
        try:
            region = ctx.region
            if (0 <= xy[0] - region.x < region.width and 0 <= xy[1] - region.y < region.height and
                    _source(ctx) == source):
                import gpu
                # Cursor callbacks draw in window pixels, unlike POST_PIXEL.
                with gpu.matrix.push_pop():
                    gpu.matrix.translate((region.x, region.y, 0.0))
                    _paint(data, erase, ctx.preferences.system.ui_scale, tri_fill)
                return
        except _ERRORS:
            pass
        _views.pop(key, None)
    # Never unlink the current cursor inside WM's draw loop.
    if not _views and not bpy.app.timers.is_registered(_detach_if_empty):
        bpy.app.timers.register(_detach_if_empty, first_interval=0.0)


def _prune(ctx):
    # Only when a new region is first used. Closed windows/regions cannot redraw.
    live = {(win.as_pointer(), area.as_pointer(), region.as_pointer())
            for win in ctx.window_manager.windows if win.screen
            for area in win.screen.areas if area.type == 'VIEW_3D'
            for region in area.regions if region.type == 'WINDOW'}
    for key in _views.keys() - live:
        del _views[key]


def show(context, *, dots=(), lines=(), faces=(), active=(), erase=False, brush=None, square=None,
         tri_fill=False):
    """Replace this region's preview. Input geometry is world-space, brush is in pixels."""
    global _handle
    try:
        source = _source(context)
        if source is None:
            clear(context)
            return
        data = _project(context, dots, lines, faces, active, brush, square)
        if not any(data):
            clear(context)
            return
        key = _key(context)
        if _views and key not in _views:
            _prune(context)
        if _handle is None:
            # Leave optional space/region filters unset so departure also clears the snapshot.
            _handle = bpy.types.WindowManager.draw_cursor_add(_draw, ())
        _views[key] = source, data, bool(erase), bool(tri_fill)
        context.region.tag_redraw()
        return bool(data[2])
    except _ERRORS:
        clear(context)


def clear(context):
    """Drop only the caller's region, even if its tool or active mesh has changed."""
    try:
        if _views.pop(_key(context), None) is not None:
            context.region.tag_redraw()
    except _ERRORS:
        pass
    _detach_if_empty()


def clear_all():
    pending = set(_views)
    _views.clear()
    if bpy.app.timers.is_registered(_detach_if_empty):
        bpy.app.timers.unregister(_detach_if_empty)
    _detach_if_empty()
    if not pending:
        return
    try:
        for win in bpy.context.window_manager.windows:
            if win.screen:
                for area in win.screen.areas:
                    for region in area.regions:
                        if (win.as_pointer(), area.as_pointer(), region.as_pointer()) in pending:
                            region.tag_redraw()
    except _ERRORS:
        pass


@persistent
def _reset(*_args):
    clear_all()


def _hooks():
    handlers = bpy.app.handlers
    return handlers.load_pre, handlers.undo_pre, handlers.redo_pre


def register():
    for hooks in _hooks():
        if _reset not in hooks:
            hooks.append(_reset)


def unregister():
    clear_all()
    for hooks in _hooks():
        if _reset in hooks:
            hooks.remove(_reset)
