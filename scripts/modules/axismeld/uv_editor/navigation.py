# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Frame visible UVs and revisit native pan/zoom positions, separately from mesh undo."""
from math import isclose, isfinite
from time import monotonic

import bpy

from . import can_edit
from .geometry import bounds, mesh_busy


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


def navigate(context, key, value):
    from . import display
    history = display.state(context).get('history')
    if key != 'view_all':
        return history.jump(context, key) if history else {'CANCELLED'}
    sample = _position(context)
    from . import visual
    ready = not mesh_busy(context) if context.mode == 'OBJECT' else can_edit(context)
    if not sample or not ready:
        return bpy.ops.image.view_all('EXEC_REGION_WIN', False, fit_view=True)
    current, size = sample
    with visual.preview_maps(context, visual.objects(context)) as meshes:
        if not any(m.faces for m in meshes):
            return bpy.ops.image.view_all('EXEC_REGION_WIN', False, fit_view=True)
        low, high = bounds(m.co(l) for m in meshes for l in m.loops)
    if not all(isfinite(v) for v in (*low, *high)):
        return {'CANCELLED'}
    left, bottom, right, top = visible_bounds(context)
    region = context.region
    screen = (right - left, top - bottom)
    delta = ((region.width - left - right) * .5, (region.height - bottom - top) * .5)
    span = high - low
    fit = min((p / (v * s) for p, v, s in zip(screen, span, size) if v > 0), default=current[0])
    zoom = max(.004, min(800., .9 * fit))
    center = tuple(c + d / (zoom * s) for c, d, s in zip((high + low) * .5, delta, size))
    if history:
        history.last = 0.
    return _move(context, current, (zoom, *center), size)


VIEWS = dict.fromkeys(('view_all', 'view_back', 'view_forward'), navigate)
