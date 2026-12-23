# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native CENTER provenance and ordered component recall. No synthetic valid witnesses."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

SCRIPT = Path(__file__).resolve()


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding='utf8')


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--writer-only', action='store_true')
    parser.add_argument('--legacy', type=Path)
    args = parser.parse_args()
    if not __debug__ or (args.writer_only and args.legacy):
        parser.error('Enable assertions and use --legacy only with the complete suite')
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    jobs = [('write', binary), ('reopen', binary)]
    if not args.writer_only:
        jobs.append(('missing', binary))
    if args.legacy:
        legacy = args.legacy.resolve(strict=True)
        assert legacy != binary
        jobs.extend([('legacy', legacy), ('upgrade', binary)])
    assert all(not root.is_relative_to(exe.parent) for _, exe in jobs)
    root.mkdir(parents=True)
    report = dict(script=sha(SCRIPT), writerOnly=args.writer_only, stages=[], passed=False)
    files = {}
    try:
        for stage, exe in jobs:
            work = root / stage
            work.mkdir()
            env = isolated_environment(work)
            env['AXISMELD_WRITER_ONLY'] = str(int(args.writer_only))
            command = [exe, '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
                       '--threads', '1', '--python-exit-code', '1', '--python', SCRIPT, '--', stage]
            log = work / 'events.log'
            with log.open('xb') as stream:
                proc = subprocess.run(command, cwd=work, env=env, stdout=stream,
                                      stderr=subprocess.STDOUT, timeout=180)
            data = log.read_bytes()
            sys.stdout.buffer.write(data[-1800:])
            assert proc.returncode == 0 and b'MERGE_WRITER_PASS' in data and b'Traceback' not in data
            assert b'Not freed memory blocks' not in data
            assert all(sha(root / name) == value for name, value in files.items())
            files.update({p.name: sha(p) for p in root.glob('*.blend')})
            details = json.loads((work / 'stage.json').read_text(encoding='utf8'))
            details['binary'] = sha(exe)
            report['stages'].append(details)
        assert sha(SCRIPT) == report['script']
        report['passed'] = True
    finally:
        report['files'] = files
        write(root / 'result.json', report)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bmesh
import bpy
from axismeld import component_sets, menubar_runtime

C = bpy.context
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
ROOT = WORK.parent
STAGE = sys.argv[-1]
ONLY = os.environ['AXISMELD_WRITER_ONLY'] == '1'
DIR = 'axismeld_component_sets'
FIELD = 'mergeCenter'
A, B = (-1, -1, -1), (1, -1, -1)
CENTER = (0, -1, -1)
F, G = (-1, 1, 1), (1, 1, 1)
SENTINEL = (1, -1, 1)
USER = 'AMCS1:artist-owned'
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
assert Path(component_sets.__file__).resolve().is_relative_to(Path(bpy.app.binary_path).resolve().parent)
C.preferences.use_preferences_save = False
assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
report = dict(stage=STAGE, provider=sha(Path(component_sets.__file__)), checks=[], selected=0, cancelled=0)


def done(label):
    report['checks'].append(label)
    print('NATIVE_MERGE', label, flush=True)


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}


def mesh():
    return bmesh.from_edit_mesh(C.object.data)


def raw():
    return getattr(C.object, DIR)


def records():
    text = raw()
    assert text.startswith('AMCS1:')
    return json.loads(text[6:])


def entries():
    return {label: (token, record) for token, label, _, _, record in records()}


def save(name):
    path = ROOT / (name + '.blend')
    assert not path.exists()
    mode('OBJECT')
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    assert path.stat().st_size


def load(name):
    path = ROOT / (name + '.blend')
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert Path(bpy.data.filepath).resolve() == path
    mode('EDIT')


def action(verb, label):
    area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with C.temp_override(area=area, region=region):
        token = '' if verb == 'CREATE' else entries()[label][0]
        return bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', False, action=verb, token=token,
                                              name=label, source=menubar_runtime.source_token(C))


def edge_key(edge):
    return frozenset(tuple(v.co) for v in edge.verts)


