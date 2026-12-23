# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use real label hits and the existing viewport scrub in a fresh private R3 window."""

import bpy
import numpy as np
from bl_ui import space_axismeld_dock as dock
from axismeld_r4_channel_cases import _divider, _panel_image
from axismeld_r6_control_cases import _drag, _setup


def _range(api):
    ctx, put, wait = bpy.context, api['put'], api['wait']
    obj, token = _setup(api, 1)
    area, region = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    original = obj.location.copy()
    locks = tuple(obj.lock_location)
    assert not any(locks) and token not in dock._channel_filters
    yield from wait(7)
    image = _panel_image(api, side, 'range-start')
    divider = _divider(image)
    # Same factory-scale lock glyph as the compact channel case. Click only labels.
    glyph = np.where(image[-112:-86, -44:-35, :].min(axis=2) > .40)[0]
    assert len(glyph) >= 3
    x = side.x + 28
    y = side.y + side.height - 112 + round(float(glyph.mean()))
    first, second, third = (x, y), (x, y - 20), (x, y - 40)

    def select(a, b, *, escape=False):
        before = dock._channel_selection[token]
        put('MOUSEMOVE', 'NOTHING', a)
        yield from wait(4)
        put('LEFTMOUSE', 'PRESS', a)
        yield from wait(3)
        put('MOUSEMOVE', 'NOTHING', b)
        yield from wait(4)
        assert dock._channel_selection[token] == before
        if escape:
            put('ESC', 'PRESS', b)
            put('ESC', 'RELEASE', b)
            yield from wait(3)
        put('LEFTMOUSE', 'RELEASE', b)
        yield from wait(5)

    def show(mode):
        with api['view']():
            assert bpy.ops.ui.axismeld_channel_filter(
                token=token, mode=mode, display=dock._channel_stamp(ctx, token)) == {'FINISHED'}

    try:
        yield from select(first, third)
        assert dock._channel_selection[token] == (7, 0), dock._channel_selection[token]
        assert obj.location == original
        start = region.x + region.width // 4, region.y + region.height // 3
        yield from _drag(api, 'MIDDLEMOUSE', token, start, (start[0] + 100, start[1]))
        assert all(abs(v - 1.0) < 1e-5 for v in obj.location - original), tuple(obj.location)
        yield from api['tap']('LEFTMOUSE', second)
        assert dock._channel_selection[token] == (2, 1)
        for end, escape in (((side.x + side.width // 2, y - 40), False),
                            ((x, side.y + divider - 18), False), (third, True)):
            yield from select(first, end, escape=escape)
            assert dock._channel_selection[token] == (2, 1), (end, escape)
            assert tuple(obj.lock_location) == locks
        obj.lock_location[1] = True
        show('UNLOCKED')
        yield from wait(6)
        yield from select(second, first)
        assert dock._channel_selection[token] == (5, 2), dock._channel_selection[token]
        assert _divider(_panel_image(api, side, 'range-filtered')) == divider
    finally:
        obj.location = original
        obj.lock_location = locks
        if token in dock._channel_filters:
            show('ALL')
        area.tag_redraw()


def cases():
    return [('channel_range', _range)]
