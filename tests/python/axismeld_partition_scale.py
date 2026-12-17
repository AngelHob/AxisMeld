# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Time one native loose-part split and verify all roles in a re-opened file."""
import argparse
from contextlib import contextmanager
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns

SCRIPT = Path(__file__).resolve()
# key -> (catalog, user-facing title, domain)
SPEC = {'all': ('quick', 'All', 'FACE'), 'stripe': ('quick', 'Stripe', 'FACE'),
        'sill': ('quick', 'Sill', 'EDGE'), 'bookmark': ('bookmark', 'All', 'FACE')}


def corners(i):
    a, b = (i % 32) * 3, (i // 32) * 3
    return [(a + x, b + y, 0) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]


def includes(key, i):
    return key != 'stripe' or i % 3 == 1


def digest(path):
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding='utf8')


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--pieces', type=int, default=64)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__ or not 2 <= args.pieces <= 512:
        parser.error('Requires Windows, assertions and 2–512 pieces')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--background', '--factory-startup', '--threads', '1', '--disable-autoexec',
           '--offline-mode', '--python-exit-code', '1', '--python', str(SCRIPT), '--', str(args.pieces)]
    result = dict(binary=digest(exe), script=digest(SCRIPT), pieces=args.pieces, passed=False)
    env = isolated_environment(root)
    start = perf_counter_ns()
    try:
        result.update(run_private(cmd, env, log, timeout=360))
        result['process_ms'] = (perf_counter_ns() - start) / 1e6
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-2200:])
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and b'PARTITION_SCALE_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit')
                            and (root / 'summary.json').exists())
    finally:
        if (root / 'summary.json').exists():
            result['measurement'] = json.loads((root / 'summary.json').read_text('utf8'))
        write(root / 'result.json', result)
    if not result['passed']:
        raise SystemExit(1)


@contextmanager
def timed(key):
    start = perf_counter_ns()
    try:
        yield
    finally:
        elapsed = (perf_counter_ns() - start) / 1e6
        SUMMARY['ms'][key] = elapsed
        print(key, round(elapsed, 3), 'ms', flush=True)
        write(ROOT / 'summary.json', SUMMARY)


def setup():
    assert C.mode == 'OBJECT' and set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for old in list(C.scene.objects):
        bpy.data.objects.remove(old, do_unlink=True)
    mesh = bpy.data.meshes.new('Panels')
    mesh.from_pydata([v for i in range(N) for v in corners(i)], [],
                     [tuple(range(i, i + 4)) for i in range(0, 4 * N, 4)])
    mesh.update()
    attr = mesh.attributes.new('ArtistFace', 'INT', 'FACE')
    for i, item in enumerate(attr.data):
        item.value = i
    obj = bpy.data.objects.new('Panels', mesh)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    tokens = {}
    for key, (role, label, domain) in SPEC.items():
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        C.tool_settings.mesh_select_mode = (False, domain == 'EDGE', domain == 'FACE')
        bm = bmesh.from_edit_mesh(mesh)
        bm.select_mode = {domain}
        layer = bm.faces.layers.int['ArtistFace']
        for face in bm.faces:
            i = face[layer]
            if includes(key, i):
                if domain == 'EDGE':
                    edge, = [e for e in face.edges if {tuple(v.co) for v in e.verts} == set(corners(i)[:2])]
                    edge.select_set(True)
                else:
                    face.select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        tokens[key] = ROLES[role].edit(C, 'CREATE', name=label)
    assert len(set(tokens.values())) == len(SPEC) and all(tokens.values())
    return tokens


def audit(tokens):
    objects = list(C.scene.objects)
    assert len(objects) == len({obj.data for obj in objects}) == N
    parts, seen = {}, {key: set() for key in SPEC}
    layer_bytes = text_bytes = layers = records = 0
    for obj in objects:
        mesh = obj.data
        assert (len(mesh.vertices), len(mesh.edges), len(mesh.polygons)) == (4, 4, 1)
        i = mesh.attributes['ArtistFace'].data[0].value
        assert 0 <= i < N and i not in parts
        points = [tuple(v.co) for v in mesh.vertices]
        ring = [points[j] for j in mesh.polygons[0].vertices]
        assert any(ring[j:] + ring[:j] == corners(i) for j in range(4)), i
        edges = sorted(tuple(sorted(points[j] for j in e.vertices)) for e in mesh.edges)
        assert edges == sorted(tuple(sorted(pair)) for pair in zip(ring, ring[1:] + ring[:1]))
        raw, required = {}, set()
        for role, module in ROLES.items():
            text = raw[role] = getattr(obj, module.DIRECTORY)
            text_bytes += len(text.encode('utf8'))
            rows = quick._decode(text, directory=module.DIRECTORY)
            expected = {tokens[k]: k for k, (catalog, _, _) in SPEC.items() if role == catalog and includes(k, i)}
            assert {row[0] for row in rows} == expected.keys(), (i, role)
            for token, title, slot, total, entry in rows:
                k = expected[token]
                assert (role, title, entry['domain']) == SPEC[k] and (slot, total) == (0, 1)
                occurrence = entry.get('copy')
                assert occurrence not in seen[k] and (occurrence is None or sets.valid_token(occurrence)), (i, k)
                seen[k].add(occurrence)
                required.update(quick.evidence.layers(token, entry))
                records += 1
        stored = {}
        for attr in mesh.attributes:
            if attr.name.startswith('.axm_'):
                domain, kind = {'p': ('POINT', 'FLOAT_VECTOR'), 'e': ('EDGE', 'INT'),
                                'f': ('FACE', 'INT'), 'w': ('FACE', 'INT')}[attr.name[-1]]
                assert (attr.domain, attr.data_type) == (domain, kind)
                vector = kind == 'FLOAT_VECTOR'
                stored[attr.name] = [tuple(v.vector) if vector else v.value for v in attr.data]
                layer_bytes += len(attr.data) * (12 if vector else 4)
                layers += 1
        assert required == stored.keys(), (i, required ^ stored.keys())
        parts[i] = sha256(json.dumps([raw, stored], sort_keys=True, allow_nan=False).encode()).hexdigest()
    assert all(None in occurrences for occurrences in seen.values())
    return dict(records=records, occurrences={k: len(v) for k, v in seen.items()}, directory_bytes=text_bytes,
                tracking_layers=layers, tracking_payload_bytes=layer_bytes, parts=parts)


