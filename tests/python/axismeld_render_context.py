# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check Cycles GPU context restoration in factory-startup Windows GUI processes."""
import json
import os
from pathlib import Path
import sys
import threading
import time
import traceback

CASES = tuple(f'{backend}-{route}' for backend in ('vulkan', 'opengl') for route in ('direct', 'sync', 'ui'))


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2), encoding='utf8')


def launch():
    import argparse
    import hashlib
    import tempfile

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    if sys.platform != 'win32':
        parser.error('A private Windows desktop is required')
    script = Path(__file__).resolve()
    sys.path[:0] = [str(script.parent), str(Path.cwd() / 'tests' / 'python')]
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    with binary.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    result = dict(binarySha256=digest, cases={}, foreground=0, samples=0, failed=[])
    for name in CASES:
        directory = output / name
        directory.mkdir()
        log = directory / 'events.log'
        backend, route = name.split('-')
        command = [str(binary), '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--gpu-backend', backend, '--window-geometry', '80', '80', '1100', '760',
                   '--python-exit-code', '1', '--python', str(script)]
        if route == 'ui':
            command.insert(1, '--enable-event-simulate')
        with tempfile.TemporaryDirectory(prefix='isolated-', dir=directory) as temp:
            env = isolated_environment(temp)
            env['AXISMELD_RENDER_ARTIFACTS'] = str(directory)
            status = run_private(command, env, log, timeout=120)
        text = log.read_text(encoding='utf8', errors='replace')
        status['assertions'] = [line for line in text.splitlines() if 'BLI_assert failed:' in line]
        status['passed'] = (not status['returncode'] and not status['foreground'] and
                            not status['assertions'] and 'Traceback' not in text and
                            'RENDER_CASE_PASS ' + name in text and (directory / 'frames.json').is_file())
        result['cases'][name] = status
        result['foreground'] += status['foreground']
        result['samples'] += status['samples']
        if not status['passed']:
            result['failed'].append(name)
        print(name, status, flush=True)
    result['passed'] = not result['failed']
    write_json(output / 'result.json', result)
    if not result['passed']:
        raise SystemExit(1)
    print('AXISMELD_RENDER_CONTEXT_PASS', flush=True)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import gpu

C = bpy.context
ART = Path(os.environ['AXISMELD_RENDER_ARTIFACTS']).resolve()
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
BACKEND, ROUTE = ART.name.split('-')
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert ROOT.is_relative_to(ART)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and gpu.platform.backend_type_get() == BACKEND.upper()
prefs = C.preferences
prefs.use_preferences_save = False
prefs.view.show_splash = False
prefs.view.show_tooltips = False
prefs.view.language = 'en_US'
prefs.view.render_display_type = 'WINDOW'
history = []
frames = {}
main_thread = threading.get_ident()
print('BUILD', bpy.app.version_string, bpy.app.build_hash, gpu.platform.backend_type_get(), ART.name,
      'main thread', main_thread, flush=True)


def watch(event):
    def callback(scene, *_):
        # Async handlers run on a worker. Never change Blender data from here.
        record = (event, scene.frame_current, threading.get_ident())
        history.append(record)
        print('HANDLER', *record, flush=True)
    return callback


for event in ('render_init', 'render_pre', 'render_post', 'render_write',
              'render_complete', 'render_cancel'):
    getattr(bpy.app.handlers, event).append(watch(event))


def region(area):
    return next(r for r in area.regions if r.type == 'WINDOW')


def viewport(win):
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    return C.temp_override(window=win, area=area, region=region(area))


def shot(win, name):
    path = ART / (name + '.png')
    with C.temp_override(window=win):
        assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    assert path.stat().st_size > 0


def redraw(win, name):
    # A redraw request alone doesn't prove that the 3D View is still drawing.
    draws = []

    def on_draw():
        if C.window == win:
            draws.append(threading.get_ident())

    space = bpy.types.SpaceView3D
    handle = space.draw_handler_add(on_draw, (), 'WINDOW', 'POST_PIXEL')
    try:
        end = time.monotonic() + 10
        while not draws:
            assert time.monotonic() < end, '3D View stopped drawing'
            with viewport(win):
                C.area.tag_redraw()
            yield .1
    finally:
        space.draw_handler_remove(handle, 'WINDOW')
    assert set(draws) == {main_thread}
    shot(win, name + '-redraw')
    frames[name]['draws'] = len(draws)
    write_json(ART / 'frames.json', frames)


