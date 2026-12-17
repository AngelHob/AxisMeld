# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify closed triangle losses on actual CENTER operations in isolated Blender processes."""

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
MODULES = ('component_merge', 'component_collapse', 'component_triangle')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--workspace', action='store_true')
    parser.add_argument('--maya-reference', type=Path)
    args = parser.parse_args()
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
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
    stages = ['create', 'reopen', 'negative']
    if args.maya_reference:
        stages.append('plate')
        shutil.copyfile(args.maya_reference, root / 'reference.json')
    report = dict(simulated=args.workspace, binary=hashlib.sha256(binary.read_bytes()).hexdigest())
    for stage in stages:
        work = root / stage
        work.mkdir()
        cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage, str(fixtures)]
        log = work / 'events.log'
        with log.open('xb') as stream:
            result = subprocess.run(cmd, cwd=work, env=isolated_environment(work), stdout=stream,
                                    stderr=subprocess.STDOUT, timeout=120)
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1300:])
        assert not result.returncode and data.rstrip().endswith(b'Blender quit') and b'TRIANGLE_OK' in data
        assert b'Traceback' not in data and b'Not freed memory blocks' not in data
        rows = json.loads((work / 'checked.json').read_text(encoding='utf8'))
        modules = rows.pop('modules')
        assert report.setdefault('modules', modules) == modules
        report[stage] = rows
    assert report['create'] == report['reopen']
    report['passed'] = True
    (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')


if not __debug__:
    raise SystemExit('Assertions required')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import bmesh
import axismeld

C = bpy.context
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
BASE = WORK.parent / 'modules'
if BASE.is_dir():
    axismeld.__path__.insert(0, str(BASE))
    for name in MODULES:
        module = importlib.reload(importlib.import_module('axismeld.' + name))
        assert Path(module.__file__).resolve() == BASE / (name + '.py')
from axismeld import component_collapse as collapse, component_merge as merge, component_triangle as triangle
from axismeld import component_sets as sets, component_tracking as tracking, component_evidence as evidence
from axismeld import set_management


A, B, MID, FAR = (-1, -1, -1), (-1, -1, 1), (-1, -1, 0), (1, 1, 1)
FAIL = {'loser', 'farLoser', 'lost', 'dead', 'mixedDead', 'mixedLost', 'lose0', 'lose1',
        'wrongPair', 'lostWithWinner', 'coalescedDead'}


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def seq(bm, domain):
    return {'POINT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[domain]


def geometry(item):
    if isinstance(item, bmesh.types.BMVert):
        return tuple(item.co)
    return tuple(sorted(tuple(v.co) for v in item.verts))


def install(records):
    setattr(C.edit_object, sets.DIRECTORY, sets._encode(records))


def capture(groups):
    bm = mesh()
    records = []
    for i, (label, parts) in enumerate(groups.items(), 1):
        token = f'{i:02x}' * 16
        selected = {d: [j for j, e in enumerate(seq(bm, d)) if geometry(e) in items]
                    for d, items in parts.items()}
        assert all(len(selected[d]) == len(parts[d]) for d in parts)
        own = not records or label.startswith('own')
        candidates = [] if own else [(row[0], row[4]) for row in records]
        record = evidence.capture(bm, token, selected, candidates)
        assert record['version'] == (1 if own else 2)
        records.append([token, label, 0, 1, record])
    return records


def code(v, key):
    x, y, z = v[key]
    assert x.is_integer() and y.is_integer() and x*x + y*y + 1 == z
    return int(x + 2048) + (int(y + 2048) << 12)


def contract(records, endpoints, k):
    bm = mesh()
    C.tool_settings.mesh_select_mode = (True, False, False)
    bpy.ops.mesh.select_all(action='DESELECT')
    pair = [v for v in bm.verts if geometry(v) in endpoints]
    assert tuple(map(geometry, pair)) == endpoints
    for v in reversed(pair):
        v.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=True)
    assert not sets._read(C.edit_object)
    if not BASE.is_dir():
        install(records)
    for token, _, _, _, record in records:
        owner = record.get('owner', token)
        key = bm.verts.layers.float_vector.get(tracking.layer_names(owner, 'POINT')[0])
        a, b = (code(v, key) for v in pair)
        values = ('AMMT1', token, owner, record['total'], record['topology'], record['digest'], a, b)
        check = hashlib.md5('/'.join(map(str, values)).encode('ascii')).hexdigest()
        record['mergeTriangle'] = ['AMMT1', a, b, check]
    before = len(bm.verts), len(bm.edges), len(bm.faces)
    assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    bm = mesh()
    after = len(bm.verts), len(bm.edges), len(bm.faces)
    assert tuple(x-y for x, y in zip(before, after)) == (1, 1+k, k)
    if BASE.is_dir():
        assert not sets._read(C.edit_object)
        install(records)
        if hasattr(C.edit_object.data, 'axismeld_merge_proof'):
            lines = {f"{r.get('owner', key)}/{r['mergeTriangle'][1]}/{r['mergeTriangle'][2]}"
                     for key, _, _, _, r in records}
            C.edit_object.data.axismeld_merge_proof = f'AMMP1:{k}:' + ','.join(sorted(lines))
    assert sets._read(C.edit_object) == records
    for group in (bm.verts, bm.edges, bm.faces):
        group.index_update()
        group.sort(key=lambda item: -item.index)
    bm.normal_update()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=True)


