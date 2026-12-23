# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop. A stale close menu must not follow a replacement dock slot."""
import json
import os
from pathlib import Path
import sys
import traceback


def blocked_route(text):
    # The displayed key name is localized. Only operator IDs and event codes are stable.
    lines = text.splitlines()
    ordered = iter(lines)
    return (any('Handle event 1 ' in s and ' op SCREEN_OT_axismeld_dock' in s for s in ordered)
            and any('Handle event 3 ' in s and ' op SCREEN_OT_area_options' in s for s in ordered)
            and any('Cancelled: bpy.ops.screen.area_options()' in s for s in ordered)
            and any("Keymap 'Screen Editing', SCREEN_OT_area_options(), handled," in s for s in ordered)
            and not any('Handle event 3 ' in s and ' op SCREEN_OT_axismeld_dock' in s for s in lines))


def launch():
    import argparse
    from hashlib import file_digest

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    parser.add_argument('--case', choices=('right', 'stale'), default='right')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    tests = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(tests))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    def sha(p):
        with p.open('rb') as stream:
            return file_digest(stream, 'sha256').hexdigest()

    exe, script = args.blender.resolve(strict=True), Path(__file__).resolve()
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    mode = 'baseline' if args.baseline else 'candidate'
    env = isolated_environment(root)
    env.update(AXM_POPUP_MODE=mode, AXM_POPUP_TESTS=str(tests), AXM_POPUP_CASE=args.case)
    command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-border', '--window-geometry', '20', '20', '1440', '900', '--python-exit-code', '1',
               '--log', 'operator,event', '--log-level', 'debug', '--python', str(script)]
    status = dict(case=args.case, mode=mode, passed=False, reproduced=False, binary=sha(exe), script=sha(script))
    log = root / 'events.log'
    try:
        status.update(run_private(command, env, log, timeout=120))
        text = log.read_text('utf8', errors='replace')
        print(text[-2200:])
        path = root / 'states.jsonl'
        status['stages'] = [json.loads(s)['stage'] for s in path.read_bytes().splitlines()] if path.exists() else []
        expected = ['control-open', 'control-result']
        if args.case == 'stale':
            expected += ['stale-open', 'shifted', 'stale-result']
            if not args.baseline:
                expected += ['fresh-open', 'fresh-result']
        elif args.baseline:
            expected = ['control-open', 'blocked']
            assert blocked_route(text)
        ok = (status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
              and status['stages'] == expected and ('POPUP_TARGET_OK '+mode) in text.splitlines()
              and text.rstrip().endswith('Blender quit') and 'Traceback' not in text and 'BLI_assert' not in text
              and status['binary'] == sha(exe) and status['script'] == sha(script))
        status['reproduced' if args.baseline else 'passed'] = ok
        if not ok:
            raise SystemExit(1)
    finally:
        (root/'result.json').write_text(json.dumps(status, indent=2), encoding='utf8')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
import runpy
from types import SimpleNamespace

C = bpy.context
MODE = os.environ['AXM_POPUP_MODE']
CASE = os.environ.get('AXM_POPUP_CASE', 'right')
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')


def helper(name):
    module = runpy.run_path(str(Path(os.environ['AXM_POPUP_TESTS']) / ('axismeld_'+name+'.py')))
    bpy.app.timers.unregister(module['tick'])
    return SimpleNamespace(**module)


dock = helper('docking_events')
images = helper('bar_controls_events')


