# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirm a native timeline camera search, including a moved cut."""
import sys

import bpy
from axismeld import camera_cuts, popup_choices


def _search(api, stale):
    ctx, win = bpy.context, api['win']
    wait, put = api['wait'], api['put']
    scene = win.scene
    assert not scene.timeline_markers and not scene.use_preview_range
    original = scene.frame_current, scene.frame_subframe, scene.camera
    with api['view']():
        timeline = camera_cuts._timeline(ctx)
        assert timeline
        enabled = camera_cuts.checked(ctx)
        if not enabled:
            assert bpy.ops.anim.axismeld_cut_slider() == {'FINISHED'}
    region = next(r for r in timeline.regions if r.type == 'WINDOW')
    point = region.x + region.width // 2, region.y + region.height // 2
    data = bpy.data.cameras.new('RC Cut')
    camera = bpy.data.objects.new('RC Cut', data)
    scene.collection.objects.link(camera)
    marker = scene.timeline_markers.new('RC Shot', frame=37)
    try:
        marker.camera = camera
        scene.frame_set(63)
        put('MOUSEMOVE', 'NOTHING', point)
        yield from wait(6)
        with ctx.temp_override(window=win, area=timeline, region=region):
            result = bpy.ops.anim.axismeld_camera_cut_jump('INVOKE_DEFAULT', False, from_view=False, step=0)
            assert result == {'INTERFACE'}, result
        yield from wait(8)
        api['grab']('camera-cut-stale' if stale else 'camera-cut-search')
        if stale:
            marker.frame = 48
            yield from wait(4)
        assert scene.frame_current == 63 and scene.camera == camera
        execute = camera_cuts.ANIM_OT_axismeld_camera_cut_jump.execute.__code__
        take = popup_choices.take_search.__code__
        selected, results = [], []

        def watch(frame, event, value):
            if event == 'return' and frame.f_code is take:
                selected.append(value)
            if event == 'return' and frame.f_code is execute:
                results.append(value)

        previous = sys.getprofile()
        sys.setprofile(watch)
        try:
            put('RET', pt=point)
            yield from wait(3)
            put('RET', 'RELEASE', point)
            yield from wait(8)
        finally:
            sys.setprofile(previous)
        api['log']('RC_CAMERA_SEARCH', stale, marker.frame, scene.frame_current, results)
        request, = selected
        assert request and request[1] == '0' and request[0][1][0][0] == 37
        assert results == [{'CANCELLED'} if stale else {'FINISHED'}], results
        assert scene.frame_current == (63 if stale else 37) and scene.camera == camera
        assert marker.frame == (48 if stale else 37) and marker.camera == camera
    finally:
        scene.timeline_markers.remove(marker)
        scene.frame_set(original[0], subframe=original[1])
        scene.camera = original[2]
        bpy.data.objects.remove(camera, do_unlink=True)
        if not data.users:
            bpy.data.cameras.remove(data)
        with api['view']():
            if not enabled and camera_cuts.checked(ctx):
                assert bpy.ops.anim.axismeld_cut_slider() == {'FINISHED'}


def cases():
    return [('camera_cut_search', lambda api: _search(api, False)),
            ('camera_cut_stale', lambda api: _search(api, True))]
