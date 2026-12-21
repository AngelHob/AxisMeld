# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Region-local Append to Polygon feedback. No geometry or event ownership."""

from math import hypot, isfinite

import bpy
from bpy.app.handlers import persistent
from mathutils import Vector

from .commands import PRESET_NAME
from .context_view import camera_hidden
from .parameter_draw import _line
from .quad_preview import _NAV, _discs, _fill

_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, ArithmeticError, IndexError)
_views = {}
_handle = None


def _source(ctx):
    from bl_ui.space_axismeld_layout import is_maya_panel
    view, rv, region = ctx.space_data, ctx.region_data, ctx.region
    if (ctx.mode != 'EDIT_MESH' or ctx.area.type != 'VIEW_3D' or region.type != 'WINDOW' or
            not rv or rv.use_clip_planes or view != ctx.area.spaces.active or
            not view.overlay.show_overlays or not view.show_object_viewport_mesh or
            not is_maya_panel(ctx) or ctx.window_manager.keyconfigs.active.name != PRESET_NAME or
            ctx.window_manager.is_interface_locked or ctx.screen.is_animation_playing or
            ctx.window.workspace != ctx.workspace or ctx.window.scene != ctx.scene or
            ctx.window.view_layer != ctx.view_layer or
            any(op.bl_idname in _NAV for op in ctx.window.modal_operators)):
        return None
    tool = ctx.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
    obj = ctx.edit_object
    if (not tool or tool.idname != 'builtin.axismeld_append' or not obj or obj.type != 'MESH' or
            obj != ctx.view_layer.objects.active or not obj.data.is_editmode or
            tuple(ctx.objects_in_mode) != (obj,) or camera_hidden(ctx, obj) or
            not obj.visible_get(view_layer=ctx.view_layer, viewport=view)):
        return None
    return (ctx.area.as_pointer(), region.as_pointer(), ctx.workspace.session_uid,
            ctx.screen.session_uid, ctx.scene.session_uid, ctx.view_layer.as_pointer(),
            view.as_pointer(), rv.as_pointer(), tool.as_pointer(), obj.session_uid,
            obj.data.session_uid, tuple(map(tuple, obj.matrix_world)), region.width,
            region.height, tuple(map(tuple, rv.perspective_matrix)))


def _project(ctx, borders, path, triangles, hover, active, editing):
    matrix = ctx.region_data.perspective_matrix @ ctx.edit_object.matrix_world
    w, h = ctx.region.width * 0.5, ctx.region.height * 0.5
    cache = {}

    def point(p):
        key = tuple(p)
        if key not in cache:
            x, y, z, t = matrix @ Vector((*key, 1.0))
            cache[key] = ((w * (1 + x / t), h * (1 + y / t), 0.0)
                          if t > 1e-7 and -t <= z <= t and isfinite(x) and isfinite(y) and isfinite(t)
                          else None)
        return cache[key]

    def batch(items, count):
        result = []
        for item in items:
            vertices = tuple(map(point, item))
            if len(vertices) == count and None not in vertices:
                result.extend(vertices)
        return result

    placed = tuple(map(point, path))
    candidate = tuple(map(point, hover))
    corners = placed if editing else placed + candidate
    segments = []
    for a, b in zip(corners, corners[1:]):
        if a and b:
            segments.extend((a, b))
    close = ()
    if len(corners) >= 3 and corners[-1] and corners[0]:
        close = (corners[-1], corners[0])
    first = corners[:2] if len(corners) >= 2 and all(corners[:2]) else ()
    return (batch(borders, 2), batch(triangles, 3), segments, close, first,
            tuple(p for p in placed if p), tuple(p for p in candidate if p),
            point(active) if active is not None else None)


def _arrow(edge, scale):
    a, b = edge
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = hypot(dx, dy)
    if length < 9 * scale:
        return ()
    size = min(10 * scale, length * 0.38)
    x, y = (a[0] + b[0]) * 0.5, (a[1] + b[1]) * 0.5
    u, v = dx * size / length, dy * size / length
    return ((x + u * 0.6, y + v * 0.6, 0.0),
            (x - u * 0.4 - v * 0.55, y - v * 0.4 + u * 0.55, 0.0),
            (x - u * 0.4 + v * 0.55, y - v * 0.4 - u * 0.55, 0.0))


def _dashes(edge, scale):
    a, b = edge
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = hypot(dx, dy)
    if length < 12 * scale:
        return edge if length else ()
    # Keep both ends symmetric and bound the batch for near-plane projections.
    count = min(512, max(2, round(length / (10 * scale))))
    return tuple((a[0] + dx * t, a[1] + dy * t, 0.0)
                 for i in range(count)
                 for t in ((i + 0.2) / count, (i + 0.8) / count))


def _drag_handle(active, color, scale):
    x, y, _ = active
    outline = (0.08, 0.08, 0.08, 1.0)
    # Screen-space movement cue. Keep all four tips clear of the center dot.
    for tint, base, tip, width in ((outline, 9, 19, 6), (color, 10, 17, 4)):
        triangles = []
        for u, v in ((scale, 0), (0, scale), (-scale, 0), (0, -scale)):
            triangles.extend(((x + u * tip, y + v * tip, 0.0),
                              (x + u * base - v * width, y + v * base + u * width, 0.0),
                              (x + u * base + v * width, y + v * base - u * width, 0.0)))
        _fill(triangles, tint)
    _discs((active,), 7.0 * scale, outline)
    _discs((active,), 6.0 * scale, color)