def build(k, reverse):
    if C.edit_object:
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add(size=2)
    bpy.ops.object.mode_set(mode='EDIT')
    bm = mesh()
    faces = [f for f in bm.faces if {A, B} <= set(geometry(f))]
    bmesh.ops.triangulate(bm, faces=faces[:k])
    dead = [geometry(f) for f in bm.faces if len(f.verts) == 3 and {A, B} <= set(geometry(f))]
    shared = sorted(next(iter(set(f)-{A, B})) for f in dead)
    assert len(shared) == k
    a, b = (B, A) if reverse else (A, B)
    remain = next(geometry(f) for f in bm.faces if a in geometry(f) and geometry(f) not in dead)

    def edge(x, y):
        return tuple(sorted((x, y)))

    winners = [edge(a, d) for d in shared]
    losers = [edge(b, d) for d in shared]
    groups = {
        'loser': {'POINT': [b]}, 'winner': {'POINT': [a]}, 'both': {'POINT': [a, b]},
        'farLoser': {'POINT': [b, FAR]}, 'remote': {'POINT': [FAR]}, 'lost': {'EDGE': [edge(a, b)]},
        'dead': {'FACE': [dead[0]]}, 'remain': {'FACE': [remain]},
        'mixedDead': {'POINT': [a], 'FACE': [dead[0]]}, 'ownWinner': {'POINT': [a]},
        'mixedWin': {'POINT': [a], 'FACE': [remain], 'EDGE': winners},
        'bothEdges': {'EDGE': [winners[0], losers[0]]},
        'mixedLost': {'POINT': [a], 'EDGE': [losers[0]]},
        'ownEdge': {'EDGE': [winners[0]]}, 'ownFace': {'FACE': [remain]},
        'ownAllEdges': {'EDGE': winners + losers},
        'coalesced': {'POINT': [a], 'EDGE': winners + losers, 'FACE': [remain]},
        'coalescedDead': {'EDGE': winners + losers, 'FACE': [dead[0]]},
        'lostWithWinner': {'EDGE': [edge(a, b), winners[0]]},
    }
    if k == 2:
        groups['wrongPair'] = {'EDGE': [winners[0], losers[1]]}
        groups['oneMissing'] = {'EDGE': winners + [losers[1]]}
    for i in range(k):
        groups['win' + str(i)] = {'EDGE': [winners[i]]}
        groups['lose' + str(i)] = {'EDGE': [losers[i]]}
    records = capture(groups)
    order = [a, b] + sorted(geometry(v) for v in bm.verts if geometry(v) not in (a, b))
    bm.verts.sort(key=lambda v: order.index(geometry(v)))
    bm.verts.index_update()
    if reverse:
        for group in (bm.edges, bm.faces):
            group.index_update()
            group.sort(key=lambda elem: -elem.index)
    contract(records, (a, b), k)
    return groups


