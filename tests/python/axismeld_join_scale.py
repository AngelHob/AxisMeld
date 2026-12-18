# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded native Separate -> Join. Measure old-layer expansion and verify persisted roles."""
import argparse
from collections import Counter
from contextlib import contextmanager
import ctypes as ct
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
from time import perf_counter_ns
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()
PIECES = (64, 256, 512)
LIMIT = 192 * 1024 ** 2


def sizes(width):
    return {'POINT': 2 * (width + 1), 'EDGE': 3 * width + 1, 'FACE': width}


def projected(n, width):
    counts = sizes(width)
    return n*n*(24*counts['POINT'] + 4*counts['EDGE'] + 12*counts['FACE'])


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=SCRIPT.parent)
    parser.add_argument('--pieces', type=int, choices=PIECES, default=64)
    parser.add_argument('--columns', type=int, default=1)
    args = parser.parse_args()
    if sys.platform != 'win32' or not __debug__:
        parser.error('Windows with assertions required')
    if not 1 <= args.columns <= 32 or projected(args.pieces, args.columns) > LIMIT:
        parser.error('Use 1-32 columns within the 192 MiB layer budget, e.g. 256x32 or 512x8')
    fixtures = args.fixtures.resolve(strict=True)
    sys.path.insert(0, str(fixtures))
    import axismeld_partition_scale as fx
    from axismeld_test_environment import isolated_environment
    from axismeld_monitor_runner import run_private

    exe, root = args.blender.resolve(strict=True), args.output.resolve()
    assert not root.is_relative_to(exe.parent)
    root.mkdir(parents=True, exist_ok=False)
    log = root / 'events.log'
    cmd = [str(exe), '--background', '--factory-startup', '--threads', '1', '--disable-autoexec',
           '--offline-mode', '--python-exit-code', '1', '--python', str(SCRIPT),
           '--', str(fixtures), str(args.pieces), str(args.columns)]
    result = dict(binary=fx.digest(exe), script=fx.digest(SCRIPT), fixture=fx.digest(Path(fx.__file__)),
                  pieces=args.pieces, columns=args.columns, passed=False)
    try:
        result.update(run_private(cmd, isolated_environment(root), log, timeout=420))
        data = log.read_bytes()
        sys.stdout.buffer.write(data[-1800:])
        result['passed'] = (result['returncode'] == result['foreground'] == 0 and result['samples'] > 0
                            and b'JOIN_SCALE_OK' in data and b'Traceback' not in data
                            and b'Not freed memory blocks' not in data and data.rstrip().endswith(b'Blender quit')
                            and (root / 'summary.json').exists())
    finally:
        if (root / 'summary.json').exists():
            result['measurement'] = json.loads((root / 'summary.json').read_text('utf8'))
        fx.write(root / 'result.json', result)
    if not result['passed']:
        raise SystemExit(1)


def memory(stage):
    # Win64 PROCESS_MEMORY_COUNTERS_EX. Peaks span the whole worker lifetime.
    assert ct.sizeof(ct.c_void_p) == 8
    info = ct.create_string_buffer(80)
    fn = ct.windll.kernel32.K32GetProcessMemoryInfo
    fn.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_uint32]
    if not fn(ct.c_void_p(-1), info, len(info)):
        raise ct.WinError()
    REPORT['memory_bytes'][stage] = {
        label: ct.c_uint64.from_buffer(info, offset).value for label, offset in
        [('peak_working', 8), ('working', 16), ('peak_commit', 64), ('private', 72)]}


@contextmanager
def timed(label):
    start = perf_counter_ns()
    try:
        yield
    finally:
        elapsed = REPORT['ms'][label] = (perf_counter_ns() - start) / 1e6
        memory(label)
        fx.write(ROOT / 'summary.json', REPORT)
        print(label, round(elapsed, 3), 'ms', flush=True)