def pick(points=(), edge=None):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = bool(points), bool(edge), False
    bm = mesh()
    bm.select_history.clear()
    if edge:
        item, = [e for e in bm.edges if edge_key(e) == frozenset(edge)]
        item.select_set(True)
        bm.select_history.add(item)
    for point in points:
        item, = [v for v in bm.verts if tuple(v.co) == point]
        item.select_set(True)
        bm.select_history.add(item)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.object.data, destructive=False, loop_triangles=False)


def check_user():
    assert C.object[DIR] == USER and C.object.data[DIR] == USER
    bm = mesh()
    layer = bm.verts.layers.float[DIR]
    assert all(v[layer] == 37.0 for v in bm.verts)


def fixture():
    ob = C.object
    assert ob.type == 'MESH' and not raw()
    ob[DIR] = ob.data[DIR] = USER
    data = ob.data.attributes.new(DIR, 'FLOAT', 'POINT')
    for element in data.data:
        element.value = 37.0
    assert not raw()
    mode('EDIT')
    save('bare')
    load('bare')
    for label, points, edge in (
            ('B', [B], None), ('A', [A], None), ('Both', [A, B], None),
            ('A+F', [A, F], None), ('B+F', [B, F], None), ('Remote', [F], None),
            ('MixedA', [A], (F, G)), ('MixedB', [B], (F, G)),
            ('RemoteEdge', [], (F, G)), ('GoneEdge', [], (A, B))):
        pick(points, edge)
        assert action('CREATE', label) == {'FINISHED'}, label
    table = entries()
    owner, first = table['B']
    assert len(table) == 10 and first['version'] == 1 and first['domain'] == 'POINT'
    for label, (_, record) in table.items():
        if label != 'B':
            assert record['version'] == 2 and record['owner'] == owner
        if label.startswith('Mixed'):
            assert set(record['parts']) == {'POINT', 'EDGE'}
        assert FIELD not in record and record['witness'] == 6 and record['shape'][:2] == [12, 6]
    check_user()
    save('seed')


def order(reverse, owner):
    first, last = (B, A) if reverse else (A, B)
    bm = mesh()
    bm.verts.index_update()
    bm.verts.sort(key=lambda v: {first: -2, last: -1}.get(tuple(v.co), v.index))
    bm.verts.index_update()
    bmesh.update_edit_mesh(C.object.data)
    pick((last, first))
    pair = [v for v in bm.verts if v.select]
    assert [tuple(v.co) for v in pair] == [first, last]
    assert [tuple(v.co) for v in bm.select_history] == [last, first]
    layer = bm.verts.layers.float_vector['.axm_' + owner + '_p']
    return [tuple(v[layer]) for v in pair]


def packed(vec):
    x, y, z = vec
    assert x.is_integer() and y.is_integer() and -2048 <= x <= 2047 and -2048 <= y <= 2047
    assert z == x*x + y*y + 1
    return int(x + 2048) | (int(y + 2048) << 12)


def sizes():
    bm = mesh()
    return [len(bm.verts), len(bm.edges), len(bm.faces)]


def layers():
    bm = mesh()
    return [sorted(getattr(seq.layers, kind).keys()) for seq in (bm.verts, bm.edges, bm.faces)
            for kind in ('int', 'float', 'float_vector')]


def verify_write(name, pre, vectors):
    after = records()
    assert len(after) == len(pre) and sizes() == [7, 11, 6]
    a, b = map(packed, vectors)
    assert a != b
    bm = mesh()
    center, = [v for v in bm.verts if tuple(v.co) == CENTER]
    layer = bm.verts.layers.float_vector['.axm_' + pre[0][0] + '_p']
    assert tuple(center[layer]) == tuple((x+y)/2 for x, y in zip(*vectors))
    seen = 0
    for old, item in zip(pre, after, strict=True):
        token, label, _, _, record = item
        if record['domain'] == 'POINT' or 'POINT' in record.get('parts', {}):
            owner = record.get('owner', token)
            text = f"AMMC1/{token}/{owner}/{record['total']}/{record['topology']}/{record['digest']}/{a}/{b}"
            check = hashlib.md5(text.encode('ascii')).hexdigest()
            field = record.pop(FIELD, None)
            assert field == ['AMMC1', a, b, check] and all(type(i) is int for i in field[1:3]), (label, field)
            seen += 1
        assert item == old, label
    assert seen == 8
    check_user()
    done(name + ' eight ordered records, two excluded edge records')


