# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify unsaved state after live duplicates across an explicit Save As."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback


SCRIPT = Path(__file__).resolve()
ANCHOR = 'Before saved Knife session'
STAGES = ['seed', 'preview', 'duplicate', 'first', 'duplicate-2', 'escape']
DIRTY = [False, False, True, False, True, True]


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
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Requires Windows and assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    files = [exe, SCRIPT, fixtures / 'axismeld_knife_duplicate_handoff.py',
             fixtures / 'axismeld_panel_isolate_window.py']
    result = dict(passed=False, hashes=hashes(files))
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), 'filtered']
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=120))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2200:])
        trace = root / 'history.jsonl'
        rows = [json.loads(s) for s in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['visible'] = {r['stage']: r['visible'] for r in rows}
        result['stages'] = [r['stage'] for r in rows]
        result['dirty'] = [r['dirty'] for r in rows]
        receipt = root / 'inventory.json'
        if receipt.exists():
            result['inventory'] = json.loads(receipt.read_text('utf8'))
        result['passed'] = (result['dirty'] == DIRTY and receipt.is_file() and
                            set(result['inventory']) == {'seed.blend', 'first.blend'} and
                            all(v['sha256'] == hashes([root / k])[k] for k, v in result['inventory'].items()) and
                            result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and result['stages'] == STAGES and result['hashes'] == hashes(files)
                            and b'KNIFE_SAVE_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit'))
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def record(stage):
    row = live.record(stage)
    stack = C.window_manager.undo_stack
    visible = [s.name for i, s in enumerate(stack.steps) if not s.is_substep and i <= stack.active_index]
    event = dict(stage=stage, visible=visible, path=Path(bpy.data.filepath).name,
                 saved=bpy.data.is_saved, dirty=bpy.data.is_dirty, active=stack.active_index)
    with (panel.ROOT / 'history.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(event), file=out)
    print('SAVE_STATE', event, flush=True)
    return row, visible


def save(label):
    path = panel.ROOT / (label + '.blend')
    assert not path.exists()
    assert bpy.ops.wm.save_as_mainfile('EXEC_DEFAULT', False, filepath=str(path), copy=False,
                                       check_existing=False) == {'FINISHED'}
    yield from panel.settle(12)
    assert bpy.data.is_saved and Path(bpy.data.filepath).resolve() == path and path.stat().st_size
    return path, dict(sha256=live.digest(path), objects=sorted(bpy.data.objects.keys()),
                      meshes=sorted(bpy.data.meshes.keys()))


def inventory(files):
    result = {}
    for path, saved in files:
        assert live.digest(path) == saved['sha256']
        # Read a byte-identical sibling if the file is the currently open project.
        view = path
        if path == Path(bpy.data.filepath).resolve():
            view = path.with_name('inventory-copy.blend')
            with view.open('xb') as out:
                out.write(path.read_bytes())
            assert live.digest(view) == saved['sha256']
        with bpy.data.libraries.load(str(view), link=False) as (source, _):
            assert sorted(source.objects) == saved['objects']
            assert sorted(source.meshes) == saved['meshes']
        result[path.name] = saved
    (panel.ROOT / 'inventory.json').write_text(json.dumps(result, indent=2), encoding='utf8')


def suite():
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    win, area = C.window, C.area
    name = live.prepare(area, cut_face=True)
    yield from panel.settle(12)
    point = [0, 0]

    def event(key, value='PRESS', **kw):
        win.event_simulate(type=key, value=value, x=point[0], y=point[1], **kw)

    def move(xy):
        region = panel.region(area)
        x, y = panel.project(area, xy)
        assert 20 < x < region.width - 20 and 20 < y < region.height - 20
        point[:] = x + region.x, y + region.y
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)

    def tap(key, ctrl=True, shift=False):
        print('INPUT', key, ctrl, shift, point, flush=True)
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        event(key, ctrl=ctrl, shift=shift, **({} if ctrl else dict(unicode=key.lower())))
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(10)

    assert bpy.ops.ed.undo_push(message=ANCHOR) == {'FINISHED'}
    yield from move(live.HITS[0])
    yield from tap('X', shift=True)
    assert C.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.knife'
    seed = yield from save('seed')
    row, visible = record('seed')
    original = live.validate(row, name)
    assert visible[-1] == ANCHOR
    for xy in live.HITS:
        yield from move(xy)
        event('LEFTMOUSE')
        yield from panel.settle(2)
        event('LEFTMOUSE', 'RELEASE')
        yield from panel.settle(4)
        assert [op.bl_idname for op in win.modal_operators] == [live.KNIFE]
    yield from move((0, -2))
    row, base = record('preview')
    assert visible == base and live.validate(row, name, live=True) == original
    yield from tap('D')
    row, current = record('duplicate')
    first = live.validate(row, name, copies=1, live=True)
    assert first[name] == original[name] and current == base
    assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / 'duplicate.png')) == {'FINISHED'}
    stored = yield from save('first')
    row, current = record('first')
    assert current == base and live.validate(row, name, copies=1, live=True) == first
    yield from tap('D')
    row, current = record('duplicate-2')
    second = live.validate(row, name, copies=2, live=True)
    assert current == base and all(second[k] == value for k, value in first.items())
    assert bpy.ops.screen.screenshot(filepath=str(panel.ROOT / 'duplicate-2.png')) == {'FINISHED'}
    event('ESC')
    event('ESC', 'RELEASE')
    yield from panel.settle(10)
    row, _ = record('escape')
    assert live.validate(row, name, copies=2) == second
    inventory([seed, stored])


def tick():
    try:
        win, = C.window_manager.windows
        area = max(panel.views(win), key=lambda a: a.width * a.height)
        with C.temp_override(window=win, area=area, region=panel.region(area)):
            next(steps)
        return .035
    except StopIteration:
        print('KNIFE_SAVE_OK', flush=True)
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

    fixtures, mode = sys.argv[-2:]
    sys.path.insert(0, fixtures)
    import axismeld_panel_isolate_window as panel
    import axismeld_knife_duplicate_handoff as live
    assert Path(live.__file__).resolve() == Path(fixtures) / 'axismeld_knife_duplicate_handoff.py'
    assert Path(panel.__file__).resolve() == Path(fixtures) / 'axismeld_panel_isolate_window.py'
    assert mode == 'filtered' and not bpy.app.timers.is_registered(panel.tick)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = live.CONTINUE_CUT = live.CLEAR_AFTER = False
    live.CUT_FACE = True
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.0)
