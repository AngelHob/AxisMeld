# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Channel manipulation controls at factory scale, in the driver's disposable window."""

import math

import bpy
import numpy as np
from bl_ui import space_axismeld_channel_controls as controls
from bl_ui import space_axismeld_dock as dock
from axismeld_r4_channel_cases import _divider, _panel_image


def _setup(api, row):
    with api['view']():
        ctx = bpy.context
        assert ctx.mode == 'OBJECT'
        obj = ctx.active_object
        assert obj and obj.type == 'MESH' and len(ctx.selected_objects) == 1
        assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
        token = dock._channel_token(ctx)
        assert bpy.ops.ui.axismeld_select_channel('INVOKE_DEFAULT', False, token=token, row=row) == {'FINISHED'}
        assert dock._scrub_source(ctx) == token
        return obj, token


def _prefs(api):
    with api['view']():
        return controls.settings(bpy.context)


def _click(api, action, reverse=False):
    area, _ = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    x = side.x + side.width - {'MODE': 106, 'SPEED': 72, 'CURVE': 39}[action]
    point = (x, side.y + side.height - 18)
    if reverse:
        put = api['put']
        put('MOUSEMOVE', 'NOTHING', point)
        yield from api['wait'](4)
        put('LEFT_SHIFT', 'PRESS', point, shift=True)
        yield from api['wait'](4)
        put('LEFTMOUSE', 'PRESS', point, shift=True)
        yield from api['wait'](4)
        put('LEFTMOUSE', 'RELEASE', point, shift=True)
        yield from api['wait'](4)
        put('LEFT_SHIFT', 'RELEASE', point)
    else:
        yield from api['tap']('LEFTMOUSE', point)
    api['put']('MOUSEMOVE', 'NOTHING')
    yield from api['wait'](5)
    api['log']('CHANNEL_CLICK', action, _prefs(api))


def _drag(api, button, token, start, end, *, cancel=False):
    put, wait = api['put'], api['wait']
    put('MOUSEMOVE', 'NOTHING', start)
    yield from wait(5)
    put(button, 'PRESS', start)
    yield from wait(4)
    put('MOUSEMOVE', 'NOTHING', tuple((a + b) / 2 for a, b in zip(start, end)))
    yield from wait(3)
    put('MOUSEMOVE', 'NOTHING', end)
    yield from wait(5)
    assert token in dock._scrub_preview, (button, start, end)
    if cancel:
        put('ESC', pt=end)
        put('ESC', 'RELEASE', end)
    put(button, 'RELEASE', end)
    yield from wait(6)
    assert token not in dock._scrub_preview


def _slider(api):
    ctx = bpy.context
    area, region = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    obj, token = _setup(api, 0)
    original = obj.location.copy()
    try:
        yield from api['wait'](9)
        assert _prefs(api) == controls.Settings()
        image = _panel_image(api, side, 'controls-start')
        y = _divider(image)
        start = region.x + region.width // 4, region.y + region.height // 3
        end = start[0] + 100, start[1]
        yield from _drag(api, 'MIDDLEMOUSE', token, start, end)
        assert abs(obj.location.x - original.x - 1.0) < 1.0e-5, obj.location[:]
        yield from _click(api, 'SPEED')
        assert _prefs(api).speed == 10.0
        yield from _drag(api, 'MIDDLEMOUSE', token, start, end)
        assert abs(obj.location.x - original.x - 11.0) < 1.0e-5, obj.location[:]
        yield from _click(api, 'SPEED')
        assert _prefs(api).speed == 0.01
        yield from _click(api, 'SPEED')
        assert _prefs(api).speed == 0.1
        yield from _click(api, 'SPEED')
        assert _prefs(api).speed == 1.0
        yield from _click(api, 'CURVE')
        assert _prefs(api).accelerate
        yield from _drag(api, 'MIDDLEMOUSE', token, start, end, cancel=True)
        assert abs(obj.location.x - original.x - 11.0) < 1.0e-5
        yield from _drag(api, 'MIDDLEMOUSE', token, start, end)
        assert abs(obj.location.x - original.x - 11.0 - math.sqrt(2)) < 1.0e-5
        assert tuple(obj.location[1:]) == tuple(original[1:])
        yield from _click(api, 'MODE', True)
        assert _prefs(api).mode == 'OFF'
        with api['view']():
            assert not dock._scrub_source(ctx)
        assert _divider(_panel_image(api, side, 'controls-off')) == y
        yield from _click(api, 'MODE')
        assert _prefs(api).mode == 'INVISIBLE' and _prefs(api).accelerate
    finally:
        obj.location = original
        controls.reset()
        area.tag_redraw()


