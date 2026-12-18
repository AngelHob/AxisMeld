# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Transient surface handles in a single captured viewport."""

from math import ceil

import bpy

from . import parameter_draw as draw

_AXES = {'U': (1.0, 0.31, 0.27, 1.0), 'V': (0.38, 0.95, 0.47, 1.0), 'NORMAL': draw._CYAN}
_DARK = (0.024, 0.027, 0.033, 0.94)
_ERRORS = (RuntimeError, ValueError, TypeError, ReferenceError, AttributeError, ArithmeticError)


def button_at(s, xy):
    return None if s.failed else draw.button_at(s, xy)


def guide_draw(s):
    import gpu
    if not draw._here(s, bpy.context):
        return
    depth, write = gpu.state.depth_test_get(), gpu.state.depth_mask_get()
    try:
        gpu.state.depth_mask_set(False)
        gpu.state.depth_test_set('NONE')
        gpu.state.program_point_size_set(True)
        for path, color in zip(s.lines or (), (draw._CYAN, draw._PALE)):
            if len(path) > 1:
                draw._line(path, color, 1.6 * s.scale)
        if s.hover is not None and not s.dragging:
            draw._points([s.hover], draw._PALE, 7 * s.scale)
        if s.center is None:
            return
        for key in sorted(s.handles, key=lambda k: k == s.mode):
            point = s.handles[key]
            selected = key == s.mode
            color = draw._GOLD if selected else _AXES[key]
            if point != s.center:
                draw._line([s.center, point], color, (3 if selected else 1.6) * s.scale)
            draw._points([point], color, (10 if selected else 7) * s.scale)
        draw._points([s.center], draw._GOLD if s.mode == 'POSITION' else draw._PALE, 9 * s.scale)
    except _ERRORS:
        s.buttons = ()
        s.failed = True
    finally:
        gpu.state.program_point_size_set(False)
        gpu.state.depth_mask_set(write)
        gpu.state.depth_test_set(depth)


def _bounds(ctx, pad):
    region = ctx.region
    left, right, bottom, top = 0, region.width, 0, region.height
    for part in ctx.area.regions:
        if part.width <= 1 or part.height <= 1:
            continue
        x, y = part.x - region.x, part.y - region.y
        end_x, end_y = x + part.width, y + part.height
        if end_x <= 0 or x >= region.width or end_y <= 0 or y >= region.height:
            continue
        if part.type in {'TOOLS', 'UI'}:
            if x <= 0:
                left = max(left, end_x)
            elif end_x >= region.width:
                right = min(right, x)
        elif part.type in {'HEADER', 'TOOL_HEADER', 'ASSET_SHELF', 'ASSET_SHELF_HEADER'}:
            if y + end_y < region.height:
                bottom = max(bottom, end_y)
            else:
                top = min(top, y)
    return left + pad, right - pad, bottom + pad, top - pad


