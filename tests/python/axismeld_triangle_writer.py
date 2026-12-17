# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Audit native ordered CENTER evidence on closed meshes losing one or two triangles."""

import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

SCRIPT = Path(__file__).resolve()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf8')


def read(path):
    return json.loads(path.read_text(encoding='utf8'))


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    options = parser.add_mutually_exclusive_group()
    options.add_argument('--writer-only', action='store_true')
    options.add_argument('--expect-legacy', action='store_true')
    options.add_argument('--legacy', type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment

    root = args.output.resolve()
    binary = args.blender.resolve(strict=True)
    jobs = [(name, binary) for name in ('write', 'reopen', 'negative')]
    if args.legacy:
        old = args.legacy.resolve(strict=True)
        assert sha(old) != sha(binary)
        jobs.extend([('legacy', old), ('upgrade', binary)])
    assert all(not root.is_relative_to(exe.parent) for _, exe in jobs)
    root.mkdir(parents=True)
    mode = 'baseline' if args.expect_legacy else 'writer' if args.writer_only else 'complete'
    report = dict(passed=False, script=sha(SCRIPT), mode=mode, stages={}, files={})
    try:
        for name, exe in jobs:
            work = root / name
            work.mkdir()
            log = work / 'events.log'
            cmd = [str(exe), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
                   '--threads', '1', '--python-exit-code', '1', '--python', str(SCRIPT), '--', mode, name]
            with log.open('xb') as stream:
                status = subprocess.run(cmd, cwd=work, env=isolated_environment(work), stdout=stream,
                                        stderr=subprocess.STDOUT, timeout=240)
            data = log.read_bytes()
            sys.stdout.buffer.write(data[-1300:])
            assert not status.returncode and b'TRIANGLE_WRITER_PASS' in data and data.rstrip().endswith(b'Blender quit')
            assert b'Traceback' not in data and b'Not freed memory blocks' not in data
            assert all(sha(root / key) == value for key, value in report['files'].items())
            report['files'].update({p.name: sha(p) for p in root.glob('*.blend')})
            report['stages'][name] = dict(binary=sha(exe), checks=read(work / 'checks.json'))
        assert sha(SCRIPT) == report['script']
        report['passed'] = True
    finally:
        dump(root / 'result.json', report)


if not __debug__:
    raise SystemExit('Enable assertions')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import bmesh
from axismeld import component_evidence as evidence, component_local, component_sets as sets, set_management

C = bpy.context
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
ROOT = WORK.parent
MODE, STAGE = sys.argv[-2:]
BASELINE = MODE == 'baseline'
A, B, M = (-1, -1, -1), (-1, -1, 1), (-1, -1, 0)
F, G = (1, 1, 1), (1, 1, -1)
CENTER, TRIANGLE = 'mergeCenter', 'mergeTriangle'
DIR = 'axismeld_component_sets'
USER = 'AMCS1:artist-owned'
CHECKS = dict(provider=sha(Path(sets.__file__)), cases={})
assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
assert Path(sets.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent)
C.preferences.use_preferences_save = False
assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))


def note(label, info):
    print('TRIANGLE', label, info, flush=True)
    CHECKS['cases'][label] = info
    dump(WORK / 'checks.json', CHECKS)


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}


def bm():
    return bmesh.from_edit_mesh(C.edit_object.data)


def raw():
    return getattr(C.edit_object, DIR)


def rows():
    assert raw().startswith('AMCS1:')
    return json.loads(raw()[6:])


def replace(records):
    setattr(C.edit_object, DIR, 'AMCS1:' + json.dumps(records, separators=(',', ':'), ensure_ascii=False))


def save(name):
    path = ROOT / (name + '.blend')
    assert not path.exists()
    mode('OBJECT')
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}


def load(name):
    path = ROOT / (name + '.blend')
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert Path(bpy.data.filepath).resolve() == path
    mode('EDIT')


def geo(elem):
    if isinstance(elem, bmesh.types.BMVert):
        return tuple(elem.co)
    return tuple(sorted(tuple(v.co) for v in elem.verts))


def elements(mesh):
    return dict(POINT=mesh.verts, EDGE=mesh.edges, FACE=mesh.faces)


