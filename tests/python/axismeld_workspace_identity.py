# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check multi-window workspace switches after closing the first child in a different workspace."""
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    import argparse
    import hashlib
    import tempfile
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--rounds', type=int, default=5)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__ or args.rounds < 1:
        parser.error('Requires Windows, assertions and at least one round')
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    exe = args.blender.resolve(strict=True)
    command = [str(exe), '--offline-mode', '--disable-autoexec', '--window-border',
               '--window-geometry', '30', '30', '1440', '900', '--python-exit-code', '1',
               '--python', str(Path(__file__).resolve())]
    cases = {}
    for mode in ('close', 'replace'):
        log = output / (mode + '.log')
        with tempfile.TemporaryDirectory(dir=output) as directory:
            env = isolated_environment(directory)
            env.update(AXISMELD_IDENTITY_STEP=mode, AXISMELD_IDENTITY_ROUNDS=str(args.rounds))
            result = run_private(command, env, log, timeout=90 + args.rounds * 3)
        text = log.read_text(encoding='utf8', errors='replace')
        marker = f'IDENTITY_PASS {mode} {args.rounds}'
        result['passed'] = (not result['foreground'] and not result['returncode'] and marker in text
                            and 'Traceback' not in text and 'Blender quit' in text)
        cases[mode] = result
        print(mode, result, text[-1600:] if not result['passed'] else marker, flush=True)
    with exe.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    passed = all(r['passed'] for r in cases.values())
    (output / 'result.json').write_text(json.dumps(
        dict(binarySha256=digest, passed=passed, rounds=args.rounds, cases=cases), indent=2), encoding='utf8')
    if not passed:
        raise SystemExit(1)
    print('AXISMELD_WORKSPACE_IDENTITY_PASS')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bpy
from bl_ui import space_axismeld_workspaces as ws

C = bpy.context
STEP = os.environ['AXISMELD_IDENTITY_STEP']
ROUNDS = int(os.environ['AXISMELD_IDENTITY_ROUNDS'])
assert __debug__ and not bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']))
C.preferences.use_preferences_save = False
C.preferences.view.show_splash = False


def children(parent):
    return [w for w in C.window_manager.windows if w.parent == parent and not w.screen.is_temporary]


def switch(parent, target=None):
    with C.temp_override(window=parent):
        assert bpy.ops.workspace.axismeld_workspace_profile(
            'EXEC_DEFAULT', False, action='PRESET' if target else 'SESSION', target=target or '') == {'FINISHED'}
    yield .08
    for _ in range(40):
        if not ws._pending:
            break
        yield .05
    yield .08
    assert not ws._pending and ws._builtin(parent.workspace) == (target or 'GENERAL')


def snapshot(window):
    area, = window.screen.areas
    image, text = area.spaces
    assert image.type == 'IMAGE_EDITOR' and image.use_image_pin and text.type == 'TEXT_EDITOR'
    return (window.screen.session_uid, window.screen.as_pointer(), window.x, window.y, window.width, window.height,
            image.image.session_uid, text.text.session_uid, text.text.as_string())


def check(parent, expected):
    # System window order may change. Check the actual association at each location.
    actual = children(parent)
    assert all(w.workspace == parent.workspace and w.scene == parent.scene for w in actual)
    assert sorted((w.screen.session_uid, w.x) for w in actual) == sorted((s[0], s[2]) for s in expected), (
        'Expected screen locations', [(s[0], s[2]) for s in expected],
        'actual', [(w.screen.session_uid, w.x) for w in actual])
    assert sorted(snapshot(w) for w in actual) == sorted(expected)


def add(parent, number):
    layout = dict(width=500, height=360, areas=[dict(x=0, y=0, w=500, h=360, spaces=[
        dict(type='TEXT_EDITOR', rank=2), dict(type='IMAGE_EDITOR', rank=1)])])
    before = {w.as_pointer() for w in children(parent)}
    with C.temp_override(window=parent):
        assert bpy.ops.wm.axismeld_layout_window(
            'EXEC_DEFAULT', False, x=80 + 140 * number, y=180, width=500, height=360,
            layout=json.dumps(layout)) == {'FINISHED'}
    yield .15
    child, = (w for w in children(parent) if w.as_pointer() not in before)
    area, = child.screen.areas
    assert area.type == 'TEXT_EDITOR'
    text = bpy.data.texts.new('Note ' + str(number))
    text.write('Unshared contents ' + str(number))
    area.spaces.active.text = text
    with C.temp_override(window=child, area=area):
        assert bpy.ops.screen.axismeld_dock('EXEC_DEFAULT', False, action='SELECT', index=1) == {'FINISHED'}
    yield .1
    area.spaces.active.image = bpy.data.images.new('Image ' + str(number), width=16, height=16)
    area.spaces.active.use_image_pin = True
    yield .1
    return snapshot(child)


def suite():
    parent, = (w for w in C.window_manager.windows if not w.parent)
    assert ws._builtin(parent.workspace) == 'GENERAL' and not children(parent)
    general = [(yield from add(parent, 0)), (yield from add(parent, 1))]
    ws.save_session(C)
    config = ws._root() / 'workspaces.json'
    original = config.read_bytes()
    yield from switch(parent, 'UV')
    assert not children(parent)
    uv = [(yield from add(parent, 2)), (yield from add(parent, 3))]
    yield from switch(parent, 'GENERAL')
    check(parent, general)
    yield from switch(parent, 'UV')
    check(parent, uv)

    first, = (w for w in children(parent) if w.screen.session_uid == uv[0][0])
    with C.temp_override(window=first):
        assert bpy.ops.wm.window_close('EXEC_DEFAULT', False) == {'FINISHED'}
    yield .12
    closed = uv.pop(0)
    if STEP == 'replace':
        # Window IDs and names may be reused. The new screen must have its own contents.
        uv.append((yield from add(parent, 4)))
        assert uv[-1][0] != closed[0]
    check(parent, uv)
    workspaces = {item.session_uid for item in bpy.data.workspaces}
    screens = {item.session_uid for item in bpy.data.screens}
    for _ in range(ROUNDS):
        yield from switch(parent, 'GENERAL')
        check(parent, general)
        yield from switch(parent)
        check(parent, general)
        yield from switch(parent, 'UV')
        check(parent, uv)
        assert workspaces == {item.session_uid for item in bpy.data.workspaces}
        assert screens == {item.session_uid for item in bpy.data.screens}
        assert config.read_bytes() == original


steps = suite()


def tick():
    try:
        return next(steps)
    except StopIteration:
        print('IDENTITY_PASS', STEP, ROUNDS, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=1.2)