def _axes(api):
    ctx = bpy.context
    obj, token = _setup(api, 0)
    area, region = api['loc']()
    view = area.spaces.active
    before = obj.location.copy()
    flags = view.show_gizmo, view.show_gizmo_context, view.show_gizmo_object_translate
    try:
        view.show_gizmo = view.show_gizmo_context = True
        view.show_gizmo_object_translate = False
        api['put']('MOUSEMOVE', 'NOTHING', (region.x + 90, region.y + 90))
        yield from api['wait'](8)
        difference = _panel_image(api, region, 'controls-invisible')
        yield from _click(api, 'MODE')
        assert _prefs(api).mode == 'STANDARD'
        with api['view']():
            stamp, fields = controls._selected(ctx)
            assert fields == (('location', 0),)
            assert not controls.begin(ctx, 1, stamp, (0, 0))
            _, vector, center = controls._visible_projection(ctx, fields[0])
        api['put']('MOUSEMOVE', 'NOTHING', (region.x + 90, region.y + 90))
        yield from api['wait'](8)
        visible = _panel_image(api, region, 'controls-standard')
        diff = np.max(np.abs(visible - difference), axis=2)
        y, x = np.where((diff > .05) & (visible[:, :, 0] > visible[:, :, 1] * 1.4))
        dx, dy = x + region.x - center.x, y + region.y - center.y
        u, v = vector.normalized()
        distance = dx * u + dy * v
        line = (distance > 9) & (distance < 190) & (abs(dx * v - dy * u) < 6)
        assert line.sum() > 10, (line.sum(), tuple(center), tuple(vector))
        pick = np.flatnonzero(line)[np.argsort(distance[line])[int(line.sum() * .66)]]
        start = int(x[pick] + region.x), int(y[pick] + region.y)
        end = round(start[0] + u * 46), round(start[1] + v * 46)
        api['log']('CHANNEL_AXIS', start, end, tuple(vector))
        yield from _drag(api, 'LEFTMOUSE', token, start, end)
        expected = ((end[0] - start[0]) * vector.x + (end[1] - start[1]) * vector.y) / vector.length_squared
        assert abs(obj.location.x - before.x - expected) < .01, (tuple(obj.location), expected)
        assert tuple(obj.location[1:]) == tuple(before[1:])
        with api['view']():
            view.show_gizmo_object_translate = True
            assert controls._visible_projection(ctx, fields[0]) is None
            assert view.show_gizmo
    finally:
        view.show_gizmo, view.show_gizmo_context, view.show_gizmo_object_translate = flags
        obj.location = before
        controls.reset()
        area.tag_redraw()


