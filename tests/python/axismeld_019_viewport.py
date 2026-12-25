# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private Windows GUI regression for #94 and #98. Launch once per graphics backend."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback

HERE = Path(__file__).resolve()


def launch():
    from axismeld_edge_style_pixels import measure
    from axismeld_monitor_runner import isolated_environment, run_private
    from PIL import Image

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--backend', choices=('vulkan', 'opengl'), required=True)
    args = parser.parse_args()
    assert __debug__ and sys.platform == 'win32'
    exe = args.blender.resolve(strict=True)
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(folder)
    env.update(LOCALAPPDATA=str(folder / 'local'), AXM_VIEW_BACKEND=args.backend)
    args = [str(exe), '--factory-startup', '--disable-autoexec', '--offline-mode', '--enable-event-simulate',
            '--gpu-backend', args.backend, '--window-geometry', '40', '40', '1600', '960',
            '--python-exit-code', '1', '--python', str(HERE)]
    log = folder / 'events.log'
    process = run_private(args, env, log, timeout=160)
    (folder / 'process.json').write_text(json.dumps(process), 'utf8')
    output = log.read_text('utf8', errors='replace')
    print(output[-2400:], flush=True)
    assert process['samples'] and process['foreground'] == process['returncode'] == 0, process
    assert 'AXM019_VIEW_OK' in output and not any(word in output for word in (
        'Traceback', 'BLI_assert', 'ERROR runtime property', 'Not freed memory', 'Error: Python:')), log
    rows = json.loads((folder / 'samples.json').read_text('utf8'))
    results = {}
    for stage, sample in rows.items():
        with Image.open(folder / (stage + '.png')) as image:
            rgb = image.convert('RGB')
            results[stage] = {edge: measure(rgb, coords) for edge, coords in sample.items()}
        print(stage, results[stage])
    (folder / 'pixels.json').write_text(json.dumps(results, indent=2), 'utf8')
    for stage, sample in results.items():
        hard, soft = sample['hard'], sample['soft']
        if stage[0] == '0':
            assert max(hard['coverage'], soft['coverage']) < .05, (stage, sample)
        else:
            assert hard['coverage'] > .94, (stage, sample)
            if stage[1] == '1':
                assert .35 < soft['coverage'] < .84 and soft['cycles'] >= 5, (stage, sample)
            else:
                assert soft['coverage'] > .94, (stage, sample)
    print('AXM019_VIEW_PIXELS_OK', folder)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import gpu
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Euler, Quaternion, Vector
from axismeld import camera_views, polygon_display
from bl_ui import space_axismeld_channel_host as host, space_axismeld_channel_shape as shape
from bl_ui.space_axismeld_view import _view_origin

sys.path.insert(0, str(HERE.parent))
from axismeld_scene_fixture import ensure_factory_objects

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert os.environ['AXISMELD_TEST_DESKTOP'] and not bpy.app.background
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT) and not bpy.data.filepath
ctx = bpy.context
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False


def wait(count=5):
    for _ in range(count):
        yield


