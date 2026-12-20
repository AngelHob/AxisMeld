# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Render a moving cube through the live top bar on a private Windows desktop."""
import argparse
import os
from pathlib import Path
import shutil
import sys
import time
import traceback


def launch():
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--tide', type=Path, help='Root of the generated Tide07 project')
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    command = [str(args.blender.resolve(strict=True)), '--offline-mode', '--disable-autoexec',
               '--enable-event-simulate', '--window-geometry', '60', '60', '1920', '1000',
               '--threads', '4', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    if args.tide:
        for folder in ('shots', 'assets', 'textures'):
            shutil.copytree(args.tide / folder, root / 'project' / folder)
        command += ['--', str(root / 'project' / 'shots' / 'Tide07.blend')]
    result = run_private(command, isolated_environment(root), log, timeout=300)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    print(result)
    if result['returncode'] or result['foreground'] or b'RENDER_OUTPUT_PASS' not in data or b'Traceback' in data:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy
from bl_ui import space_axismeld_menubar as ui


def pixels(path, size):
    assert path.is_file() and path.stat().st_size > 128, path
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        assert tuple(image.size) == size
        red = image.pixels[:][::4]
        assert max(red) - min(red) > .04
        return red
    finally:
        bpy.data.images.remove(image)


def window():
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
    ctx = bpy.context
    assert not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
    tide = '--' in sys.argv
    if tide:
        path = Path(sys.argv[sys.argv.index('--') + 1])
        assert path.resolve() == root / 'project' / 'shots' / 'Tide07.blend'
        assert bpy.ops.wm.open_mainfile(filepath=str(path), use_scripts=False, load_ui=False) == {'FINISHED'}
        yield .65
    win, = ctx.window_manager.windows
    scene = win.scene
    render = scene.render
    ctx.preferences.view.render_display_type = 'NONE'
    ctx.preferences.view.language = 'zh_HANS'
    render.resolution_percentage = 100
    size = (320, 180) if tide else (160, 96)
    render.resolution_x, render.resolution_y = size
    render.image_settings.file_format = 'PNG'
    render.use_file_extension = True
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 2
    scene.cycles.use_denoising = False
    if hasattr(scene, 'eevee') and hasattr(scene.eevee, 'taa_render_samples'):
        scene.eevee.taa_render_samples = 2
    first_frame, last_frame = (42, 43) if tide else (1, 2)
    scene.frame_start, scene.frame_end = first_frame, last_frame
    assert scene.camera
    if tide:
        assert bpy.data.libraries and scene.compositing_node_group
        assert not any(node.type == 'OUTPUT_FILE' for node in scene.compositing_node_group.nodes)
        cuts = {m.frame: m.camera.name for m in scene.timeline_markers if m.camera}
        assert set(cuts) == {1, 43, 103} and cuts[1] != cuts[43]
        expected = [(42, cuts[1]), (43, cuts[43])]
    else:
        expected = [(1, scene.camera.name), (2, scene.camera.name)]
        cube, = [ob for ob in scene.objects if ob.type == 'MESH']
        for frame, position in ((1, -1.3), (2, 1.3)):
            cube.location.x = position
            assert cube.keyframe_insert(data_path='location', frame=frame)
    top = {}

    def watch(_self, context):
        if context.window == win:
            top.update(area=context.area, region=context.region)

    bpy.types.TOPBAR_HT_upper_bar.append(watch)
    with ctx.temp_override(window=win):
        ctx.window_manager.axismeld_viewport_menus = 'RENDERING'
    yield .75
    bpy.types.TOPBAR_HT_upper_bar.remove(watch)
    assert top['area'].type == 'TOPBAR'

    def key(event):
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type=event, value=value, x=410, y=510)

    complete, cancelled, frames = [], [], []
    bpy.app.handlers.render_complete.append(lambda s: complete.append(s.render.engine))
    bpy.app.handlers.render_cancel.append(lambda s: cancelled.append(s.render.engine))
    bpy.app.handlers.render_post.append(lambda s: frames.append((s.frame_current, s.camera.name)))
    menu = 'menubar.arnold'
    for engine in ('BLENDER_WORKBENCH', 'CYCLES', 'BLENDER_EEVEE'):
        render.engine = engine
        render.filepath = str(root / (engine + '-####'))
        yield .5
        for index, action in ((1, 'render.image'), (2, 'render.animation')):
            complete.clear()
            frames.clear()
            scene.frame_set(first_frame)
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=410, y=510)
            yield .15
            with ctx.temp_override(window=win, **top):
                assert ui._menu_nodes(ctx, menu)[index]['native_key'] == action
                assert bpy.ops.wm.call_menu(name=ui._MENU_NAMES[menu]) in ({'INTERFACE'}, {'FINISHED'})
            yield .35
            print('SELECT', engine, action, flush=True)
            # Home selects the tear-off grip above the first command.
            key('HOME')
            for _ in range(index + 1):
                key('DOWN_ARROW')
            key('RET')
            deadline = time.monotonic() + 80
            yield .65
            while not complete or bpy.app.is_job_running('RENDER'):
                if not complete and not frames and not bpy.app.is_job_running('RENDER'):
                    assert bpy.ops.screen.screenshot(filepath=str(root / 'no-job.png')) == {'FINISHED'}
                    raise AssertionError((engine, action, 'no render job'))
                assert not cancelled and time.monotonic() < deadline, (engine, action, frames, cancelled)
                yield .1
            assert not cancelled and complete == [engine] and render.engine == engine
            print('FRAMES', engine, frames, flush=True)
            assert frames == expected[:index], (frames, expected[:index])
            if index == 1:
                still = root / (engine + '-still.png')
                bpy.data.images['Render Result'].save_render(str(still), scene=scene)
                pixels(still, size)
                assert not Path(render.frame_path(frame=first_frame)).exists()
            else:
                first, second = [pixels(Path(render.frame_path(frame=n)), size) for n in (first_frame, last_frame)]
                changed = sum(abs(a - b) > .05 for a, b in zip(first, second))
                assert changed > 200, changed
                print('PIXELS_CHANGED', engine, changed, flush=True)
            yield .35
    print('RENDER_OUTPUT_PASS', flush=True)


steps = window()


def tick():
    try:
        return next(steps)
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


# Loading the optional shot clears non-persistent timers before the next tick.
bpy.app.timers.register(tick, first_interval=.7, persistent=True)