def _controls(s, ctx, bounds):
    import blf
    from bl_ui.space_axismeld_layout import _t
    left, right, bottom, top = bounds
    width = right - left
    gap = max(1, round(2 * s.scale))
    pad = round(7 * s.scale)
    h = round(24 * s.scale)
    baseline = round(7 * s.scale)
    keys = ('POSITION', 'U', 'V', 'NORMAL', 'CONFIRM', 'CANCEL')
    titles = (_t(ctx, 'Position', '位置'), 'U', 'V', _t(ctx, 'Normal', '法线'),
              _t(ctx, 'Confirm', '确认'), _t(ctx, 'Cancel', '取消'))
    restrictions = []
    if s.locked:
        restrictions.append(_t(ctx, 'Fixed boundary', '固定边界'))
    if s.normal_only:
        restrictions.append(_t(ctx, 'Move along normal', '位置沿法线'))

    def size(text):
        return ceil(blf.dimensions(0, text)[0]) + 2 * pad

    status = '  ·  '.join(restrictions)
    if size(status) > width:
        status = '  '.join(filter(None, (_t(ctx, 'Fixed', '锁边') if s.locked else '',
                                        _t(ctx, 'P: N', '位置沿 N') if s.normal_only else '')))
    if status and size(status) > width:
        return bottom
    for labels in (titles, ('P', 'U', 'V', 'N', 'OK', 'Esc')):
        rows = [[]]
        used = 0
        for key, label in zip(keys, labels):
            w = max(h, size(label))
            if w > width:
                break
            if used + w > width:
                rows.append([])
                used = 0
            rows[-1].append((key, label, w))
            used += w + gap
        else:
            if (len(rows) + bool(status)) * (h + gap) <= top - bottom:
                break
    else:
        return bottom

    boxes = []
    y = bottom
    for row in reversed(rows):
        x = left + (width - sum(w for _, _, w in row) - gap * (len(row) - 1)) // 2
        for key, label, w in row:
            boxes.append((key, x, y, w, h))
            hover = not s.dragging and x <= s.pos[0] < x + w and y <= s.pos[1] < y + h
            bg = ((0.07, 0.24, 0.43, 1.0) if key == s.mode else
                  (0.16, 0.21, 0.28, 1.0) if hover else _DARK)
            draw._fill(x, y, w, h, bg)
            color = draw._GOLD if key == s.mode or (key == 'CONFIRM' and s.changed) else draw._PALE
            draw._text(x + (w - size(label)) // 2 + pad, y + baseline, label, color)
            x += w + gap
        y += h + gap
    s.buttons = tuple(boxes)
    if s.uv and y + h <= top:
        full = (status + '    ' if status else '') + f'U {s.uv[0]:.4f}    V {s.uv[1]:.4f}'
        if size(full) <= width:
            status = full
    if status:
        w = size(status)
        x = left + (width - w) // 2
        draw._fill(x, y, w, h, _DARK)
        draw._text(x + pad, y + baseline, status, draw._PALE)
        y += h + gap
    return y


def _labels(s, ctx, bounds, bottom):
    import blf
    left, right, _, top = bounds
    matrix = ctx.region_data.perspective_matrix
    taken = []
    pad, h = round(4 * s.scale), round(19 * s.scale)
    projected = {}
    for key, point in (('POSITION', s.center), *s.handles.items()):
        x, y, z, w = matrix @ point.to_4d()
        if not (w > 0 and max(abs(x), abs(y), abs(z)) <= w):
            continue
        u = round((x / w + 1) * ctx.region.width / 2)
        v = round((y / w + 1) * ctx.region.height / 2)
        if not (left <= u < right and bottom <= v < top):
            continue
        taken.append((u - pad, v - pad, u + pad, v + pad))
        if key != 'POSITION':
            projected[key] = (u, v)
    for key in sorted(projected, key=lambda k: k != s.mode):
        u, v = projected[key]
        letter = key[0]
        width = ceil(blf.dimensions(0, letter)[0]) + 2 * pad
        for a, b in ((u + 2 * pad, v - h // 2), (u - 2 * pad - width, v - h // 2),
                     (u - width // 2, v + 2 * pad), (u - width // 2, v - 2 * pad - h)):
            if a < left or b < bottom or a + width > right or b + h > top:
                continue
            if any(a < r and a + width > l and b < t and b + h > d for l, d, r, t in taken):
                continue
            taken.append((a, b, a + width, b + h))
            draw._fill(a, b, width, h, _DARK)
            draw._text(a + pad, b + pad, letter, draw._GOLD if key == s.mode else _AXES[key])
            break


def controls_draw(s):
    import blf
    import gpu
    ctx = bpy.context
    if not draw._here(s, ctx):
        return
    s.buttons = ()
    old, depth = gpu.state.blend_get(), gpu.state.depth_test_get()
    try:
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('NONE')
        blf.size(0, round(12 * s.scale))
        bounds = _bounds(ctx, round(7 * s.scale))
        bottom = _controls(s, ctx, bounds)
        if s.center is not None:
            _labels(s, ctx, bounds, bottom)
    except _ERRORS:
        s.buttons = ()
        s.failed = True
    finally:
        gpu.state.blend_set(old)
        gpu.state.depth_test_set(depth)
