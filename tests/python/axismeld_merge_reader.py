# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check installed AMMC1 writing, then exercise the reader separately on real center merges."""
import argparse
import hashlib
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()
MODULES = ('component_collapse', 'component_merge')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--workspace', action='store_true')
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment

    root = args.output.resolve()
    binary = args.blender.resolve(strict=True)
    assert not root.is_relative_to(binary.parent) and not args.output.is_symlink()
    root.mkdir(parents=True)
    if args.workspace:
        (root / 'modules').mkdir()
        for name in MODULES:
            source = SCRIPT.parents[2] / 'scripts/modules/axismeld' / (name + '.py')
            shutil.copyfile(source, root / 'modules' / source.name)
    report = {}
    stages = ('create', 'reopen', 'reversed', 'negative', 'triangles')
    if not args.workspace:
        stages = ('native', *stages)
    for stage in stages:
        work = root / stage
        work.mkdir()
        cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
        log = work / 'events.log'
        with log.open('xb') as stream:
            rc = subprocess.run(cmd, env=isolated_environment(work), cwd=work, stdout=stream,
                                stderr=subprocess.STDOUT, timeout=120)
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1300:])
        assert not rc.returncode and data.rstrip().endswith(b'Blender quit') and b'READER_OK' in data
        assert b'Traceback' not in data and b'Not freed memory blocks' not in data
        result = json.loads((work / 'checks.json').read_text(encoding='utf8'))
        modules = result.pop('modules')
        assert report.setdefault('modules', modules) == modules
        report[stage] = result
    assert report['create'] == report['reopen']
    if not args.workspace:
        assert report['native']['verified'] == report['create']
    report['binary'] = hashlib.sha256(binary.read_bytes()).hexdigest()
    report['passed'] = True
    (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')


if not __debug__:
    raise SystemExit('Use Python assertions')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import axismeld
import bmesh
import bpy

C = bpy.context
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
BASE = WORK.parent / 'modules'
FILE = WORK.parent / 'simulated.blend'
if BASE.is_dir():
    axismeld.__path__.insert(0, str(BASE))
    for name in MODULES:
        module = importlib.reload(importlib.import_module('axismeld.' + name))
        assert Path(module.__file__).resolve() == BASE / (name + '.py')
from axismeld import component_collapse as collapse, component_evidence as evidence, component_merge as merge
from axismeld import component_sets as sets, component_tracking as tracking, set_management

A, B, FAR = (-1, -1, -1), (-1, -1, 1), (1, 1, 1)
MID = (-1, -1, 0)
SIDE = (A, B, (-1, 1, -1), (-1, 1, 1))
RIM = (A, (-1, 1, -1))
KINDS = ('POINT', 'EDGE', 'FACE')
GROUPS = {
    'baseB': {'POINT': (B,)},
    'sharedA': {'POINT': (A,)},
    'sharedB': {'POINT': (B,)},
    'both': {'POINT': (A, B)},
    'bothFar': {'POINT': (A, B, FAR)},
    'far': {'POINT': (FAR,)},
    'mixedA': {'POINT': (A, FAR), 'EDGE': (RIM,), 'FACE': (SIDE,)},
    'mixedB': {'POINT': (B, FAR), 'EDGE': (RIM,), 'FACE': (SIDE,)},
    'mixedFar': {'POINT': (FAR,), 'EDGE': (RIM,), 'FACE': (SIDE,)},
    'lostEdge': {'POINT': (A, B), 'EDGE': ((A, B),)},
    'ownA': {'POINT': (A,)},
    'ownBoth': {'POINT': (A, B)},
    'edge': {'EDGE': (RIM,)},
    'loserFar': {'POINT': (B, FAR)},
}


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def geometry(elem):
    if isinstance(elem, bmesh.types.BMVert):
        return tuple(elem.co)
    return tuple(sorted(tuple(v.co) for v in elem.verts))


def seq(bm, kind):
    return (bm.verts, bm.edges, bm.faces)[KINDS.index(kind)]


def flags(bm):
    return (tuple(C.tool_settings.mesh_select_mode), tuple((type(v).__name__, v.index) for v in bm.select_history),
            bm.faces.active.index if bm.faces.active else None,
            tuple(bytes(v.select | (v.hide << 1) for v in group) for group in (bm.verts, bm.edges, bm.faces)))


def note(token, record, a, b):
    payload = '/'.join(map(str, ('AMMC1', token, record.get('owner', token), record['total'],
                                 record['topology'], record['digest'], a, b)))
    return ['AMMC1', a, b, hashlib.md5(payload.encode('ascii')).hexdigest()]


def code(v, layer):
    x, y, z = v[layer]
    assert x.is_integer() and y.is_integer() and x*x + y*y + 1 == z
    return int(x + 2048) + (int(y + 2048) << 12)


def install(records):
    setattr(C.edit_object, sets.DIRECTORY, sets._encode(records))


def build(reverse=False, triangular=False, native=False):
    assert bpy.ops.mesh.primitive_cube_add(size=2) == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bm = mesh()
    if triangular:
        faces = [f for f in bm.faces if {A, B} <= set(geometry(f))]
        bmesh.ops.triangulate(bm, faces=faces)
    records = []
    groups = {'baseB': GROUPS['baseB'], 'sharedA': GROUPS['sharedA']} if triangular else GROUPS
    for i, (label, parts) in enumerate(groups.items(), 1):
        token = f'{i:02x}' * 16
        selection = {d: [j for j, elem in enumerate(seq(bm, d)) if geometry(elem) in wanted]
                     for d, wanted in parts.items()}
        assert all(len(selection[d]) == len(parts[d]) for d in parts)
        candidates = () if label.startswith('own') else [(row[0], row[4]) for row in records]
        record = evidence.capture(bm, token, selection, candidates)
        assert record['version'] == (1 if label.startswith('own') or label == 'baseB' else 2)
        records.append([token, label, 0, 1, record])

    # Base POINT is selected-first. A is the smaller native ordinal only in the first trial.
    order = [B, A] if reverse else [A, B]
    rest = sorted(geometry(v) for v in bm.verts if geometry(v) not in order)
    bm.verts.sort(key=lambda v: (order + rest).index(geometry(v)))
    bm.verts.index_update()
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, False, False)
    pair = [v for v in bm.verts if geometry(v) in order]
    assert [geometry(v) for v in pair] == order
    for v in reversed(pair):
        v.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=True)
    for token, label, _, _, record in records:
        if 'POINT' not in groups[label]:
            continue
        owner = record.get('owner', token)
        layer = bm.verts.layers.float_vector.get(tracking.layer_names(owner, 'POINT')[0])
        a, b = (code(v, layer) for v in pair)
        record['mergeCenter'] = note(token, record, a, b)
    # Only the native test exposes a directory to the writer. Simulations run in fresh processes.
    assert not sets._read(C.edit_object)
    if native:
        original = json.loads(json.dumps(records))
        for row in original:
            row[4].pop('mergeCenter', None)
        install(original)
        assert sets._read(C.edit_object) == original
    before = len(bm.verts), len(bm.edges), len(bm.faces)
    assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    bm = mesh()
    if native:
        written = sets._read(C.edit_object)
        assert written == records, [(r[1], r[4].get('mergeCenter')) for r in written]
        assert sum('mergeCenter' in row[4] for row in written) == 13
    else:
        assert not sets._read(C.edit_object)
    after = len(bm.verts), len(bm.edges), len(bm.faces)
    assert tuple(a-b for a, b in zip(before, after)) == ((1, 3, 2) if triangular else (1, 1, 0))
    for group in (bm.verts, bm.edges, bm.faces):
        group.index_update()
        group.sort(key=lambda item: -item.index)
    bm.normal_update()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=True)
    if not native:
        install(records)
        if not triangular and hasattr(C.edit_object.data, 'axismeld_merge_proof'):
            lines = {f"{r.get('owner', key)}/{r['mergeCenter'][1]}/{r['mergeCenter'][2]}"
                     for key, _, _, _, r in records if 'mergeCenter' in r}
            C.edit_object.data.axismeld_merge_proof = 'AMMP1:0:' + ','.join(sorted(lines))


