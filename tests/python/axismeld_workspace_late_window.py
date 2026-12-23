# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open an editor after the native workspace switch but before its queued cleanup."""
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    import argparse
    from hashlib import file_digest
    from tempfile import TemporaryDirectory

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).parent)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    def sha(path):
        with path.open('rb') as f:
            return file_digest(f, 'sha256').hexdigest()

    exe = args.blender.resolve(strict=True)
    script = Path(__file__).resolve()
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    mode = 'baseline' if args.baseline else 'candidate'
    status = dict(passed=False, reproduced=False, mode=mode, binary=sha(exe), script=sha(script))
    command = [str(exe), '--offline-mode', '--disable-autoexec', '--window-border', '--window-geometry',
               '30', '30', '1440', '900', '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    try:
        with TemporaryDirectory(dir=root) as temp:
            env = isolated_environment(temp)
            env.update(AXM_LATE_OUTPUT=str(root), AXM_LATE_MODE=mode)
            status.update(run_private(command, env, log, timeout=90))
        text = log.read_text('utf8', errors='replace')
        trace = root / 'states.jsonl'
        status['stages'] = [json.loads(s)['stage'] for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        expected = ['original', 'activated', 'opened', 'settled']
        if not args.baseline:
            expected += ['general', 'modeling']
        ok = (status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
              and status['stages'] == expected and 'LATE_WINDOW_OK '+mode in text.splitlines()
              and 'Traceback' not in text and text.rstrip().endswith('Blender quit')
              and status['binary'] == sha(exe) and status['script'] == sha(script))
        status['reproduced' if args.baseline else 'passed'] = ok
        if not ok:
            print(text[-2000:])
            raise SystemExit(1)
    finally:
        (root/'result.json').write_text(json.dumps(status, indent=2), encoding='utf8')
        print(status)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
from bl_ui import space_axismeld_workspaces as ws

C = bpy.context
ROOT = Path(os.environ['AXM_LATE_OUTPUT'])
MODE = os.environ['AXM_LATE_MODE']
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']))
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False


def children():
    return [w for w in C.window_manager.windows if w.parent == parent and not w.screen.is_temporary]


def describe(w):
    areas = list(w.screen.areas)
    labels = [a.spaces.active.text.as_string() for a in areas if a.type == 'TEXT_EDITOR' and a.spaces.active.text]
    return dict(window=w.as_pointer(), stereo=w.stereo_3d_display.as_pointer(), screen=ws._screen_key(w.screen),
                workspace=w.workspace.session_uid, bounds=(w.x, w.y, w.width, w.height),
                editors=[a.type for a in areas], labels=labels)


def report(stage):
    data = dict(stage=stage, pending=parent.as_pointer() in ws._pending,
                main=describe(parent), children=[describe(w) for w in children()])
    with (ROOT/'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(data), file=f)
    print('LATE', data, flush=True)
    return data


def open_child(name, x):
    layout = dict(width=500, height=360, areas=[dict(x=0, y=0, w=500, h=360, spaces=[dict(type='TEXT_EDITOR')])])
    before = {w.as_pointer() for w in children()}
    with C.temp_override(window=parent):
        assert bpy.ops.wm.axismeld_layout_window(
            'EXEC_DEFAULT', False, x=x, y=200, width=500, height=360, layout=json.dumps(layout)) == {'FINISHED'}
    child, = (w for w in children() if w.as_pointer() not in before)
    area, = child.screen.areas
    assert child.workspace == parent.workspace and area.type == 'TEXT_EDITOR'
    text = bpy.data.texts.new(name)
    text.write(name)
    area.spaces.active.text = text
    return describe(child)


def switch(target):
    with C.temp_override(window=parent):
        assert bpy.ops.workspace.axismeld_workspace_profile(
            'EXEC_DEFAULT', False, action='PRESET', target=target) == {'FINISHED'}


def settled(key):
    for _ in range(60):
        yield .05
        if not ws._pending and ws._builtin(parent.workspace) == key:
            break
    yield .2
    assert not ws._pending and ws._builtin(parent.workspace) == key
    assert not ws._live[parent.workspace.session_uid].get('incomplete')


def suite():
    global parent
    parent, = (w for w in C.window_manager.windows if not w.parent)
    assert ws._builtin(parent.workspace) == 'GENERAL' and not children() and not ws._pending
    open_child('Original', 80)
    yield .25
    original, = report('original')['children']
    assert original['labels'] == ['Original']
    switch('MODELING')
    for _ in range(100):
        yield .001
        if ws._builtin(parent.workspace) == 'MODELING':
            break
    if ws._builtin(parent.workspace) != 'MODELING' or parent.as_pointer() not in ws._pending:
        report('missed')
        raise AssertionError('No observation between activation and cleanup')
    active = report('activated')
    old, = active['children']
    assert old['workspace'] == active['main']['workspace'] and old['screen'] != original['screen']
    assert all(old[k] == original[k] for k in ('window', 'stereo', 'bounds'))
    late = open_child('Opened after activation', 620)
    opened = report('opened')
    assert opened['pending'] and len(opened['children']) == 2 and old in opened['children']
    assert late in opened['children'] and late['labels'] == ['Opened after activation']
    yield from settled('MODELING')
    result = report('settled')
    assert result['main']['screen'] == active['main']['screen'] and 'VIEW_3D' in result['main']['editors']
    if MODE == 'baseline':
        assert not result['children']
        return
    assert result['children'] == [late]
    for key, expected in [('GENERAL', original), ('MODELING', late)]:
        switch(key)
        yield from settled(key)
        actual, = report(key.lower())['children']
        assert all(actual[k] == expected[k] for k in ('screen', 'workspace', 'bounds', 'editors', 'labels'))


def tick():
    try:
        return next(steps)
    except StopIteration:
        print('LATE_WINDOW_OK', MODE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


steps = suite()
bpy.app.timers.register(tick, first_interval=1.2)