def snapshot():
    bm = mesh()
    return (tuple(C.tool_settings.mesh_select_mode), tuple((e.index, type(e).__name__) for e in bm.select_history),
            bm.faces.active.index if bm.faces.active else None,
            tuple(bytes(x.select | (x.hide << 1) for x in group) for group in (bm.verts, bm.edges, bm.faces)))


def reject(token):
    before = snapshot()
    try:
        sets.recall(C, token)
    except set_management.SetError as exc:
        assert str(exc) == 'TOPOLOGY'
    else:
        raise AssertionError(token)
    assert snapshot() == before


def query(token):
    bm = mesh()
    result = {}
    for domain, indices in sets.members(C, token)[C.edit_object].items():
        elems = seq(bm, domain)
        elems.ensure_lookup_table()
        result[domain] = sorted(geometry(elems[i]) for i in indices)
    assert sets.recall(C, token) == 0
    return result


def verify(groups):
    def point(v):
        return MID if tuple(v) in (A, B) else tuple(v)

    report = {}
    for token, label, _, _, _ in sets._read(C.edit_object):
        if label in FAIL:
            reject(token)
            report[label] = 'refused'
            continue
        expected = {}
        for domain, items in groups[label].items():
            if domain == 'POINT':
                expected[domain] = sorted(set(map(point, items)))
            else:
                expected[domain] = sorted({tuple(sorted(set(map(point, row)))) for row in items})
        result = query(token)
        assert result == expected, (label, result, expected)
        report[label] = result
    assert set(report) == set(groups)
    return report


def negative(k, rev):
    build(k, rev)
    bm = mesh()
    records = sets._read(C.edit_object)
    by = {row[1]: row for row in records}
    token, _, _, _, record = by['winner']
    field = 'mergeTriangle'
    note = record.pop(field)
    tag, a, b, check = note
    install(records)
    reject(token)
    cases = {
        'legacy': ['AMMC1', a, b, check], 'swap': [tag, b, a, check], 'duplicate': [tag, a, a, check],
        'short': note[:-1], 'long': note + [1], 'float': [tag, float(a), b, check],
        'bool': [tag, True, b, check], 'outside': [tag, 1 << 24, b, check], 'string': 'abc',
        'token': by['loser'][4][field], 'null': None, 'badMD5': [tag, a, b, 'a'*32],
    }
    for value in cases.values():
        record[field] = value
        install(records)
        reject(token)
    record[field] = note
    record['mergeCenter'] = note
    install(records)
    reject(token)
    del record['mergeCenter']
    install(records)
    with patch.object(collapse.hashlib, 'md5', side_effect=ValueError('off')):
        reject(token)
    with patch.object(collapse, '_winner', side_effect=AssertionError('premature')):
        marker = bm.faces.layers.int.get(merge.extrusion.layer_name(record['owner']))
        f, g = list(bm.faces)[:2]
        old = f[marker]
        f[marker] = g[marker]
        reject(token)
        f[marker] = old
        f[marker], g[marker] = g[marker], f[marker]
        reject(token)
        f[marker], g[marker] = g[marker], f[marker]
        splits = triangle._splits

        def repeated(*args):
            yield from splits(*args)
            yield from splits(*args)

        with patch.object(triangle, '_splits', repeated):
            reject(token)

    def layer(name):
        return bm.edges.layers.int.get(tracking.layer_names(by[name][0], 'EDGE')[1])

    for name in ('mixedWin', 'coalesced', 'bothEdges'):
        parent = layer(name)
        edge = next(e for e in bm.edges if e[parent])
        val = edge[parent]
        edge[parent] = 0
        reject(by[name][0])
        if name == 'bothEdges':
            edge[parent] = 3 - val
            reject(by[name][0])
        edge[parent] = val
        query(by[name][0])
    bad, good = layer('lose0'), layer('win0')
    winning = next(e for e in bm.edges if e[good])
    winning[bad] = 1
    reject(by['lose0'][0])
    winning[bad] = 0
    key = bm.verts.layers.float_vector.get(tracking.layer_names(record['owner'], 'POINT')[0])
    v = next(x for x in bm.verts if geometry(x) == MID)
    old = tuple(v[key])
    v[key] = (old[0], old[1], old[2] + 1)
    reject(token)
    v[key] = old
    assert query(token) == {'POINT': [MID]}
    return dict(cases=list(cases), missing=True, parent=True, forgedLoser=True, rank=True,
                ambiguous=True, proofFirst=True, disabled=True, conflict=True)