def merge_case(name, reverse):
    load('seed')
    pre = records()
    vectors = order(reverse, pre[0][0])
    before = layers()
    assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    assert layers() == before
    verify_write(name, pre, vectors)
    write(ROOT / (name + '.json'), dict(before=pre, vectors=vectors, directory=raw()))
    if not ONLY:
        recalls(reverse)
    save(name)


def state():
    bm = mesh()
    return (tuple(C.tool_settings.mesh_select_mode), [(type(v).__name__, v.index) for v in bm.select_history],
            bm.faces.active.index if bm.faces.active else None,
            [[(v.select, v.hide) for v in seq] for seq in (bm.verts, bm.edges, bm.faces)])


def recall(label, points=None, edge=None):
    pick((SENTINEL,))
    baseline, directory = state(), raw()
    status = action('SELECT', label)
    assert raw() == directory
    if points is None:
        assert status == {'CANCELLED'} and state() == baseline, (label, status)
        report['cancelled'] += 1
        return
    assert status == {'FINISHED'}, (label, status)
    bm = mesh()
    assert tuple(C.tool_settings.mesh_select_mode) == (bool(points), bool(edge), False)
    selected = [tuple(v.co) for v in bm.verts if v.select]
    assert sorted(selected) == sorted([*points, *(edge or ())]), (label, selected)
    if edge:
        assert [edge_key(e) for e in bm.edges if e.select] == [frozenset(edge)]
    assert not any(face.select for face in bm.faces)
    report['selected'] += 1


def recalls(reverse, *, legacy=False):
    early, late = ('B', 'A') if reverse else ('A', 'B')
    recall(early, None if legacy else [CENTER])
    recall(late)
    recall('Both', None if legacy else [CENTER])
    recall(early + '+F', None if legacy else [CENTER, F])
    recall(late + '+F')
    recall('Mixed' + early, None if legacy else [CENTER], (F, G))
    recall('Mixed' + late)
    recall('Remote', [F])
    recall('RemoteEdge', [], (F, G))
    recall('GoneEdge')
    check_user()
    done(('legacy ' if legacy else '') + 'early ' + early + ' late ' + late)