def sizes():
    return [len(seq) for seq in elements(bm()).values()]


def layers():
    return [sorted(getattr(seq.layers, attr).keys()) for seq in elements(bm()).values()
            for attr in ('int', 'float', 'float_vector')]


def user():
    assert C.edit_object[DIR] == C.edit_object.data[DIR] == USER
    mesh = bm()
    assert all(v[mesh.verts.layers.float[DIR]] == 37.0 for v in mesh.verts)


def fixture(k):
    if C.edit_object:
        mode('OBJECT')
    assert bpy.ops.mesh.primitive_cube_add(size=2, location=(0, 0, 0)) == {'FINISHED'}
    obj = C.object
    obj[DIR] = obj.data[DIR] = USER
    attr = obj.data.attributes.new(DIR, 'FLOAT', 'POINT')
    for entry in attr.data:
        entry.value = 37.0
    mode('EDIT')
    mesh = bm()
    faces = [face for face in mesh.faces if {A, B} <= set(geo(face))]
    assert len(faces) == 2
    if k:
        bmesh.ops.triangulate(mesh, faces=faces[:k])
    assert sizes() == [8, 12 + k, 6 + k]
    assert all(e.is_contiguous and e.is_manifold for e in mesh.edges)
    lost = [geo(f) for f in mesh.faces if len(f.verts) == 3 and {A, B} <= set(geo(f))]
    assert len(lost) == k
    adjacent = next(geo(f) for f in mesh.faces if A in geo(f) and geo(f) not in lost)
    groups = {
        'v1B': {'POINT': [B]}, 'pointA': {'POINT': [A]}, 'pointB': {'POINT': [B]},
        'both': {'POINT': [A, B]}, 'edge': {'EDGE': [tuple(sorted((F, G)))]},
        'gone': {'EDGE': [(A, B)]}, 'face': {'FACE': [adjacent]},
        'mixed': {'POINT': [F], 'EDGE': [tuple(sorted((F, G)))], 'FACE': [adjacent]},
        'noPoint': {'EDGE': [tuple(sorted((F, G)))], 'FACE': [adjacent]},
        'v1Edge': {'EDGE': [tuple(sorted((F, G)))]}, 'v1Face': {'FACE': [adjacent]}}
    for i, face in enumerate(lost):
        third, = set(face) - {A, B}
        groups['lost' + str(i)] = {'FACE': [face]}
        for name, point in [('A', A), ('B', B)]:
            groups[name + str(i)] = {'EDGE': [tuple(sorted((point, third)))]}
    records = []
    for name, group in groups.items():
        token = set_management.new_token()
        selected = {domain: [i for i, el in enumerate(elements(mesh)[domain]) if geo(el) in items]
                    for domain, items in group.items()}
        assert all(len(indices) == len(group[d]) for d, indices in selected.items())
        prior = [] if name.startswith('v1') else [(records[0][0], records[0][4])]
        record = evidence.capture(mesh, token, selected, prior)
        component_local.stamp(mesh, token, record, selected)
        assert record['version'] == (2 if prior else 1)
        assert record['witness'] == 6 + k and record['shape'] == [12 + k, 6 + k, True]
        assert record.get('owner', token) == (prior[0][0] if prior else token)
        assert CENTER not in record and TRIANGLE not in record
        if name == 'mixed':
            record['group'] = 'MIXED'
            if k and not BASELINE:
                record['origin'] = token
        records.append([token, name, 0, 1, record])
    replace(records)
    bmesh.update_edit_mesh(obj.data)
    assert sets._read(obj) == records
    user()
    save('seed' + str(k))


def select(points, scramble=False):
    C.tool_settings.mesh_select_mode = (True, False, False)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    mesh = bm()
    if scramble:
        for domain, seq in elements(mesh).items():
            seq.index_update()
            if domain == 'POINT':
                ranks = {p: i - len(points) for i, p in enumerate(points)}
                seq.sort(key=lambda v: ranks.get(geo(v), v.index))
            else:
                seq.sort(key=lambda el: -el.index)
            seq.index_update()
    for p in reversed(points):
        v, = [v for v in mesh.verts if geo(v) == p]
        v.select_set(True)
        mesh.select_history.add(v)
    mesh.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data)
    assert tuple(geo(v) for v in mesh.select_history) == tuple(reversed(points))
    if scramble:
        assert tuple(geo(v) for v in mesh.verts if v.select) == points


