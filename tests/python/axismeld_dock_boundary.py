# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise native area edges, locked dock strip and editor RMB on a private desktop."""
import json
import os
from pathlib import Path
import sys
import traceback


CASES = ('maya-edge', 'locked-edge', 'locked-strip', 'locked-view', 'blender-edge', 'blender-view')
MAYA = 'AxisMeld_Maya_2026'
LOCK = 'axismeld_layout_locked'


def verify_route(case, text):
    calls = [s.split(' op ')[-1].strip() for s in text.splitlines() if 'Handle event 3 win ' in s]
    edge, dock = 'SCREEN_OT_area_options', 'SCREEN_OT_axismeld_dock'
    if case.endswith('-edge'):
        assert calls == [edge] and 'Cancelled: bpy.ops.screen.area_options()' not in text, (case, calls)
        assert 'SCREEN_OT_area_options(), handled,' in text
    elif case == 'locked-strip':
        assert calls in ([dock], [edge, dock]) and 'Finished bpy.ops.screen.axismeld_dock()' in text, calls
        if edge in calls:
            assert 'SCREEN_OT_area_options(), un-handled,' in text
    else:
        assert not {edge, dock}.intersection(calls), calls
        if case == 'locked-view':
            assert {'WM_OT_axismeld_command', 'VIEW3D_OT_axismeld_hotbox'}.intersection(calls), calls
        else:
            assert 'WM_OT_call_menu' in calls and 'VIEW3D_MT_object_context_menu' in text, calls
    return calls


def launch():
    import argparse
    from hashlib import file_digest

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).parent)
    parser.add_argument('--output', type=Path, required=True)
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
    env = isolated_environment(root)
    env['AXM_BOUNDARY_TESTS'] = str(tests)
    command = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
               '--window-border', '--window-geometry', '20', '20', '1440', '900', '--python-exit-code', '1',
               '--log', 'operator,event', '--log-level', 'debug', '--python', str(script)]
    status = dict(passed=False, binary=sha(exe), script=sha(script), routes={})
    log = root / 'events.log'
    try:
        status.update(run_private(command, env, log, timeout=120))
        text = log.read_text('utf8', errors='replace')
        print(text[-1600:])
        assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
        assert 'BOUNDARY_OK' in text.splitlines() and text.rstrip().endswith('Blender quit')
        assert 'Traceback' not in text and 'BLI_assert' not in text
        rows = [json.loads(s) for s in (root/'states.jsonl').read_bytes().splitlines()]
        assert tuple(r['case'] for r in rows) == CASES
        for case in CASES:
            for suffix in ('idle', 'press'):
                assert (root/(case+'-'+suffix+'.png')).stat().st_size > 0
            _, start, text = text.partition('CAPTURE '+case+'-idle\n')
            events, stop, text = text.partition('CAPTURE '+case+'-press\n')
            assert start and stop, case
            status['routes'][case] = verify_route(case, events)
        assert status['binary'] == sha(exe) and status['script'] == sha(script)
        status['passed'] = True
    finally:
        (root/'result.json').write_text(json.dumps(status, indent=2), encoding='utf8')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
import numpy as np
import runpy
from types import SimpleNamespace

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')


def helper(name):
    module = runpy.run_path(str(Path(os.environ['AXM_BOUNDARY_TESTS']) / ('axismeld_'+name+'.py')))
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
    yield from dock.preset(MAYA)
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from dock.settle(20)
    area = dock.area_of(win, 'VIEW_3D')
    yield from dock.dock(win, area, 'DUPLICATE')
    yield from dock.dock(win, area, 'ALIGN_LEFT')
    workspace, screen = win.workspace, win.screen

    def snapshot():
        assert len(C.window_manager.windows) == 1 and win.workspace == workspace and win.screen == screen
        return dock.layout(win), sorted(o.name for o in win.scene.objects if o.select_get()), win.view_layer.objects.active

    for case in CASES:
        if case == 'locked-edge':
            with C.temp_override(window=win, area=area):
                assert bpy.ops.workspace.axismeld_layout_lock() == {'FINISHED'}
            yield from dock.settle(10)
        if case == 'blender-edge':
            yield from dock.preset('Blender')
            yield from dock.settle(10)
        locked = case.startswith('locked-')
        assert workspace.get(LOCK, 0) == int(case != 'maya-edge')
        assert C.window_manager.keyconfigs.active.name == ('Blender' if case.startswith('blender-') else MAYA)
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=win, area=area, region=region):
            polls = {k: getattr(bpy.ops.screen, k).poll() for k in ('area_split', 'area_join', 'area_swap')}
            assert all(value != locked for value in polls.values()), polls
        if case.endswith('-edge'):
            out = dock.area_of(win, 'OUTLINER')
            assert abs(out.x+out.width-area.x) < 8
            xy = ((out.x+out.width+area.x)//2, out.y+out.height//2)
        elif case == 'locked-strip':
            xy = dock.strip(area, side='LEFT')
        else:
            xy = dock.center(region)
        before = snapshot()
        yield from dock.event(win, dock.center(region))
        yield from dock.event(win, xy)
        yield from dock.settle(8)
        idle = images.shot(case+'-idle', pixels=True)
        yield from dock.event(win, xy, 'RIGHTMOUSE', 'PRESS')
        yield from dock.settle(7)
        press = images.shot(case+'-press', pixels=True)
        diff = np.max(abs(press-idle), axis=2) > 10
        # Status-bar hints also react to mouse down. Keep the full width around the
        # hovered editor but separate these hints from the actual menu response.
        top = max(0, win.height - area.y - area.height)
        bottom = win.height - area.y
        assert top <= win.height - 1 - xy[1] < bottom <= win.height
        changed = int(np.count_nonzero(diff[top:bottom]))
        modals = [op.bl_idname for op in win.modal_operators]
        assert modals.count('VIEW3D_OT_axismeld_hotbox') == int(case == 'locked-view'), modals
        assert (changed < 250 if case == 'locked-strip' else changed > 1000), (case, changed)
        if case != 'locked-strip':
            for value in ('PRESS', 'RELEASE'):
                yield from dock.event(win, xy, 'ESC', value)
        yield from dock.event(win, xy, 'RIGHTMOUSE', 'RELEASE')
        yield from dock.settle(8)
        assert snapshot() == before and not win.modal_operators
        assert workspace.get(LOCK, 0) == int(case != 'maya-edge')
        with (ROOT/'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(dict(case=case, point=xy, changed=changed,
                                  screen_changed=int(np.count_nonzero(diff)), polls=polls, modals=modals)), file=stream)
    print('BOUNDARY_OK', flush=True)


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
