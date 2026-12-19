# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check redraw and paging via the actual sidebar without forcing double-click events."""

import bpy
from axismeld_r4_channel_cases import _changed, _divider, _panel_image


def _handle(api):
    wait, put, win = api['wait'], api['put'], api['win']
    area, _ = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    space = area.spaces.active
    before = space.show_region_ui, side.active_panel_category
    made = []

    def move(pt):
        put('MOUSEMOVE', 'NOTHING', pt)
        yield from wait(5)

    def image(tag):
        return _panel_image(api, side, 'divider-' + tag)

    try:
        space.show_region_ui = True
        yield from wait(7)
        if side.active_panel_category != 'Channel Box':
            side.active_panel_category = 'Channel Box'
        for i in range(36):
            group = bpy.data.collections.new('Group %02d %s' % (i, ('x' if i % 3 else 'y') * (1 + i % 8)))
            made.append(group)
            win.scene.collection.children.link(group)
        yield from move(None)
        start = image('start')
        y = _divider(start)
        x = side.x + side.width // 2
        point = x, side.y + y
        yield from move(point)
        hovered = image('hot')
        band = slice(y - 7, y + 7), slice(10, -38)
        assert _changed(start[band], hovered[band]) > side.width
        yield from move((x, side.y + y + 16))
        cold = image('cold')
        assert _changed(start[band], cold[band]) < 12
        yield from move(point)
        put('LEFTMOUSE', pt=point)
        yield from wait(2)
        top = x, side.y + side.height - 3
        yield from move(top)
        raised = _divider(image('limit'))
        assert y + 24 < raised < side.height - 55, (y, raised, side.height)
        put('ESC', pt=top)
        put('ESC', 'RELEASE', top)
        put('LEFTMOUSE', 'RELEASE', top)
        yield from move(None)
        restored = image('restored')
        assert abs(_divider(restored) - y) <= 1

        # Use the visual right edge of the highlighted handle, not the region edge
        # (which also includes the vertical page tabs).
        changed = abs(hovered[y - 2:y + 3] - start[y - 2:y + 3]).max(axis=(0, 2))
        right = int((changed > .018).nonzero()[0][-1])
        assert side.width - 50 < right < side.width
        click = (side.x + right - 1, side.y + 10)
        yield from api['tap']('LEFTMOUSE', click)
        yield from move(None)
        paged = image('page')
        assert abs(_divider(paged) - y) <= 1
        assert _changed(paged[:y - 85, 8:right - 10], restored[:y - 85, 8:right - 10]) > 60
        assert _changed(paged[y + 5:, 8:right - 10], restored[y + 5:, 8:right - 10]) < 10
        api['log']('R13_DIVIDER', side.width, side.height, y, raised, right)
    finally:
        for group in made:
            bpy.data.collections.remove(group)
        if before[1] and side.active_panel_category != before[1]:
            side.active_panel_category = before[1]
        space.show_region_ui = before[0]
        yield from wait(5)


def cases():
    return [('divider_feedback', _handle)]