def unsupported(case):
    load('bare' if case in {'bare', 'edge_only', 'large', 'triangle'} else 'seed')
    method = case if case.isupper() else 'CENTER'
    if case == 'large':
        bm = mesh()
        for i in range(8193 - len(bm.verts)):
            bm.verts.new((10+i, 0, 0))
        bmesh.update_edit_mesh(C.object.data)
        assert len(mesh().verts) == 8193
    if case == 'triangle':
        bm = mesh()
        bmesh.ops.triangulate(bm, faces=list(bm.faces))
        bmesh.update_edit_mesh(C.object.data)
    if case in {'triangle', 'large', 'edge_only'}:
        if case == 'edge_only':
            pick(edge=(F, G))
        else:
            pick((A,))
        assert action('CREATE', 'Only') == {'FINISHED'}
    if case in {'bad_vector', 'missing_w', 'missing_p', 'wrong_layer'}:
        owner = entries()['B'][0]
        bm = mesh()
        layer_name = '.axm_' + owner + '_p'
        points = bm.verts.layers.float_vector
        if case == 'bad_vector':
            vertex, = [v for v in bm.verts if tuple(v.co) == A]
            vertex[points[layer_name]].z += 8
        elif case == 'missing_w':
            bm.faces.layers.int.remove(bm.faces.layers.int['.axm_' + owner + '_w'])
        else:
            points.remove(points[layer_name])
            if case == 'wrong_layer':
                bm.verts.layers.int.new(layer_name)
        bmesh.update_edit_mesh(C.object.data)
    if case in {'unknown', 'no_shape', 'no_topology'}:
        table = records()
        for *_, record in table:
            if case == 'unknown':
                record[FIELD] = ['FUTURE', 'keep me']
            else:
                record.pop(case.removeprefix('no_'))
        setattr(C.object, DIR, 'AMCS1:' + json.dumps(table, separators=(',', ':')))
    if case == 'nonadjacent':
        pick((A, G))
    elif case == 'three':
        pick((A, B, F))
    elif method == 'COLLAPSE':
        pick(edge=(A, B))
    else:
        pick((A, B))
    if method == 'CURSOR':
        C.scene.cursor.location = CENTER
    before, size = raw(), sizes()
    if case == 'triangle':
        expected = records()
        row, = expected
        token, _, _, _, record = row
        owner = record.get('owner', token)
        bm = mesh()
        vectors = bm.verts.layers.float_vector['.axm_' + owner + '_p']
        a, b = [packed(v[vectors]) for v in bm.verts if v.select]
        text = f"AMMT1/{token}/{owner}/{record['total']}/{record['topology']}/{record['digest']}/{a}/{b}"
        record['mergeTriangle'] = ['AMMT1', a, b, hashlib.md5(text.encode('ascii')).hexdigest()]
        original_layers = layers()
    assert bpy.ops.mesh.merge(type=method) == {'FINISHED'}, case
    assert sizes()[0] < size[0]
    if case == 'triangle':
        assert sizes() == [size[0] - 1, size[1] - 3, size[2] - 2]
        assert layers() == original_layers and records() == expected
    else:
        assert before == raw(), (case, size, sizes())
    assert C.object[DIR] == USER and C.object.data[DIR] == USER
    done('verified triangle note' if case == 'triangle' else 'excluded ' + case)


def corrupt_directory(case):
    # Keep valid records ahead of the bad one to catch partial directory writes.
    table = records()
    first, second, *_, last = table
    if case == 'duplicate_token':
        last[0] = first[0]
    elif case == 'duplicate_name':
        last[1] = first[1]
    elif case == 'empty_label':
        last[1] = ''
    elif case == 'long_label':
        last[1] = '板' * 81
    elif case == 'v1_zero':
        first[4]['count'] = 0
    elif case == 'v2_negative':
        second[4]['parts']['POINT']['count'] = -1
    elif case == 'edge_zero':
        last[4]['parts']['EDGE']['count'] = 0
    elif case == 'total_zero':
        last[4]['total'] = 0
    elif case == 'size_zero':
        last[3] = 0
    elif case == 'slot_past_end':
        last[2] = last[3]
    elif case == 'slot_negative':
        last[2] = -1
    elif case == 'slot_bool':
        last[2] = False
    elif case == 'short_row':
        last.pop()
    elif case == 'future_direction':
        second[4][FIELD] = ['AMMC2', 'reserved']
    elif case == 'triangle_version':
        last[4]['mergeTriangle'] = ['AMMT2', 0, 1, 'a' * 32]
    elif case == 'duplicate_direction':
        first[4][FIELD] = ['AMMC1', 0, 1, 'a' * 32]
        first[4]['mergeTriangle'] = ['AMMT1', 0, 1, 'b' * 32]
    elif case == 'origin_type':
        second[4]['origin'] = 7
    elif case == 'total_bool':
        last[4]['total'] = True
    elif case == 'unknown_domain':
        first[4]['domain'] = 'CORNER'
    elif case == 'bad_rank':
        last[4]['witness'] = 65537
    elif case == 'bad_kind':
        second[4]['domain'] = 'EDGE'
    elif case == 'data_cut':
        second[4]['parts']['POINT']['data'] = 'x'
    elif case == 'future_codec':
        second[4]['parts']['POINT']['codec'] = 'future'
    elif case == 'future_field':
        last[4]['futureMetadata'] = {'note': 'retain'}
    elif case == 'depth16':
        nested = 1
        for _ in range(13):
            nested = [nested]
        last[4]['futureMetadata'] = nested
    elif case == 'fields49':
        last[4].update({'field' + str(i): i for i in range(49 - len(last[4]))})
    elif case == 'rows8193':
        table.extend([] for _ in range(8193 - len(table)))
    elif case == 'array8193':
        last[4]['futureMetadata'] = [1] * 8193
    else:
        raise AssertionError(case)
    text = 'AMCS1:' + json.dumps(table, separators=(',', ':'), ensure_ascii=False)
    assert len(text.encode('utf8')) < 65536
    setattr(C.object, DIR, text)
    assert raw() == text


