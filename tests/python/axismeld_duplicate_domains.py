# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated background sparse duplication. Optional -- --case point|edge|mixed|all."""
import argparse
from array import array
import json
import os
from pathlib import Path
import struct
import sys

import bmesh
import bpy
from axismeld import component_evidence as evidence, component_sets as groups
from axismeld import component_tracking as tracking


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
LOG = ROOT / 'domains.jsonl'
RESULT = ROOT / 'result.json'
assert not LOG.exists() and not RESULT.exists()
DOMAINS = ('POINT', 'EDGE', 'FACE')
CASES = ('point', 'edge', 'mixed')
N = 100_000


def log(**entry):
    with LOG.open('a', encoding='utf8') as stream:
        stream.write(json.dumps(entry) + '\n')
    print('DUPLICATE_DOMAINS', entry, flush=True)


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def sequences(bm):
    return dict(POINT=bm.verts, EDGE=bm.edges, FACE=bm.faces)


def select(parts):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(kind in parts for kind in DOMAINS)
    bm = mesh()
    for kind, indices in parts.items():
        seq = sequences(bm)[kind]
        seq.ensure_lookup_table()
        for index in indices:
            seq[index].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def setup(case):
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    C.preferences.use_preferences_save = False
    data = bpy.data.meshes.new('Domains')
    data.from_pydata([(i % 400, i // 400, 0) for i in range(N)], [(90, 91), (110, 111)],
                     [(0, 1, 401, 400), (10, 11, 411, 410)])
    data.update()
    for kind, size in zip(DOMAINS, (N, 10, 2)):
        attr = data.attributes.new('Artist' + kind, 'INT', kind)
        attr.data.foreach_set('value', array('i', range(1, size + 1)))
    obj = bpy.data.objects.new('Domains', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bm = mesh()
    bm.verts.index_update()
    bm.edges.index_update()
    bm.faces.ensure_lookup_table()
    edges = {tuple(sorted(v.index for v in e.verts)): e.index for e in bm.edges}
    wire = edges[90, 91]
    patch = {e.index for e in bm.faces[0].edges}
    assert len(patch) == 4 and edges[0, 1] in patch
    del bm

    # The mixed sets store independent components. The two single-domain
    # sets explicitly track just part of the edge and face closure.
    sources = {
        'Near': dict(POINT={2000}, EDGE={wire}, FACE={0}),
        'Far': dict(POINT={2001}, EDGE={edges[110, 111]}, FACE={1}),
        'Corners': dict(POINT={0, 90}),
        'Border': dict(EDGE={edges[0, 1]}),
    }
    for name, parts in sources.items():
        select(parts)
        groups.edit(C, 'CREATE', name=name)
    choice = {'point': dict(POINT={2000}), 'edge': dict(EDGE={wire}), 'mixed': sources['Near']}
    closure = {
        'point': dict(POINT={2000}, EDGE=set(), FACE=set()),
        'edge': dict(POINT={90, 91}, EDGE={wire}, FACE=set()),
        'mixed': dict(POINT={2000, 90, 91, 0, 1, 401, 400}, EDGE=patch | {wire}, FACE={0}),
    }[case]
    select(choice[case])
    for kind, seq in sequences(mesh()).items():
        assert {i for i, elem in enumerate(seq) if elem.select} == closure[kind], kind
    return sources, closure


def snapshot():
    bm = mesh()
    artist, raw = {}, {}
    for kind, seq in sequences(bm).items():
        attr = seq.layers.int['Artist' + kind]
        artist[kind] = array('i', (elem[attr] - 1 for elem in seq))
        points = kind == 'POINT'
        store = seq.layers.float_vector if points else seq.layers.int
        for key in store.keys():
            if key.startswith('.axm_'):
                assert key not in raw
                value = bm._axm_read_v1(key) if points else bm._axm_labels_v1(key)
                assert isinstance(value, bytes) and len(value) == len(seq) * (12 if points else 4)
                raw[key] = value
    return artist, raw


def verify(sources, artist, raw, copied):
    rows = groups._read(C.edit_object)
    assert len(rows) == len(sources) and {row[1] for row in rows} == set(sources)
    owner, = {record['owner'] for *_, record in rows}
    point_key, = tracking.layer_names(owner, 'POINT')
    salt = int(owner[:6], 16)
    # The first group is mixed, so its shared base starts in vertex order.
    for index, vector in enumerate(struct.iter_unpack('<3f', raw[point_key])):
        assert tracking._decode(vector) == (index ^ salt), (index, vector)
    keys = {point_key}
    actual = {}
    for token, name, slot, size, record in rows:
        evidence.validate(token, record)
        assert record['version'] == 2 and record['total'] == len(artist['POINT'])
        assert evidence.storage(token, record) == token
        resolved = groups.members(C, token)
        assert set(resolved) == {C.edit_object}
        actual[name] = {k: sorted(v) for k, v in resolved[C.edit_object].items()}
        expected = {}
        for kind, originals in sources[name].items():
            added = {dst for dst, src in copied[kind].items() if src in originals}
            expected[kind] = sorted(originals | added)
            if kind != 'POINT':
                key = tracking.layer_names(token, kind)[1]
                keys.add(key)
                labels = [x for x, in struct.iter_unpack('<i', raw[key])]
                wanted = [0] * len(artist[kind])
                for rank, index in enumerate(expected[kind], 1):
                    wanted[index] = rank
                assert labels == wanted, (name, kind, labels, wanted)
        assert actual[name] == expected, (name, actual[name], expected)
    assert keys == raw.keys()
    return (owner, sorted(row[:4] for row in rows)), actual


def run(case):
    log(case=case, phase='setup')
    sources, closure = setup(case)
    old, raw = snapshot()
    for kind, ids in old.items():
        assert all(i == src for i, src in enumerate(ids)), kind
    identity, members = verify(sources, old, raw, {k: {} for k in DOMAINS})
    log(case=case, phase='before', members=members, layers=sorted(raw))
    assert bpy.ops.mesh.duplicate('EXEC_DEFAULT', False) == {'FINISHED'}
    artist, current = snapshot()
    copied = {}
    for kind, ids in artist.items():
        start = len(old[kind])
        assert ids[:start] == old[kind], kind
        copied[kind] = dict(enumerate(ids[start:], start))
        assert sorted(copied[kind].values()) == sorted(closure[kind]), (kind, copied[kind])
    log(case=case, phase='copied', sources=copied)
    assert current.keys() == raw.keys()
    for key, prefix in raw.items():
        assert current[key].startswith(prefix), key
    after, members = verify(sources, artist, current, copied)
    assert after == identity
    log(case=case, phase='verified', members=members)


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--case', choices=('all', *CASES), default='all')
choice = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []).case
cases = CASES if choice == 'all' else (choice,)
for case in cases:
    run(case)
RESULT.write_text(json.dumps(dict(ok=True, cases=cases)), encoding='utf8')
print('DUPLICATE_DOMAINS_OK', cases, flush=True)
