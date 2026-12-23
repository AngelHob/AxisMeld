# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare the installed read-only BMesh binding with the Python fallback on a live edit mesh."""
import argparse
from array import array
from hashlib import sha256
import json
import os
from pathlib import Path
import random
from statistics import median
from struct import pack
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch

SCRIPT = Path(__file__).resolve()


def launch():
    sys.path.insert(0, str(SCRIPT.parent))
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--pairs', type=int, choices=range(1, 17), default=4)
    args = parser.parse_args()
    root = args.output.resolve()
    binary = args.blender.resolve(strict=True)
    assert not root.is_relative_to(binary.parent) and not args.output.is_symlink()
    root.mkdir(parents=True)
    cmd = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
           '--threads', '2', '--python-exit-code', '1', '--python', str(SCRIPT), '--', str(args.pairs)]
    log = root / 'events.log'
    with log.open('xb') as stream:
        proc = subprocess.run(cmd, cwd=root, env=isolated_environment(root), stdout=stream,
                              stderr=subprocess.STDOUT, timeout=180 + 25 * args.pairs)
    data = log.read_bytes()
    sys.stdout.buffer.write(data[-3000:])
    assert not proc.returncode and data.rstrip().endswith(b'Blender quit') and b'NATIVE_TOPOLOGY_OK' in data
    assert b'Traceback' not in data and b'Not freed memory blocks' not in data


if not __debug__:
    raise SystemExit('Use Python assertions')
if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_evidence as ev, component_sets as sets, component_tracking as tracking
from axismeld import menubar_runtime as menu

C = bpy.context
WORK = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
N = 200_000


def fallback(bm, name):
    return None


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def setup():
    data = bpy.data.meshes.new('grid')
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=499, y_segments=399, size=10)
    assert bm._axm_read_v1(None) is None  # Never read non-edit BMesh.
    bm.to_mesh(data)
    bm.free()
    obj = bpy.data.objects.new('sample', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    C.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, False, False)
    assert len(mesh().verts) == N
    return obj


def select(bits):
    bm = mesh()
    for vert, flag in zip(bm.verts, bits):
        vert.select = bool(flag)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def state(bm):
    digest = sha256()
    for seq in (bm.verts, bm.edges, bm.faces):
        digest.update(bytes(v.select | (v.hide << 1) for v in seq))
    return (digest.hexdigest(), tuple(v.index for v in bm.select_history),
            bm.faces.active.index if bm.faces.active else None, tuple(sorted(bm.select_mode)))


def reference_stream(bm):
    result = bytearray([int(ev._shape(bm)[-1])])
    for edge in bm.edges:
        a, b = edge.verts
        result.extend(pack('<II', a.index, b.index))
    for face in bm.faces:
        result.extend(pack(f'<{1 + len(face.verts)}I', len(face.verts), *(v.index for v in face.verts)))
    return result


def equivalence(token, record):
    bm = mesh()
    bm.verts.index_update()
    name = tracking.layer_names(token, 'POINT')[0]
    layer = bm.verts.layers.float_vector.get(name)
    original = state(bm)
    assert bm._axm_read_v1('.axm_' + 'f' * 32 + '_p') is None
    assert bm._axm_read_v1(name) == b''.join(pack('<3f', *v[layer]) for v in bm.verts)
    raw = bm._axm_read_v1(None)
    assert raw == reference_stream(bm)
    ids, _ = ev._identities(bm, token, N, original=True)
    assert ev._topology_shape(bm, ids) == (record['topology'], record['shape'])
    with patch.object(ev, '_native_read', fallback):
        assert ids == ev._identities(bm, token, N, original=True)[0]
        assert ev._topology(bm, ids) == record['topology']
    assert original == state(bm)
    bm.verts.ensure_lookup_table()
    bm.verts[0].index = -1
    assert bm._axm_read_v1(None) is None and bm.verts[0].index == -1
    assert ev._topology_shape(bm, ids) == (record['topology'], None)
    assert bm.verts[0].index == 0
    old = tuple(bm.verts[0][layer])
    bm.verts[0][layer] = tuple(bm.verts[1][layer])
    for read in (fallback, ev._native_read):
        with patch.object(ev, '_native_read', read):
            try:
                ev._identities(bm, token, N, original=False)
            except tracking.TrackingError as exc:
                assert str(exc) == 'IDENTITY'
            else:
                raise AssertionError('duplicate identity accepted')
    bm.verts[0][layer] = old

    other = '1' * 32
    selection = {'POINT': (0, 17), 'EDGE': (1, 8), 'FACE': (2, 9)}
    mixed = ev.capture(bm, other, selection, [(token, record)])
    assert mixed['owner'] == token and mixed['topology'] == record['topology']
    assert ev.resolve(bm, other, mixed) == selection
    ev.remove(bm, ev.layers(other, mixed) - ev.layers(token, record))
    assert state(bm) == original
    print('STREAM_MATCH', len(raw), sha256(raw).hexdigest(), 'MIXED_OK', flush=True)


