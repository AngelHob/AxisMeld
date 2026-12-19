# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private-window camera fixture, real hotbox snapshots and command dispatch."""

import bpy
from axismeld import hotbox_runtime
from axismeld_r3_camera_cases import _fixture
from axismeld_r4_filter_cases import _rows


def _frame(api):
    with _fixture(api) as owned, api['view']():
        ctx = bpy.context
        v, rv, scene = ctx.space_data, ctx.region_data, ctx.scene
        render, overlay = scene.render, v.overlay
        camera = owned[0]
        data = camera.data
        peer = bpy.data.objects.new('R10 Shared Camera', data)
        ctx.collection.objects.link(peer)
        owned.append(peer)
        saved = (overlay.show_camera_guides, overlay.show_camera_passepartout,
                 overlay.show_overlays, render.use_border)

        def dispatch(key, ok=True):
            result = hotbox_runtime.dispatch(ctx, 'view.' + key)
            assert result == ({'FINISHED'} if ok else {'CANCELLED'}), (key, result)

        def state():
            return (scene.camera, v.camera, peer.data, data.show_sensor, data.show_safe_areas,
                    data.show_passepartout, data.passepartout_alpha, data.lens, data.sensor_fit,
                    tuple(camera.matrix_world.translation), rv.view_camera_zoom,
                    tuple(rv.view_camera_offset), render.resolution_x, render.resolution_y)

        def rows(visible):
            tree = _rows()
            parent = 'maya.pane.view.camera_settings.'
            for suffix, checked in (('no_gate', not visible), ('resolution_gate', visible)):
                item = tree[parent + suffix]
                assert item['command'] == 'view.' + suffix and item['enabled'], item
                assert item['indicator'] == 'radio' and item['checked'] == checked, item
            assert tree[parent + 'film_gate']['enabled'] == visible
            assert tree[parent + 'safe_action']['enabled'] == visible
            assert tree[parent + 'gate_mask']['enabled']

        try:
            data.show_sensor = data.show_safe_areas = data.show_passepartout = True
            data.passepartout_alpha = .7
            render.use_border = False
            overlay.show_camera_guides = overlay.show_camera_passepartout = overlay.show_overlays = True
            dispatch('no_gate', False)
            rv.view_perspective = 'CAMERA'
            before = state()
            rows(True)
            dispatch('no_gate')
            dispatch('no_gate')
            assert not overlay.show_camera_guides and overlay.show_camera_passepartout
            rows(False)
            dispatch('film_gate', False)
            dispatch('safe_areas', False)
            overlay.show_overlays = False
            dispatch('resolution_gate', False)
            assert not overlay.show_overlays and not overlay.show_camera_guides
            overlay.show_overlays = True
            v.lock_camera = True
            dispatch('resolution_gate')
            dispatch('no_gate', False)
            assert overlay.show_camera_guides and v.lock_camera
            v.lock_camera = False
            render.use_border = True
            dispatch('no_gate', False)
            assert overlay.show_camera_guides and render.use_border
            render.use_border = False
            dispatch('resolution_gate')
            rows(True)
            assert state() == before and overlay.show_camera_passepartout
            api['log']('R10_FRAME', camera.name, peer.name)
        finally:
            v.lock_camera = False
            (overlay.show_camera_guides, overlay.show_camera_passepartout,
             overlay.show_overlays, render.use_border) = saved
    yield from api['wait'](6)


def cases():
    return [('camera_frame', _frame)]
