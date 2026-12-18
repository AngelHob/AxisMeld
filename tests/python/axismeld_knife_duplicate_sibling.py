# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check native Undo/Redo in a sibling window while Knife owns edit data."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
ANCHOR = 'Sibling knife anchor'
FUTURE = 'Sibling selection change'


def stages(case):
    result = ['anchor', 'preview']
    for phase in ('preview', 'copy'):
        if phase == 'copy':
            result.append('duplicate')
        if case in (phase, 'both'):
            result.extend(phase + suffix for suffix in ('-poll', '-Z', '-Y'))
    return result + ['finish-Q', 'released', 'undo', 'redo']


def hashes(files):
    values = {}
    for path in files:
        with path.open('rb') as stream:
            values[path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
    return values


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--helpers', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=('preview', 'copy', 'both'), default='copy')
    parser.add_argument('--clear-after', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    helpers = args.helpers.resolve(strict=True)
    files = [exe, SCRIPT, helpers / 'axismeld_knife_duplicate_handoff.py',
             fixtures / 'axismeld_panel_isolate_window.py']
    result = dict(passed=False, case=args.case, clearAfter=args.clear_after, hashes=hashes(files))
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), str(helpers), args.case, str(int(args.clear_after)), 'filtered']
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=120))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2200:])
        trace = root / 'history.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['visible'] = {r['stage']: r['visible'] for r in rows}
        result['stages'] = [r['stage'] for r in rows]
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and result['stages'] == stages(args.case) and result['hashes'] == hashes(files)
                            and b'KNIFE_SIBLING_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def record(stage):
    row = live.record(stage)
    stack = C.window_manager.undo_stack
    steps = [(s.name, s.type, s.is_substep) for s in stack.steps]
    visible = [name for name, _, hidden in steps[:stack.active_index + 1] if not hidden]
    windows = [dict(child=bool(w.parent), modal=[op.bl_idname for op in w.modal_operators])
               for w in C.window_manager.windows]
    event = dict(history=bpy.ops.ed.undo_history.poll(), stage=stage, windows=windows, child=bool(C.window.parent), active=stack.active_index,
                 steps=steps, visible=visible, undo=bpy.ops.ed.undo.poll(), redo=bpy.ops.ed.redo.poll())
    with (panel.ROOT / 'history.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(event), file=out)
    print('HISTORY', event, flush=True)
    if stage in {'duplicate', 'finish-Q', 'undo'}:
        assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / (stage + '.png'))) == {'FINISHED'}
    return row, event


