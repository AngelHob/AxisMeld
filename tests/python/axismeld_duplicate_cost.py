# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated background benchmark. Example: --python <script> -- --size 100 --rounds 3

Sizes count vertices, not cells. Override either side with --width or --height.
Default: plain then tracked in one process. Use --only plain or --only tracked
in separate runs if peak process memory needs to be compared independently.
"""
import argparse
from array import array
import ctypes
import gc
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns
from unittest.mock import patch

import bmesh
import bpy
from axismeld import component_duplicate as duplicate, component_evidence as evidence, component_sets as sets

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--size', type=int, default=100)
parser.add_argument('--width', type=int)
parser.add_argument('--height', type=int)
parser.add_argument('--rounds', type=int, default=3)
parser.add_argument('--only', choices=('plain', 'tracked'))
args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
W = args.size if args.width is None else args.width
H = args.size if args.height is None else args.height
if min(W, H) < 5 or args.rounds < 1 or W * H + 6 * args.rounds > 1 << 24:
    parser.error('Each grid dimension must be >=5. Use positive rounds within the component identity limit.')
V, E, F = W * H, (W - 1) * H + (H - 1) * W, (W - 1) * (H - 1)
DOMAINS = ('POINT', 'EDGE', 'FACE')
UV = array('f', (0, 0, 1, 0, 1, 1, 0, 1))
LOG = ROOT / 'samples.jsonl'
assert not LOG.exists() and not (ROOT / 'result.json').exists()


class Counters(ctypes.Structure):
    _fields_ = [('size', ctypes.c_ulong), ('faults', ctypes.c_ulong)] + [
        (name, ctypes.c_size_t) for name in ('peakWorking', 'working', 'peakPaged', 'paged',
                                            'peakNonPaged', 'nonPaged', 'pagefile', 'peakPagefile', 'private')]


def memory():
    if sys.platform != 'win32':
        return None
    dll = ctypes.WinDLL('kernel32', use_last_error=True)
    dll.GetCurrentProcess.restype = ctypes.c_void_p
    fn = dll.K32GetProcessMemoryInfo
    fn.argtypes = (ctypes.c_void_p, ctypes.POINTER(Counters), ctypes.c_ulong)
    info = Counters()
    info.size = ctypes.sizeof(info)
    if not fn(dll.GetCurrentProcess(), ctypes.byref(info), info.size):
        raise ctypes.WinError(ctypes.get_last_error())
    return dict(working=info.working, peakWorking=info.peakWorking, private=info.private)


def ms(start):
    return round((perf_counter_ns() - start) / 1e6, 4)


def log(entry):
    with LOG.open('a', encoding='utf8') as stream:
        stream.write(json.dumps(entry, allow_nan=False) + '\n')
    print('DUPLICATE_COST', entry, flush=True)


def mesh():
    return bmesh.from_edit_mesh(C.edit_object.data)


def seq(bm, domain):
    return (bm.verts, bm.edges, bm.faces)[DOMAINS.index(domain)]


def key(elem, offset=0):
    vertices = (elem,) if isinstance(elem, bmesh.types.BMVert) else elem.verts
    return tuple(sorted((v.co.x, v.co.y, v.co.z + offset) for v in vertices))


def pick(domain, indices):
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    C.tool_settings.mesh_select_mode = tuple(d == domain for d in DOMAINS)
    bm = mesh()
    elements = seq(bm, domain)
    elements.ensure_lookup_table()
    for i in indices:
        elements[i].select_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(C.edit_object.data, loop_triangles=False, destructive=False)


def setup(tracked):
    data = bpy.data.meshes.new('Grid')
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=W-1, y_segments=H-1, size=10.0)
    bm.to_mesh(data)
    bm.free()
    assert len(data.vertices) == V and len(data.edges) == E and len(data.polygons) == F
    data.uv_layers.new(name='Base')
    layer = data.uv_layers.new(name='Detail', do_init=False)
    layer.uv.foreach_set('vector', UV * F)
    data.uv_layers.active = layer
    data.attributes.new('ArtistID', 'INT', 'POINT').data.foreach_set('value', array('i', range(V)))
    data.attributes.active = data.attributes['ArtistID']
    obj = bpy.data.objects.new('Grid', data)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bm = mesh()
    for items in (bm.verts, bm.edges, bm.faces):
        items.index_update()
    bm.faces.ensure_lookup_table()
    near, far = bm.faces[0], bm.faces[-1]
    edge = next(e for e in near.edges if len(e.link_faces) == 2)
    adjacent, = (f for f in edge.link_faces if f != near)
    faces = [near.index, adjacent.index]
    footprint = sorted([key(near), key(adjacent)])
    ids = {(v.co.x, v.co.y): v.index for f in (near, adjacent) for v in f.verts}
    assert len(ids) == 6 and not any((v.co.x, v.co.y) in ids for v in far.verts)
    targets = [(label + kind, kind, elem.index, key(elem))
               for label, items in (('Near', (edge.verts[0], edge, near)), ('Far', (far.verts[0], far.edges[0], far)))
               for kind, elem in zip(DOMAINS, items)]
    groups = {}
    started = perf_counter_ns()
    if tracked:
        for label, domain, index, shape in targets:
            pick(domain, [index])
            token = sets.edit(C, 'CREATE', name=label)
            groups[token] = (label, domain, shape)
    create_ms = ms(started)
    pick('FACE', faces)
    return groups, create_ms if tracked else 0, footprint, ids


def inspect(groups, footprint, ids, step):
    data = C.edit_object.data
    bm = mesh()
    counts = [len(bm.verts), len(bm.edges), len(bm.faces)]
    assert counts == [V + 6 * step, E + 7 * step, F + 2 * step], counts
    selected = sorted(key(f) for f in bm.faces if f.select)
    assert selected == [tuple((x, y, step) for x, y, _ in shape) for shape in footprint], selected
    assert data.attributes.active.name == 'ArtistID' and data.uv_layers.active.name == 'Detail'
    attr = bm.verts.layers.int['ArtistID']
    for i, v in enumerate(bm.verts):
        assert v[attr] == (i if i < V else ids[v.co.x, v.co.y])
    layers = {}
    for elements, store, stride in ((bm.verts, bm.verts.layers.float_vector, 12),
                                    (bm.edges, bm.edges.layers.int, 4), (bm.faces, bm.faces.layers.int, 4)):
        for name in store.keys():
            if name.startswith('.axm_'):
                assert name not in layers
                layers[name] = stride * len(elements)
    expected = set()
    rows = sets._read(C.object)
    assert len(rows) == len(groups)
    for token, label, _, _, record in rows:
        assert (label, record['domain']) == groups[token][:2]
        assert ('storage' in record) == bool(step)
        expected.update(evidence.layers(token, record))
    assert layers.keys() == expected, layers.keys() ^ expected
    if groups:
        assert sum(n.endswith('_p') for n in layers) == 1
        assert sum(n.endswith('_w') for n in layers) <= 1
        assert sum(n.endswith('_e') for n in layers) == sum(n.endswith('_f') for n in layers) == 2
    # All full resolutions are intentionally outside the timed operator.
    for token, (label, domain, shape) in groups.items():
        owners = sets.members(C, token)
        assert set(owners) == {C.object} and set(owners[C.object]) == {domain}
        elements = seq(bm, domain)
        elements.ensure_lookup_table()
        found = sorted(key(elements[i]) for i in owners[C.object][domain])
        count = step + 1 if label.startswith('Near') else 1
        wanted = sorted(tuple((x, y, z + k) for x, y, z in shape) for k in range(count))
        assert found == wanted, (step, label, found, wanted)
    return dict(counts=counts, layers=len(layers), layerBytes=sum(layers.values()),
                directoryBytes=len(getattr(C.object, sets.DIRECTORY).encode('utf8'))), set(layers)


def timed(fn, row):
    def wrapped(*values, **kwargs):
        start = perf_counter_ns()
        try:
            return fn(*values, **kwargs)
        finally:
            row.setdefault(fn.__name__, []).append(ms(start))
    return wrapped


def measure(name):
    tracked = name == 'tracked'
    gc.collect()
    start = perf_counter_ns()
    groups, create, footprint, ids = setup(tracked)
    setup_time = ms(start)
    meta, old = inspect(groups, footprint, ids, 0)
    gc.collect()
    initial = dict(case=name, step=0, setupMs=setup_time, createSetsMs=create, groups=len(groups),
                   memoryBytes=memory(), **meta)
    log(initial)
    samples = []
    for number in range(1, args.rounds + 1):
        parts = {}
        with patch.object(duplicate, 'prepare', timed(duplicate.prepare, parts)), \
                patch.object(duplicate, 'finish', timed(duplicate.finish, parts)):
            start = perf_counter_ns()
            status = bpy.ops.mesh.duplicate('EXEC_DEFAULT', False)
            total = ms(start)
        assert status == {'FINISHED'}
        assert {k: len(v) for k, v in parts.items()} == ({'prepare': 1, 'finish': 1} if tracked else {}), parts
        start = perf_counter_ns()
        assert bpy.ops.transform.translate('EXEC_DEFAULT', False, value=(0, 0, 1)) == {'FINISHED'}
        move = ms(start)
        usage = memory()
        start = perf_counter_ns()
        info, names = inspect(groups, footprint, ids, number)
        assert old.isdisjoint(names)
        old = names
        stage = {k: v[0] for k, v in parts.items()}
        row = dict(case=name, step=number, duplicateMs=total, prepareMs=stage.get('prepare', 0),
                   finishMs=stage.get('finish', 0), otherMs=round(total - sum(stage.values()), 4),
                   moveMs=move, verifyMs=ms(start), memoryBytes=usage, **info)
        log(row)
        samples.append(row)
    obj = C.object
    data = obj.data
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert data.uv_layers.active.name == 'Detail' and data.attributes.active.name == 'ArtistID'
    values = array('f', [0]) * (2 * len(data.loops))
    data.uv_layers.active.uv.foreach_get('vector', values)
    assert values == UV * len(data.polygons)
    numbers = array('i', [0]) * len(data.vertices)
    data.attributes['ArtistID'].data.foreach_get('value', numbers)
    assert numbers[:V] == array('i', range(V))
    assert {k for k in data.attributes.keys() if k.startswith('.axm_')} == old
    bpy.data.objects.remove(obj, do_unlink=True)
    bpy.data.meshes.remove(data)
    return dict(initial=initial, samples=samples, medianMs={
        k: median(s[k] for s in samples) for k in ('duplicateMs', 'prepareMs', 'finishMs', 'otherMs', 'moveMs')})


for obj in list(C.scene.objects):
    bpy.data.objects.remove(obj, do_unlink=True)
cases = {name: measure(name) for name in ([args.only] if args.only else ['plain', 'tracked'])}
result = dict(passed=True, width=W, height=H, rounds=args.rounds, cases=cases,
              timing='Wall time, no undo. Prepare and finish included in duplicate. Verification excluded.',
              memory='Process bytes, peak since startup. Layer bytes count payload only.')
if len(cases) == 2:
    result['medianDeltaMs'] = round(cases['tracked']['medianMs']['duplicateMs'] -
                                    cases['plain']['medianMs']['duplicateMs'], 4)
with (ROOT / 'result.json').open('x', encoding='utf8') as out:
    json.dump(result, out, indent=2)
print('DUPLICATE_COST_OK', W, H, args.rounds, flush=True)
