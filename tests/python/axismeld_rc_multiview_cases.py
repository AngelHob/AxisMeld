# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""L03 private windows, shared camera guides and independent navigation."""

import bpy
import gpu

from axismeld import camera_views, hotbox_runtime
from axismeld_r3_camera_cases import _camera, _fixture
from axismeld_r4_filter_cases import _rows


def _multiview(api):
    ctx = bpy.context
    windows = ctx.window_manager.windows
    before = set(windows)
    wait, log = api['wait'], api['log']
    with _fixture(api) as owned:
        with api['view']():
            scene, primary = ctx.scene, ctx.space_data
            render, sentinel = scene.render, owned[0]
            left = _camera(ctx, 'RC Local A', owned)
            right = bpy.data.objects.new('RC Local B', left.data)
            owned.append(right)
            ctx.collection.objects.link(right)
            left.location = (-2, 0, 9)
            right.location = (3, 0, 7)
            ctx.view_layer.update()
            data = left.data
            data.show_passepartout, data.passepartout_alpha = True, .65
            data.show_safe_areas = False
            sentinel.data.show_safe_areas = False
            sentinel.data.show_passepartout, sentinel.data.passepartout_alpha = True, .4
            overlay = primary.overlay
            saved = overlay.show_overlays, overlay.show_camera_guides, overlay.show_camera_passepartout
            assert bpy.ops.screen.area_dupli('INVOKE_DEFAULT', False) == {'FINISHED'}
        yield from wait(12)
        child, = set(windows) - before
        area, = child.screen.areas
        region = next(r for r in area.regions if r.type == 'WINDOW')

        def peer():
            return ctx.temp_override(window=child, area=area, region=region)

        def protected():
            return (scene.camera, sentinel.data, sentinel.data.show_safe_areas,
                    sentinel.data.show_passepartout, sentinel.data.passepartout_alpha,
                    render.resolution_x, render.resolution_y, render.resolution_percentage,
                    render.pixel_aspect_x, render.pixel_aspect_y, render.use_border,
                    render.use_multiview, render.views_format, render.engine,
                    data.show_passepartout, data.passepartout_alpha, data.show_safe_center,
                    data.lens, data.sensor_fit, ctx.view_layer.objects.active,
                    tuple(ctx.selected_objects), tuple(o.matrix_world.copy() for o in owned))

        def verify(stage, cameras, masks, safe):
            assert scene.camera == sentinel and left.data == right.data == data and sentinel.data != data, stage
            assert data.show_safe_areas == safe, stage
            for index, (override, camera, mask) in enumerate(zip(views, cameras, masks)):
                with override():
                    view = ctx.space_data
                    assert ctx.scene == scene and protected() == baseline, (stage, index)
                    assert view.use_local_camera and view.camera == camera, (stage, index)
                    assert ctx.region_data.view_perspective == 'CAMERA', (stage, index)
                    assert view.overlay.show_camera_passepartout == mask, (stage, index)
                    assert view.overlay.show_camera_guides and view.overlay.show_overlays, stage
                    rows = _rows()
                    for suffix, command, value in (
                            ('gate_mask', 'view.gate_mask', mask),
                            ('safe_action', 'view.safe_areas', safe if camera != sentinel else False)):
                        row = rows['maya.pane.view.camera_settings.' + suffix]
                        assert row['enabled'] and row['command'] == command, (stage, index, row)
                        assert row['indicator'] == 'checkbox' and row['checked'] == value, (stage, index, row)
            log('RC_CAMERA', stage, [o.name for o in cameras], masks, safe)

        try:
            views = api['view'], peer
            assert child != api['win'] and area.type == 'VIEW_3D' and area.spaces.active != primary
            with api['view']():
                baseline = protected()
                log('RC_CAMERA_BACKEND', gpu.platform.backend_type_get(), render.engine)
            for override, camera in zip(views, (left, right)):
                with override():
                    view = ctx.space_data
                    view.use_local_camera = True
                    view.camera = camera
                    ctx.region_data.view_perspective = 'CAMERA'
                    view.overlay.show_overlays = view.overlay.show_camera_guides = True
                    view.overlay.show_camera_passepartout = True
                    ctx.area.tag_redraw()
            yield from wait(8)
            verify('initial', (left, right), (True, True), False)
            for index, command, masks, safe in (
                    (0, 'view.gate_mask', (False, True), False),
                    (1, 'view.safe_areas', (False, True), True),
                    (1, 'view.gate_mask', (False, False), True),
                    (0, 'view.gate_mask', (True, False), True)):
                with views[index]():
                    assert hotbox_runtime.dispatch(ctx, command) == {'FINISHED'}, command
                yield from wait(4)
                verify((index, command), (left, right), masks, safe)

            # Switching only B to the render camera separates the guide states,
            # while the mask remains with B. Rejoin the shared data before toggling A.
            for target in (sentinel, right):
                with peer():
                    assert camera_views.choose(ctx, camera_views.panel_identity(target)) == {'FINISHED'}
                yield from wait(20)
                verify('switch B', (left, target), (True, False), True)
            with api['view']():
                assert hotbox_runtime.dispatch(ctx, 'view.safe_areas') == {'FINISHED'}
            yield from wait(4)
            verify('clear from A', (left, right), (True, False), False)
        finally:
            overlay.show_overlays, overlay.show_camera_guides, overlay.show_camera_passepartout = saved
            with peer():
                assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from wait(8)
        assert set(windows) == before