def suite():
    backend = gpu.platform.backend_type_get().lower()
    print('AXM019_GRAPHICS', os.getpid(), backend, flush=True)
    assert backend == os.environ['AXM_VIEW_BACKEND']
    ensure_factory_objects()
    win = ctx.window
    preset = bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig')
    assert preset and bpy.utils.keyconfig_set(preset)
    yield from wait(10)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(23)
    area, = [a for a in win.screen.areas if a.type == 'VIEW_3D']
    region = next(r for r in area.regions if r.type == 'WINDOW')
    view = area.spaces.active
    rv = view.region_3d

    def override():
        return ctx.temp_override(window=win, area=area, region=region)

    def switch(target=None):
        identity = camera_views.panel_identity(target) if target else ''
        selected = set(ctx.selected_objects), ctx.active_object
        assert bpy.ops.view3d.axismeld_view_camera_switch(source=_view_origin(ctx), target=identity) == {'FINISHED'}
        assert selected == (set(ctx.selected_objects), ctx.active_object)
        assert camera_views.toolbar_current(view) == target and view.lock_camera == bool(target)
        assert ctx.scene.camera == render

    def button(target):
        count = len(bpy.data.cameras)
        identity = camera_views.panel_identity(target) if target else ''
        assert bpy.ops.view3d.axismeld_view_camera_button(
            source=_view_origin(ctx), target=identity, create=target is None) == {'FINISHED'}
        assert len(bpy.data.cameras) == count + int(target is None)
        assert ctx.active_object == view.camera and tuple(ctx.selected_objects) == (view.camera,)
        assert rv.view_perspective == 'CAMERA' and view.lock_camera and view.use_local_camera
        assert ctx.scene.camera == render

    def event(kind, value, dx=0, dy=0, alt=False):
        win.event_simulate(type=kind, value=value, x=region.x + region.width // 2 + dx,
                           y=region.y + region.height // 2 + dy, alt=alt)

    def gesture(hotbox=False):
        event('MOUSEMOVE', 'NOTHING')
        yield from wait(3)
        if hotbox:
            event('SPACE', 'PRESS')
            yield
        key = 'LEFTMOUSE' if hotbox else 'RIGHTMOUSE'
        dx = -95 if hotbox else 55
        event(key, 'PRESS', alt=not hotbox)
        yield from wait(2)
        event('MOUSEMOVE', 'NOTHING', dx, alt=not hotbox)
        yield from wait(2)
        event(key, 'RELEASE', dx, alt=not hotbox)
        yield
        if hotbox:
            event('SPACE', 'RELEASE', dx)
        yield from wait(8)

    with override():
        assert polygon_display.in_maya(ctx)
        render = ctx.scene.camera
        cube = bpy.data.objects['Cube']
        other = bpy.data.objects.new('Camera_B', render.data.copy())
        ctx.collection.objects.link(other)
        other.matrix_world = render.matrix_world.copy()
        other.location.x += 1
        ctx.view_layer.update()
        for selection in ((), (cube,), (cube, render)):
            bpy.ops.object.select_all(action='DESELECT')
            for obj in selection:
                obj.select_set(True)
            ctx.view_layer.objects.active = cube if selection else None
            switch(render)
            switch(other)
            switch()
        original = render.matrix_world.copy()
        switch(other)
        before = other.matrix_world.copy()
    yield from wait()
    yield from gesture()
    assert other.matrix_world != before and render.matrix_world == original
    with override():
        after = other.matrix_world.copy()
        button(other)
        assert other.matrix_world == after
        switch(render)
    yield from wait()
    yield from gesture(hotbox=True)
    assert rv.view_perspective == 'ORTHO' and abs(rv.view_rotation.w) > .999 and not view.lock_camera
    yield from gesture()
    assert other.matrix_world == after and render.matrix_world == original
    print('AXM019_CAMERA_SWITCH_OK', flush=True)

    def points():
        return [location_3d_to_region_2d(region, rv, Vector(p)) for p in (
            (-.8, .7, .45), (.75, .6, -.4), (.65, -.8, .55), (-.7, -.65, -.5))]

    with override():
        cube.location = (.85, -.55, .35)
        ctx.view_layer.update()
    for mode, follow in ((mode, follow) for mode in ('PERSP', 'ORTHO') for follow in (None, cube)):
        with override():
            switch(other)
            assert not rv.lock_rotation
            switch()
            rv.view_perspective = mode
            rv.view_rotation = Euler((.28, -.17, .35)).to_quaternion()
            rv.view_location, rv.view_distance = (0, 0, 0), 12
            view.lens = 46
            view.lock_object = follow
            area.tag_redraw()
        yield from wait(10)
        with override():
            initial = points()
            selected = set(ctx.selected_objects), ctx.active_object
            count = len(bpy.data.cameras)
            locks = view.lock_camera, rv.lock_rotation, view.lock_bone
            assert bpy.ops.view3d.axismeld_view_camera_button(
                source=_view_origin(ctx), target='') == {'FINISHED'}
        yield from wait()
        with override():
            assert len(bpy.data.cameras) == count and ctx.scene.camera == render
            assert selected == (set(ctx.selected_objects), ctx.active_object)
            assert rv.view_perspective == mode and view.lock_object == follow
            assert (view.lock_camera, rv.lock_rotation, view.lock_bone) == locks
            assert max((a - b).length for a, b in zip(initial, points())) < .1
            button(None)
            created = view.camera
            assert view.lock_object is None and not view.lock_bone and not rv.lock_rotation
            assert created.data.type == mode and created.data.lens == 46
        yield from wait(12)
        assert ctx.scene.camera == render and render.matrix_world == original
        errors = [(a - b).length for a, b in zip(initial, points())]
        print('AXM019_CAMERA_PIXELS', mode, bool(follow), errors, flush=True)
        assert max(errors) < .1, errors
        common = next(a for a in win.screen.areas if host.is_common(a))
        with ctx.temp_override(window=win, area=common, region=host.host_region(common)):
            assert shape.available(ctx, created) and shape._editable(ctx, created)
            prop = 'lens' if mode == 'PERSP' else 'ortho_scale'
            assert prop in [item[0] for item in shape._fields(ctx, created)]
            setattr(created.data, prop, 54)
            assert getattr(created.data, prop) == 54 and render.data.lens != 54
        with override():
            bpy.ops.object.select_all(action='DESELECT')
            ctx.view_layer.objects.active = cube
            cube.select_set(True)
            button(created)
            switch()
    print('AXM019_CREATE_COMMON_OK', flush=True)

    with override():
        bpy.ops.object.select_all(action='DESELECT')
        for ob in tuple(ctx.visible_objects):
            ob.hide_set(True)
        mesh = bpy.data.meshes.new('019 Wire')
        mesh.from_pydata([(x, y, 0) for y in (-2, -1, 0, 1, 2) for x in (-2, 2)],
                         [], [(i, i + 1, i + 3, i + 2) for i in range(0, 8, 2)])
        mesh.update()
        obj = bpy.data.objects.new('019 Wire', mesh)
        ctx.collection.objects.link(obj)
        ctx.view_layer.objects.active = obj
        obj.select_set(True)
        next(e for e in mesh.edges if set(e.vertices) == {6, 7}).use_edge_sharp = True
        mesh.polygons[1].use_smooth = True
        mesh.update()
        overlay = view.overlay
        overlay.show_overlays = True
        overlay.show_floor = overlay.show_ortho_grid = overlay.show_axis_x = overlay.show_axis_y = False
        overlay.show_cursor = overlay.show_wireframes = False
        overlay.wireframe_threshold = overlay.wireframe_opacity = 1
        view.shading.type = 'SOLID'
        view.shading.light = 'FLAT'
        rv.view_perspective = 'ORTHO'
        rv.view_rotation = Quaternion((1, 0, 0, 0))
        rv.view_location, rv.view_distance = (0, 0, 0), 7
        ctx.view_layer.update()
    yield from wait(8)

    def signature():
        return ([tuple(v.co) for v in mesh.vertices], [(tuple(e.vertices), e.use_edge_sharp) for e in mesh.edges],
                [p.use_smooth for p in mesh.polygons], [tuple(n.vector) for n in mesh.corner_normals])

    saved = signature()
    samples = {}
    command = 'display.soft_hard_edges'
    for stage in ('00', '01', '11', '01-again', '11-again', '10', '00-again'):
        with override():
            wire, style = bool(int(stage[0])), bool(int(stage[1]))
            overlay.show_wireframes = wire
            if polygon_display.state(ctx, command)[1] != style:
                assert bpy.ops.view3d.axismeld_polygon_guides(command=command) == {'FINISHED'}
            assert overlay.show_wireframes == wire and polygon_display.state(ctx, command)[1] == style
            assert polygon_display._handle is None, 'Style must not install a separate Python draw pass'
        yield from wait(10)
        with override():
            coords = {}
            for name, y in [('hard', 1), ('soft', 0)]:
                pts = [location_3d_to_region_2d(region, rv, Vector((x, y, 0))) for x in (-1.8, 1.8)]
                coords[name] = [(region.x + p.x, region.y + p.y) for p in pts]
            samples[stage] = coords
            assert signature() == saved
            assert bpy.ops.screen.screenshot(filepath=str(ROOT / (stage + '.png'))) == {'FINISHED'}
    (ROOT / 'samples.json').write_text(json.dumps(samples, indent=2), 'utf8')
    print('AXM019_VIEW_OK', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.8)