def pack(vec):
    x, y, z = vec
    assert x.is_integer() and y.is_integer() and -2048 <= x < 2048 and -2048 <= y < 2048
    assert z == x*x + y*y + 1
    return int(x + 2048) | (int(y + 2048) << 12)


def snapshot(k):
    records = rows()
    mesh = bm()
    pair = [v for v in mesh.verts if v.select]
    assert len(pair) == 2
    vectors = {}
    for token, _, _, _, record in records:
        owner = record.get('owner', token)
        layer = mesh.verts.layers.float_vector['.axm_' + owner + '_p']
        vectors[owner] = [list(v[layer]) for v in pair]
    return dict(k=k, before=records, size=sizes(), vectors=vectors, layers=layers())


def verify(info, baseline=False):
    k, vectors = info['k'], info['vectors']
    assert [x - y for x, y in zip(info['size'], sizes())] == [1, 1 + k, k]
    mesh = bm()
    assert all(e.is_manifold and e.is_contiguous for e in mesh.edges)
    center, = [v for v in mesh.verts if geo(v) == M]
    for owner, values in vectors.items():
        layer = mesh.verts.layers.float_vector['.axm_' + owner + '_p']
        assert list(center[layer]) == [(x+y)/2 for x, y in zip(*values)]
    current = rows()
    seen = 0
    for prior, row in zip(info['before'], current, strict=True):
        token, name, _, _, record = row
        owner = record.get('owner', token)
        marked = not baseline if k else (record['domain'] == 'POINT' or 'POINT' in record.get('parts', {}))
        if marked:
            field, tag = (TRIANGLE, 'AMMT1') if k else (CENTER, 'AMMC1')
            a, b = map(pack, vectors[owner])
            assert a != b
            payload = f"{tag}/{token}/{owner}/{record['total']}/{record['topology']}/{record['digest']}/{a}/{b}"
            expected = [tag, a, b, hashlib.md5(payload.encode('ascii')).hexdigest()]
            actual = record.pop(field, None)
            assert actual == expected and all(type(v) is int for v in actual[1:3]), (name, actual, expected)
            seen += 1
        assert row == prior, (name, row, prior)
    assert layers() == info['layers']
    user()
    return seen



def flags():
    mesh = bm()
    return (tuple(C.tool_settings.mesh_select_mode), tuple(geo(el) for el in mesh.select_history),
            geo(mesh.faces.active) if mesh.faces.active else None,
            tuple(tuple((el.select, el.hide) for el in seq) for seq in elements(mesh).values()))


def reject(token):
    before = flags()
    try:
        sets.recall(C, token)
    except set_management.SetError as exc:
        assert str(exc) == 'TOPOLOGY', exc
    else:
        raise AssertionError(('false positive', token))
    assert flags() == before


def readback(reverse, *, old=False):
    table = {name: token for token, name, _, _, _ in rows()}
    win, lose = ('B', 'A') if reverse else ('A', 'B')
    if old:
        reject(table['point' + win])
        return
    for name in ('point' + lose, 'gone', 'lost0', lose + '0'):
        reject(table[name])
    for name in ('point' + win, 'both', 'mixed', 'noPoint', 'v1Edge', 'v1Face', win + '0'):
        members = sets.members(C, table[name])[C.edit_object]
        mesh = bm()
        resolved = {}
        for kind, values in members.items():
            seq = elements(mesh)[kind]
            seq.ensure_lookup_table()
            resolved[kind] = [geo(seq[i]) for i in values]
        if name in ('point' + win, 'both'):
            assert resolved == {'POINT': [M]}
        if name == 'mixed':
            assert resolved['POINT'] == [F]
        if name in ('mixed', 'noPoint', 'v1Edge'):
            assert resolved['EDGE'] == [tuple(sorted((F, G)))]
        if name in ('mixed', 'noPoint', 'v1Face'):
            assert len(resolved['FACE']) == 1 and M in resolved['FACE'][0]
        if name == win + '0':
            assert M in resolved['EDGE'][0]
        assert sets.recall(C, table[name]) == 0


