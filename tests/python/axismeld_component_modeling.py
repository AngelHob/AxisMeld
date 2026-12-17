# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure V1 component identity evidence after native modeling edits."""
from collections import Counter
from pathlib import Path
import argparse
import hashlib
import json
import os
import subprocess
import sys
from time import perf_counter


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--local', action='store_true', help='Also test component_local on a candidate build')
    args = parser.parse_args()
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
           '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    if args.local:
        cmd.extend(['--', 'local'])
    log = root / 'console.log'
    with log.open('xb') as stream:
        proc = subprocess.run(cmd, env=isolated_environment(root), cwd=root, stdout=stream,
                              stderr=subprocess.STDOUT, timeout=120)
    data = log.read_bytes()
    sys.stdout.buffer.write(data[-2600:])
    if proc.returncode or b'MODELING_OK' not in data or b'Traceback' in data:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import bmesh
from axismeld import component_tracking as tr

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
C = bpy.context
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
DOMAINS = ('POINT', 'EDGE', 'FACE')
CASES = ('control', 'delete_far', 'merge_far', 'extrude_island', 'merge_island',
         'extrude_point', 'extrude_edge', 'extrude_face', 'copy_point', 'copy_edge', 'copy_face',
         'replace_face', 'merge_member', 'delete_member', 'mirror', 'decimate', 'remesh')


LOCAL = sys.argv[-1] == 'local'
if LOCAL:
    from axismeld import component_evidence as evidence, component_local as local
    from axismeld import component_sets as provider, set_management as sets
    CASES += ('delete_island', 'near_decimate')


def bm():
    return bmesh.from_edit_mesh(C.active_object.data)


def elements(domain):
    mesh = bm()
    return (mesh.verts, mesh.edges, mesh.faces)[DOMAINS.index(domain)]


def verts(item):
    return (item,) if isinstance(item, bmesh.types.BMVert) else item.verts


def ring(values):
    points = tuple(values)
    return min(seq[i:] + seq[:i] for seq in (points, points[::-1]) for i in range(len(seq)))


def geometry(item):
    return ring(tuple(v.co) for v in verts(item))


def expected(domain, x=0, z=0):
    return ring([(1+x, 1, 1+z), (-1+x, 1, 1+z), (-1+x, -1, 1+z), (1+x, -1, 1+z)]
                [:1 << DOMAINS.index(domain)])


def select(domain, targets):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(d == domain for d in DOMAINS)
    chosen = [item for item in elements(domain) if geometry(item) in targets]
    assert len(chosen) == len(targets)
    for item in chosen:
        item.select_set(True)
    bm().select_flush_mode()
    bmesh.update_edit_mesh(C.active_object.data)


def apply(case, obj):
    if case == 'control':
        return
    if case == 'delete_island':
        select('POINT', [geometry(v) for v in bm().verts if v.co.x > 3])
        assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
        assert len(bm().verts) == 8
        return
    if case in ('mirror', 'decimate', 'near_decimate', 'remesh'):
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        if case == 'remesh':
            obj.data.remesh_voxel_size = .2
            obj.data.use_remesh_preserve_attributes = False
            assert bpy.ops.object.voxel_remesh() == {'FINISHED'}
        else:
            mod = obj.modifiers.new(case, case.split('_')[-1].upper())
            if case == 'mirror':
                mod.use_mirror_merge = False
            else:
                mod.ratio = .95 if case == 'near_decimate' else .5
            assert bpy.ops.object.modifier_apply(modifier=mod.name) == {'FINISHED'}
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert {'near_decimate': len(bm().verts) == 7, 'mirror': len(bm().verts) == 16, 'decimate': len(bm().verts) < 8,
                'remesh': len(bm().verts) > 8}[case]
        return
    op, target = case.split('_')
    x = 6 if target == 'island' else 0
    if op in ('merge', 'delete'):
        a, b = ((1, 1, 1), (-1, 1, 1)) if target == 'member' else ((x-1, -1, -1), (x+1, -1, -1))
        select('POINT', [(a,), (b,)] if op == 'merge' else [(a,)])
        if op == 'merge':
            assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
        else:
            assert bpy.ops.mesh.delete(type='VERT') == {'FINISHED'}
        assert len(bm().verts) == (15 if x else 7)
        return
    domain = 'FACE' if x else target.upper()
    select(domain, [expected(domain, x)])
    if op in ('copy', 'replace'):
        assert bpy.ops.mesh.duplicate() == {'FINISHED'}
    else:
        assert bpy.ops.mesh.extrude_region() == {'FINISHED'}
    assert bpy.ops.transform.translate(value=(0, 0, 3)) == {'FINISHED'}
    assert expected(domain, x, 3) in [geometry(e) for e in elements(domain)]
    if op == 'replace':
        select('FACE', [expected('FACE')])
        assert bpy.ops.mesh.delete(type='ONLY_FACE') == {'FINISHED'}


