# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Measure the actual selection set menu provider and operators on a large editable mesh."""

import argparse
from collections import defaultdict
import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import random
import statistics
import subprocess
import sys
from time import perf_counter, perf_counter_ns


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def write(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False), encoding='utf8')


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if os.name != 'nt':
        parser.error('Process counters require Windows')
    binary = args.blender.resolve(strict=True)
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    script = Path(__file__).resolve()
    command = [str(binary), '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--threads', '1', '--python-exit-code', '1', '--python', str(script)]
    log = root / 'events.log'
    start = perf_counter()
    with log.open('xb') as stream:
        proc = subprocess.run(command, cwd=root, env=isolated_environment(root), stdout=stream,
                              stderr=subprocess.STDOUT, timeout=360)
    seconds = perf_counter() - start
    data = log.read_bytes()
    sys.stdout.buffer.write(data[-3800:])
    passed = (not proc.returncode and b'COMPONENT_SCALE_PASS' in data and b'Traceback' not in data and
              b'Not freed memory blocks' not in data)
    result = dict(binary=digest(binary), script=digest(script), seconds=seconds, passed=passed,
                  returncode=proc.returncode)
    if passed:
        result.update(json.loads((root / 'summary.json').read_text(encoding='utf8')))
    write(root / 'result.json', result)
    if not passed:
        raise SystemExit(1)


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy
from axismeld import component_evidence, component_sets, menubar_runtime
from bl_ui import space_axismeld_menubar

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.edit.use_global_undo = False
START = perf_counter()
COUNT = 200_000
SEED = 12172026
DENSE = 32
SAMPLES = defaultdict(list)
SUMMARY = dict(modules={m.__name__: digest(Path(m.__file__)) for m in (
    component_evidence, component_sets, menubar_runtime, space_axismeld_menubar)},
    seed=SEED, memory={}, menus={}, members=[], refresh={})
LABELS = [f'Selection {i:02}' for i in range(DENSE)]


class Counters(ctypes.Structure):
    _fields_ = [('size', ctypes.c_ulong), ('faults', ctypes.c_ulong)] + [
        (name, ctypes.c_size_t) for name in ('peakWorking', 'working', 'peakPaged', 'paged',
                                            'peakNonPaged', 'nonPaged', 'pagefile', 'peakPagefile', 'private')]


def memory(key):
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    fn = k32.K32GetProcessMemoryInfo
    fn.argtypes = (ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong)
    info = Counters()
    info.size = ctypes.sizeof(info)
    if not fn(k32.GetCurrentProcess(), ctypes.byref(info), info.size):
        raise ctypes.WinError(ctypes.get_last_error())
    SUMMARY['memory'][key] = dict(working=info.working, peakWorking=info.peakWorking, private=info.private)


def stats(values):
    ordered = sorted(values)
    return dict(n=len(ordered), median=statistics.median(ordered), p95=ordered[math.ceil(.95 * len(ordered)) - 1],
                p99=ordered[math.ceil(.99 * len(ordered)) - 1], maximum=ordered[-1])


def checkpoint():
    SUMMARY['elapsed'] = perf_counter() - START
    SUMMARY['timingsMs'] = {key: stats(values) for key, values in SAMPLES.items()}
    write(ROOT / 'samples.json', SAMPLES)
    write(ROOT / 'summary.json', SUMMARY)


