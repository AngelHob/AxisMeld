# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""View-local feedback for transient NURBS parameters."""

import bpy

_TITLES = {
    'CURVE': ('Curve Point', '曲线点'), 'KNOT': ('Edit Point', '编辑点'),
    'SURFACE': ('Surface Point', '曲面点'), 'ISO_U': ('Isoparm U', '等参线 U'),
    'ISO_V': ('Isoparm V', '等参线 V'),
    'CURVE_ALL': ('Curve + Edit Points', '曲线点和编辑点'),
}
_BUTTONS = {
    'CURSOR': ('3D Cursor', '定位游标'), 'LOCATORS': ('Point Markers', '创建定位标记'),
    'MEASURE': ('Distance', '静态距离'), 'DUPLICATE': ('Duplicate Isoparm', '提取等参线'),
    'ISO_U': ('Fix U', '固定 U'), 'ISO_V': ('Fix V', '固定 V'),
}
_GOLD = (1.0, 0.58, 0.08, 1.0)
_PALE = (0.95, 0.97, 1.0, 1.0)
_CYAN = (0.15, 0.84, 1.0, 1.0)


def actions(mode, editing=False):
    if editing:
        return ('ISO_U', 'ISO_V') if mode.startswith('ISO_') else ('CURSOR',)
    return (('ISO_U', 'ISO_V', 'DUPLICATE') if mode.startswith('ISO_') else
            ('CURSOR', 'LOCATORS', 'MEASURE'))


def _here(s, ctx):
    return (not s.failed and ctx.region and ctx.region_data and
            ctx.region.as_pointer() == s.source[3] and ctx.region_data.as_pointer() == s.source[5] and
            ctx.space_data.as_pointer() == s.source[4] and ctx.window.as_pointer() == s.source[0])


def button_at(s, xy):
    return next((name for name, x, y, w, h in s.buttons
                 if x <= xy[0] < x + w and y <= xy[1] < y + h), None)


def _line(points, color, width, primitive='LINE_STRIP', *, batch=None):
    if not points:
        return
    import gpu
    from gpu_extras.batch import batch_for_shader
    shader = gpu.shader.from_builtin('POLYLINE_UNIFORM_COLOR')
    if batch is None:
        batch = batch_for_shader(shader, primitive, {'pos': points})
    shader.bind()
    shader.uniform_float('viewportSize', gpu.state.viewport_get()[2:])
    shader.uniform_float('lineWidth', width)
    shader.uniform_float('color', color)
    batch.draw(shader)
    return batch


def _points(points, color, size, *, batch=None):
    if not points:
        return
    import gpu
    from gpu_extras.batch import batch_for_shader
    shader = gpu.shader.from_builtin('POINT_UNIFORM_COLOR')
    if batch is None:
        batch = batch_for_shader(shader, 'POINTS', {'pos': points})
    shader.bind()
    shader.uniform_float('size', size)
    shader.uniform_float('color', color)
    batch.draw(shader)
    return batch


def guide_draw(s):
    import gpu
    ctx = bpy.context
    if not _here(s, ctx):
        return
    depth = gpu.state.depth_test_get()
    write = gpu.state.depth_mask_get()
    try:
        gpu.state.depth_mask_set(False)
        # Selected points and curves are foreground highlights; actual picking checks occlusion.
        gpu.state.depth_test_set('NONE')
        if s.lines:
            segments = [p for path in s.lines.values()
                        for pair in zip(path, path[1:]) for p in pair]
            _line(segments, _GOLD, 2 * s.scale, 'LINES')
        if s.hover_line:
            _line(s.hover_line, _CYAN, 2 * s.scale)
        gpu.state.program_point_size_set(True)
        if s.projector.knots:
            gpu.state.depth_test_set('LESS_EQUAL')
            _points(s.projector.knots, _CYAN, 5 * s.scale)
            gpu.state.depth_test_set('NONE')
        if s.selected:
            _points([r[3] for r in s.selected.values()], _GOLD, 8 * s.scale)
        if s.hover:
            _points([s.hover[3]], _PALE, 9 * s.scale)
    except (RuntimeError, ValueError, TypeError, ReferenceError, AttributeError):
        s.failed = True
    finally:
        gpu.state.program_point_size_set(False)
        gpu.state.depth_mask_set(write)
        gpu.state.depth_test_set(depth)