def has_skirt(face, layer):
    # Each edge must share a quad with exactly one matching opposite edge.
    # Its two side edges connect different vertices with matching identities.
    base = set()
    for edge in face.edges:
        sides = [other for other in edge.link_faces if other != face]
        if len(sides) != 1 or len(sides[0].verts) != 4:
            return False
        side = sides[0]
        for v in edge.verts:
            peer, = [e.other_vert(v) for e in side.edges if e != edge and v in e.verts]
            if peer in face.verts or tuple(v[layer]) != tuple(peer[layer]):
                return False
            base.add(peer)
    return len(base) == len(face.verts)


def read(domain, token, record, ids):
    mesh = bm()
    names = tr.layer_names(token, domain)
    points = mesh.verts.layers.float_vector.get(names[0])
    seq = elements(domain)
    parents = seq.layers.int.get(names[-1]) if domain != 'POINT' else None
    counts = Counter(tuple(v[points]) for v in mesh.verts) if points else Counter()
    multiplicity = [counts[p] for p in ids]
    candidates = []
    matches = []
    skirts = []
    if points:
        for item in seq:
            current = ring(tuple(v[points]) for v in verts(item))
            marked = current == ids if domain == 'POINT' else parents and item[parents]
            if marked:
                candidates.append(geometry(item))
                if current == ids:
                    matches.append(geometry(item))
                    if domain == 'FACE':
                        skirts.append(has_skirt(item, points))
    try:
        indices = tr.resolve(mesh, token, record)
        seq.ensure_lookup_table()
        resolved = [geometry(seq[i]) for i in indices]
        status = 'OK'
    except tr.TrackingError as exc:
        status = str(exc)
        resolved = []
    return dict(status=status, resolved=resolved, multiplicity=multiplicity, skirt=skirts, marked=candidates, matches=matches,
                unique=all(n == 1 for n in multiplicity) and candidates == matches == [expected(domain)])


def reject(token, record):
    try:
        local.resolve(bm(), token, record)
    except tr.TrackingError:
        return
    raise AssertionError(('unexpected local recovery', token, record))


def reject_entry(token, record):
    try:
        provider._resolve(bm(), token, record)
    except sets.SetError as exc:
        assert str(exc) == 'TOPOLOGY'
        return
    raise AssertionError(('unexpected recovery through provider', token, record))


def local_checks(case, records):
    outcomes = {}
    for label, (token, record) in records.items():
        if case in ('delete_far', 'merge_island', 'extrude_island', 'delete_island'):
            indices = local.resolve(bm(), token, record)
            assert provider._resolve(bm(), token, record) == indices
            assert set(indices) == (set(DOMAINS) if label == 'mixed' else {record['domain']})
            for domain, selected in indices.items():
                seq = elements(domain)
                seq.ensure_lookup_table()
                assert [geometry(seq[i]) for i in selected] == [expected(domain)]
            reject(token, dict(record, digest='0' * 64))
            reject_entry(token, dict(record, digest='0' * 64))
            if case == 'delete_island':
                old = record.copy()
                del old['local']
                reject(token, old)
                reject(token, dict(record, local='f' * 64))
            if case == 'delete_far':
                layer = bm().verts.layers.float_vector[tr.layer_names(record.get('owner', token), 'POINT')[0]]
                v = next(v for v in bm().verts if v.co.z < 0)
                original = tuple(v[layer])
                v[layer] = tr._encode(99 ^ int(record.get('owner', token)[:6], 16))
                reject(token, record)
                reject_entry(token, record)
                mesh = bm()
                v = next(v for v in mesh.verts if v.co.z < 0)
                layer = mesh.verts.layers.float_vector[tr.layer_names(record.get('owner', token), 'POINT')[0]]
                v[layer] = original
            outcomes[label] = 'OK'
        elif case == 'merge_far' and 'witness' in record:
            # The local resolver alone cannot prove this contraction. Only a
            # generation with face origins can reconstruct the complete fan.
            reject(token, record)
            indices = provider._resolve(bm(), token, record)
            assert set(indices) == (set(DOMAINS) if label == 'mixed' else {record['domain']})
            for domain, selected in indices.items():
                seq = elements(domain)
                seq.ensure_lookup_table()
                assert [geometry(seq[i]) for i in selected] == [expected(domain)]
            reject_entry(token, dict(record, digest='0' * 64))
            outcomes[label] = 'VERIFIED_MERGE'
        else:
            reject(token, record)
            if case not in ('control', 'extrude_face', 'extrude_edge', 'extrude_point'):
                reject_entry(token, record)
            outcomes[label] = 'REFUSED'
    return outcomes


