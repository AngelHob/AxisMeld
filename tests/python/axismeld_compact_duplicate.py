# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One bounded native duplicate sample per process. Compare identical cases across builds."""
import argparse
from contextlib import ExitStack
import ctypes as ct
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from time import perf_counter_ns
from unittest.mock import patch


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--size', type=int, choices=(200000, 999994), default=200000)
    parser.add_argument('--groups', type=int, choices=(3, 6), default=3)
    parser.add_argument('--shared', action='store_true')
    parser.add_argument('--nonmembers', action='store_true')
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('The process memory limit requires Windows.')
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    command = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '1', '--python-exit-code', '1', '--python', str(Path(__file__).resolve()),
               '--', str(args.size), str(args.groups), str(int(args.shared)), str(int(args.nonmembers))]
    log = root / 'events.log'
    with log.open('xb') as stream:
        proc = subprocess.run(command, cwd=root, env=isolated_environment(root), stdout=stream,
                              stderr=subprocess.STDOUT, timeout=480)
    data = log.read_bytes()
    sys.stdout.buffer.write(data[-3800:])
    if (proc.returncode or b'COMPACT_DUPLICATE_OK' not in data or b'Traceback' in data or
            b'Not freed memory blocks' in data or not (root / 'result.json').is_file()):
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_duplicate as duplicate, component_evidence as evidence, component_sets as groups

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert not any((ROOT / name).exists() for name in ('samples.jsonl', 'result.json'))
C.preferences.use_preferences_save = False
N, COUNT, SHARED, OUTSIDE = map(int, sys.argv[sys.argv.index('--') + 1:])
assert N in (200000, 999994) and COUNT in (3, 6) and SHARED in (0, 1) and OUTSIDE in (0, 1)
LIMIT = 3 * 1024**3
K = ct.WinDLL('kernel32', use_last_error=True)
K.GetCurrentProcess.restype = ct.c_void_p
PROCESS = K.GetCurrentProcess()


def limit():
    # Win64 JOBOBJECT_EXTENDED_LIMIT_INFORMATION, JobObjectExtendedLimitInformation.
    assert ct.sizeof(ct.c_void_p) == 8
    K.CreateJobObjectW.restype = ct.c_void_p
    K.SetInformationJobObject.argtypes = [ct.c_void_p, ct.c_int, ct.c_void_p, ct.c_uint32]
    K.AssignProcessToJobObject.argtypes = [ct.c_void_p, ct.c_void_p]
    job = K.CreateJobObjectW(None, None)
    info = ct.create_string_buffer(144)
    ct.c_uint32.from_buffer(info, 16).value = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
    ct.c_uint64.from_buffer(info, 112).value = LIMIT
    if not job or not K.SetInformationJobObject(job, 9, info, len(info)) or not K.AssignProcessToJobObject(job, PROCESS):
        raise ct.WinError(ct.get_last_error())
    return job


JOB = limit()
import numpy as np

TARGET = tuple(range(N - 5, N + 1)) if OUTSIDE else (1, 2, 3, 5, 7, 11)
REPORT = dict(points=N, groups=COUNT, shared=bool(SHARED), targets=TARGET, limit_bytes=LIMIT,
              modules={m.__name__: sha256(Path(m.__file__).read_bytes()).hexdigest() for m in (duplicate, evidence)},
              script=sha256(Path(__file__).read_bytes()).hexdigest(), ms={}, memory_bytes={}, readback={})


def log(stage, **data):
    entry = dict(stage=stage, **data)
    with (ROOT / 'samples.jsonl').open('a', encoding='utf8') as stream:
        stream.write(json.dumps(entry) + '\n')
    print('COMPACT', entry, flush=True)


