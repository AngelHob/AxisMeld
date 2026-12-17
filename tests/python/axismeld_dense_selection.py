# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare dense point membership and scalar decoding in one isolated Blender process."""
import argparse
from array import array
import ctypes
from hashlib import sha256
import json
import os
from pathlib import Path
import random
from statistics import median
import subprocess
import sys
from time import perf_counter_ns


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--size', type=int, choices=(120000, 200000), default=200000)
    parser.add_argument('--rounds', type=int, choices=range(1, 21), default=5)
    args = parser.parse_args()
    sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    command = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '1', '--python-exit-code', '1', '--python', str(Path(__file__).resolve()),
               '--', str(args.size), str(args.rounds)]
    log = root / 'events.log'
    with log.open('xb') as stream:
        proc = subprocess.run(command, cwd=root, env=isolated_environment(root), stdout=stream,
                              stderr=subprocess.STDOUT, timeout=360)
    data = log.read_bytes()
    sys.stdout.buffer.write(data[-3000:])
    if (proc.returncode or b'DENSE_SELECTION_OK' not in data or b'Traceback' in data or
            b'Not freed memory blocks' in data or not (root / 'result.json').is_file()):
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)

import bmesh
import bpy
from axismeld import component_evidence as evidence, component_sets as groups

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert not any((ROOT / name).exists() for name in ('result.json', 'samples.jsonl', 'dense.blend'))
C.preferences.use_preferences_save = False
N, ROUNDS = map(int, sys.argv[sys.argv.index('--') + 1:])
assert N in (120000, 200000) and 1 <= ROUNDS <= 20
COPIED = (1, 3, 5, 15, 30, 31)
CONTROL = frozenset((30, 31, *range(100, 130)))
RULES = {'Control': CONTROL.__contains__, 'TwoThirds': lambda x: x % 3 != 0,
         'FourFifths': lambda x: x % 5 != 0}
SUMMARY = dict(size=N, rounds=ROUNDS, reads={}, phases={}, memory_bytes={},
               evidence_sha256=sha256(Path(evidence.__file__).read_bytes()).hexdigest(),
               script_sha256=sha256(Path(__file__).read_bytes()).hexdigest())


def memory(phase):
    if os.name != 'nt':
        return

    class Counters(ctypes.Structure):
        _fields_ = [('size', ctypes.c_ulong), ('faults', ctypes.c_ulong)] + [
            (name, ctypes.c_size_t) for name in ('peakWorking', 'working', 'peakPaged', 'paged',
                                                'peakNonPaged', 'nonPaged', 'commit', 'peakCommit', 'private')]

    dll = ctypes.WinDLL('kernel32', use_last_error=True)
    dll.GetCurrentProcess.restype = ctypes.c_void_p
    fn = dll.K32GetProcessMemoryInfo
    fn.argtypes = (ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong)
    info = Counters()
    info.size = ctypes.sizeof(info)
    if not fn(dll.GetCurrentProcess(), ctypes.byref(info), info.size):
        raise ctypes.WinError(ctypes.get_last_error())
    SUMMARY['memory_bytes'][phase] = dict(peakWorking=info.peakWorking, peakCommit=info.peakCommit,
                                           private=info.private)