def mode(value):
    assert bpy.ops.object.mode_set(mode=value) == {'FINISHED'}


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def fresh_grid():
    data = bpy.data.meshes.new('Grid')
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=499, y_segments=399, size=10)
    bm.to_mesh(data)
    bm.free()
    obj = bpy.data.objects.new('Assembly_A', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    C.view_layer.objects.active = obj
    obj.select_set(True)
    mode('EDIT')
    C.tool_settings.mesh_select_mode = (True, False, False)
    bm = mesh()
    size = [len(bm.verts), len(bm.edges), len(bm.faces)]
    print('SIZE', size, flush=True)
    assert size[0] == COUNT
    SUMMARY['mesh'] = size
    return obj


def mask(i):
    return random.Random(SEED + i).randbytes(COUNT).translate(bytes(j & 1 for j in range(256)))


def select(bits):
    bm = mesh()
    assert len(bits) == len(bm.verts)
    for vert, flag in zip(bm.verts, bits):
        vert.select = bool(flag)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def selected():
    return bytes(v.select for v in mesh().verts)


def action(verb, token='', name='', *, expected='FINISHED', sample=None):
    source = menubar_runtime.source_token(C)
    start = perf_counter_ns()
    actual = bpy.ops.mesh.axismeld_component_set('EXEC_DEFAULT', False, action=verb, token=token,
                                           name=name, source=source)
    elapsed = (perf_counter_ns() - start) / 1e6
    assert actual == {expected}, (verb, actual, expected)
    SAMPLES[sample or verb].append(elapsed)


def menu():
    start = perf_counter_ns()
    rows = list(component_sets.menu_rows(C))
    elapsed = (perf_counter_ns() - start) / 1e6
    return rows, elapsed


def refresh(tag):
    rows, elapsed = menu()
    SUMMARY['refresh'][tag] = elapsed
    assert len(rows) == len({r[0] for r in rows}) and all(r[2] == 'POINT' for r in rows)
    return {name: token for token, name, _ in rows}


def benchmark(n):
    rows, cold = menu()
    assert {name for _, name, _ in rows} == set(LABELS[:n])
    obj = C.edit_object
    directory = obj.axismeld_component_sets
    before = selected()
    memory(f'{n}-before')
    label = f'menu-{n}'
    for _ in range(400):
        current, elapsed = menu()
        assert current == rows
        SAMPLES[label].append(elapsed)
    memory(f'{n}-after')
    assert selected() == before and obj.axismeld_component_sets == directory
    SUMMARY['menus'][n] = dict(firstMs=cold, directoryBytes=len(directory.encode('utf8')))
    print('MENU', n, SUMMARY['menus'][n], stats(SAMPLES[label]), flush=True)
    checkpoint()


def populate():
    for i, label in enumerate(LABELS):
        bits = mask(i)
        assert .48 * COUNT <= bits.count(1) <= .52 * COUNT
        SUMMARY['members'].append(bits.count(1))
        select(bits)
        action('CREATE', name=label)
        if i + 1 in (1, 8, 16, DENSE):
            benchmark(i + 1)
    point_layers = [name for name in mesh().verts.layers.float_vector.keys() if name.startswith('.axm_')]
    assert len(point_layers) == 1
    assert not any(k.startswith('.axm_') for k in mesh().faces.layers.int.keys())
    SUMMARY['layers'] = dict(shared=len(point_layers) * COUNT * 12, independent=COUNT * 12 * DENSE)
    ids = refresh('after-fill')
    for i in (0, 31, 11, 26, 3, 13, 20, 29):
        action('SELECT', ids[LABELS[i]])
        assert selected() == mask(i)
    memory('recall')
    checkpoint()
    return ids



def invalidation(ids):
    obj = C.edit_object
    old = LABELS[0]
    token = ids[old]
    previous = obj.axismeld_component_sets
    action('RENAME', token, LABELS[1], expected='CANCELLED', sample='duplicate')
    assert refresh('duplicate') == ids and previous == obj.axismeld_component_sets
    renamed = 'Selection ZZ'
    action('RENAME', token, renamed)
    updated = refresh('rename')
    assert updated.pop(renamed) == token and old not in updated
    assert updated == {name: value for name, value in ids.items() if name != old}
    # Equal-length valid directory snapshots simulate restoration without relying on UI undo.
    newer = obj.axismeld_component_sets
    assert len(newer) == len(previous)
    obj.axismeld_component_sets = previous
    assert refresh('restore') == ids
    obj.axismeld_component_sets = newer
    assert refresh('redo')[renamed] == token
    action('RENAME', token, old)
    assert refresh('rename-back') == ids

    one = bytearray(COUNT)
    original = mask(0)
    one[original.index(0)] = 1
    select(one)
    for verb in ('ADD', 'REMOVE', 'UPDATE'):
        if verb == 'UPDATE':
            select(mask(0))
        action(verb, token)
        now = refresh(verb)
        assert now[old] != token and token not in now.values()
        token = now[old]
        ids[old] = token
        assert now == ids
        action('SELECT', token, sample='SELECT-after-edit')
        expected = bytes(a | b for a, b in zip(original, one)) if verb == 'ADD' else original
        assert selected() == expected
        select(one)
    memory('mutations')
    checkpoint()


def conflict_and_cleanup(main, ids):
    mode('OBJECT')
    bpy.ops.object.select_all(action='DESELECT')
    assert bpy.ops.mesh.primitive_plane_add() == {'FINISHED'}
    small = C.active_object
    small.name = 'Assembly_B'
    mode('EDIT')
    action('CREATE', name=LABELS[1], sample='small-create')
    second = refresh('small-object')[LABELS[1]]
    mode('OBJECT')
    main.select_set(True)
    C.view_layer.objects.active = main
    mode('EDIT')
    assert len(C.objects_in_mode) == 2
    for name in ('Assembly_B', 'Assembly_C'):
        small.name = name
        labels = refresh(name)
        assert len(labels) == DENSE + 1 and LABELS[1] not in labels
        by_token = {value: key for key, value in labels.items()}
        assert name in by_token[second] and main.name in by_token[ids[LABELS[1]]]
    action('DELETE', second, sample='small-delete')
    assert refresh('conflict-resolved') == ids
    mode('OBJECT')
    small.select_set(False)
    mode('EDIT')
    assert refresh('single-object') == ids
    for label in list(ids):
        action('DELETE', ids.pop(label))
        assert refresh('delete-' + label) == ids
    assert not main.axismeld_component_sets and not small.axismeld_component_sets
    mode('OBJECT')
    assert not any(k.startswith('.axm_') for obj in (main, small) for k in obj.data.attributes.keys())
    memory('clean')


preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
              if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
bpy.utils.keyconfig_set(str(preset))
memory('start')
main_object = fresh_grid()
memory('grid')
all_ids = populate()
invalidation(all_ids)
conflict_and_cleanup(main_object, all_ids)
checkpoint()
for verb in ('CREATE', 'SELECT', 'ADD', 'REMOVE', 'UPDATE', 'DELETE'):
    print(verb, SUMMARY['timingsMs'][verb], flush=True)
print('COMPONENT_SCALE_PASS', SUMMARY['elapsed'], flush=True)
