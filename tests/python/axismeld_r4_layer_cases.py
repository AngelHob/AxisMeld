# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the Display and Animation tabs in the live Channel Box."""

import bpy
from bl_ui import space_axismeld_dock as dock

from axismeld_r4_channel_cases import _divider, _panel_image


def _tabs(api):
    context = bpy.context
    area, main = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    prefs = context.preferences.view
    language, translate = prefs.language, prefs.use_translate_interface
    with api['view']():
        obj = context.active_object
        assert obj and obj.animation_data is None and obj.select_get()
        key = dock._attribute_view(context)
        collection = context.view_layer.active_layer_collection.collection
        target = obj.matrix_world.copy()
    assert key not in dock._anim_views and side.active_panel_category == 'Channel Box'

    def settle():
        api['put']('MOUSEMOVE', 'NOTHING')
        yield from api['wait'](6)

    def shot(label):
        img = _panel_image(api, side, 'layers-' + label)
        grip = _divider(img)
        api['log']('LAYERS', label, (side.width, side.height), grip, key in dock._anim_views)
        return grip

    try:
        prefs.language = 'en_US'
        yield from settle()
        y = shot('display')
        display = side.x + 30, side.y + y - 22
        animation = side.x + 86, side.y + y - 22
        yield from api['tap']('LEFTMOUSE', animation)
        yield from settle()
        assert shot('animation-empty') == y
        assert key in dock._anim_views and obj.animation_data is None
        data = obj.animation_data_create()
        a = data.nla_tracks.new()
        a.name = 'Body motion'
        b = data.nla_tracks.new(prev=a)
        b.name = 'Hand correction'
        b.lock = True
        a.mute = True
        area.tag_redraw()
        yield from settle()
        assert shot('tracks') == y
        yield from api['tap']('LEFTMOUSE', animation)
        assert key in dock._anim_views
        yield from api['tap']('LEFTMOUSE', display)
        yield from settle()
        assert key not in dock._anim_views
        prefs.use_translate_interface = True
        prefs.language = 'zh_HANS'
        yield from settle()
        assert shot('zh') == y
        obj.select_set(False)
        yield from settle()
        assert shot('zh-empty') == y
        obj.select_set(True)
        assert obj.matrix_world == target and obj.animation_data == data
        assert b.lock and a.mute and not a.is_solo and not b.is_solo
        assert context.view_layer.active_layer_collection.collection == collection
    finally:
        dock._anim_views.discard(key)
        obj.select_set(True)
        if obj.animation_data:
            obj.animation_data_clear()
        prefs.language, prefs.use_translate_interface = language, translate
        area.tag_redraw()
        yield from settle()


def cases():
    return [('layer_tabs', _tabs)]