def plate():
    sys.path.insert(0, sys.argv[-1])
    import axismeld_maya_merge as fixture
    reference = json.loads((WORK.parent / 'reference.json').read_text(encoding='utf8'))
    points, faces = fixture.shell(True)
    data = bpy.data.meshes.new('Plate')
    data.from_pydata(points, [], faces)
    obj = bpy.data.objects.new('Plate', data)
    bpy.ops.object.select_all(action='DESELECT')
    C.collection.objects.link(obj)
    obj.select_set(True)
    C.view_layer.objects.active = obj
    bpy.ops.object.mode_set(mode='EDIT')
    groups = {}
    for name, items in fixture.targets('triangle').items():
        parts = {}
        for item in items:
            domain = {1: 'POINT', 2: 'EDGE'}.get(len(item), 'FACE')
            parts.setdefault(domain, []).append(item[0] if domain == 'POINT' else tuple(sorted(item)))
        groups[name] = parts
    records = capture(groups)
    contract(records, fixture.endpoints('triangle'), 1)
    answers = {}
    for token, name, _, _, _ in records:
        wanted = reference[name]['actual']
        if not wanted or name in ('Mixed', 'FACE_12_5'):
            reject(token)
            answers[name] = 'refused'
            continue
        actual = []
        for domain, rows in query(token).items():
            actual.extend([(v,) if domain == 'POINT' else v for v in rows])
        assert sorted(actual) == sorted(fixture.key(item) for item in wanted), (name, actual, wanted)
        answers[name] = actual
    assert set(answers) == set(reference) and len(answers) == 53
    assert sum(v == 'refused' for v in answers.values()) == 9
    return answers


def suite(stage):
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
    C.preferences.use_preferences_save = False
    C.preferences.edit.use_global_undo = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    results = {}
    if stage == 'plate':
        results = plate()
    else:
        for k in (1, 2):
            for rev in (False, True):
                name = f'{k}-{int(rev)}'
                if stage == 'negative':
                    results[name] = negative(k, rev)
                    continue
                file = WORK.parent / 'create' / (name + '.blend')
                layout = file.with_suffix('.json')
                if stage == 'reopen':
                    assert bpy.ops.wm.open_mainfile(filepath=str(file), load_ui=False, use_scripts=False) == {'FINISHED'}
                    bpy.ops.object.mode_set(mode='EDIT')
                    groups = json.loads(layout.read_text(encoding='utf8'))
                else:
                    groups = build(k, rev)
                results[name] = verify(groups)
                if stage == 'create':
                    bpy.ops.object.mode_set(mode='OBJECT')
                    assert bpy.ops.wm.save_as_mainfile(filepath=str(file)) == {'FINISHED'}
                    layout.write_text(json.dumps(groups), encoding='utf8')
    results['modules'] = {m.__name__: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest()
                          for m in (collapse, merge, triangle, evidence, sets)}
    (WORK / 'checked.json').write_text(json.dumps(results, indent=2), encoding='utf8')
    print('TRIANGLE_OK', stage)


suite(sys.argv[-2])
