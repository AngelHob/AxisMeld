# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated background RNA publication check. Run one --case and one --fault per process."""
import argparse
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import bmesh
import bpy
from axismeld import component_evidence as evidence, component_sets as groups, set_management as sets


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
LOG = ROOT / 'publication.jsonl'
RESULT = ROOT / 'result.json'
assert not LOG.exists() and not RESULT.exists()
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--case', type=str.upper, choices=('CREATE', 'UPDATE', 'ADD', 'REMOVE'), required=True)
parser.add_argument('--fault', choices=('partial', 'late', 'rollback', 'success'), default='partial')
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
CASE, FAULT = args.case, args.fault
KEY = groups.DIRECTORY


def log(**entry):
    with LOG.open('a', encoding='utf8') as stream:
        stream.write(json.dumps(entry) + '\n')
    print('SET_PUBLICATION', entry, flush=True)


def mesh(obj):
    return bmesh.from_edit_mesh(obj.data)


def sequences(bm):
    return dict(POINT=bm.verts, EDGE=bm.edges, FACE=bm.faces)


def setup():
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    C.preferences.use_preferences_save = False
    objects = []
    for index, name in enumerate(('Left', 'Right')):
        data = bpy.data.meshes.new(name)
        coords = [(3 * i + x, y, 0) for i in range(3) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        data.from_pydata(coords, [], [tuple(range(i, i + 4)) for i in range(0, 12, 4)])
        data.update()
        for domain in ('POINT', 'EDGE', 'FACE'):
            attr = data.attributes.new('Artist' + domain, 'INT', domain)
            for i, item in enumerate(attr.data):
                item.value = (index + 1) * 100 + i
        data.attributes.active = data.attributes['ArtistFACE']
        obj = bpy.data.objects.new(name, data)
        obj.location.x = 12 * index
        C.scene.collection.objects.link(obj)
        objects.append(obj)
    C.view_layer.update()
    for obj in objects:
        obj.select_set(True)
    C.view_layer.objects.active = objects[0]
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert set(C.objects_in_mode) == set(objects)
    bm = mesh(objects[0])
    bm.verts.index_update()
    edges = {tuple(sorted(v.index for v in e.verts)): i for i, e in enumerate(bm.edges)}
    return objects, (edges[0, 1], edges[4, 5])


def target(patches):
    return {LEFT: {'EDGE': tuple(sorted(EDGES[i] for i in patches))}, RIGHT: {'FACE': tuple(patches)}}


def select(parts):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, False, False) if parts == CONTROL else (False, True, True)
    for obj, domains in parts.items():
        bm = mesh(obj)
        for kind, indices in domains.items():
            seq = sequences(bm)[kind]
            seq.ensure_lookup_table()
            for i in indices:
                seq[i].select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)


def snapshot(obj):
    user, layers = {}, {}
    for kind, seq in sequences(mesh(obj)).items():
        artist = seq.layers.int['Artist' + kind]
        user[kind] = tuple((elem[artist], elem.select, elem.hide) for elem in seq)
        for store, convert in ((seq.layers.int, int), (seq.layers.float_vector, tuple)):
            for name in store.keys():
                if name.startswith('.axm_'):
                    assert name not in layers
                    layer = store[name]
                    layers[name] = (kind, tuple(convert(elem[layer]) for elem in seq))
    user['active'] = obj.data.attributes.active.name
    assert user['active'] == 'ArtistFACE'
    return user, layers


class Injected(RuntimeError):
    pass


def transact(old, token):
    write, replace = sets._write, sets.replace
    proposed, events = {}, []
    failure = Injected(FAULT)

    def setter(obj, key, value):
        assert key == KEY and obj in old
        restoring = value == old[obj]
        events.append((obj.name, 'restore' if restoring else 'publish'))
        if restoring and FAULT == 'partial' and obj == list(proposed)[-1]:
            raise RuntimeError('blocked restore')
        write(obj, key, value)
        assert getattr(obj, key) == value
        if not restoring:
            proposed[obj] = value
            if len(proposed) == 2 and FAULT in ('partial', 'rollback'):
                raise failure

    def publish(changes):
        replace(changes)
        if FAULT == 'late':
            raise failure

    with patch.object(sets, '_write', setter), patch.object(sets, 'replace', publish):
        try:
            returned = groups.edit(C, CASE, name='Target', token=token)
        except Injected as exc:
            assert exc is failure and FAULT != 'success'
            assert bool(getattr(exc, 'rollback_incomplete', False)) == (FAULT == 'partial')
            returned = None
        else:
            assert FAULT == 'success'
    assert set(proposed) == set(old)
    order = list(proposed)
    expected = [(obj.name, 'publish') for obj in order]
    if FAULT in ('partial', 'rollback'):
        expected += [(obj.name, 'restore') for obj in reversed(order)]
    assert events == expected, events
    log(events=events, raised=returned is None, rollback_incomplete=getattr(failure, 'rollback_incomplete', False))
    for obj in order:
        restored = FAULT == 'rollback' or (FAULT == 'partial' and obj == order[0])
        assert getattr(obj, KEY) == (old[obj] if restored else proposed[obj])
    return proposed, returned


