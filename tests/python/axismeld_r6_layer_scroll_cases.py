# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Channel Box tabs retain independent scroll positions in the private R3 window."""

import bpy
from bl_ui import space_axismeld_dock as dock
from axismeld_r4_channel_cases import _changed, _divider, _panel_image


def _scroll(api):
    win, wait, put = api['win'], api['wait'], api['put']
    area, _ = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    space = area.spaces.active
    visible, category = space.show_region_ui, side.active_panel_category
    active = win.view_layer.objects.active
    with api['view']():
        assert bpy.context.mode == 'OBJECT'
        previous = dock._attribute_view(bpy.context) in dock._anim_views

    def tab(animation):
        with api['view']():
            token = dock._panel_token(bpy.context, area)
            result = bpy.ops.outliner.axismeld_layer_tab(animation=animation, token=token)
            assert result == {'FINISHED'}
            assert (dock._attribute_view(bpy.context) in dock._anim_views) == animation

    def settle():
        put('MOUSEMOVE', 'NOTHING')
        yield from wait(7)

    def wheel(count):
        pt = side.x + side.width // 3, side.y + 48
        put('MOUSEMOVE', 'NOTHING', pt)
        yield from wait(3)
        for _ in range(abs(count)):
            put('WHEELDOWNMOUSE' if count > 0 else 'WHEELUPMOUSE', pt=pt)
        yield from wait(4)
        yield from settle()

    def shot(name):
        assert side.active_panel_category == 'Channel Box' and side.width > 160
        image = _panel_image(api, side, 'layers-' + name)
        y = _divider(image)
        assert y > 130
        api['log']('LAYER_SCROLL', name, y)
        return y, image[:, 7:side.width - 39]

    made = []
    obj = bpy.data.objects.new('R6 Layer Scroll', None)
    try:
        win.scene.collection.objects.link(obj)
        obj.select_set(True)
        win.view_layer.objects.active = obj
        tracks = obj.animation_data_create().nla_tracks
        for i in range(36):
            tracks.new().name = 'Track %02d' % i
            coll = bpy.data.collections.new('Layer %02d' % i)
            made.append(coll)
            win.scene.collection.children.link(coll)
        space.show_region_ui = True
        yield from wait(8)
        side.active_panel_category = 'Channel Box'
        tab(True)
        yield from settle()
        yield from wheel(-24)
        y, anim = shot('anim-top')
        tab(False)
        yield from settle()
        yield from wheel(-24)
        split, display = shot('display-top')
        assert split == y

        def compare(name, reference, same=True):
            grip, image = shot(name)
            assert grip == y
            assert _changed(display[y + 9:-8], image[y + 9:-8]) < 12
            delta = _changed(reference[6:y - 8], image[6:y - 8])
            assert (delta < 12 if same else delta > 70), (name, delta)
            return image

        yield from wheel(3)
        down = compare('display-down', display, False)
        tab(True)
        yield from settle()
        compare('anim-return', anim)
        yield from wheel(1)
        tracks_down = compare('anim-down', anim, False)
        tab(False)
        yield from settle()
        compare('display-return', down)
        tab(True)
        yield from settle()
        compare('anim-again', tracks_down)
        while tracks:
            tracks.remove(tracks[-1])
        area.tag_redraw()
        yield from settle()
        compare('anim-empty', tracks_down, False)
        tab(False)
        yield from settle()
        compare('display-after-empty', down)
    finally:
        tab(previous)
        win.view_layer.objects.active = active
        bpy.data.objects.remove(obj, do_unlink=True)
        for coll in made:
            bpy.data.collections.remove(coll)
        if category:
            side.active_panel_category = category
        space.show_region_ui = visible


def cases():
    return [('layer_scroll', _scroll)]
