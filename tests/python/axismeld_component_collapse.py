# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test component inheritance against a separate, unmodified Groups production baseline."""
import argparse
from hashlib import sha256
import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

SCRIPT = Path(__file__).resolve()
MODULES = ('component_collapse', 'component_merge', 'component_sets')


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--baseline', type=Path, required=True, help='Original successful production test output')
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent, help='Directory with axismeld_test_environment')
    parser.add_argument('--workspace', action='store_true')
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    baseline = args.baseline.resolve(strict=True)
    assert not root.is_relative_to(binary.parent) and not root.is_relative_to(baseline)
    assert not args.output.is_symlink()
    old = json.loads((baseline / 'result.json').read_text(encoding='utf8'))
    assert old['passed']
    totals = dict(exact=0, rejected=0)
    for case in ('loop1', 'loop3', 'connect', 'multi', 'bisect', 'bevel', 'bevel_far', 'merge', 'merge_far'):
        row = json.loads((baseline / 'cuts' / (case + '.json')).read_text(encoding='utf8'))
        assert row['exact'] == (25 if case == 'merge' else 36)
        assert row['rejected'] == (11 if case == 'merge' else 0)
        assert not row['changes'] and not row['problems']
        for kind in totals:
            totals[kind] += row[kind]
    assert totals == dict(exact=313, rejected=11)
    source = baseline / 'sets.blend'
    assert digest(source) == old['files']['sets.blend']
    root.mkdir(parents=True)
    shutil.copyfile(source, root / source.name)
    geometry = json.loads((baseline / 'cuts/merge.json').read_text(encoding='utf8'))
    assert geometry['marked'] == geometry['control']
    (root / 'reference.json').write_text(json.dumps(geometry['control']), encoding='utf8')
    if args.workspace:
        base = root / 'modules'
        base.mkdir()
        for name in MODULES:
            path = SCRIPT.parents[2] / 'scripts/modules/axismeld' / (name + '.py')
            shutil.copyfile(path, base / path.name)
    report = dict(baseline=old['files']['sets.blend'], binary=digest(binary), script=digest(SCRIPT), passed=False)
    report['geometryBaseline'] = totals
    report['assetHelper'] = digest(SCRIPT.with_name('axismeld_component_production.py'))
    for stage in ('create', 'reopen', 'origins', 'negative', 'domains',
                  'ordered_create', 'ordered_reopen', 'ordered_origins'):
        work = root / stage
        work.mkdir()
        cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', stage]
        log = work / 'events.log'
        with log.open('xb') as stream:
            proc = subprocess.run(cmd, env=isolated_environment(work), cwd=work, stdout=stream,
                                  stderr=subprocess.STDOUT, timeout=180)
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1400:])
        assert not proc.returncode and b'COLLAPSE_OK' in data and data.rstrip().endswith(b'Blender quit')
        assert b'Traceback' not in data and b'Not freed memory blocks' not in data
        results = json.loads((work / 'checks.json').read_text(encoding='utf8'))
        modules = results.pop('modules')
        assert report.setdefault('modules', modules) == modules
        report[stage] = results
    assert report['create'] == report['reopen']
    assert report['ordered_create'] == report['ordered_reopen']
    assert report['ordered_create']['asset'] == report['create']['asset']
    assert report['ordered_create']['accepted']['POINT-12-5'] == [[12.5, 5, 1]]
    common = {k: v for k, v in report['ordered_create']['accepted'].items() if k != 'POINT-12-5'}
    assert common == report['create']['accepted']
    assert digest(source) == digest(root / source.name) == report['baseline']
    report['passed'] = True
    (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')


if not __debug__:
    raise SystemExit('Use Python assertions')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import axismeld
import bpy
import bmesh

C = bpy.context
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
ROOT = WORK.parent
BASE = ROOT / 'modules'
if BASE.is_dir():
    axismeld.__path__.insert(0, str(BASE))
    for name in MODULES:
        module = importlib.reload(importlib.import_module('axismeld.' + name))
        assert Path(module.__file__).resolve() == BASE / (name + '.py')
from axismeld import component_collapse, component_merge as merge, component_sets as sets
from axismeld import component_evidence as evidence, component_tracking as tracking, menubar_runtime

sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPT.parent))
from axismeld_component_production import asset, center_evidence, check_directory

