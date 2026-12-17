# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with an isolated AxisMeld --background --python. Default: observe only.
Append -- --verify for strict checks and .blend reopen (optionally followed
by case names). Outside Blender, --baseline DIR examines only old JSONL;
it cannot certify a build or claim a reopened file.

All three domains live on one Mesh with two disjoint cubes. Immediately
after native duplication Blender selects the output and deselects the input.
Use this, the original incident vertices, and subsequent translation as the
oracle. Never infer membership from the tracking attributes under test.
"""
import json
import os
from pathlib import Path
import sys

D = ('POINT', 'EDGE', 'FACE')
BOX = [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
       (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]
FACES = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
CASES = ('face', 'adjacent', 'remote', 'edge', 'point')


def closure(parts, elements):
    verts, edges, faces = (set(parts.get(d, ())) for d in D)
    by_pair = {frozenset(pair): i for i, pair in enumerate(elements['EDGE'])}
    for index in faces:
        ring = elements['FACE'][index]
        for a, b in zip(ring, ring[1:] + ring[:1]):
            edges.add(by_pair[frozenset((a, b))])
    for i in edges:
        verts.update(elements['EDGE'][i])
    if 'POINT' in parts:
        edges.update(i for i, pair in enumerate(elements['EDGE']) if set(pair) <= verts)
    if 'POINT' in parts or 'EDGE' in parts:
        for i, ring in enumerate(elements['FACE']):
            if all(by_pair[frozenset((a, b))] in edges for a, b in zip(ring, ring[1:] + ring[:1])):
                faces.add(i)
    return dict(POINT=sorted(verts), EDGE=sorted(edges), FACE=sorted(faces))


def verify(log, cases, *, baseline=False):
    rows = {case: {} for case in cases}
    for line in log.read_text(encoding='utf8').splitlines():
        row = json.loads(line)
        phases = rows[row['case']]
        assert row['phase'] not in phases
        phases[row['phase']] = row
    failures = []
    stats = {}

    def check(field, actual, wanted):
        if actual != wanted:
            failures.append(dict(case=label, phase=phase, field=field, actual=actual, expected=wanted))

    for label, data in rows.items():
        phase = 'input'
        src = data[phase]
        initial = src['elements']
        rings = [list(f) for f in FACES] + [[v + 8 for v in f] for f in FACES]
        check('faces', initial['FACE'], rings)
        check('vertices', src['co'], [list(p) for p in BOX] + [[x + 6, y, z] for x, y, z in BOX])
        check('edge count', len(initial['EDGE']), 24)
        edges = {frozenset(v): i for i, v in enumerate(initial['EDGE'])}
        top, far = edges[frozenset((4, 5))], edges[frozenset((12, 13))]
        original = dict(TopPoint={'POINT': [7]}, TopEdge={'EDGE': [top]}, TopFace={'FACE': [1]},
                        FarPoint={'POINT': [15]}, FarEdge={'EDGE': [far]}, FarFace={'FACE': [7]},
                        Mixed={'POINT': [2], 'EDGE': [top], 'FACE': [7]})
        target = dict(face={'FACE': [1]}, adjacent={'FACE': [1, 2]}, remote={'FACE': [7]},
                      edge={'EDGE': [top]}, point={'POINT': [7]})[label]
        start = closure(target, initial)
        check('input selection', src['selection']['selected'], start)
        pairs = data['provenance']['pairs']
        copies = {d: dict(pairs[d]) for d in D}
        result = {name: {d: sorted(ids + [copies[d][i] for i in ids if i in copies[d]])
                         for d, ids in parts.items()} for name, parts in original.items()}
        expanded = data['coincident']['elements']
        sources = {}
        for d in D:
            n = len(initial[d])
            check(d + ' input pairs', sorted(copies[d]), start[d])
            check(d + ' output pairs', sorted(copies[d].values()), list(range(n, n + len(start[d]))))
            check(d + ' size', len(expanded[d]), n + len(start[d]))
            check(d + ' original', expanded[d][:n], initial[d])
            sources[d] = list(range(n)) + [i for i, j in sorted(pairs[d], key=lambda p: p[1])]
            for i, j in pairs[d]:
                want = [copies['POINT'][v] for v in initial[d][i]]
                actual = expanded[d][j]
                if d == 'EDGE':
                    actual, want = sorted(actual), sorted(want)
                check(f'{d} pair {i}->{j}', actual, want)
        stage_names = ['input', 'coincident', 'moved', 'reentered']
        audits = [('control', 'input'), ('read-before-move', 'coincident'), ('recall', 'moved'),
                  ('read-reentered', 'reentered')]
        if not baseline:
            stage_names.append('reopened')
            audits.append(('recall-reopened', 'reopened'))
        for phase in stage_names:
            row = data[phase]
            base = phase == 'input'
            origin = {d: list(range(len(initial[d]))) for d in D} if base else sources
            check('topology', row['elements'], initial if base else expanded)
            coords = []
            for j, i in enumerate(origin['POINT']):
                x, y, z = src['co'][i]
                coords.append([x, y, z + (3 if j >= 16 and phase not in ('input', 'coincident') else 0)])
            check('positions', row['co'], coords)
            check('active attribute', row['activeAttribute'], 'ArtistPOINT')
            for d in D:
                check('Artist' + d, row['layers'].get('Artist' + d),
                      dict(domain=d, values=[1000 + i for i in origin[d]]))
            check('seams', row['seams'], [j for j, i in enumerate(origin['EDGE']) if i in (top, far)])
            check('UV', row['uv'], [[[i, 0], [i + 1, 0], [i + 1, 1], [i, 1]] for i in origin['FACE']])
            if not base:
                check('selection', row['selection']['selected'], {d: sorted(copies[d].values()) for d in D})
                check('mode', row['selection']['mode'], src['selection']['mode'])
                check('directory', row['directory'], data['coincident']['directory'])
                check('layers', row['layers'], data['coincident']['layers'])
            if phase in ('coincident', 'moved'):
                kinds = dict(zip(('BMVert', 'BMEdge', 'BMFace'), D))
                check('history', row['selection']['history'],
                      [[k, copies[kinds[k]][i]] for k, i in src['selection']['history']])
                check('active face', row['selection']['active'], copies['FACE'].get(src['selection']['active']))
        for phase, model in audits:
            records = data[phase]['results']
            check('groups', sorted(records), sorted(original))
            stats_row = stats.setdefault(phase, dict(total=0, exact=0, rejected=0, recalled=0))
            for name, wanted in (original if model == 'input' else result).items():
                item = records.get(name, {})
                stats_row['total'] += 1
                check(name + ' token', item.get('token'), data['control']['results'][name]['token'])
                check(name + ' kind', item.get('kind'), 'MIXED' if len(wanted) > 1 else next(iter(wanted)))
                check(name + ' members', item.get('resolved', item.get('rejected')), wanted)
                stats_row['rejected'] += int('rejected' in item)
                stats_row['exact'] += int(item.get('resolved') == wanted)
                if phase.startswith('recall') or phase == 'control':
                    actual = item.get('after', {})
                    selection = closure(wanted, data[model]['elements'])
                    mode = [d in wanted for d in D]
                    check(name + ' recall', item.get('missed', item.get('recallError')), 0)
                    check(name + ' closure', actual.get('selected'), selection)
                    check(name + ' mode', actual.get('mode'), mode)
                    check(name + ' rejected selection mutation', item.get('rejectionChangedSelection'), False)
                    stats_row['recalled'] += int(item.get('missed') == 0 and actual.get('selected') == selection
                                                 and actual.get('mode') == mode)
    return dict(passed=not baseline and not failures, offline=baseline, stats=stats, failures=failures)


if 'bpy' not in sys.modules:
    import hashlib
    if len(sys.argv) != 3 or sys.argv[1] != '--baseline':
        raise SystemExit('Expected --baseline <previous observation directory>')
    log = Path(sys.argv[2]) / 'observations.jsonl'
    proof = verify(log, CASES, baseline=True)
    proof['sha256'] = hashlib.sha256(log.read_bytes()).hexdigest()
    print(json.dumps(proof, indent=2))
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_sets as sets

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
VERIFY = '--verify' in sys.argv


def edit():
    return bmesh.from_edit_mesh(C.edit_object.data)


def sequences():
    bm = edit()
    return dict(zip(D, (bm.verts, bm.edges, bm.faces)))


def corners(e):
    return [e.index] if isinstance(e, bmesh.types.BMVert) else [v.index for v in e.verts]


def selection():
    return dict(mode=list(C.tool_settings.mesh_select_mode),
                selected={d: [i for i, e in enumerate(seq) if e.select] for d, seq in sequences().items()},
                history=[(type(e).__name__, e.index) for e in edit().select_history],
                active=edit().faces.active.index if edit().faces.active is not None else None)


def pick(parts):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(d in parts for d in D)
    bm = edit()
    bm.select_history.clear()
    bm.faces.active = None
    for d, seq in sequences().items():
        for i, e in enumerate(seq):
            if i in parts.get(d, ()):
                e.select_set(True)
                bm.select_history.add(e)
                if d == 'FACE':
                    bm.faces.active = e
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def journal(label, row):
    with (ROOT / 'observations.jsonl').open('a', encoding='utf8') as out:
        out.write(json.dumps(dict(case=label, **row), allow_nan=False) + '\n')


def snapshot(label, phase):
    bm = edit()
    seqs = sequences()
    for seq in seqs.values():
        seq.index_update()
    elements, layers = {}, {}
    for d, seq in seqs.items():
        elements[d] = [corners(e) for e in seq]
        for store, vector in ((seq.layers.int, False), (seq.layers.float_vector, True)):
            for name in store.keys():
                layer = store[name]
                layers[name] = dict(domain=d, values=[list(e[layer]) if vector else e[layer] for e in seq])
    uv = bm.loops.layers.uv['Corners']
    row = dict(phase=phase, elements=elements, co=[list(v.co) for v in bm.verts],
               layers=layers, selection=selection(), directory=getattr(C.edit_object, sets.DIRECTORY),
               activeAttribute=getattr(C.edit_object.data.attributes.active, 'name', None),
               uv=[[list(loop[uv].uv) for loop in f.loops] for f in bm.faces],
               seams=[i for i, e in enumerate(bm.edges) if e.seam])
    journal(label, row)
    return row


def fixture():
    if C.mode == 'EDIT_MESH':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    mesh = bpy.data.meshes.new('TwoIslands')
    mesh.from_pydata(BOX + [(x + 6, y, z) for x, y, z in BOX], [],
                     FACES + [tuple(i + 8 for i in f) for f in FACES])
    mesh.update()
    obj = bpy.data.objects.new('Panels', mesh)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    C.view_layer.objects.active = obj
    obj.select_set(True)
    layer = mesh.uv_layers.new(name='Corners')
    for face in mesh.polygons:
        for i, loop in enumerate(face.loop_indices):
            layer.uv[loop].vector = (face.index + int(i in (1, 2)), int(i >= 2))
    for domain in D:
        attr = mesh.attributes.new('Artist' + domain, 'INT', domain)
        for i, item in enumerate(attr.data):
            item.value = 1000 + i
    mesh.attributes.active = mesh.attributes['ArtistPOINT']
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    for seq in sequences().values():
        seq.index_update()

    def edge(a, b):
        e, = [e for e in edit().edges if set(corners(e)) == {a, b}]
        e.seam = True
        return e.index

    near, far = edge(4, 5), edge(12, 13)
    assert [corners(f) for f in edit().faces][1] == list(FACES[1])
    # Point 2 has no edge to either 4 or 5. Vertex-mode upward flush
    # cannot turn the three-domain mixed selection into two domains.
    groups = dict(TopPoint={'POINT': [7]}, TopEdge={'EDGE': [near]}, TopFace={'FACE': [1]},
                  FarPoint={'POINT': [15]}, FarEdge={'EDGE': [far]}, FarFace={'FACE': [7]},
                  Mixed={'POINT': [2], 'EDGE': [near], 'FACE': [7]})
    for name, parts in groups.items():
        pick(parts)
        sets.edit(C, 'CREATE', name=name)
    assert len(sets.rows(C)) == 7 and any(row[2] == 'MIXED' for row in sets.rows(C))
    return groups, dict(face={'FACE': [1]}, adjacent={'FACE': [1, 2]}, remote={'FACE': [7]},
                        edge={'EDGE': [near]}, point={'POINT': [7]})


def audit(label, phase, groups, *, recall):
    results = {}
    for token, name, kind in sets.rows(C):
        if VERIFY and recall:
            pick({'POINT': [3]})  # Independent known selection, including on a failed recall.
        state = selection()
        row = dict(token=token, kind=kind, original=groups[name])
        try:
            result = sets.members(C, token)
            assert list(result) == [C.edit_object]
            found = {d: list(ids) for d, ids in result[C.edit_object].items()}
            row['resolved'] = found
        except ValueError as error:
            row['rejected'] = str(error)
        assert state == selection()
        if recall:
            try:
                row['missed'] = sets.recall(C, token)
            except ValueError as error:
                row['recallError'] = str(error)
            row['before'] = state
            row['after'] = selection()
            row['rejectionChangedSelection'] = 'recallError' in row and row['after'] != state
        if phase == 'control':
            assert row.get('resolved') == groups[name] and row['missed'] == 0, row
        results[name] = row
    journal(label, dict(phase=phase, results=results))
    print('DUPLICATE_AUDIT', label, phase, {k: r.get('rejected', r.get('resolved')) for k, r in results.items()},
          flush=True)
    return results


def compare(before, coincident, moved):
    # Match the selected outputs to the original selected primitives by
    # unordered incidence. An isolated duplicate edge may reverse direction.
    pairs = {}
    for d in D:
        src = before['selection']['selected'][d]
        dst = coincident['selection']['selected'][d]
        assert len(src) == len(dst)
        assert dst == moved['selection']['selected'][d]
        assert len(before['elements'][d]) + len(src) == len(moved['elements'][d])
        assert coincident['elements'][d] == moved['elements'][d]

        def key(row, i):
            return sorted(tuple(row['co'][v]) for v in row['elements'][d][i])

        pairs[d] = []
        for i in src:
            j, = [k for k in dst if key(coincident, k) == key(before, i)]
            pairs[d].append([i, j])
        for i, points in enumerate(before['elements'][d]):
            assert i not in dst and moved['elements'][d][i] == points
    for i, (x, y, z) in enumerate(coincident['co']):
        assert moved['co'][i] == [x, y, z + (3 if i in coincident['selection']['selected']['POINT'] else 0)]
    assert moved['co'][:len(before['co'])] == before['co']
    return pairs


def run(label):
    groups, cases = fixture()
    audit(label, 'control', groups, recall=True)
    pick(cases[label])
    before = snapshot(label, 'input')
    assert bpy.ops.mesh.duplicate() == {'FINISHED'}
    same = snapshot(label, 'coincident')
    at_rest = audit(label, 'read-before-move', groups, recall=False)
    assert bpy.ops.transform.translate(value=(0, 0, 3)) == {'FINISHED'}
    moved = snapshot(label, 'moved')
    pairs = compare(before, same, moved)
    journal(label, dict(phase='provenance', pairs=pairs))
    results = audit(label, 'recall', groups, recall=True)
    domain, = cases[label]
    pick({domain: moved['selection']['selected'][domain]})
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    path = ROOT / (label + '.blend')
    assert not path.exists()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True) == {'FINISHED'}
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    snapshot(label, 'reentered')
    reentered = audit(label, 'read-reentered', groups, recall=False)
    if VERIFY:
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
        assert Path(bpy.data.filepath).resolve() == path and len(C.scene.objects) == 1
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        snapshot(label, 'reopened')
        audit(label, 'recall-reopened', groups, recall=True)
    return dict(pairs=pairs, initial=groups, coincident=at_rest, moved=results,
                reentered=reentered, blend=path.name, userLayers={d: moved['layers']['Artist' + d]['values'] for d in D})


assert not (ROOT / 'observations.jsonl').exists()
requested = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
if VERIFY:
    requested.remove('--verify')
assert not requested or len(set(requested)) == len(requested) and set(requested) <= set(CASES)
runs = {case: run(case) for case in requested or CASES}
report = dict(observation=not VERIFY, cases=runs)
if VERIFY:
    report.update(verify(ROOT / 'observations.jsonl', runs))
with (ROOT / 'result.json').open('x', encoding='utf8') as out:
    json.dump(report, out, indent=2)
if VERIFY:
    print('MESH_DUPLICATE_STATS', report['stats'], flush=True)
    assert report['passed'], (len(report['failures']), report['failures'][:2])
print('DUPLICATE_MESH_VERIFIED' if VERIFY else 'DUPLICATE_MESH_OBSERVED', list(runs), flush=True)
