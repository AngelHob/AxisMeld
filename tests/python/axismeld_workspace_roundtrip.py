# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check workspace precedence, editor tabs and file isolation in real Blender processes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


PROFILE = '镜头 跨工程'
PROJECT = 'Project-owned UI'
OBJECTS = {'plain': 'DestinationCube', 'tagged': 'OriginCube'}


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--reuse-seed', type=Path, help='Continue with a copy of a completed plain project')
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    exe = args.blender.resolve(strict=True)
    env = isolated_environment(root)
    config = root / 'user/config/axismeld/workspaces.json'
    checksums = {}
    steps = ('seed', 'save', 'cross', 'compat', 'restart', 'corrupt')
    if args.reuse_seed:
        source = args.reuse_seed.resolve(strict=True)
        log = (source / 'seed.log').read_bytes()
        assert b'ROUNDTRIP_PASS seed' in log and b'Traceback' not in log and b'Blender quit' in log
        sample = root / 'plain.blend'
        sample.write_bytes((source / sample.name).read_bytes())
        checksums[sample] = hashlib.sha256(sample.read_bytes()).digest()
        print('ROUNDTRIP_SEED', checksums[sample].hex(), flush=True)
        steps = steps[1:]
    for step in steps:
        if step == 'corrupt':
            # A separate user profile keeps the healthy snapshot available for inspection.
            damaged = root / 'damaged'
            damaged.mkdir()
            env = isolated_environment(damaged)
            config = damaged / 'user/config/axismeld/workspaces.json'
            config.parent.mkdir()
            config.write_bytes(b'{"version":1,"profiles":{"bad":')
        unchanged = config.read_bytes() if step in {'compat', 'restart', 'corrupt'} else None
        env.update(AXISMELD_WS_PHASE=step, AXISMELD_SAMPLES=str(root))
        flags = ['--factory-startup'] if step == 'seed' else []
        cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-border', '--window-geometry', '30', '30', '1440', '900', *flags,
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
        path = root / (step + '.log')
        if sys.platform == 'win32':
            from axismeld_monitor_runner import run_private
            result = run_private(cmd, env, path)
            status = result['returncode']
            assert not result['foreground']
        else:
            with path.open('wb') as log:
                status = subprocess.run(cmd, env=env, cwd=root, stdout=log, stderr=subprocess.STDOUT,
                                        timeout=120).returncode
        data = path.read_bytes()
        sys.stdout.buffer.write(data)
        if (status or b'Traceback' in data or b'Not freed memory blocks' in data or
                b'ERROR runtime property' in data or ('ROUNDTRIP_PASS ' + step).encode() not in data):
            raise SystemExit('Failed ' + step)
        if step in {'seed', 'save'}:
            sample = root / ('plain.blend' if step == 'seed' else 'tagged.blend')
            checksums[sample] = hashlib.sha256(sample.read_bytes()).digest()
        assert all(hashlib.sha256(file.read_bytes()).digest() == digest
                   for file, digest in checksums.items())
        if step == 'seed':
            assert not config.exists()
        elif unchanged is not None:
            assert config.read_bytes() == unchanged, 'A disabled or damaged profile was overwritten'
        else:
            stored = config.read_text(encoding='utf8')
            assert PROFILE in json.loads(stored)['profiles']
            assert not any(name in stored for name in (*OBJECTS.values(), 'tagged.blend',
                                                       'plain.blend', 'SecretTexture', 'SecretScript'))
        assert not (Path(env['BLENDER_USER_CONFIG']) / 'startup.blend').exists()


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
from bl_ui import space_axismeld_layout as ui
from bl_ui import space_axismeld_workspaces as ws


C = bpy.context
STEP = os.environ['AXISMELD_WS_PHASE']
SAMPLES = Path(os.environ['AXISMELD_SAMPLES']).resolve()
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert not bpy.app.background and not bpy.data.filepath
assert ROOT == SAMPLES or ROOT.parent == SAMPLES
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False


def wait(n=10):
    for _ in range(n):
        yield


def main():
    first, = (w for w in C.window_manager.windows if not w.parent)
    return first


def editor(kind):
    area, = (a for a in main().screen.areas if a.type == kind)
    return area


def apply(action, target='', name=''):
    with C.temp_override(window=main()):
        result = bpy.ops.workspace.axismeld_workspace_profile('EXEC_DEFAULT', False, action=action,
                                                     target=target, name=name)
        assert result == {'FINISHED'}, (action, target, result)
    yield from wait()
    assert not ws._pending


