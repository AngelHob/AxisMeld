# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check upward selection closure across the gap after a valid shortest path."""
import argparse
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
# Extra initial selections, active source last. Edge pairs are undirected.
CASES = {
    'gap-edge': ((4, 2), 3),
    'gap-face': ((4, 12, 3), 11),
    'boundary-edges': (((3, 4), (4, 12), (11, 12), (2, 3)), (3, 11)),
    'keep-face': ((11, 12, 19, 20, 4, 2), 3),
}


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    from axismeld_isolate_path import sha

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    mode = 'baseline' if args.baseline else 'candidate'
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), mode, 'filtered']
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    log = root / 'events.log'
    binary = sha(exe)
    status = run_private(cmd, env, log, timeout=150)
    path = root / 'states.jsonl'
    rows = [json.loads(line) for line in path.read_text('utf8').splitlines()] if path.is_file() else []
    data = log.read_bytes()
    ok = (status['foreground'] == status['returncode'] == 0 and status['samples'] > 0
          and data.rstrip().endswith(b'Blender quit') and ('PATH_CLOSURE_OK ' + mode).encode() in data
          and not any(x in data for x in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
          and [r['case'] for r in rows] == list(CASES) and binary == sha(exe)
          and all(r['ok'] and r['mode'] == mode for r in rows))
    status.update(passed=ok, mode=mode, candidate_passed=ok and not args.baseline,
                  baseline_reproduced=ok and args.baseline, binary=binary, script=sha(SCRIPT),
                  helpers={k: sha(fixtures / ('axismeld_'+k+'.py')) for k in
                           ('isolate_path', 'panel_isolate_window', 'isolate_loop_events')},
                  failures=[r['case'] for r in rows if not r['ok']])
    (root / 'result.json').write_text(json.dumps(status, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data[-2300:])
    raise SystemExit(0 if ok else 1)


def expected(inputs, dst=None, scoped=False):
    # Independent grid oracle: only promote previously absent edges/faces inside the two strips.
    edges, faces = set(), set()
    phases = (inputs,) if dst is None else (inputs, (*inputs, dst))
    for step, items in enumerate(phases):
        if isinstance(items[0], int):
            points = set(items)
            for a in points:
                for b in (a+1, a+8):
                    if b not in points or (b == a+1 and a % 8 == 7):
                        continue
                    if not scoped or step == 0 or (a, b) not in {(3, 4), (11, 12), (19, 20)}:
                        edges.add((a, b))
        else:
            edges = set(items)
            points = {v for edge in edges for v in edge}
        for i in range(14):
            a = i + i//7
            if {(a, a+1), (a, a+8), (a+1, a+9), (a+8, a+9)} <= edges:
                if not scoped or step == 0 or i not in (3, 10):
                    faces.add(i)
    return dict(POINT=sorted(points), EDGE=sorted(edges), FACE=sorted(faces))


def prepare(inputs, dst):
    vertex = isinstance(dst, int)
    C.tool_settings.mesh_select_mode = (vertex, not vertex, False)
    assert bpy.ops.mesh.select_all('EXEC_DEFAULT', False, action='DESELECT') == {'FINISHED'}
    mesh = C.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    bm.select_history.clear()
    bm.faces.active = None
    bm.verts.index_update()
    table = dict(enumerate(bm.verts)) if vertex else {
        tuple(sorted(v.index for v in edge.verts)): edge for edge in bm.edges}
    bm.edges.index_update()
    for key in inputs:
        elem = table[key]
        elem.select_set(True)
        bm.select_history.add(elem)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    return ('POINT' if vertex else 'EDGE', table[inputs[-1]].index, table[dst].index,
            0 if vertex else len(bm.verts))


def suite():
    yield from panel.settle(12)
    win, = C.window_manager.windows
    yield from panel.split(win)
    left, right = panel.views(win)

    def context(area):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context(left):
        grid.setup()
    for area in (left, right):
        with context(area):
            panel.configure(area)
    yield from panel.settle(12)
    with context(left):
        assert C.space_data.axismeld_restore_faces(grid.MASK)
        session = C.space_data.axismeld_isolate_session
        assert session
    yield from panel.settle(12)

    def confirm():
        for area in (left, right):
            with context(area):
                v = C.space_data
                assert bool(v.local_view) == (area == left)
                assert tuple(v.axismeld_isolate_faces() or ()) == (grid.MASK if area == left else ())
                assert v.axismeld_isolate_session == (session if area == left else 0)

    failed = []
    for case, (inputs, dst) in CASES.items():
        full, bounded = expected(inputs, dst), expected(inputs, dst, scoped=True)
        assert full != bounded
        results = {}
        for side, area in (('right', right), ('left', left)):
            with context(right):
                domain, src, end, offset = prepare(inputs, dst)
            confirm()
            with context(area):
                before = ref.state()
                assert grid.geometry(before) == expected(inputs)
                assert before['history'][-1] == (domain, src)
                status = bpy.ops.mesh.shortest_path_pick('EXEC_DEFAULT', False, index=offset+end,
                                                         edge_mode='SELECT', use_face_step=False,
                                                         use_fill=False, use_topology_distance=False,
                                                         skip=0, nth=1, offset=0)
                after = ref.state()
                actual = grid.geometry(after)
                want = bounded if side == 'left' and MODE != 'baseline' else full
                ok = (status == {'FINISHED'} and actual == want and before['stable'] == after['stable']
                      and after['history'] == before['history'][:-1]+[(domain, end)]
                      and before['active'] == after['active'] and before['seams'] == after['seams']
                      and before['float_layers'] == after['float_layers'])
                results[side] = dict(before=before, after=after, actual=actual, expected=want,
                                     status=sorted(status), ok=ok)
            confirm()
        ok = (all(row['ok'] for row in results.values())
              and results['left']['before'] == results['right']['before'])
        with (ROOT/'states.jsonl').open('a', encoding='utf8') as stream:
            print(json.dumps(dict(case=case, mode=MODE, inputs=inputs, dst=dst, mask=grid.MASK,
                                  session=session, results=results, bounded=bounded, ok=ok)), file=stream)
        print(case, ok, flush=True)
        if not ok:
            failed.append(case)
        yield from panel.settle(2)
    assert not failed, failed


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('PATH_CLOSURE_OK', MODE, flush=True)
        bpy.ops.wm.quit_blender('EXEC_DEFAULT')
    except BaseException:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
    import bmesh
    import bpy
    fixtures, MODE, flag = sys.argv[-3:]
    assert MODE in ('baseline', 'candidate') and flag == 'filtered'
    sys.path.insert(0, fixtures)
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_loop_events as grid
    import axismeld_isolate_path as ref
    C, ROOT = bpy.context, panel.ROOT
    assert not bpy.app.timers.is_registered(panel.tick) and not C.preferences.filepaths.use_scripts_auto_execute
    grid.C, grid.bpy, grid.bmesh = C, bpy, bmesh
    ref.C, ref.bmesh, ref.panel = C, bmesh, panel
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1)
