# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private File menu and media selectors. Never launch a player or load a project."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback
from types import SimpleNamespace

SCRIPT = Path(__file__).resolve()
CASES = ('confirm', 'selectors', 'media', 'reject')


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--only', choices=CASES, nargs='+', default=('confirm', 'media', 'reject'))
    args = parser.parse_args()
    exe = args.blender.resolve(strict=True)
    root, tests = args.output.resolve(), args.fixtures.resolve(strict=True)
    if sys.platform != 'win32' or not __debug__ or root.is_relative_to(exe.parent):
        parser.error('Use a private output directory and a Windows interpreter with assertions')
    sys.path.insert(0, str(tests))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    root.mkdir(parents=True)
    env = isolated_environment(root)
    cases = [case for case in CASES if case in args.only]
    env['AXISMELD_MEDIA_CASES'] = ' '.join(cases)
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1500', '920', '--python-exit-code', '1', '--python', str(SCRIPT)]
    result = dict(passed=False, cases=cases, hashes={p.name: digest(p) for p in (
        exe, SCRIPT, tests / 'axismeld_monitor_runner.py', tests / 'axismeld_test_environment.py')})
    log = root / 'events.log'
    try:
        result.update(run_private(cmd, env, log, timeout=150))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1800:])
        result['records'] = [json.loads(s) for s in (root / 'steps.jsonl').read_text('utf8').splitlines()]
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and [r['ok'] for r in result['records'] if 'ok' in r] == cases
                            and b'MEDIA_PASS' in data.splitlines() and data.rstrip().endswith(b'Blender quit')
                            and not any(m in data for m in (b'Traceback', b'ERROR runtime property',
                                                            b'Not freed memory blocks')))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
import gpu
import imbuf
from axismeld import hotbox_runtime as hot, media_preview as media, menubar_native as native
from bl_ui import space_axismeld_dock as dock

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
if not (__debug__ and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
        and Path(bpy.app.tempdir).resolve().is_relative_to(ROOT) and not bpy.data.filepath
        and not bpy.app.online_access and bpy.app.factory_startup):
    raise RuntimeError('Private offline factory session required')
C.preferences.use_preferences_save = C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
C.preferences.view.use_save_prompt = True
C.preferences.filepaths.save_modified_images = 'ASK'
CASES_TO_RUN = os.environ['AXISMELD_MEDIA_CASES'].split()
PROJECT = ROOT / '临时场景.blend'
REQUESTS, CHECKS, IO, BLOCKED = [], [], [], []


def guard(event, args):
    if event in {'subprocess.Popen', 'os.system', 'os.startfile', 'os.spawn', 'os.exec'}:
        BLOCKED.append(event)
        raise PermissionError('No process launch in this test')


sys.addaudithook(guard)
real_player = media._player


def observe(context, path, sequence):
    CHECKS.append((str(path), sequence))
    return real_player(context, path, sequence)


def intercept(command, **kwargs):
    REQUESTS.append((command, kwargs))


# Keep the actual native selector, execute guard, decoder and request builder.
media._player = observe
media.subprocess = SimpleNamespace(Popen=intercept, CREATE_NO_WINDOW=0x08000000)