def point(index):
    island, local = divmod(index, 2 * (W + 1))
    x, y, _ = fx.corners(island)[0]
    return (x * (W + 2) // 3 + local // 2, y + local % 2, 0)


def ring(face):
    i = 2 * (face + face // W)
    return (i, i + 2, i + 3, i + 1)


def setup():
    assert set(C.scene.objects.keys()) == {'Cube', 'Camera', 'Light'}
    for obj in list(C.scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    mesh = bpy.data.meshes.new('Panels')
    mesh.from_pydata([point(i) for i in range(N * sizes(W)['POINT'])], [], [ring(i) for i in range(N*W)])
    mesh.update()
    for title, domain in [('ArtistPoint', 'POINT'), ('ArtistFace', 'FACE')]:
        attr = mesh.attributes.new(title, 'INT', domain)
        for i, entry in enumerate(attr.data):
            entry.value = i
    mesh.attributes.active = mesh.attributes['ArtistFace']
    obj = bpy.data.objects.new('Panels', mesh)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    tokens = {}
    for key, (role, label, domain) in fx.SPEC.items():
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        C.tool_settings.mesh_select_mode = (False, domain == 'EDGE', domain == 'FACE')
        bm = bmesh.from_edit_mesh(mesh)
        bm.select_mode = {domain}
        layer = bm.faces.layers.int['ArtistFace']
        for face in bm.faces:
            if fx.includes(key, face[layer] // W):
                if domain == 'EDGE':
                    edge, = [e for e in face.edges if all(v.co.y % 3 == 0 for v in e.verts)]
                    edge.select_set(True)
                else:
                    face.select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        tokens[key] = ROLES[role].edit(C, 'CREATE', name=label)
    assert len(set(tokens.values())) == len(fx.SPEC) and all(tokens.values())
    return tokens


def inventory(mesh):
    layers = {}
    for attr in mesh.attributes:
        if attr.name.startswith('.axm_'):
            assert (attr.domain, attr.data_type) == {'POINT': ('POINT', 'FLOAT_VECTOR'),
                                                      'EDGE': ('EDGE', 'INT'), 'FACE': ('FACE', 'INT')}[attr.domain]
            layers[attr.name] = attr.domain
    return layers


def payload(domains, pieces):
    counts = Counter(domains)
    size = sum(k * pieces * sizes(W)[domain] * (12 if domain == 'POINT' else 4)
               for domain, k in counts.items())
    return dict(layers=sum(counts.values()), by_domain=dict(counts), payload_bytes=size)


def geometry(mesh, indices):
    assert mesh.attributes.active.name == 'ArtistFace'
    points = [v.value for v in mesh.attributes['ArtistPoint'].data]
    faces = [v.value for v in mesh.attributes['ArtistFace'].data]
    assert sorted(faces) == list(indices)
    assert len(points) == len(set(points)) == len(indices) // W * sizes(W)['POINT']
    assert all(tuple(v.co) == point(i) for i, v in zip(points, mesh.vertices, strict=True))
    expected = set()
    for index, poly in zip(faces, mesh.polygons, strict=True):
        ids = tuple(points[j] for j in poly.vertices)
        want = ring(index)
        assert any(ids[i:] + ids[:i] == want for i in range(4)), (index, ids)
        expected.update(tuple(sorted(edge)) for edge in zip(want, want[1:] + want[:1]))
    assert len(mesh.edges) == len(expected) and {
        tuple(sorted(points[j] for j in e.vertices)) for e in mesh.edges} == expected


def catalog(obj, tokens, island=None):
    required, raw = set(), {}
    for role, module in ROLES.items():
        text = raw[role] = getattr(obj, module.DIRECTORY)
        rows = quick._decode(text, directory=module.DIRECTORY)
        want = {tokens[k]: k for k, (kind, _, _) in fx.SPEC.items()
                if role == kind and (island is None or fx.includes(k, island))}
        assert {row[0] for row in rows} == want.keys(), (role, island)
        for token, name, slot, total, record in rows:
            assert (role, name, record['domain']) == fx.SPEC[want[token]] and (slot, total) == (0, 1)
            if island is None:
                assert 'copy' not in record
            required.update(quick.evidence.layers(token, record))
    actual = inventory(obj.data)
    assert required == actual.keys(), (island, len(required - actual.keys()), len(actual.keys() - required))
    return actual, raw


def split(tokens):
    objects = list(C.scene.objects)
    assert len(objects) == len({obj.data for obj in objects}) == N
    seen, layers, counts = set(), {}, Counter()
    for obj in objects:
        island = obj.data.attributes['ArtistFace'].data[0].value // W
        assert 0 <= island < N and island not in seen
        seen.add(island)
        geometry(obj.data, range(island * W, (island + 1) * W))
        physical, _ = catalog(obj, tokens, island)
        counts.update(physical.values())
        layers.update(physical)
        obj.select_set(True)
    assert C.active_object in objects and len(C.selected_objects) == N
    REPORT['split'] = payload(counts, 1)
    REPORT['projected'] = payload(layers.values(), N)
    assert REPORT['projected']['payload_bytes'] <= LIMIT
    return layers


def join(old):
    finish = component_join.finish

    def observe(active, snapshot):
        start = perf_counter_ns()
        try:
            memory('handoff')
            layers = inventory(active.data)
            REPORT['handoff'] = dict(payload(layers.values(), N), old=len(old.keys() & layers.keys()),
                                     unexpected=len(layers.keys() - old.keys()))
        except Exception as exc:
            REPORT['observation_error'] = repr(exc)
        finally:
            REPORT['ms']['observer'] = (perf_counter_ns() - start) / 1e6
        return finish(active, snapshot)

    with patch.object(component_join, 'finish', observe):
        memory('pre_join')
        with timed('join_wall'):
            status = bpy.ops.object.join('EXEC_DEFAULT')
    assert status == {'FINISHED'} and 'handoff' in REPORT and 'observation_error' not in REPORT
    REPORT['ms']['join_less_observer'] = REPORT['ms']['join_wall'] - REPORT['ms']['observer']


def verify(tokens, stage):
    obj, = C.scene.objects
    mesh = obj.data
    geometry(mesh, range(N * W))
    layers, raw = catalog(obj, tokens)
    values = {}
    for name, domain in layers.items():
        data = mesh.attributes[name].data
        values[name] = [list(v.vector) if domain == 'POINT' else v.value for v in data]
    checksum = sha256(json.dumps([raw, values], allow_nan=False, sort_keys=True).encode()).hexdigest()
    REPORT[stage] = dict(payload(layers.values(), N), sha256=checksum)
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    try:
        bm = bmesh.from_edit_mesh(mesh)
        edges, faces = list(bm.edges), list(bm.faces)
        fid, pid = bm.faces.layers.int['ArtistFace'], bm.verts.layers.int['ArtistPoint']
        for key, (role, _, domain) in fx.SPEC.items():
            start = perf_counter_ns()
            parts = ROLES[role].members(C, tokens[key])
            REPORT['members_ms'][stage + '_' + key] = (perf_counter_ns() - start) / 1e6
            assert parts.keys() == {obj} and parts[obj].keys() == {domain}
            indices = list(parts[obj][domain])
            wanted = [i for i in range(N*W) if fx.includes(key, i // W)]
            if domain == 'EDGE':
                assert all(0 <= i < len(edges) for i in indices)
                actual = sorted(tuple(sorted(v[pid] for v in edges[i].verts)) for i in indices)
                assert actual == [ring(i)[:2] for i in wanted]
            else:
                assert all(0 <= i < len(faces) for i in indices)
                assert sorted(faces[i][fid] for i in indices) == wanted
    finally:
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert mesh.attributes.active.name == 'ArtistFace'
    return checksum


def run():
    assert __debug__ and N in PIECES and 1 <= W <= 32 and projected(N, W) <= LIMIT
    assert bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
    assert not C.preferences.filepaths.use_scripts_auto_execute and not bpy.data.filepath and bookmarks.available()
    assert os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    for path in (bpy.utils.user_resource('CONFIG'), bpy.app.tempdir):
        assert Path(path).resolve().is_relative_to(ROOT)
    C.preferences.use_preferences_save = C.preferences.edit.use_global_undo = False
    with timed('setup'):
        tokens = setup()
    REPORT['tokens'] = tokens
    with timed('separate_operator'):
        status = bpy.ops.mesh.separate(type='LOOSE')
    assert status == {'FINISHED'}
    with timed('audit_split_and_select'):
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        C.view_layer.update()
        old = split(tokens)
    join(old)
    with timed('audit_joined'):
        C.view_layer.update()
        before = verify(tokens, 'joined')
    path = ROOT / 'joined.blend'
    with timed('save'):
        status = bpy.ops.wm.save_as_mainfile(filepath=str(path))
    assert status == {'FINISHED'}
    REPORT.update(file_bytes=path.stat().st_size, file_sha256=fx.digest(path))
    with timed('reopen'):
        status = bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    assert status == {'FINISHED'}
    with timed('audit_reopen'):
        assert verify(tokens, 'reopened') == before and fx.digest(path) == REPORT['file_sha256']
    print('JOIN_SCALE_OK', REPORT['handoff'], REPORT['joined'], flush=True)


if __name__ == '__main__':
    if 'bpy' not in sys.modules:
        launch()
        raise SystemExit
    import bpy
    import bmesh
    from axismeld import component_sets as quick, face_bookmarks as bookmarks, component_join

    fixtures, pieces, columns = sys.argv[-3:]
    sys.path.insert(0, fixtures)
    import axismeld_partition_scale as fx

    C, ROOT = bpy.context, Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    N, W = int(pieces), int(columns)
    ROLES = dict(quick=quick, bookmark=bookmarks)
    REPORT = dict(pieces=N, columns=W, ms={}, members_ms={}, memory_bytes={},
                  join_module=fx.digest(Path(component_join.__file__)))
    run()
