# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Drag a menu command into each gap around actual shelf dividers on a private desktop."""
import json
import os
from pathlib import Path
import sys
import traceback


def launch():
    import argparse
    from hashlib import file_digest

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    tests = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(tests))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    def sha(path):
        with path.open('rb') as stream:
            return file_digest(stream, 'sha256').hexdigest()

    exe, script = args.blender.resolve(strict=True), Path(__file__).resolve()
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    mode = 'baseline' if args.baseline else 'candidate'
    env.update(AXM_GAP_MODE=mode, AXM_GAP_FIXTURES=str(tests))
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-border', '--window-geometry', '20', '20', '1920', '1017',
           '--python-exit-code', '1', '--python', str(script)]
    receipt = dict(binary=sha(exe), script=sha(script), mode=mode, passed=False, reproduced=False)
    log = root/'events.log'
    try:
        receipt.update(run_private(cmd, env, log, timeout=120))
        data = log.read_text('utf8', errors='replace')
        print(data[-1600:])
        assert receipt['returncode'] == receipt['foreground'] == 0 and receipt['samples'] > 0
        assert 'MENU_GAP_OK '+mode in data.splitlines() and data.rstrip().endswith('Blender quit')
        assert 'Traceback' not in data and 'BLI_assert' not in data
        rows = [json.loads(s) for s in (root/'states.jsonl').read_bytes().splitlines()]
        assert [r['slot'] for r in rows] == [4, 1, 2, 3]
        assert [r['calls'][0][2] for r in rows] == ([4]*4 if args.baseline else [4, 1, 2, 3])
        assert receipt['binary'] == sha(exe) and receipt['script'] == sha(script)
        receipt['reproduced' if args.baseline else 'passed'] = True
    finally:
        (root/'result.json').write_text(json.dumps(receipt, indent=2), encoding='utf8')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit

import bpy
import numpy as np
import runpy
from bl_ui import space_axismeld_shelf as shelf

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
MODE = os.environ['AXM_GAP_MODE']
assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert not bpy.app.online_access and not bpy.data.filepath and not bpy.app.background


def suite():
    ctx = bpy.context
    win, = ctx.window_manager.windows
    prefs = ctx.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = prefs.view.show_tooltips = False
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    assert prefs.system.ui_scale == 1
    fixtures = Path(os.environ['AXM_GAP_FIXTURES'])
    dock = runpy.run_path(str(fixtures/'axismeld_docking_events.py'))
    bpy.app.timers.unregister(dock['tick'])
    images = runpy.run_path(str(fixtures/'axismeld_bar_controls_events.py'))
    bpy.app.timers.unregister(images['tick'])
    shot, wait = images['shot'], images['wait']
    yield from dock['preset']('AxisMeld_Maya_2026')
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(22)
    tab = '落点测试'
    key = '#maya.common.select.all'
    items = ['move', '|', '|', '|', 'cube']
    edit = bpy.ops.wm.axismeld_shelf_edit
    assert edit(action='new', name=tab) == {'FINISHED'}
    for item in items:
        assert bpy.ops.wm.axismeld_shelf_drop(key=item) == {'FINISHED'}
    yield from wait(10)
    path = shelf.path()
    original = path.read_bytes()
    before = json.loads(original)['shelves']
    assert before[tab] == items and len(ctx.selected_objects) == 1 and len(ctx.scene.objects) == 3

    def state():
        return (win.workspace, ctx.mode, win.workspace.tools.from_space_view3d_mode('OBJECT').idname,
                ctx.view_layer.objects.active, set(o.as_pointer() for o in ctx.selected_objects),
                set(o.as_pointer() for o in ctx.scene.objects))

    def event(x, y, key='MOUSEMOVE', value='NOTHING'):
        win.event_simulate(type=key, value=value, x=x, y=win.height-y)
        yield from wait(4)

    initial = state()
    # Same three painted columns and Chinese menu as the existing shelf event fixtures.
    pixels = shot('dividers', pixels=True)
    ink = np.percentile(pixels[84:106, 71:109].mean(axis=2), 10, axis=0)
    peaks = []
    for col in np.argsort(ink)[::-1]:
        if all(abs(col-other) >= 5 for other in peaks):
            peaks.append(int(col))
            if len(peaks) == 3:
                break
    centers = [71+p for p in sorted(peaks)]
    assert len(peaks) == 3 and min(ink[peaks])-np.median(ink) > 12 and min(np.diff(centers)) >= 6
    a, b, c = centers
    targets = {1: a-5, 2: (a+b)//2, 3: (b+c)//2, 4: c+5}
    code = shelf.WM_OT_axismeld_shelf_drop.execute.__code__
    for slot in (4, 1, 2, 3):
        x = targets[slot]
        assert path.read_bytes() == original and shelf.active(ctx) == tab
        from bl_ui import space_axismeld_menubar as bar
        draw = bar.draw_menu.__code__
        menus = []

        def observe(frame, event_type, value):
            if event_type == 'return' and frame.f_code is draw:
                data = frame.f_locals
                menus.append((data['identifier'], bool(data.get('grip'))))

        previous = sys.getprofile()
        sys.setprofile(observe)
        try:
            yield from event(172, 13)
            yield from event(172, 13, 'LEFTMOUSE', 'PRESS')
            yield from event(172, 13, 'LEFTMOUSE', 'RELEASE')
        finally:
            sys.setprofile(previous)
        assert menus and menus[-1][0] == 'common.select', menus
        y = 35 + (round(.55 * 22) if menus[-1][1] else 0)
        yield from event(206, y)
        shot(f'menu-{slot}')
        yield from event(206, y, 'MIDDLEMOUSE', 'PRESS')
        yield from event((x+206)//2, 65)
        yield from event(x, 96)
        calls = []

        def profile(frame, event, value):
            if frame.f_code is code and event == 'return':
                op = frame.f_locals['self']
                calls.append([op.key, op.source, op.index, sorted(value)])

        previous = sys.getprofile()
        sys.setprofile(profile)
        try:
            yield from event(x, 96, 'MIDDLEMOUSE', 'RELEASE')
        finally:
            sys.setprofile(previous)
        yield from wait(8)
        shot(f'drop-{slot}')
        after = json.loads(path.read_bytes())['shelves']
        row = dict(slot=slot, centers=centers, x=x, calls=calls, before=items, after=after[tab])
        print('MENU_GAP', row, flush=True)
        with (ROOT/'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(row), file=stream)
        index = 4 if MODE == 'baseline' else slot
        assert calls == [[key, -1, index, ['FINISHED']]], calls
        expected = dict(before)
        expected[tab] = items[:index] + [key] + items[index:]
        assert list(expected.items()) == list(after.items()) == list(shelf.pages().items())
        assert path.with_name('shelves.json.bak').read_bytes() == original
        assert shelf.active(ctx) == tab and not win.modal_operators and initial == state()
        if slot != 3:
            assert edit(action='remove', index=index, expected=key) == {'FINISHED'}
            yield from wait(10)
    assert edit(action='reload') == {'FINISHED'}
    assert list(shelf.pages().items()) == list(expected.items()) and state() == initial
    print('MENU_GAP_OK', MODE, flush=True)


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
bpy.app.timers.register(tick, first_interval=.8)