def verify_record(obj, row, expected, available):
    token, _, _, size, record = row
    assert size == 2
    required = evidence.layers(token, record)
    assert required <= available.keys(), (obj.name, token, required - available.keys())
    actual = evidence.resolve(mesh(obj), token, record)
    assert actual == expected[obj], (obj.name, token, actual, expected[obj])
    return required


def verify_mesh(obj, before, old, proposed):
    user, layers = snapshot(obj)
    assert user == before[0], obj.name
    live = groups._read(obj)
    original = groups._decode(old[obj])
    staged = groups._decode(proposed[obj])
    assert live == original or live == staged
    assert [row for row in staged if row[1] != 'Target'] == [row for row in original if row[1] != 'Target']
    for name, data in before[1].items():
        if FAULT != 'success' or name in layers:
            assert layers.get(name) == data, (obj.name, name)
    needed = set()
    if FAULT != 'success':
        for row in original:
            needed.update(verify_record(obj, row, CONTROL if row[1] == 'Anchor' else PREVIOUS, layers))
    if FAULT != 'rollback':
        for row in staged:
            needed.update(verify_record(obj, row, CONTROL if row[1] == 'Anchor' else UPDATED, layers))
    assert needed == layers.keys(), (obj.name, needed, layers.keys())
    log(mesh=obj.name, directory='original' if live == original else 'new', verified_layers=sorted(needed))
    item, = [row for row in staged if row[1] == 'Target']
    return item[0]


def reject_incomplete(token):
    try:
        groups.members(C, token)
    except sets.SetError as exc:
        assert str(exc) in {'BROKEN', 'PARTIAL'}, exc
        log(incomplete=token, rejected=str(exc))
    else:
        raise AssertionError('A split publication was exposed as a complete group')


log(case=CASE, fault=FAULT)
OBJECTS, EDGES = setup()
LEFT, RIGHT = OBJECTS
CONTROL = {obj: {'POINT': (8,)} for obj in OBJECTS}
PREVIOUS = target((0, 1) if CASE == 'REMOVE' else (0,))
UPDATED = target({'CREATE': (1,), 'UPDATE': (1,), 'ADD': (0, 1), 'REMOVE': (0,)}[CASE])
anchor = token = ''
if CASE in ('ADD', 'REMOVE'):
    select(CONTROL)
    anchor = groups.edit(C, 'CREATE', name='Anchor')
    assert groups.members(C, anchor) == CONTROL
if CASE != 'CREATE':
    select(PREVIOUS)
    token = groups.edit(C, 'CREATE', name='Target')
    assert groups.members(C, token) == PREVIOUS
select(target((1,)))
old = {obj: getattr(obj, KEY) for obj in OBJECTS}
before = {obj: snapshot(obj) for obj in OBJECTS}
proposed, returned = transact(old, token)
new, = {verify_mesh(obj, before[obj], old, proposed) for obj in OBJECTS}
assert new and new != token
if anchor:
    assert groups.members(C, anchor) == CONTROL
if FAULT == 'partial':
    reject_incomplete(new)
    if token:
        reject_incomplete(token)
elif FAULT == 'rollback':
    if token:
        assert groups.members(C, token) == PREVIOUS
else:
    assert groups.members(C, new) == UPDATED
    if FAULT == 'success':
        assert returned == new
state = {'partial': 'split-rejected', 'late': 'published-with-error',
         'rollback': 'restored', 'success': 'committed'}[FAULT]
RESULT.write_text(json.dumps(dict(case=CASE, fault=FAULT, state=state, verified=True)), encoding='utf8')
print('SET_PUBLICATION_OK', CASE, state, flush=True)
