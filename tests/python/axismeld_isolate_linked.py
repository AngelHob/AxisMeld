# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare native linked picking in two views of the same BMesh, with and without isolation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
DOMAINS = ('POINT', 'EDGE', 'FACE')
CASES = [('key', 'FACE')] + [(kind, d) for kind in ('pick', 'seam', 'remove', 'prior')
                            for d in DOMAINS] + [('outside', 'FACE'), ('outside', 'EDGE')]


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def launch():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--blender', type=Path, required=True)
    p.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--baseline', action='store_true')
    args = p.parse_args()
    if sys.platform != 'win32' or not __debug__:
        p.error('Requires Windows with assertions')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment
    exe = args.blender.resolve(strict=True)
    root = args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    mode = 'baseline' if args.baseline else 'candidate'
    cmd = [str(exe), '--factory-startup', '--offline-mode', '--disable-autoexec', '--enable-event-simulate',
           '--window-geometry', '40', '40', '1680', '960', '--python-exit-code', '1',
           '--python', str(SCRIPT), '--', str(fixtures), mode, 'filtered']
    log = root / 'events.log'
    env = isolated_environment(root)
    env['AXISMELD_TEST_ISOLATE_COMPONENTS'] = '1'
    status = run_private(cmd, env, log, timeout=150)
    path = root / 'states.jsonl'
    rows = [json.loads(s) for s in path.read_text('utf8').splitlines()] if path.is_file() else []
    data = log.read_bytes()
    ok = (status['foreground'] == status['returncode'] == 0 and status['samples'] > 0
          and data.rstrip().endswith(b'Blender quit') and ('ISOLATE_LINKED_OK ' + mode).encode() in data
          and not any(x in data for x in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
          and [r['case'] for r in rows] == [a+'-'+b for a,b in CASES]
          and all(r['ok'] and r['mode'] == mode for r in rows))
    status.update(passed=ok, mode=mode, candidate_passed=ok and not args.baseline,
                  baseline_reproduced=ok and args.baseline, binary=sha(exe), script=sha(SCRIPT),
                  helpers={k:sha(fixtures / ('axismeld_'+k+'.py')) for k in ('panel_isolate_window','isolate_loop_events')},
                  failures=[r['case'] for r in rows if not r['ok']])
    (root / 'result.json').write_text(json.dumps(status, indent=2), encoding='utf8')
    sys.stdout.buffer.write(data[-2300:])
    raise SystemExit(0 if ok else 1)



def state():
    row = panel.state()
    row['stable'].pop('dirty')
    bm = bmesh.from_edit_mesh(C.edit_object.data)
    row['stable']['seams'] = [i for i, e in enumerate(bm.edges) if e.seam]
    return row


def prepare(kind, domain):
    C.tool_settings.mesh_select_mode = tuple(d == domain for d in DOMAINS)
    action = 'SELECT' if kind == 'remove' else 'DESELECT'
    assert bpy.ops.mesh.select_all('EXEC_DEFAULT', False, action=action) == {'FINISHED'}
    mesh = C.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    bm.verts.index_update()
    bm.faces.active = None
    bm.select_history.clear()
    edges = [tuple(sorted(v.index for v in e.verts)) for e in bm.edges]
    for edge, (a, b) in zip(bm.edges, edges):
        edge.seam = kind == 'seam' and a % 8 == b % 8 == 2
    if kind == 'prior':
        for i, face in enumerate(bm.faces):
            if i % 7 >= 4:
                face.select_set(True)
        bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
    gap = kind == 'outside'
    return {'POINT': 9, 'EDGE': 24 + edges.index((3, 4) if gap else (1, 9)),
            'FACE': 24 + len(edges) + (3 if gap else 1)}[domain]


def check(row, kind, domain, restricted):
    before, after = row['before'], row['after']
    if before['stable'] != after['stable']:
        return False
    if restricted and kind == 'outside':
        return row['status'] == ['CANCELLED'] and before == after
    if row['status'] != (['EVENT'] if kind == 'key' else ['FINISHED']):
        return False
    end = 2 if kind == 'seam' else (3 if restricted else 7)
    columns = set(range(end))
    if kind == 'prior':
        columns.update((4, 5, 6))
    faces = [i for i in range(14) if i % 7 in columns]
    polys = [grid.FACES[i] for i in faces]
    edges = {tuple(sorted(pair)) for f in polys for pair in zip(f, f[1:] + f[:1])}
    expected = dict(POINT=sorted({p for f in polys for p in f}), EDGE=sorted(edges), FACE=faces)
    actual = grid.geometry(after)
    if kind == 'remove':
        return set(actual[domain]) == set(grid.geometry(before)[domain]) - set(expected[domain])
    return actual == expected


def suite():
    yield from panel.settle(12)
    win, = C.window_manager.windows
    yield from panel.split(win)
    left, right = panel.views(win)

    def context(area):
        return C.temp_override(window=win, area=area, region=panel.region(area))

    with context(left):
        grid.setup()
    for area in (left,right):
        with context(area):
            panel.configure(area)
    yield from panel.settle(12)
    for area in (left, right):
        region = panel.region(area)
        span = panel.project(area, (3.5, 0))[0] - panel.project(area, (-3.5, 0))[0]
        area.spaces.active.region_3d.view_distance *= span / min(.81 * region.width, 1.6 * region.height)
    yield from panel.settle(12)
    with context(left):
        assert C.space_data.axismeld_restore_faces(grid.MASK)
        session = C.space_data.axismeld_isolate_session
    yield from panel.settle(14)
    km = C.window_manager.keyconfigs.user.keymaps['Mesh']
    assert any(k.active and k.type == 'L' and k.value == 'PRESS' and not (k.ctrl or k.alt or k.shift)
               and k.idname == 'mesh.select_linked_pick' for k in km.keymap_items)
    failed = []
    for kind, domain in CASES:
        results = {}
        for side, area in (('right', right), ('left', left)):
            with context(area):
                index = prepare(kind, domain)
            yield from panel.settle(4)
            with context(area):
                v = C.space_data
                assert tuple(v.axismeld_isolate_faces() or ()) == (grid.MASK if side == 'left' else ())
                assert bool(v.local_view) == (side == 'left') and session
                assert v.axismeld_isolate_session == (session if side == 'left' else 0)
                row = results[side] = dict(before=state(), index=index)
            if kind == 'key':
                region = panel.region(area)
                u, v = panel.project(area, (-2., -.5))
                assert 25 < u < region.width - 25 and 25 < v < region.height - 25
                x, y = row['pixel'] = region.x + u, region.y + v
                win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
                yield from panel.settle(5)
                for value in ('PRESS', 'RELEASE'):
                    win.event_simulate(type='L', value=value, x=x, y=y)
                yield from panel.settle(10)
                row['status'] = ['EVENT']
            else:
                with context(area):
                    row['status'] = sorted(bpy.ops.mesh.select_linked_pick(
                        'EXEC_DEFAULT', False, index=index, object_index=0, deselect=kind == 'remove',
                        delimit={'SEAM'} if kind == 'seam' else set()))
            with context(area):
                row['after'] = state()
                assert C.space_data.axismeld_isolate_session == (session if side == 'left' else 0)
            row['ok'] = check(row, kind, domain, side == 'left' and MODE != 'baseline')
        ok = all(r['ok'] for r in results.values()) and results['left']['before'] == results['right']['before']
        name = kind + '-' + domain
        with (ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
            print(json.dumps(dict(mode=MODE, case=name, mask=grid.MASK, results=results, ok=ok)), file=f)
        print(name, ok, flush=True)
        if not ok:
            failed.append(name)
    assert not failed, failed


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('ISOLATE_LINKED_OK',MODE,flush=True)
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
    assert MODE in ('baseline','candidate') and flag=='filtered'
    sys.path.insert(0,fixtures)
    import axismeld_panel_isolate_window as panel
    import axismeld_isolate_loop_events as grid
    assert not bpy.app.timers.is_registered(panel.tick) and not bpy.context.preferences.filepaths.use_scripts_auto_execute
    C, ROOT = bpy.context, panel.ROOT
    grid.C, grid.bpy, grid.bmesh = C, bpy, bmesh
    steps = suite()
    bpy.app.timers.register(tick,first_interval=1)