def corrupt_layers(case):
    owner = entries()['B'][0]
    point, witness = '.axm_' + owner + '_p', '.axm_' + owner + '_w'
    bm = mesh()
    vectors = bm.verts.layers.float_vector
    ranks = bm.faces.layers.int
    if case == 'point_wrong_domain':
        vectors.remove(vectors[point])
        bm.edges.layers.float_vector.new(point)
    elif case == 'rank_wrong_domain':
        ranks.remove(ranks[witness])
        bm.edges.layers.int.new(witness)
    elif case == 'rank_wrong_type':
        ranks.remove(ranks[witness])
        bm.faces.layers.float.new(witness)
    elif case == 'rank_duplicate':
        face, other = list(bm.faces)[:2]
        face[ranks[witness]] = other[ranks[witness]]
    elif case == 'selected_duplicate':
        a, b = [v for v in bm.verts if tuple(v.co) in (A, B)]
        a[vectors[point]] = tuple(b[vectors[point]])
    elif case == 'active_decoy':
        decoy = vectors.new('artist_vector')
        for v in bm.verts:
            v[decoy] = tuple(v[vectors[point]])
        vectors.remove(vectors[point])
        bmesh.update_edit_mesh(C.object.data)
        data = C.object.data
        data.attributes.active = data.attributes['artist_vector']
        assert data.attributes.active.name == 'artist_vector'
    else:
        raise AssertionError(case)
    bmesh.update_edit_mesh(C.object.data)


def boundary_cases():
    cases = ('duplicate_token', 'duplicate_name', 'empty_label', 'long_label', 'v1_zero',
             'v2_negative', 'edge_zero', 'total_zero', 'size_zero', 'slot_past_end',
             'slot_negative', 'slot_bool', 'short_row', 'future_direction', 'future_field',
             'depth16', 'fields49', 'rows8193', 'array8193', 'triangle_version', 'duplicate_direction',
             'origin_type', 'total_bool', 'unknown_domain', 'bad_rank', 'bad_kind', 'data_cut', 'future_codec')
    bad_layers = ('point_wrong_domain', 'rank_wrong_domain', 'rank_wrong_type', 'rank_duplicate',
                  'selected_duplicate', 'active_decoy')
    outcomes = {}
    for case in (*cases, *bad_layers, 'user_directory'):
        load('seed')
        if case in cases:
            corrupt_directory(case)
        elif case in bad_layers:
            corrupt_layers(case)
        else:
            C.object[DIR] = C.object.data[DIR] = raw()
            setattr(C.object, DIR, '')
            assert not raw() and C.object[DIR].startswith('AMCS1:[')
        pick((B, A))
        before = raw()
        user = C.object[DIR], C.object.data[DIR]
        bm = mesh()
        coords = {tuple(v.co) for v in bm.verts}
        assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}, case
        bm = mesh()
        assert sizes() == [7, 11, 6] and {tuple(v.co) for v in bm.verts} == (coords - {A, B}) | {CENTER}, case
        assert [tuple(v.co) for v in bm.verts if v.select] == [CENTER], case
        assert user == (C.object[DIR], C.object.data[DIR]), case
        assert all(v[bm.verts.layers.float[DIR]] == 37.0 for v in bm.verts), case
        if case == 'active_decoy':
            assert C.object.data.attributes.active.name == 'artist_vector'
        after = raw()
        outcomes[case] = dict(unchanged=before == after,
                              before=hashlib.sha256(before.encode()).hexdigest(),
                              after=hashlib.sha256(after.encode()).hexdigest())
        write(WORK / 'boundaries.json', outcomes)
        print('DIRECTORY', case, 'intact' if before == after else 'CHANGED', flush=True)
    failures = [case for case, result in outcomes.items() if not result['unchanged']]
    assert not failures, ('native merge rewrote invalid directories', failures)
    done(f'{len(outcomes)} rejected directory and layer inputs, native CENTER preserved')