def log(**item):
    with (ROOT / 'samples.jsonl').open('a', encoding='utf8') as stream:
        stream.write(json.dumps(item) + '\n')
    print('DENSE_SELECTION', item, flush=True)


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def select(rule):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    bm = mesh()
    layer = bm.verts.layers.int['ArtistID']
    for v in bm.verts:
        v.select = rule(v[layer])
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def setup():
    assert bpy.ops.wm.read_factory_settings(use_empty=True) == {'FINISHED'}
    C.preferences.use_preferences_save = False
    data = bpy.data.meshes.new('Panel')
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=399, y_segments=N // 400 - 1, size=10)
    bm.to_mesh(data)
    bm.free()
    assert len(data.vertices) == N
    ids = array('i', range(1, N + 1))
    random.Random(191218).shuffle(ids)
    # Fix only six sites, with no common edges. Leave the rest shuffled.
    for j, source in enumerate(COPIED):
        site, old = 4010 + 12 * j, ids.index(source)
        ids[site], ids[old] = ids[old], ids[site]
    data.attributes.new('ArtistID', 'INT', 'POINT').data.foreach_set('value', ids)
    xy = array('f', [0]) * (2 * (N + 1))
    for identifier, vertex in zip(ids, data.vertices):
        xy[2 * identifier], xy[2 * identifier + 1] = vertex.co.x, vertex.co.y
    obj = bpy.data.objects.new('Panel', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = (True, False, False)
    tokens = {}
    for name, rule in RULES.items():
        select(rule)
        tokens[name] = groups.edit(C, 'CREATE', name=name)
    return tokens, xy


def scalar(ids, total, part):
    data = evidence._decode(total, part)
    return tuple(i for i, x in enumerate(ids) if x < total and data[x >> 3] & (1 << (x & 7)))


def compare(name, bm, token, record, expected):
    assert record['version'] == 2 and len(expected) > 65536
    part = record['parts']['POINT']
    assert part['count'] == len(expected)
    ids, _ = evidence.ReadBatch(bm).read(bm, evidence.storage(token, record), record)
    assert isinstance(ids, array) and ids.typecode == 'I' and ids.itemsize == 4
    assert len(ids) == N and max(ids) < N and any(i != x for i, x in enumerate(ids))
    methods = [('normal', evidence._point_members), ('scalar', scalar)]
    samples = {key: [] for key, fn in methods}
    for turn in range(ROUNDS + 1):
        for key, fn in (methods if turn % 2 == 0 else reversed(methods)):
            start = perf_counter_ns()
            actual = fn(ids, N, part)
            elapsed = (perf_counter_ns() - start) / 1e6
            assert actual == expected, (name, key, turn)
            del actual
            if turn:
                samples[key].append(elapsed)
    SUMMARY['reads'][name] = {key: median(values) for key, values in samples.items()}
    log(group=name, samples_ms=samples, median_ms=SUMMARY['reads'][name])


def inspect(phase, tokens, original):
    bm = mesh()
    layer = bm.verts.layers.int['ArtistID']
    ids = array('i', (v[layer] for v in bm.verts))
    heights = tuple(v.co.z for v in bm.verts)
    assert all(z in (0, 1) for z in heights)
    seen = bytearray(N + 1)
    for identifier, vertex, z in zip(ids, bm.verts, heights):
        assert 1 <= identifier <= N
        assert vertex.co.x == original[2 * identifier] and vertex.co.y == original[2 * identifier + 1]
        if z == 0:
            assert not seen[identifier]
            seen[identifier] = 1
    assert seen.count(1) == N
    copies = sorted(x for x, z in zip(ids, heights) if z == 1)
    assert copies == ([] if phase == 'initial' else sorted(COPIED))
    rows = groups._read(C.edit_object)
    assert len(rows) == len(tokens) and {name: token for token, name, *_ in rows} == tokens
    result = {}
    for token, name, slot, size, record in rows:
        rule = RULES[name]
        expected = tuple(i for i, x in enumerate(ids) if rule(x))
        if phase == 'initial' and name != 'Control':
            compare(name, bm, token, record, expected)
        resolved = groups.members(C, token)
        assert set(resolved) == {C.edit_object}
        assert resolved[C.edit_object] == {'POINT': expected}, (phase, name)
        start = perf_counter_ns()
        missed = groups.recall(C, token)
        elapsed = (perf_counter_ns() - start) / 1e6
        bm = mesh()
        assert missed == 0 and tuple(i for i, v in enumerate(bm.verts) if v.select) == expected, (phase, name)
        # Canonical key distinguishes each duplicate from its unmoved source.
        keys = array('I', sorted(ids[i] + int(heights[i]) * N for i in expected))
        result[name] = dict(count=len(keys), selected_sha256=sha256(keys).hexdigest(), recall_ms=elapsed)
        log(phase=phase, group=name, **result[name])
    SUMMARY['phases'][phase] = result
    memory(phase)


def duplicate():
    select(COPIED.__contains__)
    assert not any(e.select for e in mesh().edges)
    start = perf_counter_ns()
    status = bpy.ops.mesh.duplicate('EXEC_DEFAULT', False)
    elapsed = (perf_counter_ns() - start) / 1e6
    memory('operator')
    assert status == {'FINISHED'}
    bm = mesh()
    layer = bm.verts.layers.int['ArtistID']
    new = [v for v in bm.verts if v.select]
    assert len(bm.verts) == N + len(COPIED) and sorted(v[layer] for v in new) == sorted(COPIED)
    for v in new:
        v.co.z = 1
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)
    SUMMARY['duplicate_ms'] = elapsed
    log(duplicate_ms=elapsed)


tokens, original = setup()
inspect('initial', tokens, original)
duplicate()
inspect('duplicated', tokens, original)
assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
directory = getattr(C.object, groups.DIRECTORY)
path = ROOT / 'dense.blend'
assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False) == {'FINISHED'}
assert Path(bpy.data.filepath).resolve() == path and getattr(C.object, groups.DIRECTORY) == directory
assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
inspect('reopened', tokens, original)
(ROOT / 'result.json').write_text(json.dumps(SUMMARY, indent=2), encoding='utf8')
print('DENSE_SELECTION_OK', flush=True)
