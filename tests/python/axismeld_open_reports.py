# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify Open reports survive an automatic workspace change. Synthetic inputs, private Windows desktops."""
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

CASES = ('open', 'browser', 'retain', 'clean', 'next')
MISSING = 'LinkedCollection'
SCENE = 'main.blend'


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def launch():
    import argparse
    import shutil
    # Also allow a standalone copy run from the repository root.
    if not (Path(__file__).parent / 'axismeld_monitor_runner.py').exists():
        sys.path.insert(0, str(Path.cwd() / 'tests/python'))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--control', type=Path, help='Optional matching, unmodified Blender executable')
    parser.add_argument('--expect', choices=('baseline', 'fixed'), default='fixed')
    parser.add_argument('--language', choices=('en_US', 'zh_HANS'), default='zh_HANS')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Run on Windows with assertions enabled')
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(exist_ok=False, parents=True)
    control = args.control.resolve(strict=True) if args.control else None
    result = {'binarySha256': digest(exe), 'expect': args.expect, 'cases': {}, 'failed': []}

    def run(step, binary):
        folder = root / step
        folder.mkdir()
        env = isolated_environment(folder)
        env.update(AXM_REPORT_STEP=step, AXM_REPORT_LANG=args.language, LOCALAPPDATA=str(folder / 'local'))
        flags = ['--background', '--factory-startup'] if step == 'seed' else [
            '--enable-event-simulate', '--window-border', '--window-geometry', '80', '80', '1440', '880']
        cmd = [str(binary), '--offline-mode', '--disable-autoexec', *flags, '--python-exit-code', '1',
               '--python', str(Path(__file__).resolve())]
        if step == 'browser':
            (Path(env['BLENDER_USER_CONFIG']) / 'recent-files.txt').write_text(
                str(root / 'missing' / SCENE) + '\n', encoding='utf8')
        log = folder / 'run.log'
        process = run_private(cmd, env, log)
        text = log.read_text(encoding='utf8', errors='replace')
        print(text, flush=True)
        assert not process['returncode'] and not process['foreground'] and 'Traceback' not in text, process
        assert 'REPORT_OK ' + step in text
        return process

    result['seed'] = run('seed', exe)
    # Both project files are byte-identical. The negative library exists,
    # but has a different collection. Nothing in a project is edited on open.
    good = root / 'valid' / SCENE
    bad = root / 'missing' / SCENE
    shutil.copyfile(good, bad)
    files = (good, bad, good.parent / 'lib.blend', bad.parent / 'lib.blend')
    before = tuple(map(digest, files))
    assert before[0] == before[1] and before[2] != before[3]
    tests = list(CASES)
    if control:
        result['controlSha256'] = digest(control)
        tests.insert(0, 'upstream')
    for step in tests:
        process = run(step, control if step == 'upstream' else exe)
        seen = json.loads((root / step / 'observed.json').read_text(encoding='utf8'))
        expected = step in {'retain', 'upstream'} or (step != 'clean' and args.expect == 'fixed')
        # A real report disappears on the first Escape. A second Escape
        # must not remove another overlay or change the underlying view.
        valid = seen['popup'] == expected and not seen['secondPopup'] and not seen.get('stalePopup')
        result['cases'][step] = dict(process=process, expectedPopup=expected, passed=valid, **seen)
        if not valid:
            result['failed'].append(step)
        assert tuple(map(digest, files)) == before
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    assert not result['failed'], result['failed']
    print('AXISMELD_OPEN_REPORTS_PASS', args.expect)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy

C = bpy.context
STEP = os.environ['AXM_REPORT_STEP']
TEMP = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ROOT = TEMP.parent
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_') and STEP == TEMP.name
assert not bpy.data.filepath and not bpy.app.online_access
assert Path(bpy.app.tempdir).resolve().is_relative_to(TEMP)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(TEMP)
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False
C.preferences.view.language = os.environ['AXM_REPORT_LANG']
C.preferences.view.use_translate_interface = True
C.preferences.view.show_tooltips = False


def seed():
    assert bpy.app.background and bpy.app.factory_startup
    for folder, name in (('valid', MISSING), ('missing', 'AnotherCollection')):
        dest = ROOT / folder
        dest.mkdir()
        group = bpy.data.collections.new(name)
        bpy.data.libraries.write(str(dest / 'lib.blend'), {group}, fake_user=True)
        bpy.data.collections.remove(group)
    valid = ROOT / 'valid'
    with bpy.data.libraries.load(str(valid / 'lib.blend'), link=True) as (_, out):
        out.collections = [MISSING]
    C.scene.collection.children.link(out.collections[0])
    assert bpy.ops.wm.save_as_mainfile(filepath=str(valid / SCENE), check_existing=False) == {'FINISHED'}
    assert bpy.data.libraries[0].filepath.startswith('//'), bpy.data.libraries[0].filepath
    print('REPORT_OK seed', flush=True)


