# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""The transient channel selection must agree with the final release, without writing it."""

import numpy as np
from bl_ui import space_axismeld_dock as dock
from axismeld_r4_channel_cases import _panel_image
from axismeld_r6_control_cases import _setup


def _feedback(api):
    obj, token = _setup(api, 1)
    selection, original = dock._channel_selection[token], obj.location.copy()
    area, _ = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    put, wait = api['put'], api['wait']
    yield from wait(6)
    base = _panel_image(api, side, 'drag-base')
    glyph = np.where(base[-112:-86, -44:-35, :].min(axis=2) > .40)[0]
    assert len(glyph) >= 3
    y = side.height - 112 + round(float(glyph.mean()))
    points = [(side.x + 28, side.y + y - i * 20) for i in range(3)]

    def colors(image):
        return np.array([np.median(image[y - i * 20 - 5:y - i * 20 + 5, 12:88], axis=(0, 1))
                         for i in range(3)])

    unselected, selected, _ = colors(base)
    assert np.max(abs(selected - unselected)) > .18

    def inspect(name, expected):
        assert dock._channel_selection[token] == selection and obj.location == original
        sampled = colors(_panel_image(api, side, name))
        hit = tuple(np.max(abs(color - selected)) < .06 for color in sampled)
        api['log']('DRAG_ROWS', name, tuple(int(v) for v in hit))
        assert hit == expected, (name, sampled, selected)

    def move(pt):
        put('MOUSEMOVE', 'NOTHING', pt)
        yield from wait(5)

    yield from move(points[0])
    put('LEFTMOUSE', 'PRESS', points[0])
    yield from wait(4)
    yield from move(points[2])
    inspect('drag-hover', (True, True, True))
    yield from move((side.x + side.width // 2, points[2][1]))
    inspect('drag-away', (False, True, False))
    yield from move(points[1])
    inspect('drag-return', (True, True, False))
    put('ESC', 'PRESS', points[1])
    put('ESC', 'RELEASE', points[1])
    put('LEFTMOUSE', 'RELEASE', points[1])
    yield from move(api['mid']())
    inspect('drag-cancel', (False, True, False))
    yield from move(points[2])
    put('LEFTMOUSE', 'PRESS', points[2])
    yield from wait(4)
    yield from move(points[0])
    inspect('drag-reverse', (True, True, True))
    put('LEFTMOUSE', 'RELEASE', points[0])
    yield from wait(5)
    assert dock._channel_selection[token] == (7, 2) and obj.location == original


def cases():
    return [('channel_feedback', _feedback)]