def check_image(scene, path, write, visible):
    assert path.is_file() == write
    if not write:
        bpy.data.images['Render Result'].save_render(str(path), scene=scene)
    image = bpy.data.images.load(str(path))
    try:
        assert tuple(image.size) == (96, 96) and image.channels == 4
        alpha = sum(pixel > .5 for pixel in image.pixels[3::4])
    finally:
        bpy.data.images.remove(image)
    if visible:
        assert 10 < alpha < 96 * 96, alpha
    else:
        assert alpha == 0, alpha
    print('ALPHA', path.name, alpha, flush=True)
    return alpha


def input_event(win, point, kind):
    x, y = point
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield .1
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type=kind, value=value, x=x, y=y)
        yield .08


def cancel_job(win):
    # Simulated Esc does not travel through the GHOST path setting G.is_break.
    # Use the actual Stop This Job button, anchored before variable status text.
    def progress(self, _context):
        self.layout.template_running_jobs()

    header = bpy.types.STATUSBAR_HT_header
    header.prepend(progress)
    try:
        deadline = time.monotonic() + 20
        while 'render_pre' not in [event for event, _, _ in history]:
            assert time.monotonic() < deadline
            yield .1
        yield .5
        assert bpy.app.is_job_running('RENDER')
        shot(win, 'running-job')
        scale = prefs.system.ui_scale
        yield from input_event(win, (round(260 * scale), round(11 * scale)), 'LEFTMOUSE')
    finally:
        header.remove(progress)


def render(win, name, *, write=True, visible=True, cancel=False, key=False):
    scene = win.scene
    scene.objects['Cube'].users_collection[0].hide_render = not visible
    # The native Stop Job button sets the job's stop flag. Animation checks
    # this at the end of a frame, unlike a still's G.is_break-only write guard.
    scene.cycles.samples = 262144 if cancel else 1
    path = ART / (name + '.png')
    scene.render.filepath = str(ART / 'stopped-####.png' if cancel else path)
    win.view_layer.update()
    assert not bpy.app.is_job_running('RENDER') and not path.exists()
    history.clear()
    print('BEGIN', name, flush=True)
    if ROUTE == 'ui':
        with viewport(win):
            point = (C.region.x + C.region.width // 2, C.region.y + C.region.height // 2)
            if not key:
                result = bpy.ops.render.render('INVOKE_DEFAULT', write_still=write, animation=cancel)
                assert result == {'RUNNING_MODAL'}
        if key:
            yield from input_event(win, point, 'F12')
        elif cancel:
            yield from cancel_job(win)
        end = time.monotonic() + (10 if cancel else 40)
        while (not history or history[-1][0] not in {'render_complete', 'render_cancel'} or
               bpy.app.is_job_running('RENDER')):
            assert time.monotonic() < end, (name, history)
            yield .1
        yield .3
    elif name == 'plain':
        assert bpy.ops.render.render(write_still=write) == {'FINISHED'}
    else:
        with viewport(win):
            assert bpy.ops.render.render(write_still=write) == {'FINISHED'}

    assert not bpy.app.is_job_running('RENDER')
    expected = ['render_init', 'render_pre']
    if cancel:
        expected.append('render_cancel')
        assert not path.exists() and not list(ART.glob('stopped*'))
    else:
        expected.append('render_post')
        if write:
            expected.append('render_write')
        expected.append('render_complete')
    assert [row[0] for row in history] == expected, (name, history)
    assert {row[1] for row in history} == {1}
    threads = {row[2] for row in history}
    assert len(threads) == 1 and (main_thread in threads) == (ROUTE != 'ui')
    frames[name] = dict(callbacks=list(history), mainThread=main_thread, writeStill=write, cancelled=cancel)
    if not cancel:
        frames[name]['alpha'] = check_image(scene, path, write, visible)
    yield from redraw(win, name)


def suite():
    win = C.window
    scene = win.scene
    assert C.window_manager.keyconfigs.active.name == 'Blender'
    scene.frame_start = scene.frame_end = 1
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.use_denoising = False
    scene.cycles.use_adaptive_sampling = False
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = 96
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    if ROUTE == 'direct':
        yield from render(win, 'startup')
    elif ROUTE == 'sync':
        yield from render(win, 'plain')
        yield from render(win, 'transparent', visible=False)
        yield from render(win, 'restored', write=False)
        assert frames['plain']['alpha'] == frames['restored']['alpha']
    else:
        # Blender can reuse write_still from an earlier operator. Exercise
        # the unmodified factory F12 shortcut before any explicit write.
        yield from render(win, 'f12', key=True, write=False)
        yield from render(win, 'cancel', cancel=True, write=False)
        yield from render(win, 'invoke')
        assert frames['invoke']['alpha'] == frames['f12']['alpha']
    print('RENDER_CASE_PASS', ART.name, flush=True)


steps = suite()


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
    return None


if ROUTE == 'direct':
    # Reproduce --python scripts executing before the first GUI event loop.
    tick()
bpy.app.timers.register(tick, first_interval=1.0)
