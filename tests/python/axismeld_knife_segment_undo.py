# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify that Knife consumes Ctrl+Z per segment before global undo resumes."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
ANCHOR = 'Before local segment undo'
STAGES = ['anchor', 'preview', 'duplicate', 'local-1', 'local-2', 'replace', 'finish-Q', 'undo', 'redo']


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
    result = dict(passed=False, hashes=hashes(files))
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), str(helpers), 'filtered']
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=120))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2200:])
        trace = root / 'history.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['visible'] = {r['stage']: visible(r) for r in rows}
        result['stages'] = [r['stage'] for r in rows]
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and result['stages'] == STAGES and result['hashes'] == hashes(files)
                            and b'KNIFE_SEGMENT_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def bindings():
    km = C.window_manager.keyconfigs.user.keymaps['Knife Tool Modal Map']
    items = [dict(key=i.type, value=i.value, action=i.propvalue, any=i.any,
                  ctrl=i.ctrl, alt=i.alt, shift=i.shift, oskey=i.oskey, hyper=getattr(i, 'hyper', False),
                  modifier=i.key_modifier) for i in km.keymap_items
             if i.active and (i.propvalue == 'UNDO' or i.type == 'Z')]
    (panel.ROOT / 'bindings.json').write_text(json.dumps(items, indent=2), encoding='utf8')
    matched = [i for i in items if i['key'] == 'Z' and i['value'] in {'PRESS', 'ANY'}
               and i['modifier'] == 'NONE' and (i['any'] or (i['ctrl'] and not (
                   i['alt'] or i['shift'] or i['oskey'] or i['hyper'])))]
    assert len(matched) == 1 and matched[0]['action'] == 'UNDO' and not matched[0]['any'], items


def history(stage):
    stack = C.window_manager.undo_stack
    steps = [(s.name, s.type, s.is_substep) for s in stack.steps]
    state = dict(stage=stage, active=stack.active_index, steps=steps, undo=bpy.ops.ed.undo.poll(),
                 redo=bpy.ops.ed.redo.poll(), history=bpy.ops.ed.undo_history.poll())
    with (panel.ROOT / 'history.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(state), file=out)
    return state


def visible(state):
    return [name for name, _, hidden in state['steps'][:state['active'] + 1] if not hidden]


def suite():
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    name = live.prepare(C.area, cut_face=True)
    yield from panel.settle(10)
    bindings()
    assert bpy.ops.ed.undo_push(message=ANCHOR) == {'FINISHED'}
    initial = live.record('anchor')
    original = live.validate(initial, name)
    base = history('anchor')
    assert visible(base)[-1] == ANCHOR and base['undo'] and base['history']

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

    def click(xy):
        yield from move(xy)
        send('LEFTMOUSE')
        yield from panel.settle(2)
        send('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(4)
        assert [op.bl_idname for op in C.window.modal_operators] == [live.KNIFE]

    def local(stage, copies=1):
        row = live.record(stage)
        state = history(stage)
        assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / (stage + '.png'))) == {'FINISHED'}
        assert not (state['undo'] or state['redo'] or state['history']), 'Global restoration still enabled'
        assert state['steps'] == base['steps'] and state['active'] == base['active']
        live.validate(row, name, copies=copies, live=True)
        assert row['meshes'][name] == original[name] and row['ids'][name] == initial['ids'][name]
        return row

    x = y = 0
    a, b, e = live.HITS
    yield from move(a)
    yield from shortcut('X', shift=True)
    for xy in (a, b, (.85, -.85), (2, -1.1)):
        yield from click(xy)
    yield from move((0, -2))
    local('preview', 0)
    yield from shortcut('D')
    duplicate = local('duplicate')
    for i in (1, 2):
        yield from shortcut('Z')
        now = local('local-' + str(i))
        assert now['ids'] == duplicate['ids'] and now['meshes'] == duplicate['meshes']
    yield from click(e)
    yield from move((0, -2))
    replacement = local('replace')
    assert replacement['meshes'] == duplicate['meshes'] and replacement['ids'] == duplicate['ids']
    send('Q', unicode='q')
    send('Q', 'RELEASE')
    yield from panel.settle(12)
    finished = live.record('finish-Q')
    committed = history('finish-Q')
    assert committed['undo'] and committed['history'] and visible(committed)[:-1] == visible(base)
    assert finished['ids'] == duplicate['ids']
    result = live.validate(finished, name, cut=True, copies=1)
    assert all(result[k] == duplicate['meshes'][k] for k in result if k != name)
    yield from shortcut('Z')
    restored = live.record('undo')
    back = history('undo')
    assert live.validate(restored, name) == original and visible(back) == visible(base) and back['redo']
    yield from shortcut('Y')
    assert live.validate(live.record('redo'), name, cut=True, copies=1) == result
    assert visible(history('redo')) == visible(committed)


def tick():
    try:
        win, = C.window_manager.windows
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('KNIFE_SEGMENT_OK', flush=True)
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

    fixtures, helpers, mode = sys.argv[-3:]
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
    live.CLEAR_AFTER = True
    live.CUT_FACE = True
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
