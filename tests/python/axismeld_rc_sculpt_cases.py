# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Effect and undo of real viewport strokes on a disposable, registered mesh."""

from statistics import median

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector
from axismeld import menubar_runtime as menu, sculpt_brushes


def _state(ctx):
    obj = ctx.active_object
    assert ctx.mode == 'SCULPT' and obj.name == 'RC Stroke Grid'
    mesh = obj.data
    coords = tuple(v.co[:] for v in mesh.vertices)
    layer = mesh.attributes.get('.sculpt_mask')
    values = tuple(i.value for i in layer.data) if layer else (0.0,) * len(coords)
    assert len(values) == len(coords) and all(0.0 <= a <= 1.0 for a in values)
    return coords, values


def _same(current, expected):
    for a, b in zip(current, expected, strict=True):
        if a != b:
            if isinstance(a[0], tuple):
                delta = max(abs(u-v) for p, q in zip(a, b, strict=True) for u, v in zip(p, q, strict=True))
            else:
                delta = max(abs(p-q) for p, q in zip(a, b, strict=True))
            assert delta < 0.000002, delta


def _brush(api, command, radius):
    ctx = bpy.context
    with api['view']():
        before = _state(ctx)
        token = menu.source_token(ctx)
        ok, reason = menu.available(ctx, 'command', command, token)
        assert ok, reason
        assert menu.run(ctx, 'command', command, token) == {'FINISHED'}
    yield from api['wait'](9)
    with api['view']():
        assert sculpt_brushes.active(ctx, command)
        _same(_state(ctx), before)
        settings = ctx.tool_settings.sculpt
        brush = settings.brush
        ups = settings.unified_paint_settings
        ups.use_unified_size = True
        ups.size = radius
        ups.use_unified_strength = True
        ups.strength = 1.0 if command == 'sculpt.freeze' else 0.45
        brush.use_pressure_strength = False
        brush.use_pressure_size = False
        if command == 'sculpt.freeze':
            # Keep a plateau of exactly 1 and a softer outer band within one stroke.
            brush.hardness = 0.45
            brush.use_space_attenuation = False
            brush.spacing = 4
        api['log']('RC_STROKE_BRUSH', command, brush.name, ups.size, ups.strength, brush.stroke_method)
    yield from api['wait'](4)


def _stroke(api, origin, offset, invert=False):
    put, wait = api['put'], api['wait']
    x, y = origin
    points = [(x + offset + i, y) for i in range(-9, 10, 2)]
    put('MOUSEMOVE', 'NOTHING', points[0], ctrl=invert)
    yield from wait(4)
    put('LEFTMOUSE', 'PRESS', points[0], ctrl=invert)
    yield from wait(3)
    for point in points[1:]:
        put('MOUSEMOVE', 'NOTHING', point, ctrl=invert)
        yield from wait(2)
    put('LEFTMOUSE', 'RELEASE', points[-1], ctrl=invert)
    yield from wait(8)
    put('MOUSEMOVE', 'NOTHING', (x + 175, y + 20))
    yield from wait(4)


def _strokes(api, *, first_only=False):
    ctx = bpy.context
    log, wait = api['log'], api['wait']
    center = Vector((12, 12, 0))
    with api['view']():
        ctx.preferences.view.smooth_view = 0
        assert bpy.ops.mesh.primitive_grid_add(x_subdivisions=160, y_subdivisions=160, size=6,
                                              location=center) == {'FINISHED'}
        obj = ctx.active_object
        obj.name = 'RC Stroke Grid'
        obj.data.use_mirror_x = obj.data.use_mirror_y = obj.data.use_mirror_z = False
        assert bpy.ops.ed.undo_push(message='RC Registered sculpt grid') == {'FINISHED'}
        assert bpy.ops.object.mode_set('EXEC_DEFAULT', True, mode='SCULPT') == {'FINISHED'}
        rv = ctx.region_data
        rv.view_perspective = 'ORTHO'
        rv.view_rotation = Quaternion((1, 0, 0, 0))
        rv.view_location = center
        rv.view_distance = 7.5
    yield from wait(14)
    with api['view']():
        xy = location_3d_to_region_2d(ctx.region, ctx.region_data, center)
        x, y = round(ctx.region.x + xy.x), round(ctx.region.y + xy.y)
        assert 170 < xy.x < ctx.region.width - 170 and 170 < xy.y < ctx.region.height - 170
        log('RC_STROKE_VIEW', x, y, ctx.region.width, ctx.region.height)
        initial_index = ctx.window_manager.undo_stack.active_index
        plain = _state(ctx)
        assert not any(plain[1])
    yield from _brush(api, 'sculpt.freeze', 48)
    yield from _stroke(api, (x, y), -40)
    with api['view']():
        frozen = _state(ctx)
        assert frozen[0] == plain[0]
        full = [i for i, a in enumerate(frozen[1]) if a == 1]
        partial = [i for i, a in enumerate(frozen[1]) if 0.25 <= a <= 0.85]
        log('RC_STROKE_MASK', len(full), len(partial), sum(frozen[1]), max(frozen[1]))
        assert full and partial
    if first_only:
        yield from api['tap']('Z', ctrl=True, count=10)
        with api['view']():
            log('RC_STROKE_FIRST_UNDO', ctx.mode, ctx.active_object.name,
                ctx.window_manager.undo_stack.active_index, initial_index)
            _same(_state(ctx), plain)
            assert ctx.window_manager.undo_stack.active_index == initial_index
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        return
    yield from _brush(api, 'sculpt.bulge', 114)
    yield from _stroke(api, (x, y), 0)
    with api['view']():
        shaped = _state(ctx)
        assert shaped[1] == frozen[1]
        assert all(shaped[0][i] == plain[0][i] for i in full)
        # Compare the left half to the same unmasked radius on the right.
        indices = {(round(p[0], 4), round(p[1], 4)): i for i, p in enumerate(plain[0])}
        assert len(indices) == len(plain[0])
        ratios = []
        protected_controls = []
        for i in full + partial:
            a, b, z = plain[0][i]
            other = indices.get((round(-a, 4), round(b, 4)))
            if other is None or frozen[1][other] or a >= 0:
                continue
            free = shaped[0][other][2] - z
            if free > 0.00001:
                if frozen[1][i] == 1:
                    protected_controls.append(free)
                else:
                    ratios.append((shaped[0][i][2] - z) / free)
        log('RC_STROKE_BULGE', len(protected_controls), len(ratios), median(ratios) if ratios else None)
        assert protected_controls and len(ratios) >= 5 and 0 < median(ratios) < 0.95
    yield from _brush(api, 'sculpt.freeze', 48)
    yield from _stroke(api, (x, y), -40, invert=True)
    with api['view']():
        cleared = _state(ctx)
        log('RC_STROKE_ERASE', sum(frozen[1]), sum(cleared[1]))
        assert cleared[0] == shaped[0] and sum(cleared[1]) < sum(frozen[1])
        assert all(b <= a for a, b in zip(frozen[1], cleared[1], strict=True))
    for step, expected in [('erase', shaped), ('bulge', frozen), ('mask', plain)]:
        yield from api['tap']('Z', ctrl=True, count=10)
        with api['view']():
            _same(_state(ctx), expected)
            log('RC_STROKE_UNDO', step, ctx.window_manager.undo_stack.active_index)
    with api['view']():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def cases():
    return [('sculpt_freeze_strokes', _strokes),
            ('sculpt_first_undo', lambda api: _strokes(api, first_only=True))]
