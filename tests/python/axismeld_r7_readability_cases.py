# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Empty selection follows the live divider. Compact axes keep distinct click targets."""
import bpy
import numpy as np
from bl_ui import space_axismeld_dock as dock
from axismeld_r4_channel_cases import _divider, _panel_image


def _readability(api):
    ctx, put, wait = bpy.context, api['put'], api['wait']
    area, _ = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    width = side.width
    obj = api['win'].view_layer.objects.active
    assert obj and obj.select_get() and ctx.mode == 'OBJECT'

    def hint(tag):
        pixels = _panel_image(api, side, 'hint-' + tag)
        split = _divider(pixels)
        y, x = np.where(pixels[split + 10:-65, 9:-36, :].min(axis=2) > .35)
        assert len(y) > 55, len(y)
        cy = split + 10 + (int(y.min()) + int(y.max())) / 2
        cx = 9 + (int(x.min()) + int(x.max())) / 2
        api['log']('HINT', tag, side.width, side.height, split, cx, cy)
        assert abs(cy - (side.height - 56 + split) / 2) < 15
        assert abs(cx - (side.width - 26) / 2) < 12
        return split

    def move(a, b):
        put('MOUSEMOVE', 'NOTHING', a)
        yield from wait(4)
        put('LEFTMOUSE', 'PRESS', a)
        yield from wait(3)
        put('MOUSEMOVE', 'NOTHING', b)
        yield from wait(5)
        put('LEFTMOUSE', 'RELEASE', b)
        yield from wait(6)
        put('MOUSEMOVE', 'NOTHING')
        yield from wait(5)

    def resize(target):
        pos = side.x + 1, side.y + side.height // 2
        yield from move(pos, (pos[0] + side.width - target, pos[1]))

    def divider(old, new):
        x = side.x + side.width // 2
        yield from move((x, side.y + old), (x, side.y + new))

    try:
        obj.select_set(False)
        area.tag_redraw()
        yield from wait(8)
        origin = hint('initial')
        yield from divider(origin, origin + 104)
        moved = hint('raised')
        assert abs(moved - origin - 104) <= 2
        yield from divider(moved, origin)
        yield from resize(158)
        assert 135 < side.width < 165
        hint('narrow')
        obj.select_set(True)
        area.tag_redraw()
        yield from wait(8)
        img = _panel_image(api, side, 'compact-axes')
        # The first channel follows the name field. Locate the lock glyph in
        # its own column, so text and sidebar padding don't set our click.
        dots = np.where(img[side.height - 112:side.height - 86, -44:-35, :].min(axis=2) > .40)[0]
        assert len(dots) >= 3
        y = side.height - 112 + round(float(dots.mean()))
        x = side.x + 23
        with api['view']():
            token = dock._channel_token(ctx)
        for index in (0, 1, 2, 5, 7):
            point = x, side.y + y - index * 20
            yield from api['tap']('LEFTMOUSE', point)
            assert dock._channel_selection.get(token, (0,))[0] == 1 << index, (index, point)
        assert abs(_divider(img) - origin) <= 2
    finally:
        obj.select_set(True)
        if width != side.width:
            yield from resize(width)
        area.tag_redraw()


def cases():
    return [('channel_readability', _readability)]
