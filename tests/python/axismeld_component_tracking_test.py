# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run isolated BMesh tracking checks with --blender <exe> --output <new directory>."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch


def launch():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    for stage in ('create', 'reopen'):
        work = root / stage
        work.mkdir()
        cmd = [str(args.blender.resolve(strict=True)), '--background', '--factory-startup',
               '--offline-mode', '--disable-autoexec']
        if stage == 'reopen':
            cmd.append(str(root / 'tracking.blend'))
        cmd.extend(['--python-exit-code', '1', '--python', str(Path(__file__).resolve()), '--', stage, str(root)])
        log = work / 'events.log'
        with log.open('wb') as stream:
            proc = subprocess.run(cmd, env=isolated_environment(work), stdout=stream,
                                  stderr=subprocess.STDOUT, timeout=180)
        data = log.read_bytes()
        sys.stdout.buffer.write(data)
        if (proc.returncode or b'TRACKING_PASS' not in data or b'Traceback' in data or
                b'Not freed memory blocks' in data or b'Blender quit' not in data):
            raise SystemExit(1)


def reject(func, *args):
    try:
        func(*args)
    except ct.TrackingError:
        return
    raise AssertionError(f'Expected rejection by {func.__name__}')


def mesh_bm(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    return bm


def token(i):
    return f'{i:02x}' * 16


def cube(bm):
    bm.edges.ensure_lookup_table()
    ends = [v.index for v in bm.edges[0].verts]
    cases = [('POINT', [0]), ('POINT', ends), ('POINT', range(8)),
             ('EDGE', [0]), ('FACE', [0]), ('EDGE', range(12)), ('FACE', range(6))]
    records = {}
    for i, (domain, indices) in enumerate(cases):
        record = ct.capture(bm, token(i), domain, indices)
        assert ct.resolve(bm, token(i), record) == tuple(sorted(indices))
        records[token(i)] = record
    return records


def verify(bm, records):
    assert (len(bm.verts), len(bm.edges), len(bm.faces)) == (26, 48, 24)
    ids = [ct.resolve(bm, k, r) for k, r in records.items()]
    assert list(map(len, ids)) == [1, 2, 8, 2, 4, 24, 24]
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.ensure_lookup_table()
    # Compare to the geometric references captured before subdivision, including endpoints.
    for group, points in zip(ids[:3], expected['points']):
        assert sorted(tuple(bm.verts[i].co) for i in group) == sorted(map(tuple, points))
    a, b = expected['points'][1]
    midpoint = tuple((x + y) / 2 for x, y in zip(a, b))
    edges = {frozenset(tuple(v.co) for v in bm.edges[i].verts) for i in ids[3]}
    assert edges == {frozenset((tuple(end), midpoint)) for end in (a, b)}
    face_points = {tuple(v.co) for i in ids[4] for v in bm.faces[i].verts}
    corners = expected['face']
    assert len(face_points) == 9 and set(map(tuple, corners)) <= face_points
    axis = next(i for i in range(3) if len({p[i] for p in corners}) == 1)
    assert all(p[axis] == corners[0][axis] for p in face_points)


def nonuniform(bm, records):
    cut = bm.copy()
    cut.edges.ensure_lookup_table()
    edge = cut.edges[0]
    start, end = edge.verts
    half, mid = bmesh.utils.edge_split(edge, start, 0.5)
    _, quarter = bmesh.utils.edge_split(half, start, 0.5)
    assert (quarter.co - start.co.lerp(end.co, 0.25)).length < 1e-6
    assert [len(ct.resolve(cut, k, r)) for k, r in records.items()] == [1, 2, 8, 3, 1, 14, 6]
    k = token(3)
    layer = cut.verts.layers.float_vector[ct.layer_names(k, 'EDGE')[0]]
    first, second = tuple(quarter[layer]), tuple(mid[layer])
    quarter[layer], mid[layer] = second, first
    reject(ct.resolve, cut, k, records[k])
    quarter[layer], mid[layer] = first, first
    reject(ct.resolve, cut, k, records[k])
    mid[layer] = second
    # A distinct float32 value is insufficient if the error intervals overlap.
    quarter[layer] = (second[0] + 0.0002, second[1], second[2])
    assert tuple(quarter[layer]) != second
    reject(ct.resolve, cut, k, records[k])
    x, y, z = start[layer]
    quarter[layer] = (x + 0.0002, y, z)
    reject(ct.resolve, cut, k, records[k])
    for i in range(3):
        forged = list(first)
        forged[i] += 10
        quarter[layer] = forged
        reject(ct.resolve, cut, k, records[k])
    cut.free()

    # Offset all four parallel edges, then connect the new points on each side.
    cut = bm.copy()
    cut.edges.ensure_lookup_table()
    cut.faces.ensure_lookup_table()
    a, b = cut.edges[0].verts
    axis = next(i for i in range(3) if a.co[i] != b.co[i])
    ring = [e for e in cut.edges if e.verts[0].co[axis] != e.verts[1].co[axis]]
    sides = {face for e in ring for face in e.link_faces}
    split_face = cut.faces[0] in sides
    inserted = set()
    for edge in ring:
        start = min(edge.verts, key=lambda v: v.co[axis])
        _, vert = bmesh.utils.edge_split(edge, start, 0.317)
        inserted.add(vert)
    assert all(abs(v.co[axis] + 0.366) < 1e-5 for v in inserted)
    for face in sides:
        pair = [v for v in face.verts if v in inserted]
        bmesh.utils.face_split(face, *pair)
    assert [len(ct.resolve(cut, k, r)) for k, r in records.items()] == [1, 2, 8, 2, 1 + split_face, 16, 10]
    cut.free()
    print('TRACKING_CASE repeated split, offset ring, reversed, repeated and forged interpolants')


def edit_cases(bm, records):
    cut = bm.copy()
    cut.edges.ensure_lookup_table()
    cut.faces.ensure_lookup_table()
    edge = cut.edges[0]
    axis = next(i for i in range(3) if edge.verts[0].co[i] != edge.verts[1].co[i])
    ring = [e for e in cut.edges if e.verts[0].co[axis] != e.verts[1].co[axis]]
    split_face = any(e in ring for e in cut.faces[0].edges)
    bmesh.ops.subdivide_edgering(cut, edges=ring, cuts=1, interp_mode='LINEAR')
    assert (len(cut.verts), len(cut.edges), len(cut.faces)) == (12, 20, 10)
    assert [len(ct.resolve(cut, k, r)) for k, r in records.items()] == [1, 2, 8, 2, 1 + split_face, 16, 10]
    cut.free()
    for kind in ('region', 'face', 'edge'):
        copy = bm.copy()
        copy.faces.ensure_lookup_table()
        face = copy.faces[0]
        if kind == 'region':
            bmesh.ops.extrude_face_region(copy, geom=[face, *face.edges, *face.verts])
        elif kind == 'face':
            bmesh.ops.extrude_discrete_faces(copy, faces=[face])
        else:
            bmesh.ops.extrude_edge_only(copy, edges=[face.edges[0]])
        assert len(copy.verts) > 8
        for k, record in records.items():
            reject(ct.resolve, copy, k, record)
        copy.free()
    print('TRACKING_CASE ring cut and region, face, edge extrusion')


def attributes(obj):
    mesh = obj.data
    mesh.uv_layers.new(name='ExtraUV')
    mesh.uv_layers.active_index = 1
    mesh.uv_layers[0].active_render = True
    for name, kind, dom in [('A', 'FLOAT_COLOR', 'POINT'), ('B', 'BYTE_COLOR', 'CORNER')]:
        attr = mesh.color_attributes.new(name, kind, dom)
        for i, x in enumerate(attr.data):
            x.color = (i / 128, 0.2, 0.8, 1)
    mesh.color_attributes.active_color = mesh.color_attributes['B']
    mesh.color_attributes.default_color_name = 'A'
    mesh.attributes.active = mesh.attributes['A']
    for i in range(2):
        group = obj.vertex_groups.new(name=f'g{i}')
        group.add([i, i + 1], 0.25 + 0.5 * i, 'REPLACE')

    def snapshot():
        return (mesh.uv_layers.active.name,
                [(uv.name, uv.active_render, [tuple(v.vector) for v in uv.uv]) for uv in mesh.uv_layers],
                mesh.color_attributes.active_color.name, mesh.color_attributes.default_color_name,
                [(c.name, c.domain, c.data_type, [tuple(v.color) for v in c.data]) for c in mesh.color_attributes],
                obj.vertex_groups.active.name, [g.name for g in obj.vertex_groups],
                [[(w.group, w.weight) for w in v.groups] for v in mesh.vertices], mesh.attributes.active.name)

    baseline = snapshot()
    for edit in (True, False):
        for add in (True, False):
            if edit:
                assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
                bm = bmesh.from_edit_mesh(mesh)
            else:
                bm = mesh_bm(mesh)
            for i, domain in enumerate(('POINT', 'EDGE', 'FACE'), start=10):
                if add:
                    ct.capture(bm, token(i), domain, [1])
                else:
                    ct.remove(bm, token(i))
            if edit:
                bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
                assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            else:
                bm.to_mesh(mesh)
                bm.free()
            assert snapshot() == baseline
    print('TRACKING_CASE UV, color, active attribute and vertex group data preserved in edit and object modes')


def negative_cases(bm, records):
    dup = bm.copy()
    bmesh.ops.duplicate(dup, geom=[*dup.verts, *dup.edges, *dup.faces])
    for k, record in records.items():
        reject(ct.resolve, dup, k, record)
    dup.free()

    for i, seq in ((3, bm.edges), (4, bm.faces)):
        k = token(i)
        record = records[k]
        layer = seq.layers.int[ct.layer_names(k, record['domain'])[1]]
        original = next(elem for elem in seq if elem[layer])
        original[layer] = 0
        reject(ct.resolve, bm, k, record)
        original[layer] = 1
        extra = next(elem for elem in seq if not elem[layer])
        extra[layer] = 1
        reject(ct.resolve, bm, k, record)
        extra[layer] = 0
        seq.layers.int.remove(layer)
        reject(ct.resolve, bm, k, record)
        ct.remove(bm, k)
        ct.remove(bm, k)
    reject(ct.capture, bm, token(0), 'POINT', [0])
    reject(ct.capture, bm, token(8), 'POINT', [-1])
    reject(ct.capture, bm, token(8), 'POINT', [1, 1])
    reject(ct.capture, bm, token(8), 'EDGE', [])
    reject(ct.resolve, bm, token(0), dict(records[token(0)], count=2))
    reject(ct.resolve, bm, token(0), dict(records[token(0)], digest=None))

    name, edge_name = ct.layer_names(token(8), 'EDGE')
    foreign = bm.faces.layers.float.new(edge_name)
    reject(ct.capture, bm, token(8), 'POINT', [0])
    ct.remove(bm, token(8))
    assert bm.faces.layers.float.get(edge_name) is not None
    bm.faces.layers.float.remove(foreign)
    with patch.object(ct, '_boundary', side_effect=ct.TrackingError('TEST')):
        reject(ct.capture, bm, token(8), 'EDGE', [1])
    assert not bm.verts.layers.float_vector.get(name) and not bm.edges.layers.int.get(edge_name)
    assert len(ct.resolve(bm, token(0), records[token(0)])) == 1
    points = bm.verts.layers.float_vector[ct.layer_names(token(0), 'POINT')[0]]
    bm.verts.layers.float_vector.remove(points)
    reject(ct.resolve, bm, token(0), records[token(0)])
    print('TRACKING_CASE duplicate, missing, modified, conflict and rollback')


def million():
    mesh = bpy.data.meshes.new('Million')
    mesh.vertices.add(1_000_000)
    bm = mesh_bm(mesh)
    indices = (0, 4095, 4096, 4097, 999_999)
    start = time.perf_counter()
    record = ct.capture(bm, token(0), 'POINT', indices)
    written = time.perf_counter()
    assert ct.resolve(bm, token(0), record) == indices
    checked = time.perf_counter()
    assert len(json.dumps(record)) < 256
    print('TRACKING_CASE million vertices write/read seconds', written - start, checked - written)
    bm.free()
    bpy.data.meshes.remove(mesh)


def modifiers(obj):
    base = obj.data
    bm = mesh_bm(base)
    records = cube(bm)
    for v in bm.verts:
        v.co.x += 2.0
    bm.to_mesh(base)
    bm.free()
    cases = [('SUBSURF', dict(subdivision_type=mode, levels=1)) for mode in ('SIMPLE', 'CATMULL_CLARK')]
    cases += [('MIRROR', {}), ('DECIMATE', dict(ratio=0.5, use_collapse_triangulate=True)),
              ('REMESH', dict(mode='VOXEL', voxel_size=0.45))]
    for kind, params in cases:
        obj.data = base.copy()
        mod = obj.modifiers.new(kind, kind)
        for key, value in params.items():
            setattr(mod, key, value)
        bm = mesh_bm(obj.data)
        for k, r in records.items():
            assert len(ct.resolve(bm, k, r)) == r['count']
        bm.free()
        assert bpy.ops.object.modifier_apply(modifier=mod.name) == {'FINISHED'}
        bm = mesh_bm(obj.data)
        for k, r in records.items():
            if kind == 'SUBSURF':
                assert len(ct.resolve(bm, k, r)) == r['count'] * {'POINT': 1, 'EDGE': 2, 'FACE': 4}[r['domain']]
            else:
                reject(ct.resolve, bm, k, r)
        print('TRACKING_CASE', kind, params, len(bm.verts))
        bm.free()
        modified = obj.data
        obj.data = base
        bpy.data.meshes.remove(modified)


def create(obj):
    bm = mesh_bm(obj.data)
    records = cube(bm)
    bm.faces.ensure_lookup_table()
    expected['face'] = [tuple(v.co) for v in bm.faces[0].verts]
    expected['points'] = [[tuple(v.co) for j, v in enumerate(bm.verts)
                           if j in ct.resolve(bm, token(i), records[token(i)])] for i in range(3)]
    nonuniform(bm, records)
    edit_cases(bm, records)
    split = bm.copy()
    split.edges.ensure_lookup_table()
    bmesh.ops.subdivide_edges(split, edges=[split.edges[0]], cuts=1, use_grid_fill=False)
    assert len(split.verts) == 9
    assert [len(ct.resolve(split, k, r)) for k, r in records.items()] == [1, 2, 8, 2, 1, 13, 6]
    split.free()
    print('TRACKING_CASE single-edge split')
    moved = bm.copy()
    for v in moved.verts:
        v.co.y += 1
    moved.verts.sort(key=lambda v: -v.index)
    for k, record in records.items():
        assert len(ct.resolve(moved, k, record)) == record['count']
    assert ct.resolve(moved, token(0), records[token(0)]) == (7,)
    moved.free()
    print('TRACKING_CASE move and reorder')
    bmesh.ops.subdivide_edges(bm, edges=list(bm.edges), cuts=1, use_grid_fill=True)
    verify(bm, records)
    bm.to_mesh(obj.data)
    # A new set may explicitly include generated points without reassigning old identities.
    fresh = ct.capture(bm, token(9), 'POINT', range(26))
    assert ct.resolve(bm, token(9), fresh) == tuple(range(26))
    verify(bm, records)
    ct.remove(bm, token(9))
    negative_cases(bm, records)
    bm.free()
    obj['records'] = json.dumps(records)
    obj['expected'] = json.dumps(expected)
    print('TRACKING_CASE subdivision and spatial checks')


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
    else:
        import bpy
        import bmesh
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld'))
        import component_tracking as ct

        stage, root = sys.argv[-2:]
        obj = bpy.context.active_object
        if stage == 'create':
            expected = {}
            million()
            clean = obj.data.copy()
            modifiers(obj)
            obj.data = clean
            create(obj)
            attributes(obj)
            assert bpy.ops.wm.save_as_mainfile(filepath=str(Path(root) / 'tracking.blend')) == {'FINISHED'}
        else:
            expected = json.loads(obj['expected'])
            bm = mesh_bm(obj.data)
            verify(bm, json.loads(obj['records']))
            bm.free()
        print('TRACKING_PASS', stage)