def settle(n=8):
    for _ in range(n):
        yield


def main_window():
    return next(w for w in C.window_manager.windows if not w.parent and not w.screen.is_temporary)


def send(key):
    win = main_window()
    for value in ('PRESS', 'RELEASE'):
        win.event_simulate(type=key, value=value, x=680, y=515)


def pixels(label):
    import numpy as np
    path = TEMP / (label + '.png')
    with C.temp_override(window=main_window()):
        assert bpy.ops.screen.screenshot('EXEC_DEFAULT', False, filepath=str(path)) == {'FINISHED'}
    frame = bpy.data.images.load(str(path), check_existing=False)
    try:
        width, height = frame.size
        frame.colorspace_settings.name = 'Non-Color'
        rgb = np.asarray(frame.pixels[:], dtype=np.float32).reshape(height, width, 4)
        # Exclude the status bar, toolbar, viewport corners and timeline.
        return rgb[145:height-180, 30:width-30, :3].copy()
    finally:
        bpy.data.images.remove(frame)


def changed(a, b):
    import numpy as np
    return int(np.count_nonzero(np.max(np.abs(a-b), axis=2) > .07))


def check_scene(path, missing):
    assert Path(bpy.data.filepath).resolve() == path
    library, = bpy.data.libraries
    assert not library.is_missing and Path(bpy.path.abspath(library.filepath)).resolve() == path.parent / 'lib.blend'
    ids = [(s.bl_rna.identifier, s.name) for s in bpy.data.user_map() if s.is_missing]
    assert ids == ([('Collection', MISSING)] if missing else []), ids


def suite():
    assert not bpy.app.background
    valid = ROOT / 'valid' / SCENE
    target = valid if STEP == 'clean' else ROOT / 'missing' / SCENE
    # Invoke the native operator via the window event loop, as Open Recent
    # does. A direct Python call owns its reports and bypasses native popups.
    keys = C.window_manager.keyconfigs.addon.keymaps.new('Window', space_type='EMPTY')
    for key, path in (('F19', target), ('F20', valid)):
        item = keys.keymap_items.new('wm.open_mainfile', key, 'PRESS', head=True)
        item.properties.filepath = str(path)
        item.properties.use_scripts = False
        item.properties.display_file_selector = STEP == 'browser' and key == 'F19'
        item.properties.load_ui = STEP != 'retain'
    C.window_manager.keyconfigs.update()
    yield from settle(4)
    send('F19')
    if STEP == 'browser':
        yield from settle(16)
        win, = (w for w in C.window_manager.windows if any(a.type == 'FILE_BROWSER' for a in w.screen.areas))
        area = next(a for a in win.screen.areas if a.type == 'FILE_BROWSER')
        assert area.spaces.active.active_operator.bl_idname == 'WM_OT_open_mainfile'
        params = area.spaces.active.params
        params.directory = os.fsencode(str(target.parent) + os.sep)
        params.filename = target.name
        yield from settle(12)
        assert (Path(os.fsdecode(params.directory)) / params.filename).resolve() == target
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            assert bpy.ops.file.execute('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from settle(14)
    check_scene(target, STEP != 'clean')
    if STEP != 'upstream':
        assert main_window().workspace.get('axismeld_maya_layout') == 1
    before = pixels('visible')
    send('ESC')
    yield from settle()
    after = pixels('dismissed')
    send('ESC')
    yield from settle()
    first = changed(before, after)
    second = changed(after, pixels('second'))
    result = dict(changed=first, changedAgain=second, popup=first >= 4000, secondPopup=second >= 4000)
    if STEP == 'next':
        send('F20')
        yield from settle(16)
        check_scene(valid, False)
        before = pixels('clean')
        send('ESC')
        yield from settle()
        result['stalePopup'] = changed(before, pixels('clean-dismissed')) >= 4000
    (TEMP / 'observed.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    print('REPORT_OK', STEP, result, flush=True)


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        pass
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
    bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    return None


if STEP == 'seed':
    seed()
else:
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1, persistent=True)