def _fill(x, y, w, h, color):
    import gpu
    from gpu_extras.batch import batch_for_shader
    shader = gpu.shader.from_builtin('UNIFORM_COLOR')
    verts = [(x, y), (x + w, y), (x, y + h), (x + w, y + h)]
    batch = batch_for_shader(shader, 'TRI_STRIP', {'pos': verts})
    shader.bind()
    shader.uniform_float('color', color)
    batch.draw(shader)


def _text(x, y, label, color):
    import blf
    blf.position(0, x, y, 0)
    blf.color(0, *color)
    blf.draw(0, label)


def _controls(s, context):
    import blf
    from bl_ui.space_axismeld_layout import _t
    scale = s.scale
    region = context.region
    blf.size(0, round(12 * scale))
    width = lambda label: blf.dimensions(0, label)[0]
    h = round(24 * scale)
    gap, pad = max(1, round(2 * scale)), round(8 * scale)
    available = region.width - pad * 2
    entries = [(op, _t(context, *_BUTTONS[op])) for op in actions(s.mode, s.editing)]
    desired = [round(width(label)) + 2 * pad for op, label in entries]
    rows = [[]]
    used = 0
    for (name, label), w in zip(entries, desired):
        if w > available:
            s.buttons = ()
            return
        if used and used + w > available:
            rows.append([])
            used = 0
        rows[-1].append((name, label, w))
        used += w + gap
    boxes = []
    y = pad
    for row in reversed(rows):
        x = (region.width - sum(w for _, _, w in row) - gap * (len(row) - 1)) // 2
        if y + h >= region.height:
            break
        for name, label, w in row:
            boxes.append((name, x, y, w, h))
            hover = x <= s.pos[0] < x + w and y <= s.pos[1] < y + h
            enabled = name in s.enabled or name.startswith('ISO_')
            bg = ((0.07, 0.24, 0.43, 1.0) if name == s.mode else
                  (0.16, 0.21, 0.28, 1.0) if hover and enabled else (0.043, 0.048, 0.057, 0.97))
            _fill(x, y, w, h, bg)
            _text(x + pad, y + round(7 * scale), label, _PALE if enabled else (0.51, 0.53, 0.57, 1.0))
            x += w + gap
        y += h + gap
    s.buttons = tuple(boxes)
    summary = _t(context, *_TITLES[s.mode]) + '  ' + str(len(s.selected))
    if s.distance:
        distance = _t(context, 'Distance ', '直线距离 ') + s.distance
        summary = summary + '    ' + distance if width(summary + '    ' + distance) + 2 * pad <= available else distance
    active = s.hover or (next(reversed(s.selected.values())) if s.selected else None)
    if active:
        values = f'    U {active[1]:.5f}'
        if s.mode == 'CURVE_ALL':
            values = '  ' + _t(context, *_TITLES[active[0]]) + values
        if s.mode not in {'CURVE', 'KNOT', 'CURVE_ALL'}:
            values += f'    V {active[2]:.5f}'
        if width(summary + values) + 2 * pad <= available:
            summary += values
    w = round(width(summary)) + 2 * pad
    if w <= available and y + h < region.height:
        x = (region.width - w) // 2
        _fill(x, y, w, h, (0.024, 0.027, 0.033, 0.90))
        _text(x + pad, y + round(7 * scale), summary, _PALE)


def controls_draw(s):
    import gpu
    ctx = bpy.context
    if not _here(s, ctx):
        return
    old, depth = gpu.state.blend_get(), gpu.state.depth_test_get()
    try:
        gpu.state.blend_set('ALPHA')
        gpu.state.depth_test_set('NONE')
        if s.anchor is not None and s.mode in {'KNOT', 'CURVE_ALL'}:
            x, y = s.anchor
            u, v = s.pos
            _line([(x, y, 0), (x, v, 0), (u, v, 0), (u, y, 0), (x, y, 0)], _CYAN, s.scale)
        _controls(s, ctx)
    except (RuntimeError, ValueError, TypeError, ReferenceError, AttributeError):
        s.failed = True
    finally:
        gpu.state.blend_set(old)
        gpu.state.depth_test_set(depth)