DOMAINS = ('POINT', 'EDGE', 'FACE')


def load(filename='sets.blend'):
    assert bpy.ops.wm.open_mainfile(filepath=str(ROOT / filename), load_ui=False, use_scripts=False) == {'FINISHED'}
    assert C.active_object.name == 'Plate'
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    return mesh()


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def rows():
    return {name: (token, record) for token, name, _, _, record in sets._read(C.edit_object)}


def elements(bm, domain):
    return (bm.verts, bm.edges, bm.faces)[DOMAINS.index(domain)]


def key(item):
    verts = (item,) if isinstance(item, bmesh.types.BMVert) else item.verts
    return tuple(sorted(tuple(v.co) for v in verts))


def target(domain, x, y):
    return tuple(sorted(((x, y, 1), (x + 1, y, 1), (x, y + 1, 1), (x + 1, y + 1, 1))[:1 << DOMAINS.index(domain)]))


def expected(domain, original, x=12, y=5):
    removed = ((x, y, 1), (x + 1, y, 1))
    if domain == 'POINT' and original[0] in removed:
        return ()
    corners = tuple(sorted({(x + .5, y, 1) if v in removed else v for v in original}))
    return () if domain == 'EDGE' and len(corners) == 1 else corners


def pick(domain, *coords):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(d == domain for d in DOMAINS)
    bm = mesh()
    chosen = [e for e in elements(bm, domain) if key(e) in coords]
    assert len(chosen) == len(coords)
    for item in chosen:
        item.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, destructive=False, loop_triangles=False)


def contract(x=12, y=5, second=None):
    pick('POINT', ((x, y, 1),), (second or (x + 1, y, 1),))
    assert bpy.ops.mesh.merge(type='CENTER') == {'FINISHED'}
    return mesh()


def state(bm):
    return (list(C.tool_settings.mesh_select_mode), tuple(e.index for e in bm.select_history),
            bm.faces.active.index if bm.faces.active else None,
            tuple(bytes(e.select | (e.hide << 1) for e in seq) for seq in (bm.verts, bm.edges, bm.faces)))


def recall(token):
    return bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', False, action='SELECT', token=token,
                                         source=menubar_runtime.source_token(C))


def unchanged_rejection(bm, token):
    before = state(bm)
    assert recall(token) == {'CANCELLED'}
    assert state(bm) == before


