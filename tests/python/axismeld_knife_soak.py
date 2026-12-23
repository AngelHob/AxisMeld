# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise repeated Knife / Ctrl+D / Q or Escape branches in one private GUI session."""
import argparse
import json
import os
from pathlib import Path
from statistics import median
import sys
import time
import traceback


SCRIPT = Path(__file__).resolve()
ANCHOR = 'Knife soak anchor'


def plan(index):
    return (1 + int(index % 3 == 0), 'Q' if index % 2 else 'ESC', index % 6 in (1, 3, 0))


def stages(index):
    copies, finish, replay = plan(index)
    return ['preview', 'duplicate'] + (['duplicate-2'] if copies == 2 else []) + [
        'finish-Q' if finish == 'Q' else 'escape', 'undo'] + (['redo', 'rewind'] if replay else [])


def trend(rows):
    result = {}
    size = max(1, len(rows) // 5)
    for key in ('elapsedMs', 'privateMiB', 'rssMiB', 'handles', 'gdi', 'user'):
        values = [r[key] for r in rows]
        early = median(values[size:2*size] or values)
        late = median(values[-size:])
        result[key] = dict(first=values[0], last=values[-1], peak=max(values),
                           earlyMedian=early, lateMedian=late, delta=round(late-early, 3))
    return result


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--rounds', type=int, default=6)
    args = parser.parse_args()
    if args.rounds < 1 or sys.platform != 'win32' or not __debug__:
        parser.error('Positive rounds, Windows and assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    tools = fixtures.parents[1] / 'tools/axismeld'
    sys.path[:0] = [str(fixtures), str(tools)]
    from check_isolation import exclusive
    from axismeld_monitor_runner import run_private, isolated_environment
    from axismeld_knife_workspace import hashes

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    files = [exe, SCRIPT, tools / 'check_isolation.py'] + [
        fixtures / ('axismeld_' + module + '.py') for module in
        ('knife_workspace', 'knife_duplicate_handoff', 'panel_isolate_window',
         'monitor_runner', 'test_environment', 'tool_endurance')]
    result = dict(passed=False, rounds=args.rounds, hashes=hashes(files))
    cmd = [str(exe), '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), str(args.rounds), 'filtered']
    with exclusive():
        root.mkdir(parents=True, exist_ok=False)
        log = root / 'events.log'
        try:
            status = result['process'] = run_private(cmd, isolated_environment(root), log,
                                                    timeout=90 + 12 * args.rounds)
            data = log.read_bytes()
            sys.stdout.buffer.write(data[-1800:])
            assert status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
            assert data.rstrip().endswith(b'Blender quit') and b'KNIFE_SOAK_OK' in data
            assert not any(e in data for e in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
            expected = ['anchor'] + [stage for i in range(1, args.rounds+1) for stage in stages(i)]
            for kind in ('history', 'states'):
                with (root / (kind + '.jsonl')).open(encoding='utf8') as lines:
                    assert [json.loads(line)['stage'] for line in lines] == expected
            assert hashes(files) == result['hashes']
            rows = samples(root)
            assert len(rows) == args.rounds and len({r['pid'] for r in rows}) == 1
            for i, row in enumerate(rows, 1):
                assert row['round'] == i and (row['copies'], row['finish'], row['replay']) == plan(i)
                assert row['stages'] == stages(i) and min(row['elapsedMs'], row['rssMiB'], row['privateMiB']) > 0
                assert row['objects'] == rows[0]['objects'] and row['meshes'] == rows[0]['meshes']
            result['passed'] = True
        except Exception:
            result['failure'] = traceback.format_exc()
            raise
        finally:
            rows = samples(root)
            result['complete'] = len(rows)
            if rows:
                result['trend'] = trend(rows)
            (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')


def samples(root):
    path = root / 'rounds.jsonl'
    if not path.exists():
        return []
    with path.open(encoding='utf8') as lines:
        return [json.loads(line) for line in lines if line.endswith('\n')]


def inventory():
    return ({o.session_uid for o in bpy.data.objects}, {m.session_uid for m in bpy.data.meshes})


def suite():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_scene_fixture import ensure_factory_objects
    ensure_factory_objects()
    yield from panel.settle(10)
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    C.workspace['axismeld_maya_layout'] = 1
    yield from panel.settle(12)
    assert C.window_manager.keyconfigs.active.name == 'AxisMeld_Maya_2026'
    win, = C.window_manager.windows
    name = live.prepare(C.area, cut_face=True)
    yield from panel.settle(12)
    assert bpy.ops.ed.undo_push(message=ANCHOR) == {'FINISHED'}
    initial, anchor = ws.record('anchor')
    start = live.validate(initial, name)
    assert anchor['visible'][-1] == ANCHOR and not anchor['redo']
    objects, meshes = inventory()
    point = [0, 0]

    def event(key, value='PRESS', **kw):
        win.event_simulate(type=key, value=value, x=point[0], y=point[1], **kw)

    def move(xy):
        region = C.region
        x, y = panel.project(C.area, xy)
        assert 20 < x < region.width - 20 and 20 < y < region.height - 20
        point[:] = x + region.x, y + region.y
        event('MOUSEMOVE', 'NOTHING')
        yield from panel.settle(4)

    def tap(key, ctrl=True, shift=False):
        print('INPUT', index, key, ctrl, shift, point, flush=True)
        if ctrl:
            event('LEFT_CTRL', ctrl=True)
        if shift:
            event('LEFT_SHIFT', ctrl=ctrl, shift=True)
        event(key, ctrl=ctrl, shift=shift, **(dict(unicode='q') if key == 'Q' else {}))
        event(key, 'RELEASE', ctrl=ctrl, shift=shift)
        if shift:
            event('LEFT_SHIFT', 'RELEASE', ctrl=ctrl)
        if ctrl:
            event('LEFT_CTRL', 'RELEASE')
        yield from panel.settle(10)

    def check(label, count=0, cut=False, pending=False):
        observed.append(label)
        row, h = ws.record(label)
        assert len(C.window_manager.windows) == 1 and C.window == win and not bpy.data.filepath
        assert row['ids'][name] == initial['ids'][name]
        others = [pair for key, pair in row['ids'].items() if key != name]
        assert inventory() == (objects | {x for x, _ in others}, meshes | {y for _, y in others})
        assert len(bpy.data.objects) == len(objects)+count and len(bpy.data.meshes) == len(meshes)+count
        actual = live.validate(row, name, cut=cut, copies=count, live=pending)
        assert row['modal'] == ([live.KNIFE] if pending else [])
        assert h['steps'][:anchor['active']+1] == anchor['steps']
        if pending:
            assert not any(h[k] for k in ('undo', 'redo', 'history'))
            assert h['active'] == anchor['active'] and h['visible'] == anchor['visible']
        else:
            assert h['undo'] and h['history']
            if not count:
                assert h['active'] == anchor['active'] and h['visible'] == anchor['visible']
                assert h['redo'] and row['ids'] == initial['ids'] and actual == start
            else:
                assert h['visible'][:-1] == anchor['visible'] and not h['redo']
                assert h['active'] == len(h['steps'])-1
        return row, h

    abandoned = set()
    for index in range(1, ROUNDS+1):
        begin = time.perf_counter()
        count, finish, replay = plan(index)
        observed = []
        print('BEGIN', index, count, finish, replay, flush=True)
        assert not win.modal_operators and inventory() == (objects, meshes)
        yield from move(live.HITS[0])
        active = C.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname
        if active != 'builtin.knife':
            assert active == 'builtin.select_box'
            yield from tap('X', shift=True)
        assert C.workspace.tools.from_space_view3d_mode('EDIT_MESH').idname == 'builtin.knife'
        for xy in live.HITS:
            yield from move(xy)
            event('LEFTMOUSE')
            yield from panel.settle(2)
            event('LEFTMOUSE', 'RELEASE')
            yield from panel.settle(4)
            assert [op.bl_idname for op in win.modal_operators] == [live.KNIFE]
        yield from move((0, -2))
        row, _ = check('preview', pending=True)
        assert row['meshes'] == start
        for n in range(1, count+1):
            yield from tap('D')
            old = row
            row, _ = check('duplicate' if n == 1 else 'duplicate-2', n, pending=True)
            for key, value in old['meshes'].items():
                assert row['meshes'][key] == value and row['ids'][key] == old['ids'][key]
        new_ids = {uid for k, pair in row['ids'].items() if k != name for uid in pair}
        assert len(new_ids) == 2*count and new_ids.isdisjoint(abandoned)
        abandoned = new_ids
        yield from tap(finish, ctrl=False)
        cut = finish == 'Q'
        final, committed = check('finish-Q' if cut else 'escape', count, cut)
        assert final['ids'] == row['ids']
        assert all(v == row['meshes'][k] for k, v in final['meshes'].items() if not cut or k != name)
        yield from tap('Z')
        _, undo = check('undo')
        assert undo['steps'] == committed['steps']
        if replay:
            yield from tap('Y')
            redo, replayed = check('redo', count, cut)
            assert redo['ids'] == final['ids'] and redo['meshes'] == final['meshes']
            assert replayed['steps'] == committed['steps'] and replayed['active'] == committed['active']
            yield from tap('Z')
            _, restored = check('rewind')
            assert restored['steps'] == committed['steps']
        assert observed == stages(index)
        row = dict(round=index, pid=os.getpid(), copies=count, finish=finish, replay=replay, stages=observed,
                   previousTool=active, copyIDs=sorted(new_ids), objects=len(bpy.data.objects),
                   meshes=len(bpy.data.meshes), elapsedMs=round((time.perf_counter()-begin)*1000, 2),
                   **endurance.resources())
        with (panel.ROOT / 'rounds.jsonl').open('a', encoding='utf8') as out:
            print(json.dumps(row), file=out)
        print('ROUND', row, flush=True)
    print('KNIFE_SOAK_OK', ROUNDS, flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    import gpu
    print('ENDURANCE_GRAPHICS', os.getpid(), gpu.platform.backend_type_get(), time.time_ns(), flush=True)
    directory, rounds, mode = sys.argv[-3:]
    ROUNDS = int(rounds)
    sys.path.insert(0, directory)
    import axismeld_panel_isolate_window as panel
    import axismeld_knife_duplicate_handoff as live
    import axismeld_knife_workspace as ws
    import axismeld_tool_endurance as endurance

    assert mode == 'filtered' and ROUNDS > 0 and not bpy.app.timers.is_registered(panel.tick)
    C = bpy.context
    assert not C.preferences.filepaths.use_scripts_auto_execute
    C.preferences.edit.use_global_undo = True
    live.C, live.ROOT, live.bpy, live.bmesh, live.panel = C, panel.ROOT, bpy, bmesh, panel
    live.CONTROL = live.CONTINUE_CUT = live.ESCAPE = False
    live.CUT_FACE = live.CLEAR_AFTER = True
    ws.C, ws.panel, ws.live, ws.bpy = C, panel, live, bpy
    live.steps = suite()
    bpy.app.timers.register(live.tick, first_interval=1.0)
