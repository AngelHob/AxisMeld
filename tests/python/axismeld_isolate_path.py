# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare native path selection in two views of the same BMesh, with and without isolation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
DOMAINS = ('POINT', 'EDGE', 'FACE')
# kind, domain, operator properties. Domain ordinals use the 7x2 grid in loop_events.
CASES = [
    ('gap', 'FACE', {}), ('gap', 'POINT', {}), ('gap', 'EDGE', {}),
    ('existing', 'FACE', {}), ('outside-source', 'FACE', {}), ('outside-dst', 'FACE', {}),
    ('step', 'EDGE', dict(use_face_step=True)), ('step', 'POINT', dict(use_face_step=True)),
    ('seam', 'EDGE', dict(edge_mode='SEAM')), ('crease', 'EDGE', dict(edge_mode='CREASE')),
    ('interval', 'FACE', dict(skip=1, nth=1, offset=1, use_topology_distance=True)),
    *(('fill', d, dict(use_fill=True)) for d in DOMAINS),
    *(('inside', d, dict(use_topology_distance=True)) for d in DOMAINS),
    ('inside-step', 'EDGE', dict(use_face_step=True)),
    ('inside-fill', 'FACE', dict(use_fill=True)),
    ('inside-interval', 'FACE', dict(skip=1, nth=1, offset=1)),
    ('detour', 'FACE', dict(use_topology_distance=True)),
    ('detour', 'POINT', dict(use_topology_distance=True)),
]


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
          and data.rstrip().endswith(b'Blender quit') and ('ISOLATE_PATH_OK ' + mode).encode() in data
          and not any(x in data for x in (b'Traceback', b'BLI_assert failed', b'Not freed memory blocks'))
          and [r['case'] for r in rows] == [a+'-'+b for a,b,_ in CASES if not (a=='crease' and args.baseline)]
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
    row['seams'] = [i for i,e in enumerate(bm.edges) if e.seam]
    row['float_layers'] = list(bm.edges.layers.float.keys())
    return row


def run(kind, domain, options):
    C.tool_settings.mesh_select_mode = tuple(d == domain for d in DOMAINS)
    assert bpy.ops.mesh.select_all('EXEC_DEFAULT', False, action='DESELECT') == {'FINISHED'}
    mesh = C.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    bm.select_history.clear()
    bm.faces.active = None
    for e in bm.edges:
        e.seam = False
    inside = kind.startswith('inside')
    if domain == 'FACE':
        src, dst = (0, 2) if inside else (2, 4)
        if kind == 'outside-source':
            src = 3
        if kind == 'outside-dst':
            dst = 3
        seq, offset = bm.faces, len(bm.verts)+len(bm.edges)
    elif domain == 'POINT':
        src, dst = (8, 11) if inside else (10, 13)
        if kind == 'detour':
            src, dst = 2, 5
        seq, offset = bm.verts, 0
    else:
        bm.verts.index_update()
        edges = [tuple(sorted(v.index for v in e.verts)) for e in bm.edges]
        pair = ((0, 8), (3, 11)) if inside else ((10, 11), (12, 13))
        if kind == 'step':
            pair = ((2,10), (5,13))
        src, dst = map(edges.index, pair)
        seq, offset = bm.edges, len(bm.verts)
    seq.ensure_lookup_table()
    for i in ([src,dst] if kind == 'existing' else [src]):
        seq[i].select_set(True)
        bm.select_history.add(seq[i])
        if domain == 'FACE':
            bm.faces.active = seq[i]
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh,loop_triangles=False,destructive=False)
    before = state()
    props = dict(edge_mode='SELECT',use_face_step=False,use_fill=False,use_topology_distance=False,
                 skip=0,nth=1,offset=0) | options
    if kind == 'existing':
        status = bpy.ops.mesh.shortest_path_select('EXEC_DEFAULT', False, **props)
    else:
        status = bpy.ops.mesh.shortest_path_pick('EXEC_DEFAULT', False, index=offset+dst, **props)
    return dict(src=src, dst=dst, status=sorted(status), before=before, after=state())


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
    failed = []
    current = ()
    for kind, domain, options in CASES:
        if kind == 'crease' and MODE == 'baseline':
            continue
        mask = tuple(i for i in range(14) if i != 3) if kind == 'detour' else grid.MASK
        if mask != current:
            with context(left):
                assert C.space_data.axismeld_restore_faces(mask)
                session = C.space_data.axismeld_isolate_session
            yield from panel.settle(12)
            current = mask
        results = {}
        for side,area in (('right',right),('left',left)):
            with context(area):
                v = C.space_data
                assert tuple(v.axismeld_isolate_faces() or ()) == (mask if side == 'left' else ())
                assert bool(v.local_view) == (side == 'left') and session
                assert v.axismeld_isolate_session == (session if side == 'left' else 0)
                # Avoid creating a native crease layer in the ordinary control.
                if kind == 'crease' and (side == 'right' or MODE == 'baseline'):
                    continue
                results[side] = run(kind,domain,options)
        a = results['left']
        b = results.get('right')
        ok = all(t['before']['stable'] == t['after']['stable'] for t in results.values())
        if b:
            ok &= b['status']==['FINISHED'] and b['before']==a['before']
            if kind=='gap' and domain=='FACE':
                ok &= b['after']['selection']['FACE']==[2,3,4]
            if kind=='seam':
                ok &= len(b['after']['seams']) >= 3
        if MODE=='baseline' or kind.startswith('inside'):
            ok &= a==b and (not kind.startswith('inside') or a['after']!=a['before'])
        elif kind=='detour':
            ids = a['after']['selection'][domain]
            ok &= a['status']==['FINISHED'] and a['after']!=b['after']
            if domain=='FACE':
                ok &= ids==[2,4,9,10,11]
            else:
                ok &= 2 in ids and 5 in ids and 11 in ids and 12 in ids and len(ids)==6
        else:
            ok &= a['status']==['CANCELLED'] and a['before']==a['after']
        name = kind+'-'+domain
        with (ROOT/'states.jsonl').open('a',encoding='utf8') as f:
            print(json.dumps(dict(mode=MODE, case=name, mask=mask, options=options,
                                  results=results, ok=ok)),file=f)
        print(name,ok,flush=True)
        if not ok:
            failed.append(name)
        yield from panel.settle(2)
    assert not failed, failed


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        print('ISOLATE_PATH_OK',MODE,flush=True)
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