def _paint(data, valid, editing, scale):
    import gpu
    borders, triangles, segments, close, first, placed, hover, active = data
    rgb = (0.16, 1.0, 0.37) if valid else (1.0, 0.12, 0.07)
    hot = (1.0, 0.76, 0.12, 1.0) if valid else (1.0, 0.37, 0.24, 1.0)
    blend, depth, write = gpu.state.blend_get(), gpu.state.depth_test_get(), gpu.state.depth_mask_get()
    try:
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('NONE')
        gpu.state.depth_mask_set(False)
        _fill(triangles, (*rgb, 0.24))
        _line(borders, (0.12, 0.76, 1.0, 0.84), 3.0 * scale, 'LINES')
        if close:
            _line(_dashes(close, scale), (*rgb, 0.78), 1.4 * scale, 'LINES')
        _line(segments, (*rgb, 1.0), 2.4 * scale, 'LINES')
        if first:
            _fill(_arrow(first, scale), hot)
        _discs(placed, (4.0 if editing else 3.3) * scale, (*rgb, 1.0))
        _discs(hover, 4.6 * scale, hot)
        if active and editing:
            _drag_handle(active, hot, scale)
        elif active:
            _discs((active,), 6.3 * scale, (0.08, 0.08, 0.08, 1.0))
            _discs((active,), 4.9 * scale, hot)
    finally:
        gpu.state.depth_mask_set(write)
        gpu.state.depth_test_set(depth)
        gpu.state.blend_set(blend)


def _detach():
    global _handle
    if not _views and _handle is not None:
        handle, _handle = _handle, None
        try:
            bpy.types.WindowManager.draw_cursor_remove(handle)
        except _ERRORS:
            pass


def _detach_after_draw():
    # WM is iterating the paint cursors now. Unlink only after this draw completes.
    if not _views and not bpy.app.timers.is_registered(_detach):
        bpy.app.timers.register(_detach, first_interval=0.0)


def _draw(xy):
    ctx = bpy.context
    if not ctx.window:
        return
    key = ctx.window.as_pointer()
    # A closed window never draws again. Unlink the cursor only after WM finishes drawing.
    if len(_views) > 1 or key not in _views:
        for stale in _views.keys() - {w.as_pointer() for w in ctx.window_manager.windows}:
            del _views[stale]
    entry = _views.get(key)
    if entry is None:
        _detach_after_draw()
        return
    source, data, valid, editing, _owner = entry
    try:
        region = ctx.region
        if (0 <= xy[0] - region.x < region.width and 0 <= xy[1] - region.y < region.height and
                _source(ctx) == source):
            import gpu
            with gpu.matrix.push_pop():
                gpu.matrix.translate((region.x, region.y, 0.0))
                _paint(data, valid, editing, ctx.preferences.system.ui_scale)
            return
    except _ERRORS:
        pass
    _views.pop(key, None)
    _detach_after_draw()


def show(context, *, borders=(), path=(), triangles=(), hover=(), active=None, valid=True, editing=False,
         owner=None):
    """Replace the active region's preview with object-local geometry from this event."""
    global _handle
    try:
        source = _source(context)
        if source is None:
            clear(context)
            return
        data = _project(context, borders, path, triangles, hover, active, editing)
        if not any(data):
            clear(context)
            return
        key = context.window.as_pointer()
        if _views and key not in _views:
            for stale in _views.keys() - {w.as_pointer() for w in context.window_manager.windows}:
                del _views[stale]
        if _handle is None:
            # Observe departure into other editors and headers as well.
            _handle = bpy.types.WindowManager.draw_cursor_add(_draw, ())
        _views[key] = source, data, bool(valid), bool(editing), owner
        context.region.tag_redraw()
    except _ERRORS:
        clear(context)


def clear_stroke(context, window_key, owner):
    # Cancellation can run after the source area vanished or another stroke replaced it.
    entry = _views.get(window_key)
    if not entry or entry[4] != owner:
        return
    del _views[window_key]
    _detach()
    try:
        if (context.window.as_pointer() == window_key and
                entry[0][:2] == (context.area.as_pointer(), context.region.as_pointer())):
            context.region.tag_redraw()
    except _ERRORS:
        pass


def clear(context):
    try:
        key = context.window.as_pointer()
        entry = _views.get(key)
        if entry and entry[0][:2] == (context.area.as_pointer(), context.region.as_pointer()):
            del _views[key]
            context.region.tag_redraw()
    except _ERRORS:
        pass
    _detach()


@persistent
def clear_all(*_args):
    pending = set(_views)
    _views.clear()
    if bpy.app.timers.is_registered(_detach):
        bpy.app.timers.unregister(_detach)
    _detach()
    if pending:
        try:
            for window in bpy.context.window_manager.windows:
                if window.as_pointer() in pending and window.screen:
                    for area in window.screen.areas:
                        if area.type == 'VIEW_3D':
                            area.tag_redraw()
        except _ERRORS:
            pass