def memory(stage):
    # PROCESS_MEMORY_COUNTERS_EX on Win64.
    info = ct.create_string_buffer(80)
    K.K32GetProcessMemoryInfo.argtypes = [ct.c_void_p, ct.c_void_p, ct.c_uint32]
    if not K.K32GetProcessMemoryInfo(PROCESS, info, len(info)):
        raise ct.WinError(ct.get_last_error())
    values = {name: ct.c_uint64.from_buffer(info, offset).value for name, offset in
              [('peak_working', 8), ('working', 16), ('peak_commit', 64), ('private', 72)]}
    REPORT['memory_bytes'][stage] = values
    return values


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def selected(flags, mixed=False):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, mixed, False)
    bm = mesh()
    for vert, flag in zip(bm.verts, flags):
        vert.select = bool(flag)
    if mixed:
        edge, = bm.edges
        edge.select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def belongs(ids, j):
    # The MIXED group excludes the wire's endpoints from explicit point membership.
    return (ids <= N - 6) & (ids % (3, 5, 7, 11, 13, 17)[j] != 0) & (ids > (2 if j == COUNT - 1 else 0))


def artists(bm):
    layer = bm.verts.layers.int['ArtistID']
    return np.fromiter((v[layer] for v in bm.verts), dtype=np.int32, count=len(bm.verts))


def setup():
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    C.preferences.use_preferences_save = False
    data = bpy.data.meshes.new('Dense')
    data.vertices.add(N)
    coords = np.zeros((N, 3), dtype=np.float32)
    coords[:, 0] = np.arange(N) % 1000
    coords[:, 1] = np.arange(N) // 1000
    data.vertices.foreach_set('co', coords.ravel())
    data.edges.add(1)
    data.edges[0].vertices = (0, 1)
    data.update()
    ids = np.arange(1, N + 1, dtype=np.int32)
    np.random.default_rng(191218).shuffle(ids[2:])
    data.attributes.new('ArtistID', 'INT', 'POINT').data.foreach_set('value', ids)
    obj = bpy.data.objects.new('Master', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    assert np.array_equal(artists(mesh()), ids)
    tokens = []
    for j in range(COUNT):
        mask = belongs(ids, j)
        assert mask.sum() > 65536
        selected(mask, j == COUNT - 1)
        tokens.append(groups.edit(C, 'CREATE', name=f'Dense{j}'))
    owners = [obj]
    if SHARED:
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        assert bpy.ops.object.duplicate('EXEC_DEFAULT', False, linked=True) == {'FINISHED'}
        alias, = C.selected_objects
        assert alias != obj and alias.data == data
        owners.append(alias)
        obj.select_set(True)
        C.view_layer.objects.active = obj
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert all(o.select_get() and o.visible_get() for o in owners)
    assert data.users == len(owners)
    current = artists(mesh())
    selected(np.isin(current, TARGET))
    bm = mesh()
    bm.verts.ensure_lookup_table()
    bm.verts[int(np.flatnonzero(current == 19)[0])].hide_set(True)
    bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)
    assert sum(v.select for v in bm.verts) == 6
    assert sum(e.select for e in bm.edges) == int(not OUTSIDE)
    return owners, tokens, ids


def directory(owners, tokens, total):
    master = groups._read(owners[0])
    assert [row[0] for row in master] == tokens
    metadata = {}
    bases = set()
    for obj in owners:
        rows = groups._read(obj)
        assert len(rows) == COUNT
        for j, (row, source) in enumerate(zip(rows, master)):
            token, name, slot, size, record = row
            assert row[:4] == source[:4] and name == f'Dense{j}' and slot == 0 and size == 1
            assert record['total'] == total and record['domain'] == ('MIXED' if j == COUNT - 1 else 'POINT')
            assert record['version'] == (1 if j == 0 else 2)
            assert bool(record.get('copy')) == (obj != owners[0])
            assert {k: v for k, v in record.items() if k != 'copy'} == source[4]
            evidence.validate(token, record)
            bases.add(record.get('owner', evidence.storage(token, record)))
            metadata[obj.name, token] = record.get('copy')
    assert len(bases) == 1
    return metadata


def measured(name):
    original = getattr(duplicate, name)

    def wrapped(*args, **kwargs):
        start = perf_counter_ns()
        try:
            value = original(*args, **kwargs)
        finally:
            REPORT['ms'].setdefault(name, []).append((perf_counter_ns() - start) / 1e6)
        if name == 'prepare':
            if isinstance(value, str) and value and value.isascii():
                REPORT['snapshot_bytes'] = len(value)
            memory('prepared')
        return value

    return wrapped