def record(**data):
    with (ROOT / 'steps.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(data, ensure_ascii=False), file=f)
    print('MEDIA_STEP', data, flush=True)


def wait(n=8):
    for _ in range(n):
        yield


def scope(window, area):
    return C.temp_override(window=window, area=area, region=next(r for r in area.regions if r.type == 'WINDOW'))


def state():
    scene = win.scene
    return (scene.session_uid, bpy.data.filepath, bpy.data.is_saved, bpy.data.is_dirty,
            scene.frame_start, scene.frame_end, scene.frame_current, tuple(hot.recent.items()),
            sorted((im.session_uid, im.name, im.filepath, im.is_dirty) for im in bpy.data.images))


def send(kind, value='PRESS'):
    region = next(r for r in area.regions if r.type == 'WINDOW')
    win.event_simulate(type=kind, value=value, x=region.x + region.width // 2, y=region.y + region.height // 2)


def dispatch(key):
    with scope(win, area):
        return hot.dispatch(C, 'file.' + key)


def confirmations():
    # Record what the actual popup registered on its real UILayout, without clicking a writing row.
    drawn = []
    original = native.draw_native

    def inspect(layout, ctx, key, **kwargs):
        rows = []

        def row(**params):
            actual = layout.row(**params)

            class Forward:
                def __setattr__(self, name, value):
                    setattr(actual, name, value)

                def operator(self, name, **opts):
                    props = actual.operator(name, **opts)
                    rows.append((name, actual.operator_context, props))
                    return props

            return Forward()

        original(SimpleNamespace(row=row), ctx, key, **kwargs)
        for op, mode, props in rows:
            drawn.append((key, op, mode, getattr(props, 'incremental', False),
                          getattr(props, 'show_save_modified_images_dialog', False)))

    native.draw_native = inspect
    try:
        assert dispatch('save_incremental') == {'CANCELLED'}
        assert dispatch('new_scene') == {'FINISHED'}
        assert win.as_pointer() in dock._panel_requests
        save_fixture()
        yield from wait()
        assert not drawn and win.as_pointer() not in dock._panel_requests
        record(stage='stale-suppressed')
        for key, op, mode, inc, ask in (
                ('new_scene', 'wm.read_homefile', 'INVOKE_DEFAULT', False, False),
                ('save', 'wm.save_mainfile', 'EXEC_AREA', False, True),
                ('save_incremental', 'wm.save_mainfile', 'EXEC_AREA', True, True)):
            drawn.clear()
            before = state()
            assert dispatch(key) == {'FINISHED'} and not drawn
            yield from wait()
            assert drawn and set(drawn) == {('file.' + key, op, mode, inc, ask)}, drawn
            with scope(win, area):
                assert bpy.ops.screen.screenshot(filepath=str(ROOT / (key + '.png'))) == {'FINISHED'}
            send('ESC')
            send('ESC', 'RELEASE')
            yield from wait()
            assert state() == before and not IO and len(C.window_manager.windows) == 1
            record(stage=key, entered=drawn[0])
    finally:
        native.draw_native = original


def save_fixture():
    global saved
    assert not PROJECT.exists() and not bpy.data.filepath
    with scope(win, area):
        assert bpy.ops.wm.save_as_mainfile(filepath=str(PROJECT), check_existing=True,
                                           relative_remap=False) == {'FINISHED'}
    assert Path(bpy.data.filepath).resolve() == PROJECT
    saved = digest(PROJECT)
    bpy.app.handlers.load_pre.append(lambda *_: IO.append('load'))
    bpy.app.handlers.save_pre.append(lambda *_: IO.append('save'))


def picker(key, path=None, expect=False):
    before = state()
    start, check = len(REQUESTS), len(CHECKS)
    op_id = {'open': 'WM_OT_open_mainfile', 'save_as': 'WM_OT_save_as_mainfile'}.get(
        key, 'VIEW3D_OT_axismeld_view_media')
    sequence = key == 'view_sequence'
    result = dispatch(key)
    assert 'RUNNING_MODAL' in result, (key, result)
    yield from wait(16)
    (receiver, target), = [(w, a) for w in C.window_manager.windows for a in w.screen.areas
                           if a.type == 'FILE_BROWSER' and a.spaces.active.active_operator]
    op = target.spaces.active.active_operator
    assert op.bl_idname == op_id, (key, op.bl_idname)
    if op_id == 'VIEW3D_OT_axismeld_view_media':
        assert op.properties.sequence == sequence
    if path:
        assert op_id == 'VIEW3D_OT_axismeld_view_media' and path.parent == ROOT and path.is_file()
        params = target.spaces.active.params
        params.directory = os.fsencode(str(ROOT) + os.sep)
        params.filename = path.name
        yield from wait(12)
        assert (Path(os.fsdecode(params.directory)) / params.filename).resolve() == path
    assert len(CHECKS) == check and len(REQUESTS) == start
    with scope(receiver, target):
        action = bpy.ops.file.execute if path else bpy.ops.file.cancel
        assert action('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from wait(15)
    assert list(C.window_manager.windows) == [win] and state() == before, (before, state())
    assert not IO and not BLOCKED
    assert CHECKS[check:] == ([(str(path), sequence)] if path else []), CHECKS
    record(stage=key, operator=op_id, file=path.name if path else None,
           checks=CHECKS[check:], requests=REQUESTS[start:])
    if not expect:
        assert len(REQUESTS) == start, REQUESTS
        return
    (cmd, kwargs), = REQUESTS[start:]
    expected = [bpy.app.binary_path]
    backend = gpu.platform.backend_type_get()
    if backend not in {'NONE', 'UNKNOWN'}:
        expected += ['--gpu-backend', backend.lower()]
    render = win.scene.render
    expected += ['-a', '-m', '-f', str(render.fps), str(render.fps_base),
                 '-c', str(min(C.preferences.system.memory_cache_limit, 512))]
    if not sequence:
        expected += ['-s', '1', '-e', '1']
    assert cmd == expected + [str(path)] and kwargs == {'creationflags': 0x08000000}, (cmd, kwargs)


def suite():
    global win, area
    yield from wait(12)
    win, = C.window_manager.windows
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    preset = 'AxisMeld_Maya_2026'
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find(preset, 'keyconfig'))
    yield from wait(10)
    assert C.window_manager.keyconfigs.active.name == preset
    send('MOUSEMOVE', 'NOTHING')
    yield from wait()
    record(stage='ready', cases=CASES_TO_RUN)
    if 'confirm' in CASES_TO_RUN:
        yield from confirmations()
        record(ok='confirm')
    else:
        save_fixture()
        yield from wait()
    if 'selectors' in CASES_TO_RUN:
        assert not bpy.data.is_dirty
        for key in ('open', 'save_as'):
            yield from picker(key)
        record(ok='selectors')
    if {'media', 'reject'}.intersection(CASES_TO_RUN):
        files = {i: ROOT / f'镜头12.帧{i:04d}_L.png' for i in (1, 2, 3, 5)}
        canvas = imbuf.new((8, 8))
        try:
            for p in files.values():
                imbuf.write(canvas, filepath=str(p))
        finally:
            canvas.free()
        bad = ROOT / '损坏.png'
        bad.write_bytes(b'not an image')
        hashes = {p: digest(p) for p in (*files.values(), bad)}
        scratch = bpy.data.images.new('Dirty image', width=8, height=8)
        scratch.filepath_raw = str(ROOT / 'untouched.png')
        scratch.pixels[:4] = (1, 0, 0, 1)
        scratch.update()
        assert scratch.is_dirty
        win.scene.render.fps = 30
        win.scene.render.fps_base = 1.001
        win.scene.frame_start = 20
        win.scene.frame_end = 90
        win.scene.frame_set(46)
        yield from wait()
        if 'media' in CASES_TO_RUN:
            yield from picker('view_image')
            yield from picker('view_image', files[2], True)
            yield from picker('view_sequence', files[2], True)
            record(ok='media')
        if 'reject' in CASES_TO_RUN:
            old = len(CHECKS), len(REQUESTS)
            with scope(win, area):
                assert bpy.ops.view3d.axismeld_view_media('EXEC_DEFAULT', filepath=str(files[2])) == {'CANCELLED'}
            assert (len(CHECKS), len(REQUESTS)) == old
            yield from picker('view_sequence', files[3])
            yield from picker('view_image', bad)
            yield from picker('view_image', PROJECT)
            record(ok='reject')
        assert scratch.is_dirty and tuple(scratch.pixels[:4]) == (1, 0, 0, 1)
        assert not scratch.packed_file and not (ROOT / 'untouched.png').exists()
        assert hashes == {p: digest(p) for p in hashes}
        bpy.data.images.remove(scratch)
    assert not IO and not BLOCKED and digest(PROJECT) == saved
    assert list(ROOT.glob('*.blend*')) == [PROJECT]
    record(stage='complete', source_sha256=saved, io=IO, blocked=BLOCKED, players=len(REQUESTS))
    print('MEDIA_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return 0.09
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
    bpy.ops.wm.quit_blender()


bpy.app.timers.register(tick, first_interval=1.0)
