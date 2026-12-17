# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native follow-up edits on meshes with regenerated component storage.

Isolated --background --python ... [-- subdivide merge]. The cube, opposite
vertex traversal orders and link conflict follow axismeld_merge_writer.py
and axismeld_merge_link_conflict.py. No invented merge receipts or ID edits.
"""
import hashlib
import json
import os
from pathlib import Path
import sys

import bmesh
import bpy
from axismeld import component_sets as sets, component_evidence as evidence
from axismeld.exchange import set_members

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
A, B, CENTER = (-1, -1, -1), (1, -1, -1), (0, -1, -1)
F, G = (-1, 1, 1), (1, 1, 1)
VERTS = [A, B, (1, 1, -1), (-1, 1, -1), (-1, -1, 1), (1, -1, 1), G, F]
FACES = [[0, 3, 2, 1], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
DOMAINS = ('POINT', 'EDGE', 'FACE')
checks = []


def log(stage, **data):
    row = dict(stage=stage, **data)
    checks.append(row)
    with (ROOT / 'after.jsonl').open('a', encoding='utf8') as out:
        out.write(json.dumps(row) + '\n')
    print('AFTER_DUPLICATE', stage, data, flush=True)


def bm(obj=None):
    return bmesh.from_edit_mesh((obj or C.object).data)


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}
    C.view_layer.update()


def select(*owners):
    C.view_layer.update()
    for obj in C.scene.objects:
        obj.select_set(obj in owners)
    C.view_layer.objects.active = owners[0]
    C.view_layer.update()
    assert set(C.selected_objects) == set(owners)


def fixture(across):
    if C.mode != 'OBJECT':
        mode('OBJECT')
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    mapping, nodes, groups = {}, [], []
    for name in (('Main', 'Peer') if across else ('Main',)):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(VERTS, [], FACES)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        C.scene.collection.objects.link(obj)
        obj.location.x = 6 if name == 'Peer' else 0
        mapping[name] = obj
        nodes.append(dict(id=name, mesh=dict(vertices=VERTS, faces=FACES)))

    def group(name, domain, items, extra=None):
        members = [dict(id='Main', domain=domain, items=items)]
        if extra:
            members.append(extra)
        groups.append(dict(id=name, name=name, members=members))

    # B first: its V1 selected-first identity must not decide the A/B winner.
    group('B', 'POINT', [1])
    group('A', 'POINT', [0])
    group('Both', 'POINT', [0, 1])
    group('Remote', 'POINT', [7])
    group('RemoteEdge', 'EDGE', [[6, 7]])
    group('Roof', 'FACE', [1])
    group('GoneEdge', 'EDGE', [[0, 1]])
    if across:
        group('Across', 'FACE', [1], dict(id='Peer', domain='POINT', items=[0]))
    C.view_layer.update()
    wire = dict(nodes=nodes, quickSetsVersion=1, quickSets=groups)
    bindings, problems = set_members.install(C, wire, mapping)
    assert not problems and len(bindings) == len(groups), problems
    select(*mapping.values())
    mode('EDIT')
    return mapping


def records(obj):
    return {row[1]: row for row in sets._read(obj)}


def logical(rows):
    return {name: (t, slot, size, r.get('origin'), r.get('copy'), r.get('group'))
            for name, (t, _, slot, size, r) in rows.items()}


def layers(obj):
    mesh = bm(obj)
    return {k: [tuple(x[store[k]]) if vector else x[store[k]] for x in seq]
            for seq, store, vector in ((mesh.verts, mesh.verts.layers.float_vector, True),
                                       (mesh.edges, mesh.edges.layers.int, False),
                                       (mesh.faces, mesh.faces.layers.int, False))
            for k in store.keys() if k.startswith('.axm_')}


def geometry(item):
    verts = [item] if isinstance(item, bmesh.types.BMVert) else item.verts
    return tuple(sorted(tuple(v.co) for v in verts))


def rectangle(z, x=-1, y=-1, size=2):
    return tuple(sorted(((x, y, z), (x + size, y, z), (x + size, y + size, z), (x, y + size, z))))


def point(co):
    return [(co,)]


def roof(heights, split=False):
    faces = [rectangle(z) for z in heights]
    edges = [((-1, 1, z), (1, 1, z)) for z in heights]
    if split:
        z = heights[-1]
        faces[-1:] = [rectangle(z, x, y, 1) for x in (-1, 0) for y in (-1, 0)]
        edges[-1:] = [((-1, 1, z), (0, 1, z)), ((0, 1, z), (1, 1, z))]
    return dict(Remote=[((-1, 1, z),) for z in heights], RemoteEdge=edges, Roof=faces)


def state():
    return list(C.tool_settings.mesh_select_mode), {
        o.name: [[i for i, e in enumerate(seq) if e.select] for seq in (bm(o).verts, bm(o).edges, bm(o).faces)]
        for o in C.objects_in_mode}


def check(stage, expected, *, peer=None):
    rows = records(C.object)
    assert rows.keys() == expected.keys()
    for name, wanted in expected.items():
        token, _, _, _, record = rows[name]
        assert record['origin'] == token
        if wanted is None:
            select_points([(1, -1, 1)])
            before = state()
            for fn in (sets.members, sets.recall):
                try:
                    fn(C, token)
                except ValueError as exc:
                    assert str(exc) == 'TOPOLOGY' and before == state(), (stage, name, exc)
                else:
                    raise AssertionError((stage, name, 'unsafe recovery'))
            log(stage, name=name, rejected=True)
            continue
        parts = sets.members(C, token)
        assert set(parts) == ({C.object, peer} if name == 'Across' else {C.object})
        assert sets.recall(C, token) == 0
        for obj, by_domain in parts.items():
            kind = record['domain'] if obj == C.object else 'POINT'
            actual = wanted if obj == C.object else point(A)
            mesh = bm(obj)
            seq = (mesh.verts, mesh.edges, mesh.faces)[DOMAINS.index(kind)]
            items = list(seq)
            assert list(by_domain) == [kind]
            resolved = sorted(geometry(items[i]) for i in by_domain[kind])
            selected = sorted(geometry(e) for e in items if e.select)
            assert resolved == selected == sorted(actual), (stage, name, obj.name, resolved, selected, actual)
        log(stage, name=name, count=len(wanted), owners=len(parts))


def top(z):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (False, False, True)
    mesh = bm()
    face, = [f for f in mesh.faces if geometry(f) == rectangle(z)]
    face.select_set(True)
    mesh.faces.active = face
    mesh.select_flush_mode()
    bmesh.update_edit_mesh(C.object.data, destructive=False, loop_triangles=False)


def duplicate(z):
    obj = C.object
    before = records(obj)
    old = set(layers(obj))
    top(z)
    assert bpy.ops.mesh.duplicate() == {'FINISHED'}
    assert bpy.ops.transform.translate(value=(0, 0, 3)) == {'FINISHED'}
    assert [geometry(f) for f in bm().faces if f.select] == [rectangle(z + 3)]
    after = records(obj)
    assert logical(after) == logical(before)
    assert all(r['storage'] not in {t, before[name][4].get('storage')} for name, (t, _, _, _, r) in after.items())
    names = set().union(*(evidence.layers(t, r) for t, _, _, _, r in after.values()))
    assert names.isdisjoint(old) and names == set(layers(obj))
    log('storage', generation=z, groups=len(after), layers=sorted(names))


def subdivide():
    mapping = fixture(True)
    peer = mapping['Peer']
    saved = getattr(peer, sets.DIRECTORY), layers(peer)
    for z in (1, 4):
        duplicate(z)
        assert (getattr(peer, sets.DIRECTORY), layers(peer)) == saved
        heights = list(range(1, z + 4, 3))
        expected = dict(A=point(A), B=point(B), Both=point(A) + point(B), GoneEdge=[(A, B)], **roof(heights))
        expected['Across'] = expected['Roof']
        check(f'copy-{z}', expected, peer=peer)
    top(7)
    assert bpy.ops.mesh.subdivide(number_cuts=1, smoothness=0.0) == {'FINISHED'}
    assert (len(bm().verts), len(bm().edges), len(bm().faces)) == (21, 28, 11)
    expected.update(roof(heights, True))
    expected['Across'] = expected['Roof']
    check('subdivide', expected, peer=peer)
    assert (getattr(peer, sets.DIRECTORY), layers(peer)) == saved


def select_points(points):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, False, False)
    mesh = bm()
    mesh.select_history.clear()
    for wanted in points:
        v, = [v for v in mesh.verts if tuple(v.co) == wanted]
        v.select_set(True)
        mesh.select_history.add(v)
    mesh.select_flush_mode()
    bmesh.update_edit_mesh(C.object.data, destructive=False, loop_triangles=False)


def collapse(obj, first, last):
    select(obj)
    mode('EDIT')
    before = records(obj)
    mesh = bm()
    mesh.verts.index_update()
    mesh.verts.sort(key=lambda v: {first: -2, last: -1}.get(tuple(v.co), v.index))
    mesh.verts.index_update()
    bmesh.update_edit_mesh(obj.data)
    select_points((last, first))
    verts = [v for v in mesh.verts if v.select]
    assert [tuple(v.co) for v in verts] == [first, last]
    assert [tuple(v.co) for v in mesh.select_history] == [last, first]
    owner = before['B'][4]['storage']
    layer = mesh.verts.layers.float_vector['.axm_' + owner + '_p']
    a, b = [int(v[layer][0] + 2048) | (int(v[layer][1] + 2048) << 12) for v in verts]
    assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    assert (len(bm().verts), len(bm().edges), len(bm().faces)) == (11, 15, 7)
    proof = getattr(obj.data, sets.MERGE_PROOF)
    assert proof == f'AMMP1:0:{owner}/{a}/{b}', proof
    after = records(obj)
    for name, item in after.items():
        record = item[4]
        token = record['storage']
        assert record.get('owner', token) == owner
        if record['domain'] == 'POINT':
            raw = f"AMMC1/{token}/{owner}/{record['total']}/{record['topology']}/{record['digest']}/{a}/{b}"
            assert record.pop('mergeCenter') == ['AMMC1', a, b, hashlib.md5(raw.encode('ascii')).hexdigest()]
        assert item == before[name], name
    log('merge-proof', owner=obj.name, proof=proof)
    check(obj.name, merged('A' if first == A else 'B'))
    mode('OBJECT')
    return a, b


def merged(winner):
    result = dict(A=None, B=None, Both=None, GoneEdge=None, **roof([1, 4]))
    if winner:
        result[winner] = result['Both'] = point(CENTER)
    return result


def merge():
    main = fixture(False)['Main']
    duplicate(1)
    mode('OBJECT')
    select(main)
    assert bpy.ops.object.duplicate(linked=False) == {'FINISHED'}
    copy = C.object
    assert copy != main and copy.data != main.data
    copy.name = 'Opposite'
    assert all(r.get('copy') for *_, r in records(copy).values())
    left = collapse(main, A, B)
    right = collapse(copy, B, A)
    assert left == right[::-1]
    # Both objects have identical logical and physical keys. Only the real
    # Mesh receipt can distinguish these histories after Make Links > Data.
    select(copy, main)
    assert bpy.ops.object.make_links_data(type='OBDATA') == {'FINISHED'}
    assert main.data == copy.data
    for owner in (main, copy):
        select(owner)
        mode('EDIT')
        check('relinked-' + owner.name, merged('B' if owner == copy else None))
        mode('OBJECT')


assert not (ROOT / 'after.jsonl').exists()
cases = {'subdivide': subdivide, 'merge': merge}
chosen = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else list(cases)
assert chosen and len(set(chosen)) == len(chosen)
for key in chosen:
    cases[key]()
with (ROOT / 'result.json').open('x', encoding='utf8') as out:
    json.dump(dict(passed=True, cases=chosen, checks=len(checks)), out)
print('AFTER_DUPLICATE_OK', chosen, len(checks), flush=True)
