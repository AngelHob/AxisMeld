# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check rendered Maya buttons and native context menus in an isolated Blender window."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import traceback


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).parent)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--adjacent-only', action='store_true')
    group.add_argument('--restore-only', action='store_true')
    group.add_argument('--drag-conflict', choices=('baseline', 'candidate'))
    parser.add_argument('--drag-after-control', action='store_true')
    args = parser.parse_args()
    if args.drag_after_control and args.drag_conflict != 'candidate':
        parser.error('Continuation needs a candidate drag test')
    if args.drag_conflict and (sys.platform != 'win32' or not __debug__):
        parser.error('Windows with assertions required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    env = isolated_environment(root)
    env['AXISMELD_ADJACENT_ONLY'] = '1' if args.adjacent_only or args.restore_only else '0'
    env['AXISMELD_RESTORE_ONLY'] = str(int(args.restore_only))
    env['AXISMELD_DRAG_CONFLICT'] = args.drag_conflict or ''
    env['AXISMELD_DRAG_AFTER_CONTROL'] = str(int(args.drag_after_control))
    width, height = os.environ.get('AXISMELD_TEST_WINDOW_SIZE', '1920x1017').split('x')
    command = [str(args.blender.resolve()), '--offline-mode', '--disable-autoexec', '--factory-startup',
               '--window-border', '--window-geometry', '20', '20', width, height,
               '--enable-event-simulate', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    path = root / 'run.log'
    if os.name == 'nt':
        from axismeld_monitor_runner import run_private
        result = run_private(command, env, path, timeout=180)
    else:
        with path.open('xb') as stream:
            job = subprocess.run(command, env=env, stdout=stream, stderr=subprocess.STDOUT, timeout=180)
        result = {'returncode': job.returncode}
    log = path.read_bytes()
    sys.stdout.buffer.write(log)
    print(result)
    marker = b'AXISMELD_ADJACENT_PASS' if args.adjacent_only else b'AXISMELD_BAR_CONTROLS_PASS'
    if args.restore_only:
        marker = b'AXISMELD_RESTORE_PASS'
    if args.drag_conflict:
        marker = ('SHELF_DRAG_COMPLETE ' + args.drag_conflict).encode()
        trace = root / 'drag.jsonl'
        rows = [json.loads(s) for s in trace.read_bytes().splitlines()] if trace.exists() else []
        expected = ['control', 'switch', 'edit', 'cross', 'second']
        if args.drag_after_control:
            expected = expected[1:]
            marker = b'SHELF_DRAG_REMAINING candidate'
        ok = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
              and [r['case'] for r in rows] == expected and marker in log.splitlines()
              and log.rstrip().endswith(b'Blender quit') and b'Traceback' not in log and b'BLI_assert' not in log)
        result.update(mode=args.drag_conflict, passed=ok and args.drag_conflict == 'candidate' and not args.drag_after_control,
                      remaining=ok and args.drag_after_control,
                      reproduced=ok and args.drag_conflict == 'baseline')
        (root / 'monitor.json').write_text(json.dumps(result, indent=2), encoding='utf8')
        if not ok:
            raise SystemExit(1)
    if args.adjacent_only or args.restore_only:
        (root / 'monitor.json').write_text(json.dumps(result, indent=2), encoding='utf8')
        assert result.get('samples', 1) > 0 and (root / 'adjacent.json').is_file()
    if result['returncode'] or result.get('foreground') or marker not in log or b'Traceback' in log:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    main()
    raise SystemExit(0)


import bpy
import numpy as np
from bl_ui import space_axismeld_shelf as shelf


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
C = bpy.context
assert not bpy.app.background and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
assert shelf.path().is_relative_to(ROOT) and not shelf.path().exists()


def wait(frames=4):
    for _ in range(frames):
        yield


def shot(name, *, pixels=False):
    path = ROOT / (name + '.png')
    assert bpy.ops.screen.screenshot(filepath=str(path)) == {'FINISHED'}
    print('CAPTURE', name, flush=True)
    if pixels:
        image = bpy.data.images.load(str(path), check_existing=False)
        try:
            image.colorspace_settings.name = 'Non-Color'
            w, h = image.size
            assert (w, h) == (C.window.width, C.window.height)
            data = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(data)
            return np.rint(data.reshape(h, w, 4)[::-1, :, :3] * 255).astype(np.int16)
        finally:
            bpy.data.images.remove(image)


def verify_hover(idle, hover, scale, name, bounds, minimum):
    """Measure the actual hover fill and ensure it encloses the visible glyph."""
    x0, y0, x1, y1 = [round(value * scale) for value in bounds]
    resting = idle[y0:y1, x0:x1, :]
    diff = abs(hover[y0:y1, x0:x1, :] - resting)
    yy, xx = np.where(np.max(diff, axis=2) > 4)
    assert len(xx) > 250 * scale ** 2, (name, len(xx))
    size = int(np.ptp(xx)) + 1, int(np.ptp(yy)) + 1
    assert min(size) >= minimum * scale and max(size) <= 36 * scale, (name, size)
    # Inspect ink inside the changed row, including horizontal gutters outside the button.
    ink = np.max(resting[yy.min():yy.max()+1], axis=2) > 150
    iy, ix = np.where(ink)
    assert len(ix) > 12 * scale ** 2, (name, len(ix))
    margins = (ix.min() - xx.min(), xx.max() - ix.max(), iy.min(), size[1] - 1 - iy.max())
    print('HOVER', name, scale, size, 'margins', tuple(map(int, margins)), flush=True)
    assert min(margins) >= scale, (name, margins)


def click_center(first, second, target):
    # First, second, then desired row were highlighted in the same menu.
    # Keep only pixels changed against both references, excluding unrelated UI below it.
    mask = np.ones((min(len(target), 320), min(target.shape[1], 600)), dtype=bool)
    h, w = mask.shape
    for ref in (first, second):
        mask &= np.max(abs(target[:h, :w] - ref[:h, :w]), axis=2) > 8
    return highlight_center(mask.tolist())


def highlight_center(mask):
    rows = [i for i, row in enumerate(mask) if sum(row) >= 70]
    assert len(rows) >= 8 and rows[-1] - rows[0] < 32, ('ambiguous highlight', rows)
    cols = [x for x, values in enumerate(zip(*(mask[i] for i in rows))) if sum(values) > len(rows) / 2]
    assert len(cols) >= 65 and 65 <= cols[-1] - cols[0] < 520, ('ambiguous width', cols)
    return cols[len(cols) // 2], rows[len(rows) // 2]


def adjacent(move, tap, seen, scene_state):
    tab = '相邻移除'
    items = ['move', '|', '|', 'move']
    state = scene_state()
    assert bpy.ops.wm.axismeld_shelf_edit(action='new', name=tab) == {'FINISHED'}
    for key in items:
        assert bpy.ops.wm.axismeld_shelf_drop(key=key) == {'FINISHED'}
    yield from wait(10)
    path = shelf.path()
    records = []

    def verify(expected):
        assert shelf.active(C) == tab and shelf.pages()[tab] == expected
        assert list(json.loads(path.read_bytes())['shelves'].items()) == list(shelf.pages().items())
        assert all(shelf.pages()[name] == value for name, value in shelf._DEFAULTS.items())
        assert scene_state() == state and not C.window.modal_operators

    def click(index, name):
        before = path.read_bytes()
        seen.clear()
        yield from move(56, 96)
        yield from tap('RIGHTMOUSE')
        yield from wait()
        print('MENU', name, seen, flush=True)
        assert seen and seen[-1] == (tab, 0, 'move'), seen
        yield from tap('HOME')
        yield from wait()
        first = shot(name + '-first', pixels=True)
        yield from tap('DOWN_ARROW')
        yield from wait()
        second = shot(name + '-second', pixels=True)
        for _ in range(index - 1):
            yield from tap('DOWN_ARROW')
        yield from wait()
        target = shot(name + '-target', pixels=True)
        x, y = click_center(first, second, target)
        print('CLICK', name, x, y, flush=True)
        scale = C.preferences.system.ui_scale
        yield from move(x / scale, y / scale)
        yield from wait()
        hover = shot(name + '-hover', pixels=True)
        hx, hy = click_center(first, second, hover)
        assert abs(hy-y) <= 3 and abs(hx-x) <= 12 and seen[-1] == (tab, 0, 'move')
        assert path.read_bytes() == before
        yield from tap('LEFTMOUSE')
        yield from wait(8)
        shot(name + '-result')
        assert path.with_suffix('.json.bak').read_bytes() == before
        records.append(dict(action=name, slot=seen[-1], click=[x, y], items=list(shelf.pages()[tab]),
                            recovery=shelf._removed.get(tab)))
        print('SHELF', records[-1], flush=True)

    verify(items)
    restore_only = os.environ.get('AXISMELD_RESTORE_ONLY') == '1'
    if restore_only:
        assert bpy.ops.wm.axismeld_shelf_edit(action='remove', index=1, expected='|') == {'FINISHED'}
        yield from wait()
    else:
        yield from click(2, 'remove-after')
    verify(['move', '|', 'move'])
    assert shelf._removed.get(tab) == (1, '|', ['move', '|', 'move']), shelf._removed
    # The command-shortcut row is conditional. Count it only when drawn.
    from axismeld import hotkey_keyboard
    command = shelf._binding_id('move', tab)
    has_binding = bool(command and hotkey_keyboard.can_open_bindings(C, command))
    yield from click(4 + int(has_binding), 'restore')
    verify(items)
    assert tab not in shelf._removed
    (ROOT / 'adjacent.json').write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding='utf8')
    print('AXISMELD_RESTORE_PASS' if restore_only else 'AXISMELD_ADJACENT_PASS', flush=True)


def drag_conflict(first, move, scene_state, mode):
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert not first.parent and not sys.getprofile()
    ok = {'FINISHED'}
    assert bpy.ops.wm.window_new_main('EXEC_DEFAULT', False) == ok
    yield from wait(20)
    second, = [w for w in C.window_manager.windows if w != first]
    assert not second.parent and second.screen != first.screen and second.workspace.get('axismeld_maya_layout') == 1
    a, b = '拖动来源', '同步编辑'
    source, target = ['move', 'rotate', 'move', 'scale'], ['move', 'scale', 'move', 'rotate']
    with C.temp_override(window=first):
        for name, items in ((a, source), (b, target)):
            assert bpy.ops.wm.axismeld_shelf_edit(action='new', name=name) == ok
            for item in items:
                assert bpy.ops.wm.axismeld_shelf_drop(key=item) == ok
    path = shelf.path()
    backup = path.with_suffix('.json.bak')
    original = scene_state()
    code = shelf.WM_OT_axismeld_shelf_drop.execute.__code__

    def event(owner, kind, value, x):
        owner.event_simulate(type=kind, value=value, x=x, y=owner.height-96)
        yield from wait(5)

    def select(owner, tab):
        with C.temp_override(window=owner):
            assert bpy.ops.wm.axismeld_shelf_tab(tab=tab) == ok

    after_control = os.environ.get('AXISMELD_DRAG_AFTER_CONTROL') == '1'
    cases = ('control', 'switch', 'edit', 'cross', 'second')
    for case in cases[1:] if after_control else cases:
        sender = second if case == 'second' else first
        receiver = second if case == 'cross' else sender
        tab = b if sender == second else a
        select(sender, tab)
        yield from wait(10)
        if sender == first:
            yield from move(56, 96)
        else:
            yield from event(sender, 'MOUSEMOVE', 'NOTHING', 56)
        assert shelf.active(C) == tab and shelf.pages()[tab][0] == 'move'
        with C.temp_override(window=sender):
            shot(case+'-press')
        yield from event(sender, 'MIDDLEMOUSE', 'PRESS', 56)
        yield from event(sender, 'MOUSEMOVE', 'NOTHING', 110)
        if case in ('switch', 'cross'):
            select(second, b)
        if case == 'edit':
            with C.temp_override(window=second):
                assert bpy.ops.wm.axismeld_shelf_edit(action='remove', index=3, expected='scale') == ok
            assert shelf.pages()[a] == source[:-1] and a in shelf._removed
        yield from wait(8)
        active = shelf.active(C)
        assert active == (b if case in ('switch', 'cross', 'second') else a)
        old = path.read_bytes(), backup.read_bytes()
        before = json.loads(old[0])['shelves']
        expected = {k: list(v) for k, v in before.items()}
        changed = case in ('control', 'second') or (mode == 'baseline' and case in ('switch', 'edit'))
        if changed:
            expected[active].append(expected[active].pop(0))
        calls = []

        def profile(frame, event, arg):
            if frame.f_code is code and event == 'return':
                op = frame.f_locals['self']
                calls.append([op.key, op.source, op.index, sorted(arg)])

        sys.setprofile(profile)
        try:
            if case == 'cross':
                yield from event(first, 'WINDOW_DEACTIVATE', 'NOTHING', 110)
            yield from event(receiver, 'MOUSEMOVE', 'NOTHING', 310)
            yield from event(receiver, 'MIDDLEMOUSE', 'RELEASE', 310)
        finally:
            sys.setprofile(None)
        yield from wait(8)
        with C.temp_override(window=receiver):
            shot(case+'-release')
        after = json.loads(path.read_bytes())['shelves']
        with (ROOT / 'drag.jsonl').open('a', encoding='utf8') as f:
            print(json.dumps(dict(case=case, sender=sender.as_pointer(), receiver=receiver.as_pointer(),
                                  source=tab, active=active, calls=calls,
                                  before=[before[a], before[b]], after=[after[a], after[b]]), ensure_ascii=False), file=f)
        # Obsolete source tokens are rejected by shelf_drop_target in the native handler.
        assert calls == ([['move', 0, -1, ['FINISHED']]] if changed else []), calls
        assert list(after.items()) == list(expected.items()) == list(shelf.pages().items())
        assert shelf.active(C) == active and scene_state() == original
        if changed:
            assert backup.read_bytes() == old[0]
        else:
            assert old == (path.read_bytes(), backup.read_bytes())
        if case in ('control', 'switch', 'edit'):
            with C.temp_override(window=first):
                if changed:
                    assert bpy.ops.wm.axismeld_shelf_drop(key='move', source=len(after[active])-1, index=0) == ok
                if case == 'edit':
                    if changed:
                        assert bpy.ops.wm.axismeld_shelf_drop(key='scale') == ok
                    else:
                        assert bpy.ops.wm.axismeld_shelf_edit(action='restore') == ok
            assert shelf.pages()[a] == source and shelf.pages()[b] == target
    print('SHELF_DRAG_REMAINING' if after_control else 'SHELF_DRAG_COMPLETE', mode, flush=True)


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_menu_palette_events import find

    win = C.window
    prefs = C.preferences
    prefs.use_preferences_save = False
    prefs.view.show_splash = False
    prefs.view.show_tooltips = False
    prefs.view.language = 'zh_HANS'
    prefs.view.use_translate_interface = True
    cfg = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
               if (Path(p) / 'AxisMeld_Maya_2026.py').is_file())
    assert bpy.utils.keyconfig_set(str(cfg))
    yield from wait(10)
    original = win.workspace
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield from wait(20)
    maya = win.workspace
    assert maya.get('axismeld_maya_layout') == 1
    assert shelf.active(C) == 'Poly Modeling'
    pointer = [0, 0]

    def move(x, y):
        # Logical coordinates from the top left, with negative x measured from the right.
        scale = prefs.system.ui_scale
        pointer[:] = (win.width if x < 0 else 0) + round(x * scale), win.height - round(y * scale)
        for dx in (1, 0):
            win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=pointer[0] + dx, y=pointer[1])
            yield from wait(2)

    def tap(key):
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type=key, value=value, x=pointer[0], y=pointer[1])
            yield from wait(2)

    def choose(index):
        yield from tap('END' if index < 0 else 'HOME')
        for _ in range(index if index >= 0 else -1 - index):
            yield from tap('UP_ARROW' if index < 0 else 'DOWN_ARROW')
        yield from tap('RET')
        yield from wait()

    seen = []

    def observe_shelf(self, context):
        seen.append((getattr(context, 'axismeld_shelf_tab', None),
                     getattr(context, 'axismeld_shelf_index', None),
                     getattr(context, 'axismeld_shelf_key', None)))

    def observe_status(self, context):
        group = getattr(context, 'axismeld_status_group', None)
        if group is not None:
            seen.append(group)

    def menu(x, y, index, name, *, right=True, expected_slot=None):
        seen.clear()
        yield from move(x, y)
        yield from tap('RIGHTMOUSE' if right else 'LEFTMOUSE')
        if name:
            frame = shot(name, pixels=isinstance(index, str))
        # Don't press Return on an unrelated native action if a context menu was misrouted.
        if right:
            print('MENU', name, seen, flush=True)
            assert seen, (name, x, y)
            if y == 39:
                assert seen[-1] == '0', seen
            else:
                page, slot, key = seen[-1]
                entries = shelf.pages()[shelf.active(C)]
                assert page == shelf.active(C) and 0 <= slot < len(entries) and entries[slot] == key, (
                    seen, entries)
                if expected_slot is not None:
                    assert (slot, key) == expected_slot, (name, x, y, seen, expected_slot)
        if index is None:
            yield from tap('ESC')
        elif isinstance(index, str):
            # The number of appearance and hotkey actions varies by shelf item.
            # Click the actual restore label instead of a fixed menu index.
            region = frame[:420, :540, :][::-1].min(axis=2) / 255.
            px, py = find(region, index)
            scale = prefs.system.ui_scale
            yield from move(px / scale, (len(region) - py) / scale)
            yield from tap('LEFTMOUSE')
            yield from wait()
        else:
            yield from choose(index)

    def scene_state():
        return (tuple(o.name for o in C.scene.objects), tuple(o.name for o in C.selected_objects),
                C.mode, maya.tools.from_space_view3d_mode(C.mode).idname, len(C.window_manager.windows),
                C.tool_settings.use_snap, set(C.tool_settings.snap_elements))

    if mode := os.environ.get('AXISMELD_DRAG_CONFLICT'):
        prefs.view.ui_scale = 1.0
        yield from wait(12)
        assert prefs.system.ui_scale == 1.0
        yield from drag_conflict(win, move, scene_state, mode)
        return
    if os.environ.get('AXISMELD_ADJACENT_ONLY') == '1':
        prefs.view.ui_scale = 1.0
        yield from wait(12)
        bpy.types.AXISMELD_MT_shelf_button.append(observe_shelf)
        try:
            yield from adjacent(move, tap, seen, scene_state)
        finally:
            bpy.types.AXISMELD_MT_shelf_button.remove(observe_shelf)
        return

    state = scene_state()
    for scale in (1.0, 1.5, 2.0):
        prefs.view.ui_scale = scale
        yield from wait(12)
        assert abs(prefs.system.ui_scale - scale) < .03
        tag = str(round(scale * 100))
        yield from move(250, 240)
        idle = shot('bar-' + tag, pixels=True)
        yield from move(56, 96)
        hover = shot('bar-hover-' + tag, pixels=True)
        verify_hover(idle, hover, scale, 'shelf', (36, 78, 73, 115), 28)
        # The toolbox belongs to the window, independently of the Outliner.
        tools, = (r for area in win.global_areas if area.type == 'TOPBAR'
                  for r in area.regions if r.type == 'TOOLS' and r.width > 1)
        assert win.axismeld_toolbox_visible and tools.height > 70 * scale
        # Lasso is the second fixed button, visible even at 200% scaling.
        x = (tools.x + tools.width / 2) / scale
        y = (win.height - tools.y - tools.height) / scale + 22 + 31
        yield from move(x, y)
        hover = shot('toolbox-hover-' + tag, pixels=True)
        # Narrow windows reveal the native toolbox scrollbar in the leftmost nine pixels.
        verify_hover(idle, hover, scale, 'toolbox', (9.5, y - 27, 42, y + 23), 23)
        for name, x, y, arrow in [('menu-set', 61, 39, 100), ('workspace', -95, 13, -36)]:
            # Measure face pixels distinct from the header and visible arrow ink on the right.
            rows = slice(round((y - 6) * scale), round((y + 6) * scale))
            field = idle[rows, round((x - 24) * scale):round((x + 24) * scale)]
            triangle = idle[rows, round((arrow - 9) * scale):round((arrow + 9) * scale)]
            header = idle[round(39 * scale), 1]
            contrast = abs(float(np.median(field)) - float(np.median(header)))
            ink = np.count_nonzero(np.max(triangle, axis=2) > 142)
            print('SELECTOR', name, tag, 'contrast', contrast, 'arrow', ink, flush=True)
            assert contrast >= 15 and ink >= 5 * scale ** 2, (name, tag, contrast, ink)
            yield from move(x, y)
            yield from tap('LEFTMOUSE')
            expanded = shot(name + '-' + tag, pixels=True)
            diff = np.max(abs(expanded - idle), axis=2) > 8
            assert np.count_nonzero(diff[round(60 * scale):]) > 1800 * scale ** 2, (tag, name)
            yield from tap('ESC')
            assert win.workspace == maya and scene_state() == state

    prefs.view.ui_scale = 1.0
    yield from wait(12)
    bpy.types.AXISMELD_MT_shelf_button.append(observe_shelf)
    bpy.types.UI_MT_button_context_menu.append(observe_status)
    # The final three rows of the file group's native context menu are New, Open, Save.
    for hidden in (True, False):
        yield from menu(119, 39, -1, 'status-file-' + ('hide' if hidden else 'show'))
        keys = maya.get('axismeld_status_hidden', '').split()
        assert ('save' in keys) == hidden, keys
        shot('status-file-' + ('hidden' if hidden else 'restored'))
    # Legacy keys are still valid, but neither Show All nor a saved key can restore a snap strip.
    yield from move(250, 240)
    toggle = bpy.ops.wm.axismeld_status_button
    assert toggle(key='SHOW_ALL') == {'FINISHED'}
    yield from wait()
    assert maya['axismeld_status_hidden'] == ''
    expanded = shot('status-expanded', pixels=True)
    assert toggle(key='INCREMENT') == {'FINISHED'}
    yield from wait()
    assert maya['axismeld_status_hidden'] == 'INCREMENT' and scene_state() == state
    legacy = shot('status-first-snap-hidden', pixels=True)
    assert np.array_equal(expanded[30:49, 110:800], legacy[30:49, 110:800]), 'Legacy snap key changed status line'
    assert toggle(key='RESET') == {'FINISHED'}
    yield from wait()
    assert 'INCREMENT' not in maya['axismeld_status_hidden'].split()
    assert scene_state() == state and not shelf.path().exists()

    # Use a short, known shelf so a disabled tool, editor and text command all fit at 1024px.
    tab = '按钮验证'
    edit = bpy.ops.wm.axismeld_shelf_edit
    assert edit(action='new', name=tab) == {'FINISHED'}
    items = ['move', 'cube', 'knife', '@UV', '#maya.common.select.all']
    for key in items:
        assert bpy.ops.wm.axismeld_shelf_drop(key=key) == {'FINISHED'}
    yield from wait(8)
    shot('custom-items')

    def verify(expected):
        on_disk = json.loads(shelf.path().read_text('utf8'))['shelves']
        assert shelf.active(C) == tab and shelf.pages()[tab] == expected, shelf.pages()[tab]
        assert on_disk[tab] == expected
        assert all(on_disk[k] == v for k, v in shelf._DEFAULTS.items())
        assert scene_state() == state and not win.modal_operators

    yield from menu(56, 96, None, 'cancel')
    verify(items)
    for offset, name in enumerate(('tool', 'primitive', 'disabled', 'editor', 'command')):
        yield from menu(56 + offset * 34, 96, 0, 'remove-' + name)
        verify(items[:offset] + items[offset + 1:])
        if offset == 0:
            yield from menu(19, 98, '恢复刚移除的按钮', 'restore-gear', right=False)
        else:
            yield from menu(56, 96, '恢复刚移除的按钮', 'restore-button-' + name)
        verify(items)
    for index, side in ((1, 'before'), (2, 'after')):
        yield from menu(56, 96, index, 'insert-' + side)
        verify(items[:index - 1] + ['|'] + items[index - 1:])
        shot('separator-' + side)
        yield from menu(69 if index == 1 else 56, 96, index, 'remove-' + side)
        verify(items)
    assert edit(action='remove', tab=tab, index=1, expected='knife') == {'CANCELLED'}
    assert edit(action='remove', tab='Poly Modeling', index=0, expected='sphere') == {'CANCELLED'}
    verify(items)
    # Measure the painted dividers instead of guessing their centers from button padding.
    for language in ('zh_HANS', 'en_US'):
        prefs.view.language = language
        for _ in range(3):
            assert bpy.ops.wm.axismeld_shelf_drop(key='|', index=1) == {'FINISHED'}
        yield from wait(10)
        divided = items[:1] + ['|'] * 3 + items[1:]
        verify(divided)
        scale = prefs.system.ui_scale
        image = shot('dividers-' + language, pixels=True)
        start = round(71 * scale)
        strip = image[round(84 * scale):round(106 * scale), start:round(109 * scale)]
        ink = np.percentile(strip.mean(axis=2), 10, axis=0)
        peaks = []
        for column in np.argsort(ink)[::-1]:
            if all(abs(column - other) >= 5 * scale for other in peaks):
                peaks.append(int(column))
                if len(peaks) == 3:
                    break
        centers = [(start + p) / scale for p in sorted(peaks)]
        print('DIVIDERS', language, centers, ink[peaks], flush=True)
        assert min(ink[peaks]) - np.median(ink) > 12 and min(np.diff(centers)) >= 6
        first, middle, last = centers
        yield from menu(56, 96, None, '', expected_slot=(0, 'move'))
        yield from menu(last + 20, 96, None, '', expected_slot=(4, 'cube'))
        yield from move(middle, 96)
        yield from tap('LEFTMOUSE')
        yield from menu(first + 2, 96, None, '', expected_slot=(1, '|'))
        verify(divided)
        yield from menu(middle - 2, 96, 0, 'remove-divider-' + language, expected_slot=(2, '|'))
        verify(divided[:2] + divided[3:])
        assert shelf._removed[tab][:2] == (2, '|')
        yield from menu(first, 96, 1, 'restore-divider-' + language, expected_slot=(1, '|'))
        verify(divided)
        for index in (3, 2, 1):
            yield from menu(centers[index - 1], 96, 0, '', expected_slot=(index, '|'))
            verify(items[:1] + ['|'] * (index - 1) + items[1:])
        assert edit(action='reload') == {'FINISHED'}
        verify(items)
        print('PASS shelf separator removal and restore', language, flush=True)
    yield from menu(124, 96, None, 'disabled-en')
    verify(items)
    bpy.types.AXISMELD_MT_shelf_button.remove(observe_shelf)
    bpy.types.UI_MT_button_context_menu.remove(observe_status)
    win.workspace = original
    yield from wait(12)
    assert win.workspace == original and not original.get('axismeld_status_hidden')
    shot('native-layout')
    print('AXISMELD_BAR_CONTROLS_PASS', win.width, win.height, flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.7)
