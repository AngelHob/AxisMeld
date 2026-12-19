# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use the dedicated layer menu on a factory-scale Channel Box."""

import bpy
from bl_ui.space_axismeld_layer_bar import VIEW3D_MT_axismeld_layer_options
from axismeld_r4_channel_cases import _divider, _panel_image


def _layer(api):
    area, _ = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    space = area.spaces.active
    win = api['win']
    original = win.view_layer
    wait, tap = api['wait'], api['tap']
    initial = space.use_local_collections
    seen = []

    def observe(self, context):
        from bl_ui import space_axismeld_layer_bar as bar
        assert bar._menu_target(context) is not None
        seen.append((context.area.as_pointer(), context.view_layer.as_pointer(),
                     context.space_data.use_local_collections))

    VIEW3D_MT_axismeld_layer_options.append(observe)
    try:
        yield from wait(7)
        grip = _divider(_panel_image(api, side, 'layer-start'))
        point = (side.x + 80, side.y + grip - 42)
        yield from tap('LEFTMOUSE', point)
        yield from wait(4)
        api['grab']('layer-options')
        assert seen and seen[-1] == (area.as_pointer(), original.as_pointer(), initial), seen
        # The native property has no mnemonic. This menu opens left at factory width.
        local_point = (point[0] - 120, side.y + grip - 180)
        yield from tap('LEFTMOUSE', local_point)
        yield from wait(5)
        assert space.use_local_collections != initial
        assert side.active_panel_category == 'Channel Box' and win.view_layer == original
        assert _divider(_panel_image(api, side, 'layer-local')) == grip
        api['log']('LAYER_OPTIONS', side.width, grip, initial, space.use_local_collections)
    finally:
        VIEW3D_MT_axismeld_layer_options.remove(observe)
        space.use_local_collections = initial
    yield from wait(5)


def cases():
    return [('layer_options', _layer)]