def central(create, *, ordered):
    filename = 'merged-ordered.blend' if ordered else 'merged.blend'
    bm = load()
    directory, proof = center_evidence()
    if create:
        bm = contract()
        check_directory(directory, proof, ordered=ordered)
    else:
        bm = load(filename)
        current = C.edit_object.axismeld_component_sets
        if ordered:
            check_directory(directory, proof, ordered=True)
        else:
            assert current == directory
    saved_directory = C.edit_object.axismeld_component_sets
    accepted, extended, rejected = {}, [], []
    for name, (token, record) in rows().items():
        domain, x, y = name.split('-')
        original = target(domain, int(x), int(y))
        answer = expected(domain, original)
        if ordered and name == 'POINT-12-5':
            answer = ((12.5, 5, 1),)
        pick('POINT', ((18, 6, 1),))
        try:
            merge.resolve(bm, token, record)
        except tracking.TrackingError:
            assert answer != original
        else:
            assert answer == original
        if not answer:
            unchanged_rejection(bm, token)
            rejected.append(name)
            continue
        assert recall(token) == {'FINISHED'}
        assert tuple(C.tool_settings.mesh_select_mode) == tuple(d == domain for d in DOMAINS)
        actual = [key(e) for e in elements(bm, domain) if e.select]
        assert actual == [answer], (name, actual, answer)
        accepted[name] = answer
        if answer != original:
            extended.append(name)
    if ordered:
        assert len(accepted) == 34 and len(extended) == 9
        assert set(rejected) == {'POINT-13-5', 'EDGE-12-5'}
        assert accepted['POINT-12-5'] == ((12.5, 5, 1),)
    else:
        assert len(accepted) == 33 and len(extended) == 8
        assert set(rejected) == {'POINT-12-5', 'POINT-13-5', 'EDGE-12-5'}
    assert len(accepted) - len(extended) == 25
    assert sum(len(accepted[k]) == 3 for k in extended) == 2
    assert C.edit_object.axismeld_component_sets == saved_directory
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    current = asset()
    baseline = json.loads((ROOT / 'reference.json').read_text(encoding='utf8'))
    assert current == baseline, [k for k in current if baseline[k] != current[k]]
    assert C.active_object.axismeld_component_sets == saved_directory
    path = ROOT / filename
    if create:
        assert not path.exists()
        assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    return dict(accepted=accepted, extended=extended, rejected=rejected, file=digest(path),
                asset=current, directory=sha256(saved_directory.encode('utf8')).hexdigest(),
                unchanged=25, inherited=len(extended), refused=len(rejected))


def origins(*, ordered):
    report = []
    extra = 0
    for x, y in [(a, b) for a in range(10, 14) for b in range(4, 7)] + [(16, 5)]:
        bm = load()
        prior = {}
        # These integer layers are independent of every production proof input.
        for domain in DOMAINS:
            seq = elements(bm, domain)
            stamp = seq.layers.int.new('oracle_' + domain)
            for number, elem in enumerate(seq, 1):
                elem[stamp] = number
        for name in rows():
            domain, a, b = name.split('-')
            seq = elements(bm, domain)
            stamp = seq.layers.int.get('oracle_' + domain)
            corners = target(domain, int(a), int(b))
            prior[name] = next(e[stamp] for e in seq if key(e) == corners)
        endpoints = (target('POINT', x, y), target('POINT', x + 1, y))
        stamp = bm.verts.layers.int.get('oracle_POINT')
        points = [(v[stamp], key(v)) for v in bm.verts if key(v) in endpoints]
        assert len(points) == 2 and points[0][0] < points[1][0]
        order = [p for _, p in points]
        winner = order[0]
        directory = C.edit_object.axismeld_component_sets
        assert all('mergeCenter' not in r for _, r in rows().values())
        bm = contract(x, y)
        if not ordered:
            C.edit_object.axismeld_component_sets = directory
        for seq in (bm.verts, bm.edges, bm.faces):
            seq.index_update()
            seq.sort(key=lambda elem: -elem.index)
        bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
        for v in bm.verts:
            v.co = (v.co.x + 101, v.co.y * 2 - 42, v.co.z + 123)
        bm.normal_update()
        bmesh.update_edit_mesh(C.edit_object.data)
        before = state(bm)
        accepted = {}
        for name, (token, record) in rows().items():
            domain, a, b = name.split('-')
            original = target(domain, int(a), int(b))
            wanted = expected(domain, original, x, y)
            inherited = ordered and domain == 'POINT' and original == winner
            if inherited:
                wanted = ((x + .5, y, 1),)
                extra += 1
            try:
                result = sets._resolve(bm, token, record, mesh=C.edit_object.data)
            except sets.sets.SetError:
                assert not wanted, (x, y, name)
                continue
            assert wanted
            seq = elements(bm, domain)
            seq.ensure_lookup_table()
            stamp = seq.layers.int.get('oracle_' + domain)
            index, = result[domain]
            elem = seq[index]
            # The newly interpolated vertex can no longer carry the pre-merge integer oracle.
            if not inherited:
                assert elem[stamp] == prior[name]
            assert key(elem) == tuple(sorted((u + 101, v * 2 - 42, z + 123) for u, v, z in wanted))
            accepted[name] = prior[name]
        assert before == state(bm)
        report.append(dict(x=x, y=y, accepted=accepted, beforeOrder=points))
    count = sum(len(r['accepted']) for r in report)
    if ordered:
        assert extra >= 9 and count == 435 + extra
    else:
        assert count == 435
    return dict(accepted=count, rejected=468 - count, inheritedPoints=extra, trials=report)


