# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Background-only closed-shell tests for read-only component resolution after a bent cut.

Use native BMesh edge interpolation and edgenet splitting. Never fill missing
identity or parent values. Coordinates are fixture assertions only. Each
adversarial change is applied to a separate copy of a proven positive mesh.
"""
import argparse
from copy import deepcopy
import os
from pathlib import Path
import subprocess
import sys


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True)
    cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
           '--threads', '1', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    log = root / 'events.log'
    with log.open('xb') as stream:
        run = subprocess.run(cmd, cwd=root, env=isolated_environment(root), timeout=120,
                             stdout=stream, stderr=subprocess.STDOUT)
    data = log.read_bytes()
    sys.stdout.buffer.write(data)
    assert run.returncode == 0 and b'BEND_CHECKS_OK' in data and b'Traceback' not in data
    assert b'Not freed memory blocks' not in data


if not __debug__:
    raise SystemExit('Assertions required')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy
import bmesh
from axismeld import component_evidence as evidence, component_sets as sets, component_tracking as tracking
from axismeld import component_extrusion as extrusion, set_management

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
DOMAINS = ('POINT', 'EDGE', 'FACE')
A, B, D, E = (-4, -4, 4), (4, -4, 4), (4, 4, 4), (-4, 4, 4)
L, R = (-4, -1, 4), (4, 1, 4)
P = (-4, -4, -4)
CAP, EDGE, POINT, MIX, SHARED = (f'{i:02x}' * 16 for i in range(1, 6))


def key(e):
    return tuple(sorted(tuple(v.co) for v in e.verts)) if hasattr(e, 'verts') else (tuple(e.co),)


def elements(bm):
    return dict(zip(DOMAINS, (bm.verts, bm.edges, bm.faces)))


def vertex(bm, co):
    v, = [v for v in bm.verts if tuple(v.co) == co]
    return v


def top(bm):
    return [f for f in bm.faces if all(v.co.z == 4 for v in f.verts)]


def fixture(bm, bends):
    bmesh.ops.create_cube(bm, size=8)
    bm.faces.layers.int.new('ArtistFace')
    bm.verts.layers.int.new('ArtistPoint')
    for i, v in enumerate(bm.verts):
        v[bm.verts.layers.int['ArtistPoint']] = 100 + i
    for f in bm.faces:
        f[bm.faces.layers.int['ArtistFace']] = 71 if f in top(bm) else 31
    indices = {d: [i for i, e in enumerate(seq) if key(e) == want]
               for (d, seq), want in zip(elements(bm).items(), ((P,), (A, E), tuple(sorted((A, B, D, E)))))}
    assert all(len(row) == 1 for row in indices.values())
    records = {}
    for token, domain in ((CAP, 'FACE'), (EDGE, 'EDGE'), (POINT, 'POINT')):
        records[token] = evidence.capture(bm, token, {domain: indices[domain]})
        assert records[token]['version'] == 1 and records[token]['witness'] == 6
    for token, selection in ((MIX, indices), (SHARED, {'FACE': indices['FACE']})):
        records[token] = evidence.capture(bm, token, selection, [(CAP, records[CAP])])
        assert records[token]['version'] == 2 and records[token]['owner'] == CAP
    assert records[MIX]['domain'] == 'MIXED'
    # Obtain fresh element references only after all custom layers exist.
    bm.normal_update()
    face, = top(bm)
    path = []
    for start, end, factor in ((A, E, .375), (B, D, .625)):
        v, other = vertex(bm, start), vertex(bm, end)
        path.append(bmesh.utils.edge_split(bm.edges.get((v, other)), v, factor)[1])
    assert [tuple(v.co) for v in path] == [L, R]
    path[1:1] = [bm.verts.new(p) for p in bends]
    chain = [bm.edges.new((a, b)) for a, b in zip(path, path[1:])]
    bmesh.utils.face_split_edgenet(face, chain)
    bm.normal_update()
    assert len(bm.faces) == 7 and len(top(bm)) == 2 and all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert all(f.normal.z > .999 and f[bm.faces.layers.int['ArtistFace']] == 71 for f in top(bm))
    assert abs(sum(f.calc_area() for f in top(bm)) - 64) < 1e-4
    points = bm.verts.layers.float_vector[tracking.layer_names(CAP, 'POINT')[0]]
    assert all(tuple(vertex(bm, co)[points]) == (0, 0, 0) for co in bends)
    assert all(tracking._decode(vertex(bm, co)[points]) is None for co in (L, R))
    expected = dict(POINT=[(P,)], EDGE=[(A, L), (L, E)],
                    FACE=sorted(tuple(sorted((*corners, L, R, *bends))) for corners in ((A, B), (D, E))))
    return records, expected


def snapshot(bm):
    data = []
    for d, seq in elements(bm).items():
        layers = [(n, store[n]) for store in (seq.layers.int, seq.layers.float_vector) for n in sorted(store.keys())]
        data.append([(tuple(tuple(v.co) for v in e.verts) if d != 'POINT' else key(e),
                      e.hide, e.select, [(n, e[l] if isinstance(e[l], int) else tuple(e[l])) for n, l in layers])
                     for e in seq])
    return data, set(bm.select_mode), [key(e) for e in bm.select_history], key(bm.faces.active) if bm.faces.active else None


def verify(bm, token, record, expected=None, label='positive'):
    before, original = snapshot(bm), deepcopy(record)
    try:
        answer = sets._resolve(bm, token, record)
    except set_management.SetError as error:
        assert expected is None and str(error) == 'TOPOLOGY', (label, token, error)
    else:
        assert expected is not None, (label, 'accepted damaged evidence', answer)
        actual = {}
        for domain, indices in answer.items():
            seq = elements(bm)[domain]
            seq.ensure_lookup_table()
            actual[domain] = sorted(key(seq[i]) for i in indices)
        wanted = expected if token == MIX else {record['domain']: expected[record['domain']]}
        assert actual == wanted, (label, token, actual, wanted)
    assert snapshot(bm) == before and original == record, (label, 'read modified data')
    print(label, token[:2], 'exact' if expected else 'rejected', flush=True)


def damage(bm, case, inner):
    points = bm.verts.layers.float_vector[tracking.layer_names(CAP, 'POINT')[0]]
    a, l, r, mid = [vertex(bm, p) for p in (A, L, R, inner)]
    edge = bm.edges.layers.int[tracking.layer_names(MIX, 'EDGE')[1]]
    face = bm.faces.layers.int[tracking.layer_names(MIX, 'FACE')[1]]
    first, second = top(bm)
    if case == 'duplicate-origin':
        a[points] = tuple(vertex(bm, B)[points])
    elif case == 'zero-origin':
        a[points] = (0, 0, 0)
    elif case == 'swapped-ends':
        l[points], r[points] = tuple(r[points]), tuple(l[points])
    elif case == 'zero-end':
        l[points] = (0, 0, 0)
    elif case == 'interior':
        mid[points] = (3, 7, 0)
    elif case == 'face-parent':
        first[face] = 0
    elif case == 'edge-parent':
        bm.edges.get((a, l))[edge] = 0
    elif case == 'cross-parent':
        bm.edges.get((l, mid))[edge] = 1
    elif case == 'wrong-rank':
        witness = bm.faces.layers.int[extrusion.layer_name(CAP)]
        other = next(f for f in bm.faces if f not in (first, second))
        first[witness], other[witness] = other[witness], first[witness]
    elif case == 'branch':
        bm.edges.new((mid, a))
    elif case == 'substitute':
        # Exchange two genuine identity vectors, keeping the inventory intact.
        p = vertex(bm, P)
        a[points], p[points] = tuple(p[points]), tuple(a[points])
    elif case == 'direction':
        first.normal_flip()
    else:
        raise AssertionError(case)


def edit_checks(bm, records):
    obj = C.object
    data = obj.data
    data.clear_geometry()
    bm.to_mesh(data)
    data.update()
    directory = sets._encode([[CAP, 'Top', 0, 1, records[CAP]]])
    setattr(obj, sets.DIRECTORY, directory)
    sibling = obj.copy()
    C.scene.collection.objects.link(sibling)
    sibling.select_set(False)
    assert sibling.data == data
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    edit = bmesh.from_edit_mesh(data)
    first, second = top(edit)
    first.hide_set(True)
    assert sets.recall(C, CAP) == 1
    assert [key(f) for f in edit.faces if f.select] == [key(second)] and first.hide
    second.hide_set(True)
    bottom, = [f for f in edit.faces if all(v.co.z == -4 for v in f.verts)]
    bottom.select_set(True)
    edit.faces.active = bottom
    edit.select_history.add(bottom)
    before = snapshot(edit)
    try:
        sets.recall(C, CAP)
    except set_management.SetError as exc:
        assert str(exc) == 'UNAVAILABLE'
    else:
        raise AssertionError('Hidden group recalled')
    assert before == snapshot(edit)
    assert getattr(obj, sets.DIRECTORY) == getattr(sibling, sets.DIRECTORY) == directory
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    print('shared mesh, partial and all hidden', flush=True)


def ambiguous():
    # The two exterior neighbors coincide. Trading V and the new interior I
    # leaves a plausible alternate history. Never return I as the original V.
    bm = bmesh.new()
    try:
        coords = ((-4, 0, 0), (0, -1, 0), (4, 0, 0), (0, 4, 0), (0, -4, 0))
        left, old, right, up, down = [bm.verts.new(co) for co in coords]
        bm.faces.new((left, old, right, up))
        bm.faces.new((right, old, left, down))
        bm.normal_update()
        bm.verts.index_update()
        record = evidence.capture(bm, POINT, {'POINT': [old.index]})
        verify(bm, POINT, record, {'POINT': [(coords[1],)]}, 'ambiguous-before')
        left, old, right, up, down = [vertex(bm, co) for co in coords]
        face, = up.link_faces
        a, b = [bmesh.utils.edge_split(bm.edges.get((old, v)), old, frac)[1]
                for v, frac in ((left, .375), (right, .625))]
        inner = bm.verts.new((0, 1, 0))
        chain = [bm.edges.new((a, inner)), bm.edges.new((inner, b))]
        bmesh.utils.face_split_edgenet(face, chain)
        bm.normal_update()
        assert len(bm.faces) == 3 and all(f.normal.z > .999 for f in bm.faces)
        assert all(len(v.link_faces) == len(v.link_edges) == 2 for v in (old, inner))
        layer = bm.verts.layers.float_vector[tracking.layer_names(POINT, 'POINT')[0]]
        assert tuple(inner[layer]) == (0, 0, 0) and tracking._decode(old[layer]) is not None
        inner[layer], old[layer] = tuple(old[layer]), tuple(inner[layer])
        old.select_set(True)
        bm.select_history.add(old)
        verify(bm, POINT, record, label='shared-neighbor-traded-V-I')
    finally:
        bm.free()


def run():
    for bends in (((-1, 1, 4),), ((-2, 1, 4), (1, -2, 4))):
        bm = bmesh.new()
        try:
            records, wanted = fixture(bm, bends)
            for token, record in records.items():
                verify(bm, token, record, wanted)
            if len(bends) == 1:
                edit_checks(bm, records)
                continue
            for seq in elements(bm).values():
                seq.index_update()
                seq.sort(reverse=True)
                seq.index_update()
            for token, record in records.items():
                verify(bm, token, record, wanted, 'reordered')
            for field in ('topology', 'islands', 'shape'):
                damaged = deepcopy(records[CAP])
                damaged[field] = [13, 6, True] if field == 'shape' else '0' * 64
                verify(bm, CAP, damaged, label='wrong-' + field)
                del damaged[field]
                if field == 'topology':
                    del damaged['witness']
                verify(bm, CAP, damaged, label='missing-' + field)
            for case in ('duplicate-origin', 'zero-origin', 'swapped-ends', 'zero-end', 'interior',
                         'face-parent', 'edge-parent', 'cross-parent', 'wrong-rank', 'branch', 'substitute', 'direction'):
                clone = bm.copy()
                try:
                    damage(clone, case, bends[0])
                    sentinel = vertex(clone, P)
                    sentinel.select_set(True)
                    clone.select_history.add(sentinel)
                    verify(clone, MIX, records[MIX], label=case)
                finally:
                    clone.free()
        finally:
            bm.free()
    ambiguous()
    print('BEND_CHECKS_OK', flush=True)


run()
