# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare native mesh selections after nonuniform local changes."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cmd = [args.blender.resolve(strict=True), '--background', '--factory-startup', '--offline-mode',
           '--disable-autoexec', '--threads', '1', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    with log.open('xb') as stream:
        proc = subprocess.run(cmd, env=isolated_environment(root), cwd=root, stdout=stream,
                              stderr=subprocess.STDOUT, timeout=120)
    data = log.read_bytes()
    if proc.returncode or b'ISLAND_TRIM_OK' not in data or b'Traceback' in data:
        sys.stdout.buffer.write(data[-2000:])
        raise SystemExit(1)
    print((root / 'result.json').read_text(encoding='utf8'))


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import bmesh
from axismeld import component_sets as groups, set_management as sets
C = bpy.context
root = Path(os.environ['AXISMELD_TEST_ROOT'])
assert __debug__ and bpy.app.background and not bpy.app.online_access
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(root)
C.preferences.use_preferences_save = False


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def xyz(v):
    return tuple(round(k, 6) for k in v.co)


def coords(e):
    return sorted(xyz(v) for v in (e.verts if hasattr(e, 'verts') else [e]))


def seq(d):
    bm = mesh()
    return (bm.verts, bm.edges, bm.faces)[d]


def setup(case):
    bpy.ops.object.select_all(action='DESELECT')
    me = bpy.data.meshes.new('Plate')
    corners = [12*y + x for y in range(5) for x in range(11) if x != 6 or case == 'connected']
    me.from_pydata([(x, y, 0) for y in range(6) for x in range(12)], [],
                   [(k, k+1, k+13, k+12) for k in corners])
    ob = bpy.data.objects.new('Plate', me)
    C.collection.objects.link(ob)
    ob.select_set(True)
    C.view_layer.objects.active = ob
    bpy.ops.object.mode_set(mode='EDIT')
    tokens = {}
    # Rotate first owner to exercise both the original and shared point record.
    for x in ((2, 9) if case == 'double' else (9, 2)):
        for d in (0, 1, 2):
            C.tool_settings.mesh_select_mode = tuple(j == d for j in range(3))
            bpy.ops.mesh.select_all(action='DESELECT')
            target = sorted([(x, 2, 0), (x+1, 2, 0), (x, 3, 0), (x+1, 3, 0)][:2**d])
            el, = [e for e in seq(d) if coords(e) == target]
            el.select_set(True)
            mesh().select_flush_mode()
            tokens[x, d] = groups.edit(C, 'CREATE', name=f'{x}-{d}')
    rows = groups._read(C.object)
    assert [row[4]['version'] for row in rows] == [1, 2, 2, 2, 2, 2]
    return {(x, d): tokens[x, d] for x in (9, 2) for d in range(3)}


def flags():
    bm = mesh()
    return (tuple(C.tool_settings.mesh_select_mode), tuple((type(e).__name__, e.index) for e in bm.select_history),
            tuple(tuple(e.select for e in seq(d)) for d in range(3)), bm.faces.active.index if bm.faces.active else None)


def apply(case):
    bm = mesh()

    def cut(x, normal, clear):
        geom = [e for d in range(3) for e in seq(d) if max(c[0] for c in coords(e)) <= 6]
        bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(x, 2, 0), plane_no=normal,
                               dist=1e-7, clear_inner=clear)

    def vertex(x, y):
        return next(v for v in bm.verts if xyz(v) == (x, y, 0))

    cut(1.346, (1, -.07, 0), case != 'split')
    if case == 'double':
        cut(4.617, (-1, -.083, 0), True)
        assert sum(not v.co.x.is_integer() for v in bm.verts) == 12
    if case == 'reverse':
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if f.calc_center_median().x < 5])
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
        for d in range(3):
            seq(d).index_update()
            seq(d).sort(key=lambda e: e.index, reverse=True)
    if case == 'bridge':
        bm.edges.new((vertex(6, 2), vertex(7, 2)))
    if case == 'target':
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if f.calc_center_median().x > 10])
    if case == 'separate':
        edges = [e for e in bm.edges if all(v.co.x == 10 for v in e.verts)]
        bmesh.ops.split_edges(bm, edges=edges)
    if case == 'copy':
        bmesh.ops.duplicate(bm, geom=[vertex(9, 2)])
    if case == 'merge':
        bmesh.ops.pointmerge(bm, verts=[vertex(10, 0), vertex(11, 0)], merge_co=(10.5, 0, 0))
    layer, = bm.verts.layers.float_vector.values()
    if case == 'conflict':
        vertex(4, 0)[layer] = vertex(9, 2)[layer]
    if case == 'forged':
        next(v for v in bm.verts if not v.co.x.is_integer())[layer] = (.125, .25, 1.5)
    if case == 'swap':
        a, b = vertex(9, 2), vertex(4, 0)
        a[layer], b[layer] = tuple(b[layer]), tuple(a[layer])
    for d in range(3):
        seq(d).index_update()
        seq(d).ensure_lookup_table()
    bmesh.update_edit_mesh(C.edit_object.data)


def trial(case):
    tokens = setup(case)
    apply(case)
    answers = []
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = mesh()
    sentinel = next(v for v in bm.verts if xyz(v) == (8, 4, 0))
    sentinel.select_set(True)
    bm.select_history.add(sentinel)
    for (x, d), token in tokens.items():
        expected = sorted([(x, 2, 0), (x+1, 2, 0), (x, 3, 0), (x+1, 3, 0)][:2**d])
        accept = case == 'split' or (x == 9 and case in {'trim', 'reverse', 'double'})
        before = flags()
        try:
            groups.recall(C, token)
        except sets.SetError as exc:
            assert str(exc) == 'TOPOLOGY' and not accept and before == flags(), (case, x, d, exc)
            answers.append('rejected')
        else:
            actual = [coords(e) for e in seq(d) if e.select]
            assert accept and actual == [expected], (case, x, d, actual)
            answers.append('exact')
    print(case, answers, flush=True)
    bpy.ops.object.mode_set(mode='OBJECT')
    return answers


cases = ('split', 'trim', 'reverse', 'double', 'connected', 'bridge', 'target', 'separate',
         'copy', 'merge', 'conflict', 'forged', 'swap')
out = {case: trial(case) for case in cases}
(root / 'result.json').write_text(json.dumps(out, indent=2), encoding='utf8')
print('ISLAND_TRIM_OK')
