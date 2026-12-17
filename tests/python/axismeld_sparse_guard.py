# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run in an isolated background process. Use -- --case to isolate one failure mode.

Use one grid of points with a small connected patch and distant loose controls.
All duplication and original-to-copy maps come from the native edit operator.
"""
import argparse
from array import array
from contextlib import ExitStack
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

import bmesh
import bpy
from axismeld import component_duplicate as duplicate, component_evidence as evidence
from axismeld import component_sets as groups, set_management as sets


C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
REJECTED = ('rna', 'postwrite', 'silent')
RETAINED = ('double', 'late', 'full-double', 'full-late')
CASES = ('rebuild', 'storage', 'order', 'topology', 'forged', *REJECTED, 'invalid', *RETAINED)
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--case', choices=('all', *CASES), default='all')
case = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []).case
LOG = ROOT / 'guard.jsonl'
assert not LOG.exists() and not (ROOT / 'result.json').exists()
DOMAINS = ('POINT', 'EDGE', 'FACE')
N = 100_000


def log(**entry):
    with LOG.open('a', encoding='utf8') as out:
        out.write(json.dumps(entry) + '\n')
    print('SPARSE_GUARD', entry, flush=True)


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def sequences(bm):
    return dict(POINT=bm.verts, EDGE=bm.edges, FACE=bm.faces)


def select(kind, index):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(key == kind for key in DOMAINS)
    bm = mesh()
    seq = sequences(bm)[kind]
    seq.ensure_lookup_table()
    seq[index].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def setup():
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    C.preferences.use_preferences_save = False
    data = bpy.data.meshes.new('Sparse')
    data.from_pydata([(i % 400, i // 400, 0) for i in range(N)], [(90, 91)],
                     [(0, 1, 401, 400), (1, 2, 402, 401)])
    data.update()
    for kind, size in zip(DOMAINS, (N, 8, 2)):
        layer = data.attributes.new('Artist' + kind, 'INT', kind)
        assert len(layer.data) == size
        layer.data.foreach_set('value', array('i', range(1, size + 1)))
    obj = bpy.data.objects.new('Sparse', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bm = mesh()
    bm.verts.index_update()
    bm.edges.index_update()
    bm.faces.ensure_lookup_table()
    edge, = [e.index for e in bm.faces[0].edges if len(e.link_faces) == 2]
    targets = dict(POINT=0, EDGE=edge, FACE=0)
    del bm
    for kind, index in targets.items():
        select(kind, index)
        groups.edit(C, 'CREATE', name=kind)
    assert obj.data.users == 1 and len(groups._read(obj)) == 3
    return {kind: index + 1 for kind, index in targets.items()}


def artist():
    data = {}
    for kind, seq in sequences(mesh()).items():
        attr = seq.layers.int['Artist' + kind]
        data[kind] = array('i', (item[attr] for item in seq)).tobytes()
    return data


def snapshot():
    # No element wrappers or borrowed pointers inside the transaction.
    bm = mesh()
    sizes, data = {}, {}
    for kind, seq in sequences(bm).items():
        sizes[kind] = len(seq)
        store = seq.layers.float_vector if kind == 'POINT' else seq.layers.int
        for key in store.keys():
            if key.startswith('.axm_'):
                assert key not in data
                raw = bm._axm_read_v1(key) if kind == 'POINT' else bm._axm_labels_v1(key)
                assert isinstance(raw, bytes) and len(raw) == len(seq) * (12 if kind == 'POINT' else 4)
                data[key] = raw
    assert len(data) in (3, 6), list(data)
    return sizes, data, getattr(C.edit_object, groups.DIRECTORY).encode('utf8')


def hashes(snap):
    return {name: sha256(raw).hexdigest() for name, raw in dict(snap[1], directory=snap[2]).items()}


def inherited(before, after, old_artist, new_artist):
    sizes, old, directory = before
    counts, new, current = after
    assert current == directory and old.keys() == new.keys()
    assert [counts[k] - sizes[k] for k in DOMAINS] == [4, 4, 1]
    for name, raw in old.items():
        assert new[name].startswith(raw), name
    for kind in DOMAINS:
        assert new_artist[kind].startswith(old_artist[kind])
        sources = list(memoryview(new_artist[kind]).cast('i')[sizes[kind]:])
        assert len(set(sources)) == len(sources) and TARGET[kind] in sources
        for key in old:
            if key.endswith('_' + kind[0].lower()):
                stride = 12 if kind == 'POINT' else 4
                assert all(1 <= i <= sizes[kind] for i in sources)
                expected = b''.join(old[key][(i-1)*stride:i*stride] for i in sources)
                assert new[key][len(old[key]):] == expected, key


def check_records(total):
    bm = mesh()
    rows = groups._read(C.edit_object)
    assert len(rows) == 3
    for token, kind, _, _, record in rows:
        evidence.validate(token, record)
        selection = groups.members(C, token)
        assert set(selection) == {C.edit_object}
        indices = selection[C.edit_object][kind]
        seq = sequences(bm)[kind]
        seq.ensure_lookup_table()
        artist = seq.layers.int['Artist' + kind]
        assert len(indices) == total and all(seq[i][artist] == TARGET[kind] for i in indices)
        assert indices == tuple(i for i, item in enumerate(seq) if item[artist] == TARGET[kind])


def perturb(case):
    bm = mesh()
    bm.verts.index_update()
    before = bm._axm_read_v1(None)
    assert before
    if case == 'order':
        # Exchange two isolated original IDs. Every edge/face index stays identical.
        bm.verts.sort(key=lambda v: {80: 81, 81: 80}.get(v.index, v.index))
        bm.verts.index_update()
        bm.verts.ensure_lookup_table()
        assert bm.verts[80][bm.verts.layers.int['ArtistPOINT']] == 82
    elif case == 'topology':
        bm.verts.ensure_lookup_table()
        loose, = [e for e in bm.edges if not e.link_faces]
        attr = bm.edges.layers.int['ArtistEDGE']
        value = loose[attr]
        bm.edges.remove(loose)
        replacement = bm.edges.new((bm.verts[93], bm.verts[94]))
        replacement[attr] = value
    else:
        assert case == 'invalid'
        name, = [k for k in bm.faces.layers.int.keys() if k.endswith('_f') and k.startswith('.axm_')]
        bm.faces.ensure_lookup_table()
        bm.faces[0][bm.faces.layers.int[name]] = -1
    bm.verts.index_update()
    after = bm._axm_read_v1(None)
    assert after and len(after) == len(before) and (after != before) == (case == 'topology')
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=True)


def trial(case, count):
    if case in ('order', 'topology', 'invalid'):
        sizes = duplicate._sizes(mesh())
        perturb(case)
        assert duplicate._sizes(mesh()) == sizes
    select('FACE', 0)
    obj = C.edit_object
    before, old_artist = snapshot(), artist()
    records = {row[0]: row[4] for row in groups._read(obj)}
    events, state = [], {}
    log(case=case, start=before[0], hashes=hashes(before))
    prepare, finish = duplicate.prepare, duplicate.finish
    commit, changes = duplicate._commit, duplicate._changes
    confirm, write, replace = duplicate.confirm, sets._write, sets.replace
    full = case.startswith('full-')
    reject = case in REJECTED or case in ('double', 'full-double')

    def on_prepare(*args):
        value = prepare(*args)
        events.append('prepared' if value else 'rejected')
        return value

    def on_finish(*args, **kwargs):
        native = kwargs.get('native', args[5] if len(args) > 5 else False)
        events.append('native' if native else 'retry')
        state['inherited' if native else 'retry'] = snapshot()
        if full:
            assert native
            kwargs['native'] = False
        result = finish(*args, **kwargs)
        if isinstance(result, dict):
            events.append('plan')
            if case == 'forged':
                # The proposal is internally valid but substitutes unrelated point IDs.
                # Readback must compare it with the native pairs, not with itself.
                rebuilt = json.loads(result['proposal'])
                token, = (t for t, row in rebuilt.items() if row['domain'] == 'POINT')
                record = rebuilt[token]
                key = evidence.storage(token, record)
                size = record['total']
                first = 150
                mask = evidence._mask(range(size), range(first, first + record['parts']['POINT']['count']))
                record['parts']['POINT'] = evidence._encode(range(size), mask)
                record['digest'] = evidence._seal(key, record)
                if 'storage' in record:
                    record['binding'] = evidence.binding(token, record)
                evidence.validate(token, record)
                result['proposal'] = json.dumps(rebuilt)
                events.append('forged')
        else:
            events.append('done' if result is True else 'failed')
        return result

    def on_confirm(*args, **kwargs):
        events.append('confirm')
        state['tentative'] = snapshot()
        status = confirm(*args, **kwargs)
        events.append('status=' + str(status) if type(status) is int else 'invalid-status')
        if case == 'late':
            return None  # Lost native return value after a successful publication.
        return status

    def on_changes(*args, **kwargs):
        if case == 'rebuild' and 'reject' not in events:
            events.append('reject')
            raise ValueError('Injected first readback refusal')
        events.append('validate')
        return changes(*args, **kwargs)

    def on_commit(*args, **kwargs):
        events.append('commit')
        state['restored'] = snapshot()
        return commit(*args, **kwargs)

    def on_replace(changes):
        result = replace(changes)
        if case == 'full-late':
            raise RuntimeError('Result lost after commit')
        return result

    def on_write(owner, key, value):
        if reject and 'attempt' in state:
            assert value.encode('utf8') == before[2]
            events.append('restore')
            if case in RETAINED:
                raise RuntimeError('Injected failure to restore the original value')
            return write(owner, key, value)
        events.append('write')
        if reject:
            state['attempt'] = owner == obj and key == groups.DIRECTORY and value != getattr(owner, key)
            if case == 'silent':
                return
            if case in ('postwrite', 'double', 'full-double'):
                write(owner, key, value)
            raise ValueError('Injected RNA field rejection')
        return write(owner, key, value)

    with ExitStack() as stack:
        for module, name, fn in ((duplicate, 'prepare', on_prepare), (duplicate, 'finish', on_finish),
                                 (duplicate, '_changes', on_changes), (duplicate, '_commit', on_commit),
                                 (duplicate, 'confirm', on_confirm),
                                 (sets, '_write', on_write), (sets, 'replace', on_replace)):
            stack.enter_context(patch.object(module, name, fn))
        assert bpy.ops.mesh.duplicate('EXEC_DEFAULT', False) == {'FINISHED'}
    after, new_artist = snapshot(), artist()
    log(case=case, events=events, end=after[0], hashes=hashes(after),
        captured={name: hashes(s) for name, s in state.items() if name != 'attempt'})
    if case == 'invalid':
        assert events == ['rejected'], events
        inherited(before, after, old_artist, new_artist)
        return count
    inherited(before, state['inherited'], old_artist, new_artist)
    if case in ('rebuild', 'storage', 'forged', *REJECTED):
        assert 'tentative' in state, events
        tentative = state['tentative']
        assert tentative[2] == before[2]
        for name, raw in before[1].items():
            assert tentative[1][name].startswith(raw)
            assert tentative[1][name] != state['inherited'][1][name], name
    planned = ['prepared', 'native', 'plan', 'confirm']
    if case in REJECTED:
        restored = ['restore'] if case == 'postwrite' else []
        assert events == planned + ['validate', 'write', *restored, 'status=-1'], events
        assert state['attempt'] and after == state['inherited']
        return count
    rows = {row[0]: row[4] for row in groups._read(obj)}
    assert rows.keys() == records.keys() and after[2] != before[2]
    if case in RETAINED:
        if full:
            restored = ['restore'] if case == 'full-double' else []
            assert events == ['prepared', 'native', 'commit', 'validate', 'write', *restored, 'failed'], events
            assert len(after[1]) == 6 and before[1].keys() <= after[1].keys()
            for token, record in rows.items():
                assert record['storage'] != records[token].get('storage', token)
        else:
            suffix = ['restore', 'status=-1'] if case == 'double' else ['status=1']
            assert events == planned + ['validate', 'write', *suffix], events
            assert after[1] == state['tentative'][1]
        assert all(after[1][name].startswith(raw) for name, raw in before[1].items())
    elif case == 'storage':
        assert events == planned + ['validate', 'write', 'status=1'], events
        for token, record in rows.items():
            previous = records[token]
            assert record['storage'] == previous['storage'] != token
            assert record['binding'] == evidence.binding(token, record) != previous['binding']
        assert after[1].keys() == before[1].keys()
        assert all(after[1][name].startswith(raw) for name, raw in before[1].items())
    else:
        expected = ['prepared', 'native']
        if case in ('rebuild', 'forged'):
            if case == 'forged':
                planned.insert(3, 'forged')
            expected = planned + ['reject' if case == 'rebuild' else 'validate', 'status=0', 'retry']
            assert state['retry'] == state['inherited']
        assert events == expected + ['commit', 'validate', 'write', 'done'], events
        assert state['restored'] == state['inherited']
        for token, record in rows.items():
            assert record['storage'] != records[token].get('storage', token)
            assert record['binding'] == evidence.binding(token, record)
        assert not any(name in after[1] for name in before[1] if name.startswith('.axm_'))
    check_records(count + 1)
    return count + 1


TARGET = setup()
plan = CASES if case == 'all' else ('rebuild', 'storage') if case == 'storage' else (case,)
count = 1
check_records(count)
for current in plan:
    if len(plan) > 1 and current in RETAINED:
        TARGET = setup()
        count = 1
        check_records(count)
    count = trial(current, count)
    if current in REJECTED and 'invalid' in plan:
        # The native operator intentionally retains geometry after metadata rejection.
        # Remove only that uncommitted suffix before the invalid-input case.
        bm = mesh()
        bm.verts.index_update()
        copies = [v for v in bm.verts if v.select]
        assert [v.index for v in copies] == list(range(len(bm.verts) - 4, len(bm.verts)))
        bmesh.ops.delete(bm, geom=copies, context='VERTS')
        bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=True)
        check_records(count)
with (ROOT / 'result.json').open('x', encoding='utf8') as out:
    json.dump(dict(passed=True, cases=plan), out)
print('SPARSE_GUARD_OK', plan, flush=True)