def write_sample(kind):
    obj = bpy.data.objects['Cube']
    obj.name = OBJECTS[kind]
    obj.location.x = 37 if kind == 'plain' else 15
    if kind == 'tagged':
        text = bpy.data.texts.new('SecretScript')
        text.write('# Project only')
        text.use_fake_user = True
        image = bpy.data.images.new('SecretTexture', width=8, height=8)
        image.filepath_raw = '//SecretTexture.png'
        image.use_fake_user = True
    path = SAMPLES / (kind + '.blend')
    assert not path.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), relative_remap=False) == {'FINISHED'}


def check_sample(kind):
    assert Path(bpy.data.filepath).resolve() == SAMPLES / (kind + '.blend')
    assert set(bpy.data.objects.keys()) == {OBJECTS[kind], 'Camera', 'Light'}
    assert bpy.data.objects[OBJECTS[kind]].location.x == (37 if kind == 'plain' else 15)
    assert ('SecretScript' in bpy.data.texts) == (kind == 'tagged')
    assert ('SecretTexture' in bpy.data.images) == (kind == 'tagged')
    assert not bpy.data.libraries
    if kind == 'plain':
        assert all('SecretTexture' not in i.filepath for i in bpy.data.images)


def reopen(kind, load_ui=True):
    path = SAMPLES / (kind + '.blend')
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=load_ui, use_scripts=False) == {'FINISHED'}
    yield from wait(20)
    assert not ws._pending
    check_sample(kind)
    print('OPEN', kind, 'UI', load_ui, main().workspace.name, len(C.window_manager.windows), flush=True)


def click(area, offset, left=False, drag=None):
    scale = C.preferences.system.ui_scale
    x, y = (9, offset) if left else (offset, 9)
    x, y = area.x + round(x * scale), area.y + area.height - round(y * scale)
    events = [('MOUSEMOVE', 'NOTHING', x), ('LEFTMOUSE', 'PRESS', x)]
    if drag:
        x = area.x + round(drag * scale)
        events.append(('MOUSEMOVE', 'NOTHING', x))
    events.append(('LEFTMOUSE', 'RELEASE', x))
    for button, value, pos in events:
        main().event_simulate(type=button, value=value, x=pos, y=y)
        yield from wait(3)
        if value == 'PRESS':
            assert any(op.bl_idname == 'SCREEN_OT_axismeld_dock' for op in main().modal_operators)
    yield from wait()


def outline(data):
    box, = (a for a in data['main']['areas'] if a['spaces'][0]['type'] == 'OUTLINER')
    return box


def tabs(data):
    group, = (a for a in data['main']['areas'] if len(a['spaces']) == 3)
    return [(s['type'], s['rank']) for s in group['spaces']]


def check_personal():
    window = main()
    assert ui._tagged(window.workspace)
    assert ws._current(window.workspace) == PROFILE, 'Saved workspace identity lost'
    data = ws._capture(C, window)
    saved = ws._read()['profiles'][PROFILE]
    assert data['builtin'] == 'ANIMATION'
    assert tabs(data) == tabs(saved), (tabs(data), tabs(saved))
    assert tabs(data)[0] == ('GRAPH_EDITOR', 2)
    assert outline(data)['fold'] == outline(saved)['fold'] != 0
    assert outline(data)['extent'] == outline(saved)['extent'] > 100
    assert editor('OUTLINER').width < 80 * C.preferences.system.ui_scale
    floating, = (w for w in C.window_manager.windows if w.parent == window)
    assert floating.screen.areas[0].ui_type == 'UV'
    assert (floating.x, floating.y, floating.width, floating.height) == (220, 175, 630, 455)
    assert not floating.screen.areas[0].spaces.active.image
    print('PERSONAL', window.workspace.name, tabs(data), outline(data)['extent'], flush=True)


def check_tagged():
    workspace = main().workspace
    assert workspace.name == PROJECT and ui._tagged(workspace)
    assert not ws._current(workspace), 'A different file inherited an unrelated personal profile'
    assert workspace['project_marker'] == 17
    assert len(C.window_manager.windows) == 1
    assert editor('IMAGE_EDITOR').ui_type == 'UV'


def check_native():
    assert C.preferences.view.use_axismeld_blender_ui
    assert C.window_manager.keyconfigs.active.name == 'Blender'
    assert not ui._tagged(main().workspace) and len(C.window_manager.windows) == 1
    assert not bpy.ops.workspace.axismeld_workspace_profile.poll()


def failed_open():
    damaged = SAMPLES / 'unreadable.blend'
    assert not damaged.exists()
    damaged.write_bytes(b'Not a Blender project')
    calls = []

    def record(path):
        calls.append(Path(path))

    bpy.app.handlers.load_post_fail.append(record)
    try:
        try:
            result = bpy.ops.wm.open_mainfile(filepath=str(damaged), load_ui=True, use_scripts=False)
        except RuntimeError:
            # Blender propagates its file format error through the Python operator API.
            pass
        else:
            assert result == {'CANCELLED'}
    finally:
        bpy.app.handlers.load_post_fail.remove(record)
    yield from wait()
    assert calls == [damaged], calls
    check_personal()
    check_sample('plain')
    print('FAILED_OPEN_KEPT_PROJECT', flush=True)


