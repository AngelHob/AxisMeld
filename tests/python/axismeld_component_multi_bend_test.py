# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with AxisMeld --background --factory-startup --offline-mode --disable-autoexec
--python-exit-code 1 --python axismeld_component_multi_bend_test.py.

Append -- --mixed-only for just the mixed straight/bent cases.
Construct the cuts with native edge interpolation and face splitting. Only the
negative cases edit evidence. No scene object, view or external file is needed.
"""
from copy import deepcopy
import sys

import bmesh
import bpy
from mathutils import Matrix

from axismeld import component_evidence as evidence, component_extrusion as extrusion
from axismeld import component_sets as sets, component_tracking as tracking, set_management


if not __debug__ or not bpy.app.background or bpy.app.online_access or bpy.data.filepath:
    raise RuntimeError('Use a fresh offline background process with assertions')

POINT, MIX = '03' * 16, '04' * 16
A, B, C, D = (-4, -4, 0), (4, -4, 0), (4, 4, 0), (-4, 4, 0)
E, F = (0, -4, 0), (0, 4, 0)
P, Q, R, S = (-4, -2, 0), (4, -2, 0), (-4, 1, 0), (4, 1, 0)
M, I, J = (0, 0, 0), (-2, -.25, 0), (2, -.25, 0)


def elements(bm):
    return {'POINT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}


def key(elem):
    return tuple(sorted(tuple(v.co) for v in elem.verts)) if hasattr(elem, 'verts') else (tuple(elem.co),)


def snapshot(bm):
    rows = []
    for seq in elements(bm).values():
        layers = [(name, store[name]) for store in (seq.layers.int, seq.layers.float_vector)
                  for name in sorted(store.keys())]
        rows.append([(tuple(tuple(v.co) for v in e.verts) if hasattr(e, 'verts') else key(e),
                      e.hide, e.select, [(name, e[l] if isinstance(e[l], int) else tuple(e[l])) for name, l in layers])
                     for e in seq])
    active = key(bm.faces.active) if bm.faces.active else None
    return rows, set(bm.select_mode), [key(e) for e in bm.select_history], active


def verify(bm, token, record, case, expected=None):
    before, original = snapshot(bm), deepcopy(record)
    try:
        answer = sets._resolve(bm, token, record)
    except set_management.SetError as exc:
        assert expected is None and str(exc) == 'TOPOLOGY', (case, exc)
    else:
        actual = {}
        for domain, indices in answer.items():
            seq = elements(bm)[domain]
            seq.ensure_lookup_table()
            actual[domain] = sorted(key(seq[i]) for i in indices)
        assert expected is not None, (case, 'unsafe acceptance', actual)
        assert actual == {d: sorted(tuple(sorted(k)) for k in rows) for d, rows in expected.items()}, (case, actual)
    assert snapshot(bm) == before and original == record, (case, 'mutated')
    print(case, 'exact' if expected else 'rejected', flush=True)


def vertex(bm, co):
    v, = [v for v in bm.verts if tuple(v.co) == co]
    return v


def edge(bm, a, b):
    return bm.edges.get((vertex(bm, a), vertex(bm, b)))


def split(bm, a, b, t):
    return bmesh.utils.edge_split(edge(bm, a, b), vertex(bm, a), t)[1]


def cut(bm, corner, left, mid, right):
    face, = vertex(bm, corner).link_faces
    assert left in face.verts and right in face.verts
    inner = bm.verts.new(mid)
    bmesh.utils.face_split_edgenet(face, [bm.edges.new((left, inner)), bm.edges.new((inner, right))])
    bm.normal_update()
    assert len(inner.link_edges) == len(inner.link_faces) == 2
    assert all(f.normal.z > .999 for f in inner.link_faces)
    assert tuple(inner[points(bm)]) == (0, 0, 0)


def points(bm):
    return bm.verts.layers.float_vector[tracking.layer_names(POINT, 'POINT')[0]]


def build(bm, polygons, start):
    vertices = {co: bm.verts.new(co) for co in dict.fromkeys(co for face in polygons for co in face)}
    for poly in polygons:
        bm.faces.new([vertices[co] for co in poly])
    # Trigger a real witness layer on the open panels via a disjoint closed shell.
    bmesh.ops.create_cube(bm, size=2, matrix=Matrix.Translation((12, 0, 0)))
    bm.normal_update()
    bm.verts.index_update()
    index = vertex(bm, start).index
    record = evidence.capture(bm, POINT, {'POINT': [index]})
    assert record['version'] == 1 and record['witness'] == len(polygons) + 6
    return record


def sentinel(bm, corner):
    anchor = vertex(bm, corner)
    anchor.select_set(True)
    bm.select_history.add(anchor)
    bm.faces.active, = anchor.link_faces


def trade(bm, a, b):
    layer = points(bm)
    x, y = vertex(bm, a), vertex(bm, b)
    assert tuple(x[layer]) != tuple(y[layer])
    x[layer], y[layer] = tuple(y[layer]), tuple(x[layer])


def parallel(bm):
    record = build(bm, [(A, B, C, D)], A)
    cut(bm, A, split(bm, A, D, .25), (0, -1, 0), split(bm, B, C, .25))
    cut(bm, D, split(bm, P, D, .5), (0, 2, 0), split(bm, Q, C, .5))
    sentinel(bm, A)
    assert len(bm.faces) == 9
    verify(bm, POINT, record, 'parallel', {'POINT': [(A,)]})
    # Both samples still interpolate AD. Their permutation breaks only the
    # strict order along the reconstructed edge, not the parent or face graph.
    trade(bm, P, R)
    verify(bm, POINT, record, 'parallel-reversed-samples')


def seam(bm):
    record = build(bm, [(A, E, F, D), (E, B, C, F)], E)
    for seq in elements(bm).values():
        seq.index_update()
    part = {'POINT': [vertex(bm, E).index], 'EDGE': [edge(bm, E, F).index],
            'FACE': [next(iter(vertex(bm, A).link_faces)).index]}
    mixed = evidence.capture(bm, MIX, part, [(POINT, record)])
    assert mixed['version'] == 2 and mixed['owner'] == POINT
    m = split(bm, E, F, .5)
    cut(bm, A, split(bm, A, D, .25), I, m)
    cut(bm, B, m, J, split(bm, B, C, .25))
    sentinel(bm, B)
    assert len(bm.faces) == 10 and len(vertex(bm, M).link_edges) == 4
    verify(bm, POINT, record, 'cross', {'POINT': [(E,)]})
    verify(bm, MIX, mixed, 'cross-left-only', {'POINT': [(E,)], 'EDGE': [(E, M), (M, F)],
                                             'FACE': [(A, E, M, I, P), (P, I, M, F, D)]})
    for case in ('rank', 'parent', 'edge', 'end', 'winding'):
        clone = bm.copy()
        try:
            left, = vertex(clone, A).link_faces
            right, = vertex(clone, B).link_faces
            if case in ('rank', 'parent'):
                name = extrusion.layer_name(POINT) if case == 'rank' else tracking.layer_names(MIX, 'FACE')[1]
                layer = clone.faces.layers.int[name]
                assert left[layer] != right[layer]
                left[layer], right[layer] = right[layer], left[layer]
            elif case == 'edge':
                # Keep the marker count, but route half of EF into the right Knife stroke.
                layer = clone.edges.layers.int[tracking.layer_names(MIX, 'EDGE')[1]]
                x, y = edge(clone, M, F), edge(clone, M, J)
                assert x[layer] and not y[layer]
                x[layer], y[layer] = y[layer], x[layer]
            elif case == 'end':
                trade(clone, M, P)
            else:
                # Each parent disk remains coherently oriented by itself.
                for f in list(vertex(clone, J).link_faces):
                    f.normal_flip()
                assert not edge(clone, M, E).is_contiguous
            token, data = (MIX, mixed) if case in ('edge', 'parent') else (POINT, record)
            verify(clone, token, data, 'cross-' + case)
        finally:
            clone.free()


def ambiguous(bm):
    # The two parent faces share L-V-R. Both cuts end at the SAME samples.
    # Three paths X-(I,V,J)-Y yield two possible assignments of the old V.
    left, old, right, up, down = (-4, 0, 0), (0, -1, 0), (4, 0, 0), (0, 4, 0), (0, -4, 0)
    upper, lower = (0, 1, 0), (0, -2, 0)
    record = build(bm, [(left, old, right, up), (right, old, left, down)], old)
    x, y = split(bm, old, left, .5), split(bm, old, right, .5)
    cut(bm, up, x, upper, y)
    cut(bm, down, x, lower, y)
    sentinel(bm, up)
    assert len(bm.faces) == 10 and len(x.link_edges) == len(y.link_edges) == 4
    assert all(len(vertex(bm, p).link_edges) == 2 for p in (old, upper, lower))
    trade(bm, old, upper)
    legacy = dict(record)
    del legacy['witness']
    evidence.validate(POINT, legacy)
    verify(bm, POINT, legacy, 'three-path-trade-no-witness')
    # Put the narrow strip between V and I on the opposite parent. Even a
    # consistent assignment of ranks to the *forged* disks must not suffice.
    witness = bm.faces.layers.int[extrusion.layer_name(POINT)]
    strip, = set(vertex(bm, old).link_faces) & set(vertex(bm, upper).link_faces)
    bottom, = vertex(bm, down).link_faces
    assert strip[witness] != bottom[witness]
    strip[witness] = bottom[witness]
    verify(bm, POINT, record, 'three-path-trade-reassigned-strip')


def straight(bm, corner, left, right):
    face, = vertex(bm, corner).link_faces
    assert left in face.verts and right in face.verts
    line = bm.edges.new((left, right))
    bmesh.utils.face_split_edgenet(face, [line])
    bm.normal_update()
    assert line.is_manifold and line.is_contiguous
    assert all(f.normal.z > .999 for f in line.link_faces)


def shared(bm, record, start, end, corner):
    for seq in elements(bm).values():
        seq.index_update()
    face, = vertex(bm, corner).link_faces
    part = {'POINT': [vertex(bm, start).index], 'EDGE': [edge(bm, start, end).index], 'FACE': [face.index]}
    mixed = evidence.capture(bm, MIX, part, [(POINT, record)])
    assert mixed['version'] == 2 and mixed['owner'] == POINT
    return mixed


def mixed_bends(bm):
    # The four segments along AD include TWO edges between interpolated
    # points. Both belong to the selected original edge, unlike PQ and TU.
    k, t, u = (0, 1.5, 0), (-4, 2.5, 0), (4, 2.5, 0)
    record = build(bm, [(A, B, C, D)], A)
    mixed = shared(bm, record, A, D, A)
    straight(bm, A, split(bm, A, D, .25), split(bm, B, C, .25))
    cut(bm, D, split(bm, P, D, .5), k, split(bm, Q, C, .5))
    sentinel(bm, A)
    lower = [(A, B, Q, P), (P, Q, S, k, R)]
    verify(bm, MIX, mixed, 'mixed-second', {'POINT': [(A,)], 'EDGE': [(A, P), (P, R), (R, D)],
                                           'FACE': lower + [(R, k, S, C, D)]})
    straight(bm, D, split(bm, R, D, .5), split(bm, S, C, .5))
    assert len(bm.faces) == 10
    expected = {'POINT': [(A,)], 'EDGE': [(A, P), (P, R), (R, t), (t, D)],
                'FACE': lower + [(R, k, S, u, t), (t, u, C, D)]}
    verify(bm, MIX, mixed, 'mixed-third', expected)
    verify(bm, POINT, record, 'mixed-original', {'POINT': [(A,)]})
    # The two ends still have valid interpolants in a valid inventory.
    # Neither geometric alignment nor a valid boundary digest alone suffices.
    for case, a, b in (('opposite-side', P, Q), ('reversed-runs', P, t)):
        clone = bm.copy()
        try:
            trade(clone, a, b)
            verify(clone, POINT, record, 'mixed-' + case)
        finally:
            clone.free()


def mixed_seam(bm):
    record = build(bm, [(A, E, F, D), (E, B, C, F)], E)
    # Select the right parent alone. Neither child of that parent has a bend.
    mixed = shared(bm, record, E, F, B)
    m = split(bm, E, F, .5)
    cut(bm, A, split(bm, A, D, .25), I, m)
    straight(bm, B, m, split(bm, B, C, .25))
    sentinel(bm, B)
    assert len(bm.faces) == 10 and len(m.link_edges) == 4
    expected = {'POINT': [(E,)], 'EDGE': [(E, M), (M, F)], 'FACE': [(E, B, Q, M), (M, Q, C, F)]}
    verify(bm, MIX, mixed, 'mixed-seam-right', expected)
    for case in ('rank', 'parent', 'edge', 'end', 'fork'):
        clone = bm.copy()
        try:
            if case in ('rank', 'parent'):
                name = extrusion.layer_name(POINT) if case == 'rank' else tracking.layer_names(MIX, 'FACE')[1]
                layer = clone.faces.layers.int[name]
                x, = vertex(clone, A).link_faces
                y, = vertex(clone, B).link_faces
                assert x[layer] != y[layer]
                x[layer], y[layer] = y[layer], x[layer]
            elif case == 'edge':
                layer = clone.edges.layers.int[tracking.layer_names(MIX, 'EDGE')[1]]
                x, y = edge(clone, E, M), edge(clone, M, Q)
                assert x[layer] and not y[layer]
                x[layer], y[layer] = y[layer], x[layer]
            elif case == 'end':
                trade(clone, M, Q)
            else:
                # A second straight stroke leaves the SAME side of the seam.
                # Counts and signatures still admit a disk, but M is now a fork.
                straight(clone, C, vertex(clone, M), split(clone, Q, C, .5))
                assert len(clone.faces) == 11 and len(vertex(clone, M).link_edges) == 5
            token, data = (MIX, mixed) if case in ('edge', 'parent') else (POINT, record)
            verify(clone, token, data, 'mixed-seam-' + case)
        finally:
            clone.free()


if __name__ == '__main__':
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    if args not in ([], ['--mixed-only']):
        raise SystemExit('Expected -- --mixed-only or no script arguments')
    exercises = () if args else (parallel, seam, ambiguous)
    for exercise in (*exercises, mixed_bends, mixed_seam):
        mesh = bmesh.new()
        try:
            exercise(mesh)
        finally:
            mesh.free()
    print('MULTI_BEND_CHECKS_OK', flush=True)
