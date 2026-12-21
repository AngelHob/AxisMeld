# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the real Channel Box divider, not a reconstruction of the layout code."""

import bpy
import numpy as np


# Center of the first Display row relative to the splitter, at factory UI scale.
LAYER_FIRST_1X = 99
LAYER_STEP_1X = 25
# Wide sidebar, after the eye, playback, type and properties controls.
LAYER_FOCUS_X_1X = 104


def _panel_image(api, side, name):
    api['grab'](name)
    image = bpy.data.images.load(str(api['root'] / (name + '.png')), check_existing=False)
    try:
        w, h = image.size
        assert (w, h) == (api['win'].width, api['win'].height)
        rgba = np.empty(4 * w * h, dtype=np.float32)
        image.pixels.foreach_get(rgba)
        return rgba.reshape(h, w, 4)[side.y:side.y + side.height, side.x:side.x + side.width, :3].copy()
    finally:
        bpy.data.images.remove(image)


def _channel_field_point(region, baseline, image, scale, label):
    """Find the one changed number to the right of the channel label."""
    changed = np.max(np.abs(image - baseline), axis=2) > .05
    changed[:, :round(region.width * .4)] = False
    ys, xs = np.nonzero(changed)
    assert len(ys) > 8 and np.ptp(ys) < 24 * scale, (label, 'missing or ambiguous number', len(ys))
    return region.x + round(float(np.median(xs))), region.y + round(float(np.median(ys)))


def _divider(image):
    # The factory-scale grip has a uniform dotted center. Compare all four phases
    # in the middle third so slots, text and the vertical page strip cannot match.
    h, w = image.shape[:2]
    center = round((w - 26) * .5)
    line = image[:, center - 26:center + 26, :].mean(axis=2).reshape(h, 13, 4)
    score = np.ptp(line.mean(axis=1), axis=1) - line.std(axis=1).max(axis=1)
    y = int(score.argmax())
    assert score[y] > .018, (y, float(score[y]))
    return y


def _changed(a, b):
    return np.count_nonzero(np.max(np.abs(a - b), axis=2) > .012)


def _split(api):
    ctx, wait, put, win = bpy.context, api['wait'], api['put'], api['win']
    area, _ = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    space = area.spaces.active
    before = space.show_region_ui, side.active_panel_category
    obj, layer = win.view_layer.objects.active, win.view_layer
    assert ctx.mode == 'OBJECT' and obj and obj.select_get()
    start = obj.matrix_world.copy(), layer.active_layer_collection.collection
    made = []

    def settle():
        put('MOUSEMOVE', 'NOTHING')
        yield from wait(6)

    def shot(name):
        assert side.active_panel_category == 'Channel Box' and side.width > 160
        img = _panel_image(api, side, 'split-' + name)
        y = _divider(img)
        api['log']('CHANNEL_DIVIDER', name, (side.x, side.y, side.width, side.height), y)
        return y, img

    def move(y, target, *, cancel=False):
        x = side.x + side.width // 2
        a, b = (x, side.y + y), (x, side.y + target)
        put('MOUSEMOVE', 'NOTHING', a)
        yield from wait(3)
        put('LEFTMOUSE', pt=a)
        yield from wait(2)
        put('MOUSEMOVE', 'NOTHING', (x, (a[1] + b[1]) // 2))
        yield from wait(2)
        put('MOUSEMOVE', 'NOTHING', b)
        yield from wait(4)
        if cancel:
            put('ESC', pt=b)
            put('ESC', 'RELEASE', b)
        put('LEFTMOUSE', 'RELEASE', b)
        yield from settle()

    def wheel(y):
        pos = side.x + side.width // 3, side.y + y
        put('MOUSEMOVE', 'NOTHING', pos)
        yield from wait(3)
        put('WHEELDOWNMOUSE', pt=pos)
        yield from wait(4)
        yield from settle()

    try:
        space.show_region_ui = True
        yield from wait(8)
        if side.active_panel_category != 'Channel Box':
            side.active_panel_category = 'Channel Box'
        for i in range(28):
            collection = bpy.data.collections.new('Display layer %02d' % i)
            made.append(collection)
            win.scene.collection.children.link(collection)
        yield from settle()
        y0, _ = shot('main')
        assert abs(y0 / side.height - .34) < .025
        yield from move(y0, side.height - 170)
        y1, raised = shot('raised')
        assert abs(y1 - (side.height - 170)) < 6 and y1 > y0
        # The two headers and the other body must not scroll with this one.
        yield from wheel(side.height - 94)
        y2, channels = shot('channels')
        keep = slice(7, side.width - 39)
        assert y1 == y2 and _changed(raised[y1 + 8:-38, keep], channels[y1 + 8:-38, keep]) > 80
        assert _changed(raised[6:y1 - 7, keep], channels[6:y1 - 7, keep]) < 8
        assert _changed(raised[-30:, keep], channels[-30:, keep]) < 8
        yield from wheel(y2 - 111)
        y3, layers = shot('layers')
        assert y2 == y3 and _changed(channels[7:y2 - 38, keep], layers[7:y2 - 38, keep]) > 80
        assert _changed(channels[y2 - 33:, keep], layers[y2 - 33:, keep]) < 8
        yield from move(y3, 28, cancel=True)
        y4, _ = shot('cancel')
        assert abs(y3 - y4) < 3
        yield from move(y4, 1)
        y5, _ = shot('minimum')
        assert 50 <= y5 < y0
        yield from move(y5, y0)
        obj.select_set(False)
        yield from settle()
        y6, _ = shot('empty')
        assert abs(y6 - y0) < 4
        obj.select_set(True)
        side.active_panel_category = 'Attribute Editor'
        yield from settle()
        assert side.active_panel_category == 'Attribute Editor'
        side.active_panel_category = 'Channel Box'
        yield from settle()
        y7, _ = shot('returned')
        assert abs(y7 - y0) < 4
        assert (obj.matrix_world.copy(), layer.active_layer_collection.collection) == start
    finally:
        obj.select_set(True)
        for collection in made:
            bpy.data.collections.remove(collection)
        if before[1] and side.active_panel_category != before[1]:
            side.active_panel_category = before[1]
        space.show_region_ui = before[0]
        yield from settle()


def cases():
    return [('channel_split', _split)]
