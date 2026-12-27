# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Frame visible UVs and revisit native pan/zoom positions, separately from mesh undo."""
from itertools import chain
from math import isclose, isfinite
from time import monotonic

import bpy

from . import can_edit
from .geometry import bounds, maps, mesh_busy


def visible_bounds(context, scale=1.):
    # Overlay regions share the WINDOW area. Exclude the sidebar and toolbars.
    win = context.region
    left, bottom, right, top = 0, 0, win.width, win.height
    for region in context.area.regions:
        if region.width <= 1 or region.height <= 1 or region == win:
            continue
        x, y = region.x - win.x, region.y - win.y
        if region.type in {'TOOLS', 'UI'}:
            if x < win.width / 2:
                left = max(left, x + region.width)
            else:
                right = min(right, x)
        elif region.type in {'TOOL_HEADER', 'HEADER'}:
            if y < win.height / 2:
                bottom = max(bottom, y + region.height)
            else:
                top = min(top, y)
    return tuple(x / scale for x in (left, bottom, right, top))


def _position(context):
    region = context.region
    w, h = region.width, region.height
    zoom = context.space_data.zoom_percentage * .01
    a = region.view2d.region_to_view(0, 0)
    b = region.view2d.region_to_view(w, h)
    if not zoom or any(y <= x for x, y in zip(a, b)):
        return None
    center = tuple((x + y) * .5 for x, y in zip(a, b))
    # Measure the displayed pixels per tile. This includes image aspect and
    # Blender's default size for editing without a texture.
    size = tuple(n / ((y - x) * zoom) for n, x, y in zip((w, h), a, b))
    if all(isfinite(v) for v in (*center, *size, zoom)) and min(size) > 0:
        return (zoom, *center), size
    return None


def _move(context, current, target, size):
    zoom, *center = target
    offset = tuple((p - q) * s for p, q, s in zip(center, current[1:], size))
    result = bpy.ops.image.view_pan('EXEC_REGION_WIN', False, offset=offset)
    if 'FINISHED' in result:
        context.space_data.zoom_percentage = zoom * 100
        context.region.tag_redraw()
    return result


class History:
    """Store plain coordinates only. Coalesce a continuous gesture into one step."""
    def __init__(self):
        self.image = None
        self.steps = []
        self.index = -1
        self.last = 0.

    def record(self, context):
        sample = _position(context)
        if not sample:
            return
        current, _ = sample
        from .image_view import source_image
        image = source_image(context.space_data)
        uid = image.session_uid if image else 0
        if self.image != uid:
            self.image, self.steps, self.index = uid, [], -1
        if self.steps and all(isclose(x, y, abs_tol=1.e-6, rel_tol=1.e-6)
                              for x, y in zip(self.steps[self.index], current)):
            return
        now = monotonic()
        del self.steps[self.index + 1:]
        if self.index > 0 and now - self.last < .25:
            self.steps[-1] = current
        else:
            self.steps.append(current)
            self.steps = self.steps[-32:]
            self.index = len(self.steps) - 1
        self.last = now

    def available(self, key):
        if key == 'view_back':
            return self.index > 0
        return 0 <= self.index < len(self.steps) - 1

    def jump(self, context, key):
        if not self.available(key):
            return {'CANCELLED'}
        target = self.index + (-1 if key == 'view_back' else 1)
        sample = _position(context)
        if not sample:
            return {'CANCELLED'}
        current, size = sample
        result = _move(context, current, self.steps[target], size)
        if 'FINISHED' in result:
            self.index, self.last = target, 0.
        return result


def _object_bounds(context):
    """Read only UV and face visibility arrays, one shared data-block at a time."""
    import numpy as np
    from mathutils import Vector

    from .visual import objects

    low = high = None
    for obj in objects(context):
        mesh = obj.data
        coords = np.empty((len(mesh.loops), 2), dtype=np.float32)
        mesh.uv_layers.active.uv.foreach_get('vector', coords.ravel())
        if '.hide_poly' in mesh.attributes:
            hidden = np.empty(len(mesh.polygons), dtype=bool)
            mesh.polygons.foreach_get('hide', hidden)
            if hidden.any():
                counts = np.empty(len(hidden), dtype=np.int32)
                mesh.polygons.foreach_get('loop_total', counts)
                coords = coords[np.repeat(~hidden, counts)]
        if len(coords):
            lo, hi = coords.min(axis=0), coords.max(axis=0)
            low = lo if low is None else np.minimum(low, lo)
            high = hi if high is None else np.maximum(high, hi)
    return (Vector(low), Vector(high)) if low is not None else None


def frame_bounds(context, selected):
    if context.mode == 'OBJECT':
        return _object_bounds(context)
    meshes = maps(context)
    # Resolve selection across *all* edited meshes before falling back. A mesh
    # with no selected UVs must not expand the frame of a different mesh.
    if selected:
        chosen = (m.co(loop) for m in meshes for f in m.faces for loop in f.loops if m.vertex(loop))
        first = next(chosen, None)
        if first is not None:
            return bounds(chain((first,), chosen))
    if any(m.faces for m in meshes):
        return bounds(m.co(loop) for m in meshes for f in m.faces for loop in f.loops)
    return None


FRAME_ACTIONS = {'view_all', 'view_selected'}


def navigate(context, key, value):
    from . import display
    history = display.state(context).get('history')
    if key not in FRAME_ACTIONS:
        return history.jump(context, key) if history else {'CANCELLED'}
    sample = _position(context)
    ready = not mesh_busy(context) if context.mode == 'OBJECT' else can_edit(context)
    box = frame_bounds(context, key == 'view_selected') if sample and ready else None
    if box is None:
        return bpy.ops.image.view_all('EXEC_REGION_WIN', False, fit_view=True)
    current, size = sample
    low, high = box
    if not all(isfinite(v) for v in (*low, *high)):
        return {'CANCELLED'}
    left, bottom, right, top = visible_bounds(context)
    region = context.region
    screen = (right - left, top - bottom)
    if min(screen) <= 0:
        return {'CANCELLED'}
    delta = ((region.width - left - right) * .5, (region.height - bottom - top) * .5)
    span = high - low
    fit = min((p / (v * s) for p, v, s in zip(screen, span, size) if v > 0), default=current[0])
    zoom = max(.004, min(800., .9 * fit)) if any(span) else current[0]
    center = tuple(c + d / (zoom * s) for c, d, s in zip((high + low) * .5, delta, size))
    if history:
        history.last = 0.
    return _move(context, current, (zoom, *center), size)


VIEWS = dict.fromkeys((*FRAME_ACTIONS, 'view_back', 'view_forward'), navigate)