def _dials(api):
    ctx = bpy.context
    area, region = api['loc']()
    view = area.spaces.active
    obj, token = _setup(api, 3)
    rotation, scale = obj.rotation_euler.copy(), obj.scale.copy()
    flags = view.show_gizmo, view.show_gizmo_context, view.show_gizmo_object_rotate, view.show_gizmo_object_scale
    try:
        view.show_gizmo = view.show_gizmo_context = True
        view.show_gizmo_object_rotate = view.show_gizmo_object_scale = False
        idle = region.x + 80, region.y + 80
        api['put']('MOUSEMOVE', 'NOTHING', idle)
        yield from api['wait'](8)
        hidden = _panel_image(api, region, 'controls-no-dial')
        yield from _click(api, 'MODE')
        for path, slot in (('rotation_euler', 3), ('scale', 6)):
            if slot == 6:
                obj.rotation_euler = rotation
                _, token = _setup(api, slot)
            api['put']('MOUSEMOVE', 'NOTHING', idle)
            yield from api['wait'](9)
            with api['view']():
                stamp, fields = controls._selected(ctx)
                assert fields == ((path, 0),)
                axis, direction, center = controls._visible_projection(ctx, fields[0])
                facing = (ctx.region_data.view_matrix.to_3x3() @ axis).z
            image = _panel_image(api, region, 'controls-' + path)
            delta = np.max(np.abs(image - hidden), axis=2)
            y, x = np.where((delta > .08) & (image[:, :, 0] > image[:, :, 1] * 1.5))
            x, y = x + region.x, y + region.y
            distances = np.hypot(x - center.x, y - center.y)
            live = np.flatnonzero((distances > 12) & (distances < 135))
            assert len(live) > 10, (path, len(live))
            k = live[np.argsort(distances[live])[int(len(live) * .80)]]
            start = int(x[k]), int(y[k])
            a, b = start[0] - center.x, start[1] - center.y
            if slot == 3:
                end = round(center.x - b), round(center.y + a)
                expected = rotation.x + math.copysign(math.pi / 2, facing)
            else:
                ux, uy = direction.normalized()
                end = round(start[0] + ux * 28), round(start[1] + uy * 28)
                expected = scale.x + ((end[0] - start[0]) * ux + (end[1] - start[1]) * uy) / 100
            api['log']('CHANNEL_HANDLE', path, start, end, expected)
            yield from _drag(api, 'LEFTMOUSE', token, start, end)
            values = getattr(obj, path)
            assert abs(values.x - expected) < .025, (values[:], expected)
            assert tuple(values[1:]) == tuple((rotation if slot == 3 else scale)[1:])
    finally:
        view.show_gizmo, view.show_gizmo_context, view.show_gizmo_object_rotate, view.show_gizmo_object_scale = flags
        obj.rotation_euler, obj.scale = rotation, scale
        controls.reset()
        area.tag_redraw()


def _narrow(api):
    area, _ = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    put, wait = api['put'], api['wait']
    original = side.width

    def resize(width):
        x, y = side.x + 1, side.y + side.height // 2
        end = x + side.width - width, y
        put('MOUSEMOVE', 'NOTHING', (x, y))
        yield from wait(4)
        put('LEFTMOUSE', 'PRESS', (x, y))
        yield from wait(3)
        put('MOUSEMOVE', 'NOTHING', end)
        yield from wait(5)
        put('LEFTMOUSE', 'RELEASE', end)
        yield from wait(8)
        put('MOUSEMOVE', 'NOTHING')
        yield from wait(4)
        api['log']('CHANNEL_WIDTH', width, side.width)

    try:
        yield from resize(158)
        api['grab']('controls-narrow')
        assert 135 < side.width < 165
        x, y = side.x + side.width, side.y + side.height - 18
        yield from api['tap']('LEFTMOUSE', (x - 60, y))
        assert _prefs(api).speed == 10.0, _prefs(api)
        yield from api['tap']('LEFTMOUSE', (x - 40, y))
        assert _prefs(api).accelerate
        yield from api['tap']('LEFTMOUSE', (x - 80, y))
        assert _prefs(api).mode == 'STANDARD'
    finally:
        controls.reset()
        if abs(original - side.width) > 2:
            yield from resize(original)
        area.tag_redraw()


def cases():
    return [('channel_slider', _slider), ('channel_axes', _axes),
            ('channel_dials', _dials), ('channel_narrow', _narrow)]
