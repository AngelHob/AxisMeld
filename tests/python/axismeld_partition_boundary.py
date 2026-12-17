# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate shared endpoints and corner data on both halves of Separate Selected."""
import argparse
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()
VERTS = [(0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 0), (3, 0, 0), (3, 1, 0)]
FACES = [(0, 1, 2, 3), (1, 4, 5, 2)]
UVS = [(i/16, (8-i)/16) for i in range(8)]
ART, UV = 'ArtistCorner', 'Print'
BOTH = 'Panels'
SPEC = {'point': ('Corner', 'POINT'), 'edge': ('Joint', 'EDGE'), 'face': (BOTH, 'FACE'),
        'bookmark': (BOTH, 'FACE')}
USER = {'axismeld_component_sets': 'artist quick data', 'axismeld_face_bookmarks': 'artist face data',
        'axismeld_quick_manifest': 'artist manifest data'}


def signature(path):
    with path.open('rb') as f:
        return file_digest(f, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    args = parser.parse_args()
    if not __debug__ or sys.platform != 'win32':
        parser.error('Windows and assertions required')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_monitor_runner import run_private
    from axismeld_test_environment import isolated_environment

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--background', '--factory-startup', '--threads', '1', '--offline-mode',
           '--disable-autoexec', '--python-exit-code', '1', '--python', str(SCRIPT)]
    result = dict(passed=False, script=signature(SCRIPT), binary=signature(exe))
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=150))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2000:])
        trace = root / 'states.jsonl'
        rows = [json.loads(line) for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
        result['steps'] = [r['stage'] for r in rows]
        result['failures'] = [r['stage'] for r in rows if r.get('failures')]
        blend = root / 'partition.blend'
        if blend.exists():
            result['blend'] = signature(blend)
        result['passed'] = bool(result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                                and 'blend' in result and not result['failures'] and result['steps'][-1:] == ['done']
                                and b'PARTITION_BOUNDARY_OK' in data and b'Traceback' not in data
                                and data.rstrip().endswith(b'Blender quit') and b'Not freed memory blocks' not in data)
    finally:
        (root / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
    if not result['passed']:
        raise SystemExit(1)


def record(stage, **kwargs):
    with (ROOT / 'states.jsonl').open('a', encoding='utf8') as f:
        print(json.dumps(dict(stage=stage, **kwargs)), file=f)
    print(stage, kwargs.get('failures', []), flush=True)


def wire():
    mesh = dict(vertices=list(map(list, VERTS)), faces=list(map(list, FACES)),
                uvs=[dict(name=UV, data=list(map(list, UVS)))])
    node = dict(id='panel', name='Sheet', type='MESH', parent=None, mesh=mesh,
                matrix=[float(i % 5 == 0) for i in range(16)])
    return dict(version=1, nodes=[node], fps=24, start=1, end=10, materials={},
                quickSetsVersion=1, quickSets=[], isolateSetsVersion=1, isolateSets=[])


def setup():
    assert set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    C.scene.unit_settings.system = 'NONE'
    SOURCE.write_bytes(b'//Maya ASCII 2026 scene\n// Synthetic receipt fixture only.\n')
    data = wire()
    direct.validate(data)
    with patch.object(direct, 'read', return_value=(SOURCE, signature(SOURCE), data)):
        native_scene.load(C, SOURCE)
    obj = C.scene.objects['Sheet']
    raw = obj[direct.TAG]
    manifest = getattr(obj, set_origins.MANIFEST)
    receipt = direct.source_tag(raw)
    assert receipt and receipt['sha'] == signature(SOURCE) and receipt['id'] == 'panel'
    assert receipt['source'] == str(SOURCE) and manifest.startswith(set_origins.MANIFEST_PREFIX)
    payload = json.loads(manifest[len(set_origins.MANIFEST_PREFIX):])
    assert payload['batch'] == receipt['batch'] and direct.fingerprint(payload) == receipt['quickSetManifest']
    for key, value in USER.items():
        obj[key] = value
    assert getattr(obj, set_origins.MANIFEST) == manifest and not getattr(obj, groups.DIRECTORY)
    assert not getattr(obj, bookmarks.DIRECTORY)
    mesh = obj.data
    edges = [tuple(sorted(e.vertices)) for e in mesh.edges]
    for domain, values in [('POINT', range(6)), ('EDGE', [10*a+b for a, b in edges]), ('FACE', range(2))]:
        attr = mesh.attributes.new('Artist'+domain, 'INT', domain)
        for i, value in enumerate(values):
            attr.data[i].value = 100+value
    attr = mesh.attributes.new(ART, 'FLOAT_VECTOR', 'CORNER')
    for i, item in enumerate(attr.data):
        item.vector = (i, 2, -3)
    mesh.attributes.active = attr
    enter([obj])
    tokens = {}
    for key, (name, domain) in SPEC.items():
        choose(domain)
        tokens[key] = ROLES[key].edit(C, 'CREATE', name=name)
    assert len(set(tokens.values())) == 4 and all(set_management.valid_token(t) for t in tokens.values())
    return obj, tokens, (raw, manifest)


def enter(objects):
    assert C.mode == 'OBJECT'
    for obj in C.scene.objects:
        obj.select_set(obj in objects)
    C.view_layer.objects.active = objects[0]
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert set(C.objects_in_mode) == set(objects)


def leave():
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    C.view_layer.update()


def choose(domain, only_b=False):
    C.tool_settings.mesh_select_mode = tuple(d == domain for d in ('POINT', 'EDGE', 'FACE'))
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    mesh = C.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    bm.select_mode = {'VERT' if domain == 'POINT' else domain}
    bm.select_history.clear()
    seq = {'POINT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[domain]
    ids = seq.layers.int['Artist'+domain]
    wanted = {'POINT': [101], 'EDGE': [112], 'FACE': [101] if only_b else [100, 101]}[domain]
    for item in seq:
        if item[ids] in wanted:
            item.select_set(True)
            bm.select_history.add(item)
            if domain == 'FACE':
                bm.faces.active = item
    bm.select_flush_mode()
    assert sorted(item[ids] for item in seq if item.select) == wanted
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)


def capture(obj):
    bm = bmesh.from_edit_mesh(obj.data)
    p = bm.verts.layers.int['ArtistPOINT']
    e = bm.edges.layers.int['ArtistEDGE']
    f = bm.faces.layers.int['ArtistFACE']
    uv = bm.loops.layers.uv[UV]
    art = bm.loops.layers.float_vector[ART]
    ids = dict(POINT=[v[p]-100 for v in bm.verts], EDGE=[edge[e]-100 for edge in bm.edges],
               FACE=[face[f]-100 for face in bm.faces])
    positions = sorted((v[p]-100, tuple(v.co)) for v in bm.verts)
    edges = sorted((edge[e]-100, tuple(sorted(v[p]-100 for v in edge.verts))) for edge in bm.edges)
    corners = {}
    for face in bm.faces:
        ring = [(l.vert[p]-100, tuple(l[uv].uv), tuple(l[art])) for l in face.loops]
        corners[face[f]-100] = min(ring[i:]+ring[:i] for i in range(len(ring)))
    layers = {}
    for seq, store, cast in [(bm.verts, bm.verts.layers.float_vector, tuple),
                             (bm.edges, bm.edges.layers.int, int), (bm.faces, bm.faces.layers.int, int)]:
        for name in store.keys():
            if name.startswith('.axm_'):
                layer = store[name]
                layers[name] = [cast(item[layer]) for item in seq]
    return dict(ids=ids, positions=positions, edges=edges, corners=corners, layers=layers,
                attributes=active(obj), hidden=sum(item.hide for seq in (bm.verts, bm.edges, bm.faces) for item in seq))


def expected(indices):
    points = sorted({v for i in indices for v in FACES[i]})
    edges = {tuple(sorted(pair)) for i in indices for pair in zip(FACES[i], FACES[i][1:]+FACES[i][:1])}
    corners = {}
    for i in indices:
        ring = [(v, UVS[4*i+j], (4*i+j, 2, -3)) for j, v in enumerate(FACES[i])]
        corners[i] = min(ring[j:]+ring[:j] for j in range(4))
    return dict(positions=[(v, VERTS[v]) for v in points], edges=sorted((10*a+b, (a, b)) for a, b in edges),
                corners=corners, attributes=(ART, UV), hidden=0)


def active(obj):
    return tuple(getattr(a, 'name', None) for a in (obj.data.attributes.active, obj.data.uv_layers.active))


def directories(obj):
    return [getattr(obj, role.DIRECTORY) for role in (groups, bookmarks)]


def inspect_edit(stage, objects, tokens, source, initial=False):
    indices = {o.name: ([0, 1] if initial else [int(o.name != 'Sheet')]) for o in objects}
    checks, physical, users, reads, metadata = [], {}, {}, {}, {}
    before = {o.name: directories(o) for o in objects}
    for obj in objects:
        name = obj.name
        record(stage+'/read/'+name, raw=before[name])
        actual = physical[name] = capture(obj)
        for field, want in expected(indices[name]).items():
            if actual[field] != want:
                checks.append([name, field, want])
        if sorted(actual['ids']['FACE']) != indices[name]:
            checks.append([name, 'face IDs'])
        users[name] = {k: obj.get(k) for k in USER}
        if users[name] != USER:
            checks.append([name, 'user properties'])
        info = (obj.get(direct.TAG), getattr(obj, set_origins.MANIFEST))
        metadata[name] = dict(has_tag=direct.TAG in obj, valid=direct.is_source_tag(info[0]),
                              has_manifest=bool(info[1]))
        if name == 'Sheet':
            if info != source:
                checks.append([name, 'receipt changed'])
        elif direct.TAG in obj or info[1]:
            checks.append([name, 'inherited source'])
        required = set()
        for role, raw in zip((groups, bookmarks), before[name]):
            rows = groups._decode(raw, directory=role.DIRECTORY)
            keys = [key for key in SPEC if ROLES[key] is role]
            if set(row[0] for row in rows) != {tokens[key] for key in keys}:
                checks.append([name, role.DIRECTORY, 'token mismatch'])
                continue
            for token, title, slot, count, entry in rows:
                key, = [k for k in keys if tokens[k] == token]
                if (title, entry['domain']) != SPEC[key] or (slot, count) != (0, 1):
                    checks.append([name, key, 'slot or domain'])
                if ('copy' in entry) != (name != 'Sheet'):
                    checks.append([name, key, 'copy identity'])
                required.update(evidence.layers(token, entry))
        if set(actual['layers']) != required:
            checks.append([name, 'tracking layers', sorted(required)])
    for key, token in tokens.items():
        domain = SPEC[key][1]
        want = {name: {'POINT': [1], 'EDGE': [12], 'FACE': faces}[domain] for name, faces in indices.items()}
        try:
            parts = ROLES[key].members(C, token)
            found = {}
            for obj, domains in parts.items():
                if set(domains) != {domain} or obj.name not in physical:
                    checks.append([key, 'wrong owner/domain', obj.name, sorted(domains)])
                    continue
                values = physical[obj.name]['ids'][domain]
                assert all(0 <= i < len(values) for i in domains[domain])
                found[obj.name] = sorted(values[i] for i in domains[domain])
        except set_management.SetError as ex:
            found = str(ex)
        reads[key] = found
        if found != want:
            checks.append([key, 'members', want])
    if before != {o.name: directories(o) for o in objects}:
        checks.append(['read changed directory'])
    result = dict(physical=physical, users=users, metadata=metadata, reads=reads, raw=before)
    record(stage, failures=checks, **result)
    if checks:
        FAILURES.append(stage)
    return result


def inspect_split(stage, tokens, source):
    assert C.mode == 'OBJECT'
    obj = C.scene.objects['Sheet']
    other, = [o for o in C.scene.objects if o != obj]
    assert obj.data != other.data
    result = {}
    for label, objects in [('original', [obj]), ('new', [other]), ('together', [obj, other])]:
        path = stage+'/'+label
        values = {o.name: active(o) for o in objects}
        failed = [name for name, value in values.items() if value != (ART, UV)]
        record(path+'/mesh', active=values, failures=failed)
        if failed:
            FAILURES.append(path+'/mesh')
        enter(objects)
        result[label] = inspect_edit(path, objects, tokens, source)
        leave()
    for label, item in [('original', obj), ('new', other)]:
        for field in ('physical', 'raw'):
            if result[label][field][item.name] != result['together'][field][item.name]:
                FAILURES.append(stage+'/'+label+'/'+field)
    return result


def run():
    assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    assert not C.preferences.filepaths.use_scripts_auto_execute and bookmarks.available()
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
    assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = False
    record('start', build=bpy.app.build_hash.decode(errors='replace'))
    obj, tokens, source = setup()
    record('created', tokens=tokens, receipt=sha256(source[0].encode()).hexdigest(), source=signature(SOURCE))
    inspect_edit('initial', [obj], tokens, source, initial=True)
    assert not FAILURES, FAILURES
    choose('FACE', only_b=True)
    record('separate')
    assert bpy.ops.mesh.separate(type='SELECTED') == {'FINISHED'}
    leave()
    before = inspect_split('split', tokens, source)
    path = ROOT / 'partition.blend'
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
    digest = signature(path)
    record('saved', blend=digest)
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
    after = inspect_split('reopen', tokens, source)
    if after != before:
        FAILURES.append('reopen mismatch')
    if digest != signature(path) or signature(SOURCE) != direct.source_tag(source[0])['sha']:
        FAILURES.append('file hash')
    record('done', failures=FAILURES)
    assert not FAILURES, FAILURES
    print('PARTITION_BOUNDARY_OK', flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bmesh
    import bpy
    from axismeld import component_evidence as evidence, component_sets as groups, face_bookmarks as bookmarks
    from axismeld import set_management, set_origins
    from axismeld.exchange import direct, native_scene

    C = bpy.context
    ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    SOURCE = ROOT / 'synthetic.ma'
    ROLES = {k: bookmarks if k == 'bookmark' else groups for k in SPEC}
    FAILURES = []
    run()
