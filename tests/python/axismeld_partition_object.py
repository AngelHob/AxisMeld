# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object-mode Separate of coincident islands, several materials, a wire and a lone point."""
import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys
import traceback

SCRIPT = Path(__file__).resolve()
CASES = ('material', 'loose')
TITLE = 'Panel mix'
FACES = [tuple(range(i, i+4)) for i in range(0, 16, 4)]
MATERIALS = (0, 1, 2, 0)
UV = ('Bake', 'Paint')
COLOR = ('BaseTint', 'MaskTint')
USER = {'axismeld_component_sets': 'artist-quick', 'axismeld_face_bookmarks': 'artist-bookmark'}
POINTS = [(offset+x, y, 0) for offset in (0, 0, 3, 6) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
POINTS.extend([(9, 0, 0), (10, 0, 0), (9, 0, 0)])


def edge_id(pair):
    a, b = sorted(pair)
    return a*32+b


def parts(case):
    blocks = [tuple(f) for f in FACES]
    if case == 'material':
        return sorted([blocks[0]+blocks[3], blocks[1], blocks[2]])
    return sorted(blocks+[(16, 17), (18,)])


def geometry(points):
    ids = [i for i, ring in enumerate(FACES) if set(ring) <= set(points)]
    edges = [edge_id(pair) for i in ids for pair in zip(FACES[i], FACES[i][1:]+FACES[i][:1])]
    if 16 in points:
        edges.append(edge_id((16, 17)))
    return dict(POINT=sorted(points), EDGE=sorted(edges), FACE=ids)


def target(case, role):
    if role == 'bookmark':
        return {'FACE': [0, 1]}
    data = dict(POINT=[12], EDGE=[edge_id((4, 5))], FACE=[0])
    if case == 'loose':
        data['POINT'].append(18)
        data['EDGE'].append(edge_id((16, 17)))
    return data


def expected(case, role, owners):
    result = {}
    for domain, values in target(case, role).items():
        found = sorted(set(values).intersection(owners[domain]))
        if found:
            result[domain] = found
    return result


def digest(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--case', choices=(*CASES, 'all'), default='all')
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows and assertions required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, binary=digest(exe), script=digest(SCRIPT), cases={})
    try:
        for case in CASES if args.case == 'all' else (args.case,):
            work = root / case
            work.mkdir()
            cmd = [str(exe), '--background', '--threads', '1', '--factory-startup', '--offline-mode',
                   '--disable-autoexec', '--python-exit-code', '1', '--python', str(SCRIPT), '--', case]
            log = work / 'events.log'
            status = report['cases'][case] = run_private(cmd, isolated_environment(work), log, timeout=150)
            data = log.read_bytes()
            sys.stdout.buffer.write(data[-1800:])
            trace = work / 'states.jsonl'
            rows = [json.loads(line) for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
            status['steps'] = [row['stage'] for row in rows]
            status['failures'] = [row['stage'] for row in rows if row.get('errors')]
            path = work / 'parts.blend'
            if path.exists():
                status['blend'] = digest(path)
            status['passed'] = bool(status['returncode'] == status['foreground'] == 0 and status['samples'] > 0
                                    and 'blend' in status and not status['failures'] and status['steps'][-1:] == ['done']
                                    and f'PARTITION_OBJECT_OK {case}'.encode() in data and b'Traceback' not in data
                                    and data.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in data)
            (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
        report['passed'] = all(row['passed'] for row in report['cases'].values())
    finally:
        (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')
    if not report['passed']:
        raise SystemExit(1)


def record(stage, errors=(), **info):
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as stream:
        print(json.dumps(dict(case=CASE, stage=stage, errors=errors, **info)), file=stream)
    print(stage, errors, flush=True)
    if errors:
        FAILURES.append(stage)


def uv_value(i, channel):
    return (i/32, (i+channel+1)/32)


def color_value(i, channel):
    return (i/32, channel/2, 0.25, 1.)


def setup():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    mesh = bpy.data.meshes.new('Islands')
    wire = CASE == 'loose'
    mesh.from_pydata(POINTS if wire else POINTS[:16], [(16, 17)] if wire else [], FACES)
    mesh.update()
    if not wire:
        for i in range(3):
            mesh.materials.append(bpy.data.materials.new('Finish'+str(i)))
        for face, index in zip(mesh.polygons, MATERIALS):
            face.material_index = index
    for domain, values in [('POINT', range(len(mesh.vertices))), ('EDGE', [edge_id(e.vertices) for e in mesh.edges]),
                           ('FACE', range(4))]:
        attr = mesh.attributes.new('Artist'+domain, 'INT', domain)
        for i, v in enumerate(values):
            attr.data[i].value = 1000+v
    for index, name in enumerate(UV):
        layer = mesh.uv_layers.new(name=name, do_init=False)
        for i, data in enumerate(layer.uv):
            data.vector = uv_value(i, index)
    mesh.uv_layers.active_index = 1
    mesh.uv_layers[0].active_render = True
    attr = mesh.attributes.new('ArtistCorner', 'FLOAT_VECTOR', 'CORNER')
    for i, item in enumerate(attr.data):
        item.vector = (i, -i, 2)
    for index, name in enumerate(COLOR):
        attr = mesh.color_attributes.new(name, 'FLOAT_COLOR', 'POINT')
        for i, data in enumerate(attr.data):
            data.color = color_value(i, index)
    mesh.color_attributes.active_color = mesh.color_attributes[COLOR[1]]
    mesh.color_attributes.default_color_name = COLOR[0]
    mesh.attributes.active = mesh.attributes['ArtistPOINT']
    obj = bpy.data.objects.new('Panel', mesh)
    C.scene.collection.objects.link(obj)
    for name, value in USER.items():
        obj[name] = value
        assert not getattr(obj, name)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    tokens = {}
    for key, role in ROLES.items():
        mixed = key == 'quick'
        C.tool_settings.mesh_select_mode = (mixed, mixed, True)
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        bm = bmesh.from_edit_mesh(mesh)
        bm.select_mode = {'VERT', 'EDGE', 'FACE'} if mixed else {'FACE'}
        for domain, seq in [('FACE', bm.faces), ('EDGE', bm.edges), ('POINT', bm.verts)]:
            ids = seq.layers.int['Artist'+domain]
            for item in seq:
                if item[ids]-1000 in target(CASE, key).get(domain, ()):
                    item.select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(mesh, destructive=False, loop_triangles=False)
        del bm, seq, ids, item
        tokens[key] = role.edit(C, 'CREATE', name=TITLE)
    assert tokens['quick'] != tokens['bookmark']
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert list(C.selected_objects) == [obj] and C.active_object == obj
    return tokens


def labels(bm):
    result = {}
    for domain, seq in [('POINT', bm.verts), ('EDGE', bm.edges), ('FACE', bm.faces)]:
        result[domain] = []
        if seq:
            layer = seq.layers.int['Artist'+domain]
            result[domain] = [x[layer]-1000 for x in seq]
    return result


def inspect_object(obj, bm, tokens, initial, state, issues):
    mesh = obj.data
    ids = labels(bm)
    state['ids'] = ids
    points = tuple(sorted(ids['POINT']))
    state['points'] = points
    actual = {d: sorted(indices) for d, indices in ids.items()}
    if actual != geometry(points):
        issues.append('geometry IDs')
    pid = bm.verts.layers.int['ArtistPOINT']
    for vert, i in zip(bm.verts, ids['POINT']):
        if not 0 <= i < len(POINTS) or tuple(vert.co) != POINTS[i]:
            issues.append(['vertex', i, tuple(vert.co)])
    for edge, i in zip(bm.edges, ids['EDGE']):
        if edge_id([v[pid]-1000 for v in edge.verts]) != i:
            issues.append(['edge', i])
    state['active'] = (getattr(mesh.attributes.active, 'name', None),
                       getattr(mesh.color_attributes.active_color, 'name', None),
                       mesh.color_attributes.default_color_name)
    if state['active'] != ('ArtistPOINT', COLOR[1], COLOR[0]):
        issues.append('active attribute or color')
    for index, name in enumerate(COLOR):
        color = mesh.color_attributes[name]
        if color.domain != 'POINT' or len(color.data) != len(points):
            issues.append(['color domain', name])
        for item, mark in zip(color.data, mesh.attributes['ArtistPOINT'].data):
            if tuple(item.color) != color_value(mark.value-1000, index):
                issues.append(['color', name, mark.value])
    if ids['FACE']:
        state['uv'] = (getattr(mesh.uv_layers.active, 'name', None),
                       [layer.name for layer in mesh.uv_layers if layer.active_render])
        if state['uv'] != (UV[1], [UV[0]]):
            issues.append('active or render UV')
        vectors = bm.loops.layers.float_vector['ArtistCorner']
        uvs = [bm.loops.layers.uv[name] for name in UV]
        state['materials'] = [mat.name for mat in mesh.materials]
        state['face_slots'] = []
        for face, i in zip(bm.faces, ids['FACE']):
            ring = tuple(loop.vert[pid]-1000 for loop in face.loops)
            if not any(ring[j:]+ring[:j] == FACES[i] for j in range(4)):
                issues.append(['winding', i, ring])
                continue
            for loop, mark in zip(face.loops, ring):
                j = 4*i+FACES[i].index(mark)
                if tuple(loop[vectors]) != (j, -j, 2) or any(
                        tuple(loop[layer].uv) != uv_value(j, k) for k, layer in enumerate(uvs)):
                    issues.append(['corner', i, j])
            state['face_slots'].append((i, face.material_index))
            if CASE == 'material':
                finish = 'Finish'+str(MATERIALS[i])
                if initial:
                    if state['materials'][face.material_index] != finish:
                        issues.append(['source material', i])
                elif state['materials'] != [finish] or face.material_index != 0:
                    issues.append(['partition material', i, finish])
    required = set()
    state['records'] = {}
    for key, role in ROLES.items():
        raw = state['raw'][key]
        want = expected(CASE, key, ids)
        if not want:
            if raw:
                issues.append([key, 'unexpected catalog on empty recipient'])
            continue
        rows = groups._decode(raw, directory=role.DIRECTORY)
        if len(rows) != 1:
            issues.append([key, 'row count', len(rows)])
            continue
        token, title, slot, count, entry = rows[0]
        tag = entry.get('copy')
        group = entry.get('group', entry['domain'])
        row = state['records'][key] = dict(copy=tag, group=group, slot=slot, total=count, expected=want)
        if ((token, title, slot, count) != (tokens[key], TITLE, 0, 1) or
                group != ('MIXED' if key == 'quick' else 'FACE')):
            issues.append([key, 'token, name, slot or group'])
        required.update(groups.evidence.layers(token, entry))
        try:
            resolved = groups._resolve(bm, token, entry, mesh=mesh)
            found = {}
            for domain, indices in resolved.items():
                assert all(0 <= i < len(ids[domain]) for i in indices)
                found[domain] = sorted(ids[domain][i] for i in indices)
            row['found'] = found
            if want != found:
                issues.append([key, 'physical members'])
        except Exception:
            issues.append([key, traceback.format_exc()])
    state['tracking'] = {}
    for attr in mesh.attributes:
        if attr.name.startswith('.axm_'):
            state['tracking'][attr.name] = dict(domain=attr.domain, type=attr.data_type,
                values=[tuple(x.vector) if attr.data_type == 'FLOAT_VECTOR' else x.value for x in attr.data])
    state['required'] = sorted(required)
    if required != state['tracking'].keys():
        issues.append(['tracking layers', sorted(required.symmetric_difference(state['tracking']))])


def snapshot(stage, tokens):
    C.view_layer.update()
    assert C.mode == 'OBJECT'
    objects = list(C.scene.objects)
    assert all(o.type == 'MESH' and not o.data.is_editmode for o in objects)
    assert len({o.data for o in objects}) == len(objects)
    initial = stage == 'before'
    states, problems = {}, []
    for obj in objects:
        issues = []
        state = states[obj.name] = dict(raw={k: getattr(obj, role.DIRECTORY) for k, role in ROLES.items()},
                                        user={k: obj.get(k) for k in USER})
        if state['user'] != USER:
            issues.append('user properties')
        bm = bmesh.new()
        try:
            bm.from_mesh(obj.data)
            inspect_object(obj, bm, tokens, initial, state, issues)
        except Exception:
            issues.append(traceback.format_exc())
        finally:
            bm.free()
        if issues:
            problems.append(obj.name)
        record(stage+'/'+obj.name, issues, state=state)
    want = parts(CASE)
    if initial:
        want = [tuple(sorted(i for item in want for i in item))]
    got = sorted(row.get('points', ()) for row in states.values())
    if got != want:
        problems.append(['partition', got, want])
    for key in ROLES:
        copies = [s['records'][key]['copy'] for s in states.values() if key in s.get('records', {})]
        total = sum(bool(expected(CASE, key, geometry(points))) for points in want)
        if len(copies) != total or copies.count(None) != 1 or len(set(copies)) != len(copies):
            problems.append([key, 'identity', copies, total])
    record(stage, problems, tokens=tokens)
    return states


def run():
    assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert not C.preferences.filepaths.use_scripts_auto_execute and bookmarks.available()
    assert CASE in CASES and ROOT.name == CASE and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = False
    record('start', build=bpy.app.build_hash.decode(errors='replace'))
    tokens = setup()
    snapshot('before', tokens)
    assert not FAILURES, FAILURES
    assert C.mode == 'OBJECT' and list(C.selected_objects) == [C.active_object]
    record('operator', mode=C.mode, type=CASE.upper())
    assert bpy.ops.mesh.separate(type=CASE.upper()) == {'FINISHED'}
    split = snapshot('split', tokens)
    path = ROOT / 'parts.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    signature = digest(path)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    again = snapshot('reopen', tokens)
    if split != again or digest(path) != signature:
        FAILURES.append('persistence')
    record('done', tuple(FAILURES))
    assert not FAILURES, FAILURES
    print('PARTITION_OBJECT_OK', CASE, flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_sets as groups, face_bookmarks as bookmarks

    C = bpy.context
    CASE = sys.argv[-1]
    ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    ROLES = dict(quick=groups, bookmark=bookmarks)
    FAILURES = []
    run()