def negative():
    cases = ('nonadjacent', 'duplicate', 'rank', 'substitute', 'removed', 'replace_face', 'parent_swap',
             'parent_extra', 'parent_missing', 'bad_center', 'relink', 'second_merge', 'asymmetric',
             'fan_flip', 'duplicate_shell', 'no_witness', 'same_edge_rank', 'edge_alias')
    for case in cases:
        load()
        if case == 'duplicate_shell':
            pick('FACE', target('FACE', 16, 4))
            assert bpy.ops.mesh.duplicate() == {'FINISHED'}
        bm = contract(second=(14, 6, 1) if case == 'nonadjacent' else None)
        token, record = rows()['FACE-12-4']
        owner = record['owner']
        points = bm.verts.layers.float_vector.get(tracking.layer_names(owner, 'POINT')[0])
        witness = bm.faces.layers.int.get(merge.extrusion.layer_name(owner))
        parents = bm.faces.layers.int.get(tracking.layer_names(token, 'FACE')[1])

        def vertex(x, y):
            return next(v for v in bm.verts if tuple(v.co) == (x, y, 1))

        def face(x, y):
            return next(f for f in bm.faces if key(f) == target('FACE', x, y))

        chosen = next(f for f in bm.faces if f[parents])
        if case == 'duplicate':
            vertex(12, 4)[points] = tuple(vertex(13, 4)[points])
        elif case == 'rank':
            alt = next(f for f in bm.faces if len(f.verts) == 3 and f != chosen and vertex(12.5, 5) in f.verts)
            chosen[witness], alt[witness] = alt[witness], chosen[witness]
        elif case == 'no_witness':
            bm.faces.layers.int.remove(witness)
        elif case == 'substitute':
            u, v = vertex(12, 4), vertex(13, 4)
            u[points], v[points] = tuple(v[points]), tuple(u[points])
        elif case == 'removed':
            bm.faces.remove(face(16, 4))
        elif case == 'replace_face':
            verts = list(chosen.verts)
            bm.faces.remove(chosen)
            bm.faces.new(verts)
        elif case == 'parent_swap':
            chosen[parents] = 0
            face(16, 4)[parents] = 1
        elif case == 'parent_extra':
            face(16, 4)[parents] = 1
        elif case == 'parent_missing':
            chosen[parents] = 0
        elif case == 'bad_center':
            vertex(12.5, 5)[points] = tuple(vertex(12, 4)[points])
        elif case == 'relink':
            edge = next(e for e in bm.edges if key(e) == target('EDGE', 16, 5))
            assert bmesh.ops.rotate_edges(bm, edges=[edge], use_ccw=True)['edges']
        elif case == 'second_merge':
            bm = contract(16, 5)
        elif case == 'asymmetric':
            v = vertex(12.5, 5)
            values = tuple(v[points])
            v[points] = (values[0] + .125, *values[1:])
        elif case == 'fan_flip':
            chosen.normal_flip()
        elif case in ('same_edge_rank', 'edge_alias'):
            token, record = rows()['EDGE-11-5']
            parent = bm.edges.layers.int.get(tracking.layer_names(token, 'EDGE')[1])
            old = next(edge for edge in bm.edges if edge[parent])
            if case == 'edge_alias':
                old[parent] = 0
            next(e for e in bm.edges if key(e) == expected('EDGE', target('EDGE', 13, 5)))[parent] = 1
        else:
            assert case in ('nonadjacent', 'duplicate_shell')
        pick('POINT', ((18, 6, 1),))
        unchanged_rejection(bm, token)
        print('REJECT', case, flush=True)
    return dict(rejected=cases)


