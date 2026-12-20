# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""L03: real 6/7 presses across an isolated view and its independent peer."""
from time import perf_counter

import bmesh
import bpy
import gpu

from axismeld import adapter, viewport_actions
from axismeld_r3_camera_cases import _fixture


def _pair(api, *, faces, peer_only=False):
    ctx, win = bpy.context, api['win']
    wait, log = api['wait'], api['log']
    windows = ctx.window_manager.windows
    initial = set(windows)
    engine = 'BLENDER_EEVEE' if faces else 'BLENDER_WORKBENCH'
    log('RC_SHADING_BACKEND', engine, gpu.platform.backend_type_get())
    with _fixture(api) as owned:
        with api['view']():
            scene, main, layer = ctx.scene, ctx.space_data, ctx.view_layer
            render, camera = scene.render, owned[0]
            assert not main.local_view and main.shading.type == 'SOLID'
            original = render.engine, tuple(ctx.tool_settings.mesh_select_mode), main.shading.use_scene_lights
            mesh = bpy.data.meshes.new('RC shading cube')
            bm = bmesh.new()
            try:
                bmesh.ops.create_cube(bm, size=1.5)
                bm.to_mesh(mesh)
            finally:
                bm.free()
            obj = bpy.data.objects.new('RC isolated', mesh)
            scene.collection.objects.link(obj)
            obj.location = ctx.region_data.view_location
            camera.select_set(False)
            obj.select_set(True)
            layer.objects.active = obj
            layer.update()

        def protected():
            return (scene.camera, scene.world, render.engine, render.filepath, render.resolution_x,
                    render.resolution_y, render.resolution_percentage, render.use_border,
                    render.use_multiview, camera.data, camera.matrix_world.copy(), camera.data.lens,
                    layer.objects.active, tuple(o.name for o in layer.objects if o.select_get(view_layer=layer)),
                    tuple((lamp.session_uid, lamp.energy, tuple(lamp.color)) for lamp in bpy.data.lights),
                    obj.matrix_world.copy(), tuple(obj.users_collection))

        def state(view):
            shading = view.shading
            return (shading.type, shading.use_scene_lights, shading.use_scene_lights_render,
                    shading.use_scene_world, shading.use_scene_world_render, shading.color_type,
                    view.camera, view.use_local_camera, view.overlay.show_overlays)

        try:
            render.engine = engine
            yield from wait(6)
            with api['view']():
                assert ctx.engine == engine and ctx.scene.camera == camera
                assert bpy.ops.screen.area_dupli('INVOKE_DEFAULT', False) == {'FINISHED'}
            yield from wait(12)
            child, = set(windows) - initial
            area, = child.screen.areas
            region = next(r for r in area.regions if r.type == 'WINDOW')
            peer = area.spaces.active
            assert child.scene == scene and child.view_layer == layer and peer != main

            def other():
                return ctx.temp_override(window=child, area=area, region=region)

            if faces:
                with api['view']():
                    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
                    bpy.ops.mesh.select_mode(type='FACE')
                    bpy.ops.mesh.select_all(action='DESELECT')
                    edit = bmesh.from_edit_mesh(mesh)
                    edit.faces.ensure_lookup_table()
                    edit.faces[2].select_set(True)
                    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
                yield from wait(5)
            yield from api['tap']('I', shift=True, count=10)
            assert main.local_view and not peer.local_view
            if not faces:
                # The rendered Workbench viewport has no scene-light switch.
                peer.shading.type = 'RENDERED'
            main.shading.use_scene_lights = True
            peer.shading.use_scene_lights = True
            yield from wait(8)
            base, primary, secondary = protected(), state(main), state(peer)
            assert primary[:2] == ('SOLID', True)
            assert secondary[:2] == ('SOLID' if faces else 'RENDERED', True)

            def verify(label, mode, lights):
                assert protected() == base and scene.camera == camera and render.engine == engine, label
                assert state(main) == primary, (label, state(main), primary)
                assert state(peer) == (mode, lights, *secondary[2:]), (label, state(peer))
                assert main.local_view and not peer.local_view and obj.local_view_get(main)
                assert not camera.local_view_get(main)
                with api['view']():
                    if faces:
                        assert ctx.mode == 'EDIT_MESH' and tuple(main.axismeld_isolate_faces() or ()) == (2,)
                        live = bmesh.from_edit_mesh(mesh)
                        assert [i for i, f in enumerate(live.faces) if f.select] == [2]
                        assert not any(f.hide for f in live.faces)
                    else:
                        assert ctx.mode == 'OBJECT' and obj.select_get()
                log('RC_SHADING_STATE', engine, label, primary[:3], state(peer)[:3], camera.name)

            def availability(override, preview, lights):
                with override():
                    ready, reason = adapter.available(ctx, 'view.material_preview')
                    lamp, why = viewport_actions.available(ctx, 'view.scene_lights')
                    log('RC_SHADING_GATES', ctx.engine, ready, reason, lamp, why)
                    assert (ready, lamp) == (preview, lights)

            def peer_key(key):
                x, y = region.x + region.width // 2, region.y + region.height // 2
                child.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
                yield from wait(3)
                for value in ('PRESS', 'RELEASE'):
                    child.event_simulate(type=key, value=value, x=x, y=y)
                    yield from wait(4)

            availability(api['view'], False, False)
            availability(other, faces, False)
            verify('start', *secondary[:2])
            if not peer_only:
                for key in ('SIX', 'SEVEN'):
                    yield from api['tap'](key)
                    verify('isolated-' + key, *secondary[:2])
            if not faces:
                for key in ('SIX', 'SEVEN'):
                    yield from peer_key(key)
                    verify('workbench-' + key, *secondary[:2])
                return

            # One small material preview only. A post-pixel callback is not a
            # shader compiler timer. Record the separate global job observation.
            first = []
            shader_samples = []

            def drawn():
                if ctx.window == child and ctx.area == area and ctx.region == region and peer.shading.type == 'MATERIAL':
                    if not first:
                        first.append(perf_counter())

            x, y = region.x + region.width // 2, region.y + region.height // 2
            child.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
            yield from wait(3)
            handle = bpy.types.SpaceView3D.draw_handler_add(drawn, (), 'WINDOW', 'POST_PIXEL')
            try:
                started = perf_counter()
                for value in ('PRESS', 'RELEASE'):
                    child.event_simulate(type='SIX', value=value, x=x, y=y)
                idle = resets = 0
                timeline = scene.frame_current, scene.frame_subframe
                while idle < 5:
                    yield from wait(1)
                    elapsed = perf_counter() - started
                    busy = bpy.app.is_job_running('SHADER_COMPILATION')
                    if not shader_samples or shader_samples[-1][1] != busy:
                        shader_samples.append((round(elapsed, 4), busy))
                    idle = idle + 1 if first and not busy else 0
                    assert elapsed < 45, (first, shader_samples, resets)
                    # SHADER_COMPILATION includes pipelines compiled since the
                    # last frame update. Start a fresh observation interval at
                    # the exact same time, never advance the user's timeline.
                    if first and busy:
                        scene.frame_set(timeline[0], subframe=timeline[1])
                        assert (scene.frame_current, scene.frame_subframe) == timeline
                        resets += 1
                log('RC_MATERIAL_FIRST_POST_PIXEL_SECONDS', round(first[0] - started, 4),
                    'SHADER_JOB_SAMPLES', shader_samples, 'FRAME_UPDATES', resets,
                    'IDLE_OBSERVED_SECONDS', round(elapsed, 4))
            finally:
                bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
            verify('peer-preview', 'MATERIAL', False)
            availability(other, True, True)
            yield from api['tap']('SEVEN')
            verify('isolated-cannot-light-peer', 'MATERIAL', False)
            yield from peer_key('SEVEN')
            verify('peer-scene-lights', 'MATERIAL', True)
            yield from api['tap']('SIX')
            verify('isolated-cannot-reset-peer', 'MATERIAL', True)
        finally:
            for window in set(windows) - initial:
                with ctx.temp_override(window=window):
                    assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
            yield from wait(8)
            with api['view']():
                if main.local_view:
                    assert bpy.ops.view3d.localview('EXEC_DEFAULT', False, frame_selected=False) == {'FINISHED'}
                if ctx.mode == 'EDIT_MESH':
                    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
                render.engine, ctx.tool_settings.mesh_select_mode, main.shading.use_scene_lights = original
                bpy.data.objects.remove(obj, do_unlink=True)
                if not mesh.users:
                    bpy.data.meshes.remove(mesh)
                assert not main.local_view and set(windows) == initial


def _workbench(api):
    yield from _pair(api, faces=False)


def _face_preview(api):
    yield from _pair(api, faces=True)


def cases():
    return [('shading_workbench_pair', _workbench), ('shading_face_pair', _face_preview),
            ('shading_face_peer', lambda api: _pair(api, faces=True, peer_only=True))]