def _history_limit(api):
    ctx, wait = bpy.context, api['wait']
    windows = ctx.window_manager.windows
    previous = set(windows)
    back = bpy.ops.view3d.axismeld_view_back
    forward = bpy.ops.view3d.axismeld_view_forward

    def pose(i):
        return (i * .25, -i * .5, float(i % 4))

    def move(view, region, i):
        view.view_location = pose(i)
        region.tag_redraw()

    with api['view']():
        scene, active = ctx.scene, ctx.active_object
        selected = set(ctx.selected_objects)
        assert bpy.ops.screen.area_dupli('INVOKE_DEFAULT', False) == {'FINISHED'}
    yield from wait(12)
    child, = set(windows) - previous
    peer_area, = child.screen.areas
    peer_region = next(r for r in peer_area.regions if r.type == 'WINDOW')

    def peer():
        return ctx.temp_override(window=child, area=peer_area, region=peer_region)

    try:
        with peer():
            other = ctx.region_data
            move(other, peer_region, -1)
        yield from wait(5)
        with peer():
            move(other, peer_region, -2)
        yield from wait(5)
        with api['view']():
            view, region = ctx.region_data, ctx.region
            start = tuple(view.view_location)
            assert other != view and ctx.space_data.axismeld_view_history
        for index in range(1, 71):
            move(view, region, index)
            yield from wait(2)
        # Force idle redraws. They must not evict any of the 64 distinct positions.
        for _ in range(5):
            region.tag_redraw()
            yield from wait(2)
        assert tuple(view.view_location) == pose(70)
        yield from api['tap']('LEFT_BRACKET')
        assert tuple(view.view_location) == pose(69)
        with api['view']():
            for i in range(68, 6, -1):
                assert back.poll() and back('EXEC_DEFAULT', False) == {'FINISHED'}, i
                assert tuple(view.view_location) == pose(i), (i, tuple(view.view_location))
            assert not back.poll() and forward.poll()
            for i in range(8, 71):
                assert forward('EXEC_DEFAULT', False) == {'FINISHED'}
                assert tuple(view.view_location) == pose(i), i
            assert not forward.poll()
            assert back('EXEC_DEFAULT', False) == {'FINISHED'}
            move(view, region, 111)
            assert not forward.poll() and back.poll()
            assert back('EXEC_DEFAULT', False) == {'FINISHED'}
            assert tuple(view.view_location) == pose(69)
        yield from api['tap']('RIGHT_BRACKET')
        assert tuple(view.view_location) == pose(111)
        with peer():
            assert tuple(other.view_location) == pose(-2)
            assert back('EXEC_DEFAULT', False) == {'FINISHED'}
            assert tuple(other.view_location) == pose(-1)
        with api['view']():
            assert tuple(view.view_location) == pose(111) and not forward.poll()
            assert ctx.scene == scene and ctx.active_object == active and set(ctx.selected_objects) == selected
            view.view_location = start
            api['log']('RC_HISTORY_LIMIT', 70, (7, 70), 'branch', 111, 'peer', -1)
    finally:
        with peer():
            assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from wait(8)
        assert set(windows) == previous


def cases():
    return [('multiview_camera_isolation', _multiview), ('history_capacity', _history_limit)]
