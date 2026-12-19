# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 driver. Exercise native view feedback independently of transform keymaps."""

import bpy
import numpy as np

from axismeld_r4_channel_cases import _panel_image


def _feedback(api):
    screen = api['win'].screen
    saved = screen.show_statusbar
    area, _ = api['loc']()
    try:
        screen.show_statusbar = False
        yield from api['wait'](8)
        area, region = api['loc']()
        scale = bpy.context.preferences.system.ui_scale
        width = region.width - sum(r.width for r in area.regions
                                   if r.type in {'TOOLS', 'UI'} and r.width > 1 and
                                   region.x <= r.x and r.x + r.width <= region.x + region.width)
        # Force overflow while staying below the 550-byte native header limit.
        digits = '4' * min(165, max(10, round(width / (12 * scale)) - 6))

        def shot(x, z, name):
            area.header_text_set(f'Dx: -{digits}.{x} m   Dy: -{digits}.25 m   Dz: -{z}.75 m')
            yield from api['wait'](5)
            return _panel_image(api, region, name)[:round(90 * scale)]

        base = yield from shot('00', '0000', 'r18-feedback')
        first = yield from shot('88', '0000', 'r18-feedback-x')
        last = yield from shot('00', '8888', 'r18-feedback-z')

        def row(other):
            y, _ = np.nonzero(np.max(np.abs(other - base), axis=2) > .12)
            assert len(y) > 5, 'axis digits missing from bottom feedback'
            return float(np.median(y))

        assert row(first) > row(last) + 8 * scale, 'expected X above Z in wrapped status'
    finally:
        area.header_text_set(None)
        screen.show_statusbar = saved
    yield from api['wait'](6)


def cases():
    return [('r18_feedback', _feedback)]
