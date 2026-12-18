# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""M116: joined component sets with external owners and artist attributes."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
CASES = ('external', 'collision')
DOMAINS = ('POINT', 'EDGE', 'FACE')
ART = ('axismeld_component_sets', 'axismeld_face_bookmarks')
# Face count, corners per face, and world X offset.
LAYOUT = dict(A=(3, 3, 0), B=(2, 4, 0), C=(4, 4, 20), D=(3, 4, 40))


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--case', choices=(*CASES, 'both'), default='external')
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and assertions required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    result = dict(passed=False, binary=digest(exe), script=digest(SCRIPT), cases={})
    try:
        for case in CASES if args.case == 'both' else (args.case,):
            work = root/case
            work.mkdir()
            log = work/'events.log'
            cmd = [str(exe), '--background', '--factory-startup', '--threads', '1', '--offline-mode',
                   '--disable-autoexec', '--python-exit-code', '1', '--python', str(SCRIPT), '--', case]
            run = result['cases'][case] = run_private(cmd, isolated_environment(work), log, timeout=150)
            raw = log.read_bytes()
            sys.stdout.buffer.write(raw[-2000:])
            trace = work/'states.jsonl'
            rows = [json.loads(line) for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
            run['steps'] = [r['stage'] for r in rows]
            run['errors'] = {r['stage']: r['errors'] for r in rows if r.get('errors')}
            blend = work/'joined.blend'
            if blend.exists():
                run['blend'] = digest(blend)
            run['passed'] = bool(run['returncode'] == run['foreground'] == 0 and run['samples'] > 0
                                 and 'blend' in run and not run['errors']
                                 and run['steps'] == ['before', 'join', 'joined', 'reopen', 'done']
                                 and b'M116_OK' in raw and raw.rstrip().endswith(b'Blender quit')
                                 and not any(x in raw for x in
                                             (b'Traceback', b'Not freed memory blocks', b'BLI_assert failed:')))
            if run['foreground'] or run['returncode'] or not raw.rstrip().endswith(b'Blender quit'):
                break
        result['passed'] = all(r['passed'] for r in result['cases'].values())
    finally:
        (root/'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def record(stage, **kwargs):
    with (ROOT/'states.jsonl').open('a', encoding='utf8') as out:
        print(json.dumps(dict(stage=stage, **kwargs)), file=out)
    print('M116', stage, kwargs.get('errors', []), flush=True)


def base(name):
    return ('ABCD'.index(name)+1)*10000


def geometry(name):
    count, width, x = LAYOUT[name]
    points = [(x+3*i+u, v, 0) for i in range(count)
              for u, v in ((0, 0), (1, 0), (1, 1), (0, 1))[:width]]
    points.extend([(x+j, 3, 0) for j in range(3)])
    polys = [tuple(range(i*width, (i+1)*width)) for i in range(count)]
    return points, [(len(points)-3, len(points)-2)], polys


def edge_code(name, a, b):
    return base(name)+min(a, b)*100+max(a, b)


def ring(seq):
    return min(seq[i:]+seq[:i] for i in range(len(seq)))


def reference(names):
    data = {d: {} for d in DOMAINS}
    for name in names:
        verts, wires, faces = geometry(name)
        offset = base(name)
        for i, co in enumerate(verts):
            data['POINT'][offset+i] = co
        for i, poly in enumerate(faces):
            data['FACE'][offset+i] = ring(tuple(offset+j for j in poly))
            wires.extend(zip(poly, poly[1:]+poly[:1]))
        for a, b in wires:
            data['EDGE'][edge_code(name, a, b)] = tuple(sorted((offset+a, offset+b)))
    return data


def targets(joined):
    specs = {}
    for name in 'ABC':
        points, wires, faces = geometry(name)
        owner = 'B' if joined and name == 'A' else name
        values = dict(POINT=base(name)+len(points)-1, EDGE=edge_code(name, *wires[0]),
                      FACE=base(name)+len(faces)-1)
        mixed = DOMAINS['ABC'.index(name)]
        entries = [('Quick '+d, d, val) for d, val in values.items()]
        entries.extend([('Quick Mixed', mixed, values[mixed]), ('Bookmark Across', 'FACE', base(name))])
        if name in 'AB':
            entries.extend([('Quick '+name, 'FACE', base(name)),
                            ('Bookmark '+name, 'FACE', values['FACE'])])
        for label, domain, code in entries:
            specs.setdefault(label, {}).setdefault(owner, {}).setdefault(domain, []).append(code)
    return specs


def closure(data, requested):
    out = {d: set(requested.get(d, ())) for d in DOMAINS}
    by_pair = {pair: i for i, pair in data['EDGE'].items()}
    for i in out['FACE']:
        loop = data['FACE'][i]
        out['EDGE'].update(by_pair[tuple(sorted(pair))] for pair in zip(loop, loop[1:]+loop[:1]))
    for i in out['EDGE']:
        out['POINT'].update(data['EDGE'][i])
    return {d: sorted(ids) for d, ids in out.items()}


def role(label):
    return fb if label.startswith('Bookmark') else groups


def create(name):
    verts, edges, faces = geometry(name)
    scale = -1 if name == 'A' else 1
    mesh = bpy.data.meshes.new('Mesh'+name)
    mesh.from_pydata([(scale*x, y, z) for x, y, z in verts], edges, faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    C.scene.collection.objects.link(obj)
    obj.scale.x = scale
    for d in DOMAINS:
        attr = mesh.attributes.new('Artist'+d, 'INT', d)
        for i, item in enumerate(attr.data):
            item.value = edge_code(name, *mesh.edges[i].vertices) if d == 'EDGE' else base(name)+i
    if name == 'B':
        for key in ART:
            obj[key] = 'artist-'+key
            attr = mesh.attributes.new(key, 'INT', 'FACE')
            for i, item in enumerate(attr.data):
                item.value = -base(name)-i
        mesh.attributes.active = mesh.attributes['ArtistFACE']


def select(names):
    assert C.mode == 'OBJECT'
    for obj in C.scene.objects:
        obj.select_set(obj.name in names)
    C.view_layer.objects.active = C.scene.objects['B']
    C.view_layer.update()
    assert {o.name for o in C.selected_objects} == set(names)


def enter(names):
    select(names)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert {o.name for o in C.objects_in_mode} == set(names)


def leave():
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    C.view_layer.update()


def domains(bm):
    return dict(POINT=bm.verts, EDGE=bm.edges, FACE=bm.faces)


def mode(spec):
    return tuple(any(d in values for values in spec.values()) for d in DOMAINS)


def choose(spec):
    flags = mode(spec)
    C.tool_settings.mesh_select_mode = flags
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    for obj in C.objects_in_mode:
        bm = bmesh.from_edit_mesh(obj.data)
        bm.select_mode = {d for d, enabled in zip(('VERT', 'EDGE', 'FACE'), flags) if enabled}
        bm.select_history.clear()
        bm.faces.active = None
        for d, seq in domains(bm).items():
            tag = seq.layers.int['Artist'+d]
            for elem in seq:
                if elem[tag] in spec.get(obj.name, {}).get(d, ()):
                    elem.select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)


def setup():
    assert set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'} and fb.available()
    assert ART == (groups.DIRECTORY, fb.DIRECTORY)
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for name in INPUTS:
        create(name)
    enter('ABC')
    tokens = {}
    for label, spec in targets(False).items():
        choose(spec)
        tokens[label] = role(label).edit(C, 'CREATE', name=label)
    leave()
    assert len(set(tokens.values())) == len(tokens)
    conflict = ''
    if CASE == 'collision':
        token = tokens['Quick A']
        rec, = [r[4] for r in groups._read(C.scene.objects['A']) if r[0] == token]
        conflict = tracking.layer_names(rec.get('storage', token), 'FACE')[-1]
        attr = C.scene.objects['A'].data.attributes[conflict]
        assert attr.domain == 'FACE' and attr.data_type == 'INT'
        d = C.scene.objects['D']
        assert not getattr(d, groups.DIRECTORY) and not getattr(d, fb.DIRECTORY)
        layer = d.data.attributes.new(conflict, 'INT', 'FACE')
        assert layer.name == conflict
        for item, value in zip(layer.data, SENTINELS, strict=True):
            item.value = value
        entries = {r[0]: r[4] for r in groups._read(C.scene.objects['A'])}
        edge = tokens['Quick EDGE']
        key = tracking.layer_names(entries[edge].get('storage', edge), 'EDGE')[-1]
        assert C.scene.objects['A'].data.attributes[key].domain == 'EDGE'
        layer = d.data.attributes.new(key, 'FLOAT', 'POINT')
        assert layer.name == key
        for i, item in enumerate(layer.data):
            item.value = i + .25
        evidence = groups.evidence.layers(token, rec)
        point, = [k for k in evidence if k.endswith('_p')]
        group = d.vertex_groups.new(name=point)
        assert group.name == point
        group.add([0, 2], .625, 'REPLACE')
        conflict = (conflict, key, point)
    return tokens, conflict


def mesh_state(obj):
    mesh = obj.data
    ids = {d: [v.value for v in mesh.attributes['Artist'+d].data] for d in DOMAINS}
    assert all(len(set(values)) == len(values) for values in ids.values())
    verts = ids['POINT']
    return dict(POINT={i: tuple(obj.matrix_world @ v.co)
                       for i, v in zip(verts, mesh.vertices, strict=True)},
                EDGE={i: tuple(sorted(verts[k] for k in e.vertices))
                      for i, e in zip(ids['EDGE'], mesh.edges, strict=True)},
                FACE={i: ring(tuple(verts[k] for k in p.vertices))
                      for i, p in zip(ids['FACE'], mesh.polygons, strict=True)})


def artist_values(obj, name):
    mesh = obj.data
    attr = mesh.attributes[name]
    assert attr.domain == 'FACE' and attr.data_type == 'INT'
    return {k.value: v.value for k, v in zip(mesh.attributes['ArtistFACE'].data, attr.data, strict=True)}


def members(label, token):
    resolved = {}
    for obj, parts in role(label).members(C, token).items():
        seqs = domains(bmesh.from_edit_mesh(obj.data))
        converted = resolved[obj.name] = {}
        for d, indices in parts.items():
            seq = seqs[d]
            tag = seq.layers.int['Artist'+d]
            values = [item[tag] for item in seq]
            assert all(0 <= i < len(values) for i in indices)
            converted[d] = sorted(values[i] for i in indices)
    return resolved


def selected():
    result = {}
    for obj in C.objects_in_mode:
        parts = result[obj.name] = {}
        for d, seq in domains(bmesh.from_edit_mesh(obj.data)).items():
            tag = seq.layers.int['Artist'+d]
            parts[d] = sorted(item[tag] for item in seq if item.select)
    return result


def inspect(stage, tokens, conflict):
    joined = stage != 'before'
    names = 'BC' if joined else INPUTS
    assert set(C.scene.objects.keys()) == set(names) == set(bpy.data.objects.keys())
    specs = targets(joined)
    data = {name: reference(INPUTS.replace('C', '') if joined and name == 'B' else name) for name in names}
    state = dict(tokens=tokens, expected=specs, geometry={}, artists={}, slots={}, members={}, recall={},
                 errors=[], exceptions={})
    errors = state['errors']
    for obj in C.scene.objects:
        actual = state['geometry'][obj.name] = mesh_state(obj)
        if actual != data[obj.name]:
            errors.append(obj.name+' geometry')
        for m in (groups, fb):
            rows = groups._read(obj, directory=m.DIRECTORY)
            for token, label, slot, size, record_data in rows:
                state['slots'].setdefault(label, []).append([obj.name, slot, size])
                if (tokens.get(label) != token or role(label) is not m or
                        obj.name not in specs.get(label, {}) or
                        record_data.get('group', record_data['domain']) !=
                        ('MIXED' if label == 'Quick Mixed' else next(iter(specs[label][obj.name])))):
                    errors.append(obj.name+' invalid directory row '+label)
    b = C.scene.objects['B']
    state['active_attribute'] = getattr(b.data.attributes.active, 'name', None)
    for key in ART:
        values = state['artists'][key] = artist_values(b, key)
        if b.get(key) != 'artist-'+key or any(values.get(i) != -i for i in reference('B')['FACE']):
            errors.append('B artist data '+key)
    if conflict:
        try:
            face, point, weight = conflict
            owner = b if joined else C.scene.objects['D']
            values = state['artists'][face] = artist_values(owner, face)
            mesh = owner.data
            attr = mesh.attributes[point]
            assert attr.domain == 'POINT' and attr.data_type == 'FLOAT'
            ids = [v.value for v in mesh.attributes['ArtistPOINT'].data]
            numbers = state['artists'][point] = dict(zip(ids, [v.value for v in attr.data], strict=True))
            expected = {i: (i - base('D') + .25 if i >= base('D') else 0.0) for i in ids}
            if numbers != expected:
                errors.append('collision user domain or values')
            index = owner.vertex_groups[weight].index
            weights = state['artists'][weight] = {i: g.weight for i, v in zip(ids, mesh.vertices, strict=True)
                                                 for g in v.groups if g.group == index}
            if weights != {base('D'): .625, base('D')+2: .625}:
                errors.append('vertex group collision')
            if any(values.get(base('D')+i) != value for i, value in enumerate(SENTINELS)):
                errors.append('collision user values')
            if joined and any(values[i] != 0 for i in reference('AB')['FACE']):
                errors.append('internal labels leaked into artist layer')
        except Exception:
            errors.append('collision layer missing or wrong type')
            state['exceptions']['collision'] = traceback.format_exc()
    enter(names)
    for label, spec in specs.items():
        slots = state['slots'].get(label, [])
        if (sorted(r[0] for r in slots) != sorted(spec) or sorted(r[1] for r in slots) != list(range(len(spec)))
                or any(r[2] != len(spec) for r in slots)):
            errors.append(label+' slots')
        try:
            actual = state['members'][label] = members(label, tokens[label])
            if actual != spec:
                errors.append(label+' members')
        except Exception:
            errors.append(label+' unresolved')
            state['exceptions'][label] = traceback.format_exc()
        if role(label) is groups:
            try:
                assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
                missed = groups.recall(C, tokens[label])
                actual = state['recall'][label] = selected()
                wanted = {n: closure(data[n], spec.get(n, {})) for n in names}
                if missed or tuple(C.tool_settings.mesh_select_mode) != mode(spec) or actual != wanted:
                    errors.append(label+' recall')
            except Exception:
                errors.append(label+' recall exception')
                state['exceptions'][label+' recall'] = traceback.format_exc()
    leave()
    record(stage, **state)
    return not errors


def run():
    assert __debug__ and bpy.app.background and C.mode == 'OBJECT' and not bpy.data.filepath
    assert not bpy.app.online_access and not C.preferences.filepaths.use_scripts_auto_execute
    assert ROOT.name == CASE and CASE in CASES and Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    tokens, conflict = setup()
    assert inspect('before', tokens, conflict), 'Fixture did not establish exact pre-join membership'
    select(INPUTS.replace('C', ''))
    assert C.active_object.name == 'B' and not C.scene.objects['C'].select_get()
    ids = {n: (C.scene.objects[n].session_uid, C.scene.objects[n].data.session_uid) for n in 'BC'}
    status = bpy.ops.object.join()
    C.view_layer.update()
    record('join', status=sorted(status), inputs=INPUTS.replace('C', ''), conflict=conflict,
           objects=sorted(C.scene.objects.keys()), active=C.active_object.name)
    assert status == {'FINISHED'} and C.active_object.name == 'B' and not C.scene.objects['C'].select_get()
    assert all((C.scene.objects[n].session_uid, C.scene.objects[n].data.session_uid) == ids[n] for n in 'BC')
    ok = inspect('joined', tokens, conflict)
    path = ROOT/'joined.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    checksum = digest(path)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    reopened = inspect('reopen', tokens, conflict)
    assert digest(path) == checksum
    record('done', blend=checksum)
    if ok and reopened:
        print('M116_OK', CASE, flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_sets as groups, face_bookmarks as fb, component_tracking as tracking

    ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    C, CASE = bpy.context, sys.argv[-1]
    INPUTS = 'ABCD' if CASE == 'collision' else 'ABC'
    SENTINELS = (0, 713, -991)
    run()