def menus(tokens):
    providers = {'quick': lambda: tuple(quick.menu_rows(C)), 'bookmark': lambda: tuple(bookmarks.rows(C)),
                 'scene': lambda: isolation.menu_entries(C.scene)}
    for key, provider in providers.items():
        costs = []
        for _ in range(4):
            start = perf_counter_ns()
            rows = provider()
            costs.append((perf_counter_ns() - start) / 1e6)
            if key == 'scene':
                entry, = rows
                assert entry.enabled and entry.editable
                assert (entry.kind, entry.token, entry.name) == ('FACE_BOOKMARK', tokens['bookmark'], 'All')
            else:
                assert sorted(rows) == sorted((tokens[k], label, domain)
                                              for k, (catalog, label, domain) in SPEC.items() if catalog == key)
        SUMMARY['menu_ms'][key] = dict(first=costs[0], repeat=costs[1:], median=median(costs[1:]))


def resolve(tokens):
    for k, (role, _, domain) in SPEC.items():
        start = perf_counter_ns()
        parts = ROLES[role].members(C, tokens[k])
        elapsed = (perf_counter_ns() - start) / 1e6
        with timed('validate_' + k):
            SUMMARY['members_ms'][k] = elapsed
            found = []
            for obj, domains in parts.items():
                assert set(domains) == {domain}
                index, = domains[domain]
                bm = bmesh.from_edit_mesh(obj.data)
                face, = bm.faces
                i = face[bm.faces.layers.int['ArtistFace']]
                if domain == 'EDGE':
                    edges = list(bm.edges)
                    assert 0 <= index < len(edges)
                    assert {tuple(v.co) for v in edges[index].verts} == set(corners(i)[:2]), i
                else:
                    assert index == 0
                found.append(i)
            assert sorted(found) == [i for i in range(N) if includes(k, i)], k
        del parts


def run():
    assert __debug__ and 2 <= N <= 512 and bpy.app.background and bpy.app.factory_startup
    assert not bpy.app.online_access and not C.preferences.filepaths.use_scripts_auto_execute
    assert not bpy.data.filepath and bookmarks.available()
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    for path in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(path).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = C.preferences.edit.use_global_undo = False
    with timed('setup'):
        tokens = setup()
    SUMMARY['tokens'] = tokens
    with timed('separate_operator'):
        status = bpy.ops.mesh.separate(type='LOOSE')
    assert status == {'FINISHED'}
    with timed('leave_and_update'):
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        C.view_layer.update()
    with timed('audit_before_save'):
        before = audit(tokens)
        SUMMARY['storage'] = {key: value for key, value in before.items() if key != 'parts'}
    write(ROOT / 'parts.json', before['parts'])
    path = ROOT / 'pieces.blend'
    with timed('save'):
        status = bpy.ops.wm.save_as_mainfile(filepath=str(path))
    assert status == {'FINISHED'}
    SUMMARY['file_bytes'] = path.stat().st_size
    with timed('reopen'):
        status = bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    assert status == {'FINISHED'}
    with timed('audit_after_reopen'):
        assert audit(tokens) == before
    with timed('enter_all'):
        for obj in C.scene.objects:
            obj.select_set(True)
        C.view_layer.objects.active = C.scene.objects[0]
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert len(C.objects_in_mode) == N
    menus(tokens)
    write(ROOT / 'summary.json', SUMMARY)
    resolve(tokens)
    SUMMARY['file_sha256'] = digest(path)
    write(ROOT / 'summary.json', SUMMARY)
    print('PARTITION_SCALE_OK', SUMMARY['menu_ms'], SUMMARY['members_ms'], flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_sets as quick, face_bookmarks as bookmarks, view_isolation as isolation
    from axismeld import component_partition, set_management as sets

    C, ROOT = bpy.context, Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    N = int(sys.argv[-1])
    ROLES = dict(quick=quick, bookmark=bookmarks)
    SUMMARY = dict(pieces=N, ms={}, menu_ms={}, members_ms={}, partition_sha256=digest(Path(component_partition.__file__)))
    run()