def direct_rejection(bm, token, record):
    before = state(bm)
    try:
        merge.resolve(bm, token, record, inherit=True)
    except tracking.TrackingError:
        assert before == state(bm)
        return
    raise AssertionError('Lost component accepted')


def domains():
    bm = load()

    def original(domain, *coords):
        want = [target(domain, x, y) for x, y in coords]
        indices = tuple(i for i, item in enumerate(elements(bm, domain)) if key(item) in want)
        assert len(indices) == len(coords)
        return indices

    selection = {'POINT': original('POINT', (10, 6)), 'EDGE': original('EDGE', (11, 5), (13, 5)),
                 'FACE': original('FACE', (11, 5), (12, 4), (12, 5), (13, 4))}
    shared = tuple(rows().values())
    mixed = evidence.capture(bm, 'f' * 32, selection, shared)
    lost = dict(selection, POINT=original('POINT', (12, 5)))
    lost_record = evidence.capture(bm, 'e' * 32, lost, shared)
    v1 = {domain: evidence.capture(bm, key_char * 32, {domain: selection[domain]})
          for domain, key_char in (('EDGE', 'a'), ('FACE', 'b'))}
    bm = contract()
    result = sets._resolve(bm, 'f' * 32, mixed)
    lengths = {d: len(indices) for d, indices in result.items()}
    assert lengths == {'POINT': 1, 'EDGE': 2, 'FACE': 4}
    direct_rejection(bm, 'e' * 32, lost_record)
    for domain, key_char in (('EDGE', 'a'), ('FACE', 'b')):
        assert v1[domain]['version'] == 1
        assert sets._resolve(bm, key_char * 32, v1[domain])[domain] == result[domain]

    # A complete recreation carrying all original labels is indistinguishable.
    chosen = next(f for f in bm.faces if key(f) == expected('FACE', target('FACE', 12, 4)))
    verts = list(chosen.verts)
    attrs = [(layer, chosen[layer]) for layer in bm.faces.layers.int.values()]
    bm.faces.remove(chosen)
    substitute = bm.faces.new(verts)
    for layer, value in attrs:
        substitute[layer] = value
    token, record = rows()['FACE-12-4']
    seq = bm.faces
    seq.ensure_lookup_table()
    index, = sets._resolve(bm, token, record)['FACE']
    assert seq[index] == substitute

    bm = load()
    adjacent = [f for f in bm.faces if key(f) in (target('FACE', 12, 4), target('FACE', 12, 5))]
    assert len(adjacent) == 2
    bmesh.ops.triangulate(bm, faces=adjacent)
    record = evidence.capture(bm, 'c' * 32, {'EDGE': original('EDGE', (11, 5))})
    before = len(bm.verts), len(bm.edges), len(bm.faces)
    bm = contract()
    after = len(bm.verts), len(bm.edges), len(bm.faces)
    assert tuple(a - b for a, b in zip(before, after)) == (1, 3, 2)
    direct_rejection(bm, 'c' * 32, record)
    return dict(mixed=lengths, v1=True, lostMixedRejected=True, trianglesRejected=True,
                indistinguishableCompleteRewrite=True)


def run():
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
    C.preferences.use_preferences_save = False
    C.preferences.edit.use_global_undo = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    stage = sys.argv[-1]
    ordered = stage.startswith('ordered_')
    action = stage.removeprefix('ordered_')
    if action in ('create', 'reopen'):
        data = central(action == 'create', ordered=ordered)
    elif action == 'origins':
        data = origins(ordered=ordered)
    else:
        data = {'negative': negative, 'domains': domains}[action]()
    data['modules'] = {m.__name__: digest(Path(m.__file__)) for m in (component_collapse, merge, sets, evidence)}
    (WORK / 'checks.json').write_text(json.dumps(data, indent=2), encoding='utf8')
    print('COLLAPSE_OK', stage)


run()