def reopened(name, reverse, *, legacy=False):
    load(name)
    original = 'swapped' if reverse else 'normal'
    spec = json.loads((ROOT / (original + '.json')).read_text(encoding='utf8'))
    assert raw() == spec['directory']
    verify_write(name, spec['before'], spec['vectors'])
    if not ONLY:
        recalls(reverse, legacy=legacy)


def broken(case):
    load('normal')
    table = records()
    by_name = {label: record for _, label, _, _, record in table}
    winner = by_name['A']
    mark = winner[FIELD]
    if case == 'missing':
        for record in by_name.values():
            record.pop(FIELD, None)
    elif case == 'transplanted':
        winner[FIELD] = by_name['B'][FIELD]
    elif case == 'wrong_tag':
        mark[0] = 'ammc1'
    elif case == 'short':
        mark.pop()
    elif case == 'digest':
        mark[3] = ('0' if mark[3][0] != '0' else '1') + mark[3][1:]
    elif case == 'reversed':
        mark[1], mark[2] = mark[2], mark[1]
    elif case == 'float':
        mark[1] = float(mark[1])
    elif case == 'bool':
        mark[2] = True
    elif case == 'text':
        mark[1] = str(mark[1])
    elif case == 'wrong_container':
        winner[FIELD] = {'unknown': True}
    else:
        raise AssertionError(case)
    setattr(C.object, DIR, 'AMCS1:' + json.dumps(table, separators=(',', ':')))
    recall('A')
    recall('Remote', [F])
    recall('RemoteEdge', [], (F, G))
    if case == 'missing':
        save('unmarked')
    else:
        recall('Both', [CENTER])
    done('rejected ' + case)


def cleanup():
    load('normal')
    old = entries()['A'][0]
    pick((F,))
    assert action('UPDATE', 'A') == {'FINISHED'}
    token, record = entries()['A']
    assert token != old and FIELD not in record
    recall('A', [F])
    recall('Both', [CENTER])
    assert action('DELETE', 'A') == {'FINISHED'} and 'A' not in entries()
    recall('Both', [CENTER])
    check_user()
    done('update and delete isolated from sibling')


if STAGE == 'write':
    fixture()
    for name, reverse in (('normal', False), ('swapped', True)):
        merge_case(name, reverse)
    for case in ('bare', 'edge_only', 'nonadjacent', 'three', 'CURSOR', 'FIRST', 'LAST', 'COLLAPSE',
                 'unknown', 'bad_vector', 'missing_w', 'missing_p', 'wrong_layer', 'no_shape',
                 'no_topology', 'triangle', 'large'):
        unsupported(case)
    boundary_cases()
elif STAGE == 'reopen':
    reopened('normal', False)
    reopened('swapped', True)
    if not ONLY:
        for case in ('transplanted', 'wrong_tag', 'short', 'digest', 'reversed', 'float',
                     'bool', 'text', 'wrong_container', 'missing'):
            broken(case)
        cleanup()
elif STAGE == 'missing':
    load('unmarked')
    assert all(FIELD not in record for _, record in entries().values())
    recalls(False, legacy=True)
elif STAGE == 'legacy':
    reopened('normal', False, legacy=True)
    save('old-roundtrip')
elif STAGE == 'upgrade':
    reopened('old-roundtrip', False)
else:
    raise AssertionError(STAGE)
write(WORK / 'stage.json', report)
print('MERGE_WRITER_PASS', STAGE, flush=True)