def suite():
    win, = C.window_manager.windows
    prefs = C.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = prefs.view.show_tooltips = False
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    prefs.view.ui_scale = 1.0
    yield from dock.preset('AxisMeld_Maya_2026')
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from dock.settle(20)
    area = dock.area_of(win, 'VIEW_3D')
    side = 'RIGHT' if CASE == 'right' else 'LEFT'
    workspace, screen = win.workspace, win.screen
    other = {a.as_pointer(): a.spaces.active.as_pointer() for a in screen.areas if a != area}

    def state():
        assert win.workspace == workspace and win.screen == screen and len(C.window_manager.windows) == 1
        assert other == {a.as_pointer(): a.spaces.active.as_pointer() for a in screen.areas if a != area}
        return {int(s.lens): s.as_pointer() for s in area.spaces}

    def record(stage, **extra):
        data = dict(stage=stage, views=state(), active=area.spaces.active.as_pointer(), **extra)
        print('POPUP', data, flush=True)
        with (ROOT/'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(data), file=stream)

    def tap(xy, key):
        for value in ('PRESS', 'RELEASE'):
            yield from dock.event(win, xy, key, value)
        yield from dock.settle(4)

    def capture(name):
        return images.shot(name, pixels=True)

    def highlight(first, second, target):
        import numpy as np
        mask = (np.max(abs(target-first), axis=2) > 8) & (np.max(abs(target-second), axis=2) > 8)
        return images.highlight_center(mask.tolist())

    def close(case):
        point = dock.strip(area, 38, side)
        before = state()
        yield from dock.event(win, (point[0]-1, point[1]+1))
        yield from dock.event(win, point)
        if case == 'control':
            yield from dock.event(win, point, 'LEFTMOUSE', 'PRESS')
            assert any(op.bl_idname == 'SCREEN_OT_axismeld_dock' for op in win.modal_operators)
            yield from tap(point, 'ESC')
            yield from dock.event(win, point, 'LEFTMOUSE', 'RELEASE')
            yield from dock.settle()
            assert state() == before and not win.modal_operators
        idle = capture(case+'-idle')
        yield from dock.event(win, point, 'RIGHTMOUSE', 'PRESS')
        yield from dock.settle()
        press = capture(case+'-press')
        yield from dock.event(win, point, 'RIGHTMOUSE', 'RELEASE')
        yield from dock.settle()
        opened = capture(case+'-open')
        record(case+'-open', point=point)
        if CASE == 'right' and MODE == 'baseline':
            assert (press == idle).all() and (opened == idle).all() and state() == before
            record('blocked')
            return
        if case == 'stale':
            yield from dock.dock(win, area, 'CLOSE', 1)
            record('shifted')
            assert state() == {k: before[k] for k in (52, 77)} and area.spaces.active.lens == 77
        current = state()
        yield from tap(point, 'HOME')
        first = capture(case+'-first')
        yield from tap(point, 'DOWN_ARROW')
        second = capture(case+'-second')
        yield from tap(point, 'END')
        target = capture(case+'-last')
        x, y = highlight(first, second, target)
        xy = (x, win.height-1-y)
        yield from dock.event(win, (xy[0]-1, xy[1]))
        yield from dock.event(win, xy)
        yield from dock.settle()
        hx, hy = highlight(first, second, capture(case+'-hover'))
        assert abs(hx-x) < 12 and abs(hy-y) < 3 and current == state()
        yield from tap(xy, 'LEFTMOUSE')
        yield from dock.settle()
        images.shot(case+'-result')
        record(case+'-result', click=xy)
        expected = dict(current)
        if case != 'stale' or MODE == 'baseline':
            del expected[35 if case == 'control' else 52]
        assert state() == expected and area.spaces.active.lens == 77

    area.spaces.active.lens = 35
    for lens in (52, 77):
        yield from dock.dock(win, area, 'DUPLICATE')
        area.spaces.active.lens = lens
    yield from dock.dock(win, area, 'ALIGN_'+side)
    assert len(area.spaces) == 3 and set(state()) == {35, 52, 77}
    yield from close('control')
    if CASE == 'right':
        print('POPUP_TARGET_OK', MODE, flush=True)
        return
    yield from dock.dock(win, area, 'SELECT', 1)
    area.spaces.active.lens = 35
    yield from dock.dock(win, area, 'DUPLICATE')
    area.spaces.active.lens = 52
    yield from dock.dock(win, area, 'SELECT', 3)
    assert set(state()) == {35, 52, 77}
    yield from close('stale')
    if MODE == 'candidate':
        yield from close('fresh')
    print('POPUP_TARGET_OK', MODE, flush=True)


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


steps = suite()
bpy.app.timers.register(tick, first_interval=.7)