def reordered(token, record):
    bm = mesh()
    bm.verts.index_update()
    bm.verts.sort(key=lambda v: -v.index)
    bm.verts.index_update()
    ids, _ = ev._identities(bm, token, N, original=True)
    changed, shape = ev._topology_shape(bm, ids)
    assert changed != record['topology'] and shape == record['shape']
    with patch.object(ev, '_native_read', fallback):
        assert changed == ev._topology(bm, ids)
    assert ev._share(bm, [(token, record)]) is None
    print('REORDER_OK')


def benchmark(obj, owner, token, bits, pairs):
    one = bytearray(N)
    index = bits.index(0)
    one[index] = 1
    select(one)
    initial = state(mesh())
    measurements = []
    real = ev._native_read
    for i in range(pairs):
        for native in ((False, True) if i % 2 == 0 else (True, False)):
            for action in ('ADD', 'REMOVE'):
                hits = [0, 0]

                def read(bm, name):
                    raw = real(bm, name) if native else None
                    if raw is not None:
                        hits[int(name is None)] += 1
                    return raw

                with patch.object(ev, '_native_read', read):
                    start = perf_counter()
                    assert bpy.ops.mesh.axismeld_component_set(
                        'EXEC_DEFAULT', False, action=action, token=token,
                        source=menu.source_token(C)) == {'FINISHED'}
                    elapsed = (perf_counter() - start) * 1000
                records = sets._read(obj)
                assert len(records) == 2
                token, record = records[-1][0], records[-1][4]
                assert record['owner'] == owner and record['topology'] == records[0][4]['topology']
                assert record['shape'] == records[0][4]['shape']
                assert state(mesh()) == initial
                expected = bytearray(bits)
                expected[index] = int(action == 'ADD')
                actual = bytearray(N)
                for j in sets.members(C, token)[obj]['POINT']:
                    actual[j] = 1
                assert actual == expected
                row = dict(pair=i, native=native, action=action, ms=elapsed, hits=hits)
                measurements.append(row)
                print(row, flush=True)
                (WORK / 'measurements.json').write_text(json.dumps(measurements, indent=2), encoding='utf8')
    for action in ('ADD', 'REMOVE'):
        for native in (False, True):
            rows = [r for r in measurements if r['action'] == action and r['native'] == native]
            print('MEDIAN_MS', action, native, median(r['ms'] for r in rows))
            if native:
                assert all(all(r['hits']) for r in rows), 'fast path missed, inspect measurements.json'