def operate():
    names = ('prepare', '_mapped', '_commit', '_changes', 'finish')
    with ExitStack() as stack:
        for name in names:
            stack.enter_context(patch.object(duplicate, name, measured(name)))
        before = memory('before')
        log('before', memory_bytes=before)
        start = perf_counter_ns()
        status = bpy.ops.mesh.duplicate('EXEC_DEFAULT', False)
        REPORT['ms']['operator'] = (perf_counter_ns() - start) / 1e6
    after = memory('after')
    REPORT['peak_commit_growth'] = after['peak_commit'] - before['peak_commit']
    log('operator', status=sorted(status), snapshot_bytes=REPORT.get('snapshot_bytes'),
        ms=REPORT['ms'], memory_bytes=REPORT['memory_bytes'], peak_commit_growth=REPORT['peak_commit_growth'])
    assert status == {'FINISHED'} and REPORT['snapshot_bytes'] > 0
    assert all(len(REPORT['ms'][name]) == 1 for name in names)


def check(tokens, original):
    bm = mesh()
    assert (len(bm.verts), len(bm.edges), len(bm.faces)) == (N + 6, 1 + int(not OUTSIDE), 0)
    ids = artists(bm)
    assert [int(ids[i]) for i, v in enumerate(bm.verts) if v.hide] == [19]
    copied = np.fromiter((v.select for v in bm.verts), dtype=np.bool_, count=N + 6)
    assert sorted(ids[copied].tolist()) == sorted(TARGET)
    # Verify every ID at its source coordinate, even if the editor reorders elements.
    coords = np.fromiter((x for v in bm.verts for x in v.co), dtype=np.float32, count=3 * (N + 6)).reshape(-1, 3)
    positions = (coords[:, 0] + 1000 * coords[:, 1]).astype(np.int32)
    assert np.all(coords[:, 0] == positions % 1000) and np.all(coords[:, 1] == positions // 1000)
    assert not np.any(coords[:, 2])
    assert np.array_equal(np.sort(positions[~copied]), np.arange(N))
    assert np.all((positions >= 0) & (positions < N)) and np.array_equal(original[positions], ids)
    bm.verts.index_update()
    edge_flags = []
    for e in bm.edges:
        a, b = (v.index for v in e.verts)
        assert {ids[a], ids[b]} == {1, 2} and copied[a] == copied[b]
        edge_flags.append(bool(copied[a]))
    assert sorted(edge_flags) == ([False] if OUTSIDE else [False, True])

    for j, token in enumerate(tokens):
        start = perf_counter_ns()
        resolved = groups.members(C, token)
        elapsed = (perf_counter_ns() - start) / 1e6
        assert set(resolved) == {C.edit_object}
        parts = resolved[C.edit_object]
        assert set(parts) == ({'POINT', 'EDGE'} if j == COUNT - 1 else {'POINT'})
        if 'EDGE' in parts:
            assert tuple(parts['EDGE']) == tuple(range(len(edge_flags)))
        actual = np.asarray(parts['POINT'], dtype=np.int32)
        expected = belongs(ids, j)
        assert np.array_equal(actual, np.flatnonzero(expected)), j
        keys = ids[actual] + copied[actual].astype(np.int32) * N
        keys.sort()
        entry = dict(read_ms=elapsed, points=len(actual), edges=len(parts.get('EDGE', ())),
                     added=sorted(ids[expected & copied].tolist()), sha256=sha256(keys).hexdigest())
        REPORT['readback'][f'Dense{j}'] = entry
        log('readback', group=j, **entry)
        del resolved, parts, actual, keys


log('start', size=N, groups=COUNT, shared=bool(SHARED), targets=TARGET, memory_bytes=memory('startup'))
owners, tokens, original = setup()
metadata = directory(owners, tokens, N)
operate()
assert directory(owners, tokens, N + 6) == metadata
check(tokens, original)
memory('verified')
(ROOT / 'result.json').write_text(json.dumps(REPORT, indent=2), encoding='utf8')
print('COMPACT_DUPLICATE_OK', flush=True)