def lifetime():
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0)) == {'FINISHED'}
    obj = C.active_object
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert bpy.ops.mesh.primitive_cube_add(location=(6, 0, 0)) == {'FINISHED'}
    for domain in DOMAINS:
        select(domain, [expected(domain)])
        provider.edit(C, 'CREATE', name=domain)
    a, b, c = provider._read(obj)
    assert a[4]['version'] == 1 and b[4]['owner'] == c[4]['owner'] == a[0]
    assert all('local' in item[4] for item in (a, b, c))
    layer_name = tr.layer_names(a[0], 'POINT')[0]
    provider.edit(C, 'DELETE', token=a[0])
    apply('delete_island', obj)
    for domain, row in [('EDGE', b), ('FACE', c)]:
        assert bm().verts.layers.float_vector.get(layer_name) is not None
        assert provider.recall(C, row[0]) == 0
        assert [geometry(e) for e in elements(domain) if e.select] == [expected(domain)]
        provider.edit(C, 'DELETE', token=row[0])
    assert bm().verts.layers.float_vector.get(layer_name) is None
    print('SHARED_LIFETIME_OK', flush=True)


def benchmark():
    report = {}
    for side in (32, 80, 160, 0):
        mesh = bmesh.new()
        if side:
            bmesh.ops.create_grid(mesh, x_segments=side, y_segments=side, size=1.0)
        else:
            source = bpy.data.meshes.new('Million')
            source.vertices.add(1_000_000)
            mesh.from_mesh(source)
            bpy.data.meshes.remove(source)
        token = '3' * 32
        selection = {'POINT': [0]}
        start = perf_counter()
        record = evidence.capture(mesh, token, selection)
        captured = perf_counter()
        for _ in range(5):
            local.stamp(mesh, token, record, selection)
        end = perf_counter()
        assert 'local' not in record
        report[len(mesh.verts)] = dict(capture_ms=(captured - start) * 1000, stamp_ms=(end - captured) * 200)
        mesh.free()
    print('BENCHMARK', report, flush=True)
    return report


def run(case):
    if C.mode == 'EDIT_MESH':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0)) == {'FINISHED'}
    obj = C.active_object
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    if case.endswith('island'):
        assert bpy.ops.mesh.primitive_cube_add(location=(6, 0, 0)) == {'FINISHED'}
    captured = {}
    selections = {}
    records = {}
    for domain in DOMAINS:
        token = hashlib.sha256(domain.encode()).hexdigest()[:32]
        index, = [j for j, item in enumerate(elements(domain)) if geometry(item) == expected(domain)]
        record = tr.capture(bm(), token, domain, [index])
        points = bm().verts.layers.float_vector[tr.layer_names(token, domain)[0]]
        seq = elements(domain)
        seq.ensure_lookup_table()
        ids = ring(tuple(v[points]) for v in verts(seq[index]))
        captured[domain] = token, record, ids
        selections[domain] = [index]
        if LOCAL:
            records[domain] = token, local.stamp(bm(), token, record, {domain: [index]})
    if LOCAL:
        for key, token, members in [('mixed', 'd' * 32, selections),
                                    ('shared', 'e' * 32, {'EDGE': selections['EDGE']})]:
            candidates = [] if key == 'mixed' else [records['mixed']]
            record = evidence.capture(bm(), token, members, candidates)
            assert record['version'] == 2 and record['owner'] == 'd' * 32
            records[key] = token, local.stamp(bm(), token, record, members)
    bmesh.update_edit_mesh(obj.data)
    apply(case, obj)
    report = {d: read(d, *captured[d]) for d in DOMAINS}
    for d, result in report.items():
        if case == 'control':
            assert result['resolved'] == [expected(d)]
        elif case in ('mirror', 'decimate', 'remesh', 'merge_member', 'delete_member') or case.startswith('copy'):
            assert not result['resolved'], (case, d, result)
        if case in ('delete_far', 'merge_far', 'extrude_island', 'merge_island'):
            assert result['unique'], (case, d, result)
    if case in ('extrude_face', 'replace_face'):
        face = report['FACE']
        assert face['marked'] == face['matches'] == [expected('FACE', z=3)]
        assert face['multiplicity'] == [2] * 4 and face['skirt'] == [case == 'extrude_face']
        assert not face['resolved']
    if case in ('extrude_edge', 'extrude_point'):
        d = case.split('_')[1].upper()
        assert sorted(report[d]['matches']) == sorted([expected(d), expected(d, z=3)])
        assert not report[d]['resolved']
    print(case, [(r['status'], r['multiplicity'], len(r['marked']), len(r['matches']))
                 for r in report.values()], flush=True)
    if LOCAL:
        report['local'] = local_checks(case, records)
    return report


data = {'tracking_sha256': hashlib.sha256(Path(tr.__file__).read_bytes()).hexdigest(), 'cases': {}}
for case in CASES:
    data['cases'][case] = run(case)
    (ROOT / 'cases.json').write_text(json.dumps(data, indent=2))
if LOCAL:
    lifetime()
    data['benchmark'] = benchmark()
    data['local_sha256'] = hashlib.sha256(Path(local.__file__).read_bytes()).hexdigest()
    (ROOT / 'cases.json').write_text(json.dumps(data, indent=2))
print('MODELING_OK', flush=True)
