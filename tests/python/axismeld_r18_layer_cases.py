# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Factory-scale screenshots. The darker list stays below the two fixed headers."""

import numpy as np

from axismeld_r4_channel_cases import _divider, _panel_image


def _list(api):
    area, _ = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    space = area.spaces.active
    show, category = space.show_region_ui, side.active_panel_category
    obj = api['win'].view_layer.objects.active
    selected = obj.select_get()
    put, wait = api['put'], api['wait']

    def panel(name):
        put('MOUSEMOVE', 'NOTHING')
        yield from wait(7)
        image = _panel_image(api, side, 'layers-' + name)
        y = _divider(image)
        # Compare the blank part of the list with the left margin and the empty
        # part of the fixed tab bar. Neither the upper pane nor the bar is tinted.
        body = float(np.median(image[20:50, 35:150]))
        margin = float(np.median(image[20:50, 2:5]))
        tabs = float(np.median(image[y - 28:y - 16, -87:-53]))
        api['log']('LIST_BACKGROUND', name, y, body, margin, tabs)
        assert y > 150 and body + .003 < min(margin, tabs)
        return y, image

    try:
        space.show_region_ui = True
        yield from wait(7)
        if side.active_panel_category != 'Channel Box':
            side.active_panel_category = 'Channel Box'
        grip, main = yield from panel('display')
        obj.select_set(False)
        same, empty = yield from panel('empty')
        assert same == grip
        assert np.max(np.abs(empty[20:48, 35:150] - main[20:48, 35:150])) < .003
        pos = side.x + 85, side.y + grip - 22
        put('MOUSEMOVE', 'NOTHING', pos)
        yield from wait(3)
        yield from api['tap']('LEFTMOUSE', pos)
        same, anim = yield from panel('animation')
        assert same == grip
        assert np.max(np.abs(empty[grip - 31:grip - 14, 20:100] -
                             anim[grip - 31:grip - 14, 20:100])) > .03
        pos = side.x + 32, side.y + grip - 22
        put('MOUSEMOVE', 'NOTHING', pos)
        yield from wait(3)
        yield from api['tap']('LEFTMOUSE', pos)
    finally:
        obj.select_set(selected)
        if category and category != side.active_panel_category:
            side.active_panel_category = category
        space.show_region_ui = show
        put('MOUSEMOVE', 'NOTHING')
        yield from wait(6)


def cases():
    return [('layer_contrast', _list)]