def rejected(fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except tracking.TrackingError:
        return
    raise AssertionError('unexpected proof')


def cancel(token):
    bm = mesh()
    previous = flags(bm)
    try:
        sets.recall(C, token)
    except set_management.SetError as exc:
        assert str(exc) == 'TOPOLOGY'
    else:
        raise AssertionError('unexpected selection')
    assert flags(bm) == previous


def verify(winner):
    bm = mesh()
    summary = {}
    for token, label, _, _, record in sets._read(C.edit_object):
        parts = GROUPS[label]
        pts = set(parts.get('POINT', ()))
        missing = pts & {A, B}
        if missing:
            rejected(merge.resolve, bm, token, record, inherit=False)
        if (missing and winner not in missing) or label == 'lostEdge':
            cancel(token)
            summary[label] = 'rejected'
            continue
        expected = {}
        for domain, members in parts.items():
            if domain == 'POINT':
                expected[domain] = sorted((pts - missing) | ({MID} if missing else set()))
            else:
                expected[domain] = sorted(tuple(sorted({MID if v in (A, B) else v for v in item}))
                                          for item in members)
        selected = sets.members(C, token)[C.edit_object]
        actual = {}
        for domain, indices in selected.items():
            elements = seq(bm, domain)
            elements.ensure_lookup_table()
            actual[domain] = sorted(geometry(elements[i]) for i in indices)
        assert actual == expected, (label, actual, expected)
        assert sets.recall(C, token) == 0
        if set(parts) == {'POINT'}:
            assert sorted(geometry(v) for v in bm.verts if v.select) == expected['POINT']
        summary[label] = actual
    assert set(summary) == set(GROUPS)
    return summary


def negatives():
    build()
    bm = mesh()
    records = sets._read(C.edit_object)
    by_name = {row[1]: row for row in records}
    token, _, _, _, record = by_name['sharedA']
    valid = record.pop('mergeCenter')
    tag, a, b, checksum = valid
    install(records)
    cancel(token)
    cases = {
        'wrong_version': ['AMMC2', a, b, checksum],
        'short': [tag, a, b],
        'extra': valid + [None],
        'unrecognized': {'proof': valid},
        'string': ''.join(map(str, valid)),
        'null': None,
        'checksum': [tag, a, b, '0' * 32],
        'uppercase': [tag, a, b, checksum.upper()],
        'number': [tag, a, b, 123],
        'nonascii': [tag, a, b, chr(0x4e2d) * 32],
        'unordered': [tag, b, a, checksum],
        'repeated': note(token, record, a, a),
        'outside': note(token, record, a, 1 << 24),
        'negative': note(token, record, -1, b),
        'bool': note(token, record, False, b),
        'float': note(token, record, float(a), b),
        'other_pair': note(token, record, (a + 1) % (1 << 24), b),
        'token': by_name['sharedB'][4]['mergeCenter'],
        'owner': note(token, dict(record, owner=token), a, b),
        'digest': note(token, dict(record, digest='f' * 64), a, b),
        'graph': note(token, dict(record, topology='f' * 64), a, b),
        'total': note(token, dict(record, total=9), a, b),
    }
    for label, value in cases.items():
        record['mergeCenter'] = value
        install(records)
        cancel(token)
    record['mergeCenter'] = valid
    for label in ('edge', 'mixedFar', 'far'):
        by_name[label][4]['mergeCenter'] = ['unknown']
    install(records)
    with patch.object(collapse.hashlib, 'md5', side_effect=ValueError('disabled')):
        cancel(token)
        cancel(by_name['both'][0])
        for label in ('edge', 'mixedFar', 'far'):
            assert sets.recall(C, by_name[label][0]) == 0

    # A damaged private parent still cancels the entire mixed group, even with a valid point field.
    mixed = by_name['mixedA']
    parent = bm.edges.layers.int.get(tracking.layer_names(mixed[0], 'EDGE')[1])
    edge = next(e for e in bm.edges if e[parent])
    edge[parent] = 0
    cancel(mixed[0])
    edge[parent] = 1
    assert sets.recall(C, mixed[0]) == 0

    # Even a correctly checksummed note must not be read until the unique inverse has succeeded.
    witness = bm.faces.layers.int.get(merge.extrusion.layer_name(record['owner']))
    face = next(iter(bm.faces))
    old = face[witness]
    face[witness] = 0
    with patch.object(collapse, '_winner', side_effect=AssertionError('premature use')):
        cancel(token)
    face[witness] = old
    assert sets.recall(C, token) == 0
    return dict(malformed=sorted(cases), absent=True, disabled=True, brokenParent=True, proofFirst=True)


def suite():
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
    C.preferences.use_preferences_save = False
    C.preferences.edit.use_global_undo = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    stage = sys.argv[-1]
    if stage == 'native':
        build(native=True)
        actual = verify(A)
        original = sets._read(C.edit_object)
        fields = {row[1]: row[4].pop('mergeCenter', None) for row in original}
        install(original)
        assert sets._read(C.edit_object) == original
        cancel(next(row[0] for row in original if row[1] == 'sharedA'))
        results = dict(fields=fields, verified=actual, removedThenRejected=True)
    elif stage == 'negative':
        results = negatives()
    elif stage == 'triangles':
        build(triangular=True)
        with patch.object(collapse, '_winner', side_effect=AssertionError('lost face')):
            for row in sets._read(C.edit_object):
                cancel(row[0])
        results = dict(rejected=True)
    else:
        if stage == 'reopen':
            assert bpy.ops.wm.open_mainfile(filepath=str(FILE), load_ui=False, use_scripts=False) == {'FINISHED'}
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        else:
            build(reverse=stage == 'reversed')
        results = verify(B if stage == 'reversed' else A)
        if stage == 'create':
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            assert bpy.ops.wm.save_as_mainfile(filepath=str(FILE)) == {'FINISHED'}
    results['modules'] = {m.__name__: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
                          for m in (collapse, merge, evidence, sets)}
    (WORK / 'checks.json').write_text(json.dumps(results, indent=2), encoding='utf8')
    print('READER_OK', stage)


suite()