def merge_case(k, reverse, shared=False):
    label = 'shared' if shared else f'k{k}-{int(reverse)}'
    load('seed' + str(k))
    if shared:
        mode('OBJECT')
        obj = C.object
        twin = obj.copy()
        C.scene.collection.objects.link(twin)
        twin.select_set(False)
        assert twin.data == obj.data
        saved = getattr(twin, DIR)
        mode('EDIT')
        assert C.edit_object == obj and len(C.objects_in_mode) == 1
    select((B, A) if reverse else (A, B), True)
    info = snapshot(k)
    before = raw()
    assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    seen = verify(info, BASELINE)
    if k and BASELINE:
        assert before == raw()
    if shared:
        assert getattr(twin, DIR) == saved
        mode('OBJECT')
        obj.select_set(False)
        twin.select_set(True)
        C.view_layer.objects.active = twin
        mode('EDIT')
        assert C.edit_object == twin and raw() == saved
        readback(reverse, old=True)
        note(label, dict(marked=seen, unedited='unchanged and refused'))
        return
    info['directory'] = raw()
    dump(ROOT / (label + '.json'), info)
    note(label, dict(marked=seen, count=len(rows()), before=info['size'], after=sizes()))
    save(label)


def reopen(k, reverse):
    label = f'k{k}-{int(reverse)}'
    info = read(ROOT / (label + '.json'))
    load('retained' if STAGE == 'upgrade' else label)
    assert raw() == info['directory']
    seen = verify(info, BASELINE)
    if k and MODE != 'writer':
        readback(reverse, old=BASELINE or STAGE == 'legacy')
    if STAGE == 'legacy':
        save('retained')
    note(label, dict(marked=seen, count=len(info['before'])))


def negative(case):
    load('seed1')
    mesh = bm()
    table = rows()
    if case in ('rank', 'bad_vector', 'missing_w', 'missing_p', 'wrong_domain'):
        for owner in {row[4].get('owner', row[0]) for row in table}:
            point, rank = '.axm_' + owner + '_p', '.axm_' + owner + '_w'
            points, ranks = mesh.verts.layers.float_vector, mesh.faces.layers.int
            if case == 'rank':
                layer = ranks[rank]
                for f in mesh.faces:
                    f[layer] = 1
            elif case == 'bad_vector':
                first = next(iter(mesh.verts))
                first[points[point]].z += 8
            elif case == 'missing_w':
                ranks.remove(ranks[rank])
            else:
                points.remove(points[point])
                if case == 'wrong_domain':
                    mesh.faces.layers.float_vector.new(point)
    elif case in ('shape', 'witness', 'topology', 'mismatch', 'wrong_total', 'open_flag'):
        for *_, record in table:
            if case == 'mismatch':
                record['shape'][0] += 1
            elif case == 'open_flag':
                record['shape'][2] = False
            elif case == 'wrong_total':
                record['total'] += 1
            else:
                record.pop(case)
        replace(table)
    elif case in ('future', 'unknown', 'duplicate', 'origin', 'broken_old'):
        if case == 'duplicate':
            table[-1][0] = table[0][0]
        elif case == 'unknown':
            table[-1][4]['futureMarker'] = 'preserve'
        elif case == 'origin':
            table[-1][4]['origin'] = True
        elif case == 'broken_old':
            table[-1][4][CENTER] = ['AMMC1', 1, 1, 'f'*32]
        else:
            table[-1][4][TRIANGLE] = ['AMMT2', 2, 5, 'a'*32]
        replace(table)
    elif case == 'flip':
        next(f for f in mesh.faces if {A, B} <= set(geo(f))).normal_flip()
    elif case == 'open':
        face = next(f for f in mesh.faces if {A, B} <= set(geo(f)) and len(f.verts) == 4)
        mesh.faces.remove(face)
    method = case if case in ('FIRST', 'LAST', 'CURSOR') else 'CENTER'
    if method == 'CURSOR':
        C.scene.cursor.location = M
    select((A, F) if case == 'diagonal' else (A, B, F) if case == 'three' else (A, B))
    before, count = raw(), sizes()
    assert bpy.ops.mesh.merge(type=method) == {'FINISHED'}
    assert sizes()[0] < count[0] and raw() == before, case
    user()
    note(case, dict(before=count, after=sizes(), unchanged=True))