def suite():
    if STEP == 'seed':
        assert not any(ui._tagged(w) for w in bpy.data.workspaces)
        write_sample('plain')
        return
    if STEP == 'save':
        yield from apply('PRESET', 'UV')
        main().workspace.name = PROJECT
        main().workspace['project_marker'] = 17
        write_sample('tagged')
        yield from apply('PRESET', 'ANIMATION')
        area = editor('GRAPH_EDITOR')
        # Place the tab on the right half of Dope Sheet, after the grip and Graph Editor.
        assert tabs(ws._capture(C, main()))[0] == ('GRAPH_EDITOR', 1)
        yield from click(area, 38, drag=191)
        moved = tabs(ws._capture(C, main()))
        assert moved[0] == ('GRAPH_EDITOR', 2), moved
        yield from click(editor('OUTLINER'), 38)
        screen = dict(width=800, height=600, areas=[dict(x=0, y=0, w=800, h=600, spaces=[dict(type='UV')])])
        with C.temp_override(window=main()):
            assert bpy.ops.wm.axismeld_layout_window(x=220, y=175, width=630, height=455,
                                                     layout=json.dumps(screen)) == {'FINISHED'}
        yield from wait()
        child, = (w for w in C.window_manager.windows if w.parent)
        child.screen.areas[0].spaces.active.image = bpy.data.images['SecretTexture']
        yield from apply('SAVE', name=PROFILE)
        assert len(ws._read()['profiles'][PROFILE]['windows']) == 1
        # A change after Save As must affect only the next session.
        main().workspace['axismeld_status_collapsed'] = 3
        return
    if STEP == 'cross':
        check_personal()
        assert main().workspace['axismeld_status_collapsed'] == 3
        assert ws._read()['profiles'][PROFILE]['settings']['axismeld_status_collapsed'] == 0
        main().workspace['axismeld_status_collapsed'] = 5
        yield from reopen('plain')
        check_personal()
        assert main().workspace['axismeld_status_collapsed'] == 5
        out = editor('OUTLINER')
        extent = outline(ws._capture(C, main()))['extent']
        yield from click(out, 38, left=True)
        assert abs(out.width - extent) <= 3, (out.width, extent)
        graph = editor('GRAPH_EDITOR')
        yield from click(graph, 38)
        assert (graph.type, graph.ui_type) == ('DOPESHEET_EDITOR', 'DOPESHEET'), graph.ui_type
        yield from click(graph, 157)
        assert graph.type == 'GRAPH_EDITOR'
        yield from apply('RESET', PROFILE)
        check_personal()
        assert main().workspace['axismeld_status_collapsed'] == 0
        yield from failed_open()
        yield from reopen('tagged', load_ui=False)
        check_personal()
        # Retaining the UI should keep the link to the named profile editable.
        main().workspace['axismeld_status_collapsed'] = 2
        yield from apply('UPDATE', PROFILE)
        assert ws._read()['profiles'][PROFILE]['settings']['axismeld_status_collapsed'] == 2
        yield from reopen('tagged')
        check_tagged()
        yield from apply('OPEN', PROFILE)
        check_personal()
        check_sample('tagged')
        assert bpy.data.workspaces[PROJECT]['project_marker'] == 17
        return
    if STEP == 'compat':
        check_personal()
        yield from reopen('tagged')
        check_tagged()
        with C.temp_override(window=main()):
            assert bpy.ops.screen.userpref_show(section='INTERFACE') == {'FINISHED'}
        yield from wait()
        prefs, = (w for w in C.window_manager.windows if w.screen.is_temporary)
        with C.temp_override(window=prefs, area=prefs.screen.areas[0]):
            assert bpy.ops.wm.axismeld_interface_mode(native=True) == {'FINISHED'}
        yield from wait()
        with C.temp_override(window=prefs):
            assert bpy.ops.wm.save_userpref() == {'FINISHED'}
            assert bpy.ops.wm.window_close() == {'FINISHED'}
        yield from wait()
    if STEP in {'compat', 'restart'}:
        check_native()
        for kind in ('plain', 'tagged'):
            yield from reopen(kind)
            check_native()
        return
    assert STEP == 'corrupt'
    assert ws._load_error and ui._tagged(main().workspace) and main().workspace.name == 'Maya'
    yield from reopen('plain')
    assert ui._tagged(main().workspace) and main().workspace.name == 'Maya'
    yield from reopen('tagged')
    check_tagged()


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        print('ROUNDTRIP_PASS', STEP, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.9, persistent=True)
