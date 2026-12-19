# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare actual viewport pixels while the channel operation is still pending."""

import bpy
import numpy as np
from bl_ui import space_axismeld_channel_preview as preview
from bl_ui import space_axismeld_dock as dock
from axismeld_r4_channel_cases import _panel_image
from axismeld_r6_control_cases import _drag, _setup


def _preview(api):
    obj, token = _setup(api, 0)
    put, wait = api['put'], api['wait']
    area, region = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    original = obj.location.copy()
    start = region.x + region.width // 4, region.y + region.height // 3
    end = start[0] + 100, start[1]

    def pixels(name):
        return _panel_image(api, region, name)[:, :side.x - region.x, :]

    try:
        put('MOUSEMOVE', 'NOTHING', start)
        yield from wait(6)
        initial = obj.matrix_world.copy()
        before = pixels('preview-base')
        put('MIDDLEMOUSE', 'PRESS', start)
        yield from wait(4)
        put('MOUSEMOVE', 'NOTHING', (start[0] + 20, start[1]))
        yield from wait(3)
        put('MOUSEMOVE', 'NOTHING', end)
        yield from wait(7)
        assert token in dock._scrub_preview
        assert obj.matrix_world == initial and obj.location == original
        with api['view']():
            state = preview.current(bpy.context).wires[obj.session_uid]
            assert len(state.lines.points) == 24
            assert abs(state.matrix.translation.x - initial.translation.x - 1.0) < 1.0e-5
        during = pixels('preview-wire')
        diff = np.max(abs(during - before), axis=2)
        r, g, b = np.moveaxis(during, -1, 0)
        line = (b > r + .13) & (g > r + .08) & (diff > .08)
        api['log']('CHANNEL_WIRE', int(line.sum()), int((diff > .08).sum()), state.lines.shape is not None)
        assert line.sum() > 40 and state.lines.shape is not None
        put('ESC', pt=end)
        put('ESC', 'RELEASE', end)
        put('MIDDLEMOUSE', 'RELEASE', end)
        yield from wait(7)
        assert token not in preview._previews and token not in dock._scrub_preview
        assert obj.matrix_world == initial and obj.location == original
        after = pixels('preview-cancel')
        assert np.count_nonzero(np.max(abs(after - before), axis=2)[line] > .08) < line.sum() * .1
        yield from _drag(api, 'MIDDLEMOUSE', token, start, end)
        assert token not in preview._previews and abs(obj.location.x - original.x - 1) < 1.0e-5
        with api['view']():
            view = bpy.context.space_data
            was_visible = view.overlay.show_overlays
            try:
                view.overlay.show_overlays = False
                preview.start(bpy.context, token, {(obj.session_uid, 'location', 0): obj.location.x})
                assert token not in preview._previews
            finally:
                view.overlay.show_overlays = was_visible
    finally:
        obj.location = original
        area.tag_redraw()


def cases():
    return [('channel_preview', _preview)]