def suite():
    global target
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    parent, = C.window_manager.windows
    assert not parent.parent and C.window == parent
    main = parent.as_pointer()
    panel.configure(C.area)
    assert bpy.ops.wm.axismeld_layout_window('EXEC_DEFAULT', False, x=90, y=90,
                                             width=1250, height=780) == {'FINISHED'}
    child, = (w for w in C.window_manager.windows if w != parent)
    assert child.parent == parent and child.scene == parent.scene and child.view_layer == parent.view_layer
    target = child.as_pointer()
    yield from panel.settle(12)
    assert C.window == child and C.area.type == 'VIEW_3D'
    name = live.prepare(C.area, cut_face=True)
    yield from panel.settle(10)
    sub = target
    assert bpy.ops.ed.undo_push(message=ANCHOR) == {'FINISHED'}
    assert bpy.ops.mesh.select_all('EXEC_DEFAULT', False, action='DESELECT') == {'FINISHED'}
    assert bpy.ops.ed.undo_push(message=FUTURE) == {'FINISHED'}
    target = main
    yield from panel.settle()
    assert bpy.ops.ed.undo('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from panel.settle(10)
    initial, base = record('anchor')
    original = live.validate(initial, name)
    assert base['visible'][-1] == ANCHOR and base['steps'][-1][0] == FUTURE
    assert base['undo'] and base['redo'] and base['history'] and not base['child']
    target = sub
    yield from panel.settle()

    def send(key, value='PRESS', **kwargs):
        C.window.event_simulate(type=key, value=value, x=x, y=y, **kwargs)

    def move(xy):
        nonlocal x, y
        r = C.region
        u, v = panel.project(C.area, xy)
        assert 20 < u < r.width - 20 and 20 < v < r.height - 20
        x, y = r.x + u, r.y + v
        send('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)

    def shortcut(key, shift=False):
        print('INPUT', key, shift, x, y, flush=True)
        send('LEFT_CTRL', ctrl=True)
        if shift:
            send('LEFT_SHIFT', ctrl=True, shift=True)
        send(key, ctrl=True, shift=shift)
        send(key, 'RELEASE', ctrl=True, shift=shift)
        if shift:
            send('LEFT_SHIFT', 'RELEASE', ctrl=True)
        send('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(10)

    x = y = 0
    yield from move(live.HITS[0])
    yield from shortcut('X', shift=True)
    for xy in live.HITS:
        yield from move(xy)
        send('LEFTMOUSE')
        yield from panel.settle(2)
        send('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(4)
        assert [op.bl_idname for op in child.modal_operators] == [live.KNIFE]
    yield from move((0, -2))
    preview, preview_stack = record('preview')
    assert live.validate(preview, name, live=True) == original and preview['ids'] == initial['ids']

    def blocked(phase, expected, history):
        global target
        target = main
        yield from panel.settle()
        yield from move((0, 0))
        for key in ('poll', 'Z', 'Y'):
            if key != 'poll':
                yield from shortcut(key)
            row, state = record(phase + '-' + key)
            assert not state['child'] and not row['modal']
            assert len(state['windows']) == 2
            assert [w['modal'] for w in state['windows'] if w['child']] == [[live.KNIFE]]
            assert row['ids'] == expected['ids'] and row['meshes'] == expected['meshes']
            assert row['active'] == name and row['mode'] == 'EDIT_MESH'
            assert state['steps'] == history['steps'] and state['active'] == history['active']
            assert state['active'] > 0 and state['active'] < len(state['steps']) - 1
            assert not any(state[k] for k in ('undo', 'redo', 'history')), (
                'Unsafe history access during live Knife, stopping before further input', state)
        target = sub
        yield from panel.settle()
        yield from move((0, -2))

    if CASE in {'preview', 'both'}:
        yield from blocked('preview', preview, preview_stack)
    yield from shortcut('D')
    duplicate, copy_stack = record('duplicate')
    copied = live.validate(duplicate, name, copies=1, live=True)
    assert copied[name] == original[name] and duplicate['ids'][name] == initial['ids'][name]
    if CASE in {'copy', 'both'}:
        yield from blocked('copy', duplicate, copy_stack)

    send('Q', unicode='q')
    send('Q', 'RELEASE')
    yield from panel.settle(12)
    finished, commit = record('finish-Q')
    final = live.validate(finished, name, cut=True, copies=1)
    assert finished['ids'] == duplicate['ids']
    assert all(final[k] == copied[k] for k in copied if k != name)
    assert commit['visible'][:-1] == base['visible'] and not commit['redo']
    target = main
    yield from panel.settle()
    yield from move((0, 0))
    row, released = record('released')
    assert released['history'] and released['undo'] and not released['child']
    assert len(released['windows']) == 2 and not any(w['modal'] for w in released['windows'])
    assert row['meshes'] == final
    yield from shortcut('Z')
    undo, restored = record('undo')
    assert live.validate(undo, name) == original and restored['visible'] == base['visible']
    assert restored['redo'] and restored['history']
    yield from shortcut('Y')
    redo, redone = record('redo')
    assert live.validate(redo, name, cut=True, copies=1) == final and redone['visible'] == commit['visible']
    assert len(redone['windows']) == 2 and not any(w['modal'] for w in redone['windows'])


def tick():
    try:
        win, = (w for w in C.window_manager.windows if target is None or w.as_pointer() == target)
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('KNIFE_SIBLING_OK', flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
elif __name__ == '__main__':
    import bpy
    import bmesh

    fixtures, helpers, CASE, clear, mode = sys.argv[-5:]
    sys.path[:0] = [fixtures, helpers]
    import axismeld_panel_isolate_window as panel
    # Load the exact requested live helper even when fixtures contain an older copy.
    import importlib.util
    spec = importlib.util.spec_from_file_location('knife_live', Path(helpers) / 'axismeld_knife_duplicate_handoff.py')
    live = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(live)
    assert Path(panel.__file__).resolve() == Path(fixtures) / 'axismeld_panel_isolate_window.py'
    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = live.CONTINUE_CUT = False
    live.CLEAR_AFTER = bool(int(clear))
    live.CUT_FACE = True
    target = None
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
