# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One real R3-window case for the Show > Viewport > HUD gate."""

import bpy

from axismeld import hotbox_runtime, viewport_actions
from axismeld_r4_channel_cases import _changed, _panel_image
from axismeld_r4_filter_cases import _rows


def _hud(api):
    ctx, win, wait = bpy.context, api['win'], api['wait']
    area, _ = api['loc']()
    others = {a.as_pointer() for a in win.screen.areas}
    view = area.spaces.active
    overlay = view.overlay
    key = 'view.viewport_hud'
    lock = 'axismeld_layout_locked'
    workspace = win.workspace
    saved_lock = workspace.get(lock)
    split = False

    def source():
        region = next(r for r in area.regions if r.type == 'WINDOW')
        return ctx.temp_override(window=win, area=area, region=region)

    def flags(v):
        o = v.overlay
        return (o.show_overlays, o.show_text, o.show_stats, o.show_performance,
                v.axismeld_hud_readouts, o.show_floor, o.show_cursor)

    def row(enabled, checked):
        item = _rows()['maya.pane.show.viewport.hud']
        assert item['command'] == key and item['indicator'] == 'checkbox', item
        assert item['enabled'] == enabled and item['checked'] == checked, item
        return item

    def shot(label):
        region = next(r for r in area.regions if r.type == 'WINDOW')
        image = _panel_image(api, region, 'hud-' + label)
        return image[-245:-4, :min(230, region.width // 2)]

    saved = flags(view)
    assert view.axismeld_viewport_hud
    try:
        with source():
            workspace[lock] = 0
            assert bpy.ops.view3d.axismeld_side_by_side() == {'FINISHED'}
            split = True
        yield from wait(10)
        other, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a.as_pointer() not in others)
        peer = other.spaces.active
        control = peer.axismeld_viewport_hud, flags(peer)
        overlay.show_overlays = overlay.show_text = overlay.show_stats = True
        overlay.show_performance = False
        view.axismeld_hud_readouts = 2  # Focal Length
        area.tag_redraw()
        yield from wait(8)
        baseline = flags(view)
        before = shot('before')
        with source():
            row(True, True)
            assert hotbox_runtime.dispatch(ctx, key) == {'FINISHED'}
            row(True, False)
        yield from wait(8)
        hidden = shot('hidden')
        assert _changed(before, hidden) > 120
        assert flags(view) == baseline and not view.axismeld_viewport_hud
        assert (peer.axismeld_viewport_hud, flags(peer)) == control
        with source():
            assert hotbox_runtime.dispatch(ctx, key) == {'FINISHED'}
            row(True, True)
        yield from wait(8)
        restored = shot('restored')
        assert _changed(before, restored) < 20
        assert flags(view) == baseline
        with source():
            assert hotbox_runtime.dispatch(ctx, key) == {'FINISHED'}
            for item in ('display.hud_object_details', 'display.hud_poly_count', 'display.hud_evaluation'):
                assert hotbox_runtime.dispatch(ctx, item) == {'FINISHED'}, item
            assert flags(view)[1:4] == (False, False, True)
            overlay.show_overlays = False
            assert row(False, False)['reason']
            assert viewport_actions.run(ctx, key) == {'CANCELLED'}
            assert not view.axismeld_viewport_hud and not overlay.show_overlays
            overlay.show_overlays = True
            assert hotbox_runtime.dispatch(ctx, key) == {'FINISHED'}
            assert flags(view)[1:4] == (False, False, True) and view.axismeld_hud_readouts == 2
            assert (peer.axismeld_viewport_hud, flags(peer)) == control
    finally:
        try:
            view.axismeld_viewport_hud = True
            (overlay.show_overlays, overlay.show_text, overlay.show_stats,
             overlay.show_performance, view.axismeld_hud_readouts) = saved[:5]
            if split:
                with source():
                    assert bpy.ops.view3d.axismeld_previous_arrangement() == {'FINISHED'}
        finally:
            if saved_lock is not None:
                workspace[lock] = saved_lock
            elif lock in workspace:
                del workspace[lock]
    yield from wait(8)


def cases():
    return [('viewport_hud', _hud)]