def empty_edit(count):
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    data = bpy.data.meshes.new('sparse')
    data.vertices.add(count)
    data.update()
    obj = bpy.data.objects.new('sparse', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    C.view_layer.objects.active = obj
    obj.select_set(True)
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bm = mesh()
    assert len(bm.verts) == count
    return bm


def expect_error(exception, fn, *args):
    try:
        fn(*args)
    except exception:
        return
    raise AssertionError(f'expected {exception.__name__}')


def invalid_reads(bm):
    class Unexpected:
        def __str__(self):
            raise AssertionError('coercion must not run')

    class Subclass(str):
        pass

    dead = bmesh.new()
    dead.free()
    expect_error(ReferenceError, dead._axm_read_v1, None)
    read = bm._axm_read_v1
    expect_error(TypeError, read)
    expect_error(TypeError, read, None, None)
    name, integer, edge = (tracking.layer_names(x * 32, 'POINT')[0] for x in '012')
    bm.verts.layers.int.new(integer)
    bm.edges.layers.float_vector.new(edge)
    assert read(name) is None
    bad_names = [name[:5] + ch + name[6:] for ch in ('X', 'g', 'F', '_')]
    for value in bad_names:
        bm.verts.layers.float_vector.new(value)
    layer = bm.verts.layers.float_vector.new(name)
    for bad in (*bad_names, name[:5] + chr(0xD800) + name[6:], name * 100000, False, 1, Unexpected(), b'', [], '', name + '0', Subclass(name), integer, edge,
                name[:10] + chr(0) + name[11:], name[:-1] + 'e'):
        assert read(bad) is None
    bm.verts.ensure_lookup_table()
    last = bm.verts[-1]
    last[layer] = (-2048, -2048, 8388609)
    first = read(name)
    assert isinstance(first, bytes) and len(first) == 12 * len(bm.verts)
    last[layer] = (1.25, -2, 7)
    second = read(name)
    assert first[-12:] == pack('<3f', -2048, -2048, 8388609)
    assert second[-12:] == pack('<3f', 1.25, -2, 7) and first[:-12] == second[:-12]
    bm.verts.layers.float_vector.remove(layer)
    assert read(name) is None
    print('INVALID_READS_OK')


def sparse_cases():
    from math import cos, sin, tau

    bm = empty_edit(99_999)
    assert bm._axm_read_v1(None) is None
    bm.verts.new((0, 0, 0))
    bm.verts.index_update()
    assert bm._axm_read_v1(None) == bytes(1)
    invalid_reads(bm)
    bm.verts.ensure_lookup_table()

    def check(closed):
        before = state(bm)
        raw = bm._axm_read_v1(None)
        assert raw == reference_stream(bm) and raw[0] == int(closed)
        assert before == state(bm)
        return raw

    a, b, c, d, e = [bm.verts[i] for i in range(5)]
    a.co, b.co, c.co, d.co, e.co = (0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (0, -1, 0)
    for ring in ((a, c, b), (a, b, d), (b, c, d), (c, a, d)):
        bm.faces.new(ring)
    a.select_set(True)
    bm.select_history.add(a)
    e.hide_set(True)
    closed = check(True)
    edge, face = next(iter(bm.edges)), next(iter(bm.faces))
    edge.index = face.index = -1
    assert check(True) == closed and edge.index == face.index == -1
    e.hide_set(False)
    bm.faces.new((a, b, e))
    assert len(bm.edges.get((a, b)).link_faces) == 3
    check(False)
    bm.edges.new((bm.verts[6], bm.verts[7]))
    check(False)

    ring = [bm.verts[i + 10] for i in range(4097)]
    for i, v in enumerate(ring):
        angle = tau * i / len(ring)
        v.co = (cos(angle), sin(angle), 3)
    large = bm.faces.new(ring)
    forward = check(False)
    large.normal_flip()
    assert check(False) != forward

    # Duplicate a valid index deep inside a mostly isolated mesh. Keep the counts unchanged.
    loose = bm.verts[73_031]
    loose.index = 73_030
    assert bm._axm_read_v1(None) is None and loose.index == 73_030
    bm.verts.index_update()
    assert loose.index == 73_031
    bm.verts.remove(loose)
    assert bm._axm_read_v1(None) is None
    bm.verts.new((2, 2, 2))
    assert len(bm.verts) == 100_000
    order = [v.index for v in bm.verts]
    raw = bm._axm_read_v1(None)
    assert order == [v.index for v in bm.verts]
    assert (raw is not None) == all(x == i for i, x in enumerate(order))
    ids = array('I', range(len(order)))
    observed = ev._topology(bm, ids)
    with patch.object(ev, '_native_read', fallback):
        assert ev._topology(bm, ids) == observed
    check(False)
    bm.normal_update()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=True)
    print('SPARSE_CASES_OK')


def upper_bound():
    bm = empty_edit(1_000_000)
    bm.verts.index_update()
    assert bm._axm_read_v1(None) == bytes(1)
    bm.verts.new((1, 0, 0))
    bm.verts.index_update()
    assert len(bm.verts) == 1_000_001 and bm._axm_read_v1(None) is None
    print('UPPER_BOUND_OK')


def suite():
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    assert Path(bpy.app.tempdir).resolve().is_relative_to(WORK)
    assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(WORK)
    C.preferences.use_preferences_save = False
    C.preferences.edit.use_global_undo = False
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    print(ev.__file__, sha256(Path(ev.__file__).read_bytes()).hexdigest())
    obj = setup()
    bits = random.Random(12172026).randbytes(N).translate(bytes(i & 1 for i in range(256)))
    select(bits)
    with patch.object(ev, '_native_read', fallback):
        owner = sets.edit(C, 'CREATE', name='base')
    record = sets._read(obj)[0][4]
    equivalence(owner, record)
    token = sets.edit(C, 'CREATE', name='shared')
    benchmark(obj, owner, token, bits, int(sys.argv[-1]))
    reordered(owner, record)
    sparse_cases()
    upper_bound()
    print('NATIVE_TOPOLOGY_OK')


area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
with C.temp_override(area=area, region=next(r for r in area.regions if r.type == 'WINDOW')):
    suite()