def tampered():
    load('k1-0')
    original = rows()
    item = next(i for i, row in enumerate(original) if row[1] == 'pointA')
    token = original[item][0]
    for case in ('order', 'digest', 'missing', 'old', 'transplant'):
        table = deepcopy(original)
        target = table[item][4]
        field = target[TRIANGLE]
        if case == 'order':
            field[1], field[2] = field[2], field[1]
        elif case == 'digest':
            field[3] = '0'*32 if field[3] != '0'*32 else '1'*32
        elif case == 'missing':
            del target[TRIANGLE]
        elif case == 'old':
            target[CENTER] = ['AMMC1', *field[1:]]
        else:
            target[TRIANGLE] = table[-1][4][TRIANGLE]
        replace(table)
        reject(token)
        note('tamper-' + case, 'refused without selection changes')
    replace(original)
    assert sets.recall(C, token) == 0


def next_generation(k):
    # Repeated edits may coexist with an untouched older record, in either direction.
    load(f'k{k}-0')
    mesh = bm()
    old = rows()
    if k:
        edge = next(e for e in mesh.edges if F in geo(e) and G in geo(e))
    else:
        edge = next(e for e in mesh.edges if any(len(f.verts) == 3 for f in e.link_faces))
    points = geo(edge)
    lost = sum(len(f.verts) == 3 for f in edge.link_faces)
    assert (lost == 0) == bool(k)
    select(points, True)
    token = set_management.new_token()
    part = {'POINT': [i for i, v in enumerate(mesh.verts) if v.select]}
    record = evidence.capture(mesh, token, part, [(row[0], row[4]) for row in old])
    assert record['version'] == 1 and record['total'] == 7
    component_local.stamp(mesh, token, record, part)
    replace(old + [[token, 'fresh', 0, 1, record]])
    bmesh.update_edit_mesh(C.edit_object.data)
    layer = mesh.verts.layers.float_vector['.axm_' + token + '_p']
    a, b = (pack(tuple(v[layer])) for v in mesh.verts if v.select)
    before = sizes()
    assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    assert [x - y for x, y in zip(before, sizes())] == [1, 1 + lost, lost]
    result = rows()
    assert result[:-1] == old
    current = result[-1][4]
    if not (lost and BASELINE):
        field, tag = (TRIANGLE, 'AMMT1') if lost else (CENTER, 'AMMC1')
        payload = f"{tag}/{token}/{token}/7/{record['topology']}/{record['digest']}/{a}/{b}"
        assert current.pop(field) == [tag, a, b, hashlib.md5(payload.encode('ascii')).hexdigest()]
    assert current == record
    note(f'next-generation-{k}', dict(kept=len(old), previousLoss=k, currentLoss=lost))


def repeat():
    load('k2-0')
    select((G, F), True)
    before, count = raw(), sizes()
    assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    assert sizes()[0] == count[0] - 1 and raw() == before
    note('repeat', dict(before=count, after=sizes(), unchanged=True))


if STAGE == 'write':
    for k in (0, 1, 2):
        fixture(k)
    for k in (0, 1, 2):
        for reverse in (False, True):
            merge_case(k, reverse)
    merge_case(1, True, shared=True)
elif STAGE == 'reopen':
    for k in (0, 1, 2):
        for reverse in (False, True):
            reopen(k, reverse)
elif STAGE == 'negative':
    for case in ('FIRST', 'LAST', 'CURSOR', 'diagonal', 'three', 'open', 'flip',
                 'shape', 'witness', 'topology', 'mismatch', 'wrong_total', 'open_flag',
                 'future', 'unknown', 'duplicate', 'origin', 'broken_old', 'rank', 'bad_vector',
                 'missing_w', 'missing_p', 'wrong_domain'):
        negative(case)
    repeat()
    next_generation(0)
    next_generation(2)
    if MODE == 'complete':
        tampered()
elif STAGE in ('legacy', 'upgrade'):
    reopen(2, True)
else:
    raise AssertionError(STAGE)
print('TRIANGLE_WRITER_PASS', STAGE, flush=True)
