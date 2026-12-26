# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Background-only differential checks against the unchanged packaged CAD library."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
from statistics import median
from time import perf_counter

import bpy
import numpy as np
from axismeld import cad_snap_bounds
from axismeld_nurbs import snapping as snap

assert __debug__ and bpy.app.factory_startup and bpy.app.background and not bpy.data.filepath
output = Path(os.environ['AXISMELD_TEST_ARTIFACTS']) / 'cad-snap-012.json'
report = dict(grow=0, picks=0, checks={}, milliseconds={})
identity = np.eye(4)
rng = np.random.default_rng(70)


def mesh(name, verts, faces=(), edges=()):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, edges, faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    return obj


def strip(count, *, flip=False, bent=False):
    x = np.linspace(-1, 1, count + 1)
    x[1:-1] += rng.uniform(-.25, .25, count - 1) / count
    points = [(float(u), v, .1 if bent and u >= .5 else 0.) for u in x for v in (-.25, .25)]
    faces = [(k, k + 2, k + 3, k + 1) for k in range(0, 2 * count, 2)]
    if flip:
        faces[::5] = [f[::-1] for f in faces[::5]]
        rng.shuffle(faces)
    return mesh('strip', points, faces)


def disconnected():
    # A simple path plus an unrelated closed fan passes degree checks.
    points = [(i, y, 0.) for i in range(513) for y in (0., 1.)]
    faces = [(k, k + 2, k + 3, k + 1) for k in range(0, 1024, 2)]
    n = len(points)
    points.extend([(-2., 0., 0.), (-1., 0., 0.), (-2., 1., 0.), (-3., 0., 0.), (-2., -1., 0.)])
    faces.extend([(n, n + i + 1, n + (i + 1) % 4 + 1) for i in range(4)])
    return mesh('disconnected', points, faces)


def run(fn, times=1):
    durations = []
    for _ in range(times):
        start = perf_counter()
        answer = fn()
        durations.append((perf_counter() - start) * 1000)
    return answer, round(median(durations), 3)


def hooks():
    return snap.MeshData._grow, snap.MeshTarget.loose_e, snap.MeshTarget.loose_v, snap.Targets._mesh_near, snap.MeshTarget.near


def compare_region(obj, seeds, *, timed=False):
    data = snap.MeshData(obj)
    data._faces_geometry()
    tests = [(s, None, 200_000) for s in seeds] + [(0, .1, 200_000), (1, None, 11)]
    for seed, stop, cap in tests:
        def measure():
            return data._grow(seed, .0001, stop, cap)
        (mask, area), old = run(measure)
        with ExitStack() as stack:
            cad_snap_bounds.register(snap, stack)
            (current, total), new = run(measure)
        np.testing.assert_array_equal(mask, current)
        assert area.hex() == total.hex(), (seed, old, new, area, total)
        if timed and stop is None and cap == 200_000:
            report['milliseconds']['grow_' + str(seed)] = [old, new]
            assert new < old
        report['grow'] += 1


def same(left, right):
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(same(v, right[k]) for k, v in left.items())
    if isinstance(left, np.ndarray):
        return np.array_equal(left, right)
    if isinstance(left, (tuple, list)):
        return len(left) == len(right) and all(same(a, b) for a, b in zip(left, right))
    return left == right


def verify(targets, view, point, elements, edges=True):
    targets.mesh_elements = lambda: elements
    mouse = np.array(point, float)
    expected = targets.pick_info(view, mouse, edges=edges)
    with ExitStack() as stack:
        cad_snap_bounds.register(snap, stack)
        result = targets.pick_info(view, mouse, edges=edges)
        for m in targets._meshes:
            if m.ok:
                assert m.loose_e is m.d.loose_e and m.loose_v is m.d.loose_v
    assert same(expected, result), (point, expected, result)
    report['picks'] += 1


def loose(count):
    coords = [(i / count - .5, y, 0.) for i in range(count + 1) for y in (-.1, .1)]
    return mesh('wire', coords, edges=[(i, i + 1) for i in range(0, len(coords), 2)])


def main():
    original = hooks()
    compare_region(disconnected(), (0, 512, -1))
    compare_region(strip(511), (0, 170))
    compare_region(strip(1024, flip=True), (0, 512, 901))
    compare_region(strip(1024, bent=True), (0, 512, 901))
    compare_region(strip(48000), (0, 24000), timed=True)
    # A branched coplanar grid has to use the native search.
    bpy.ops.mesh.primitive_grid_add(x_subdivisions=32, y_subdivisions=32)
    compare_region(bpy.context.active_object, (0, 500))

    points = rng.uniform(-.75, .75, (1600, 3)).tolist()
    points[:6] = [[-.5, 0, 0], [.5, 0, 0], [-.5, 0, 0], [.5, 0, 0], [0, 0, -.5], [0, 0, .5]]
    wire = mesh('mixed', points, edges=[(i, i + 1) for i in range(0, 1600, 2)])
    targets = snap.collect([wire, loose(520)])
    perspective = identity.copy()
    perspective[3, 2] = 2.
    tilted = identity.copy()
    tilted[0, 1] = .25
    for matrix, width in ((identity, 1280), (tilted, 1280), (perspective, 1280), (identity, 670)):
        view = snap.View(matrix, identity, width, 800)
        for point in [(width / 2 + i, 400) for i in (0, 12, 12.00001, 13, 21)] + list(rng.uniform(130, 615, (9, 2))):
            for elements in (('VERTEX',), ('EDGE',), ('EDGE_MIDPOINT',), snap.MESH_ELEMENTS):
                verify(targets, view, point, elements)
            verify(targets, view, point, snap.MESH_ELEMENTS, edges=False)
    # An exception inside the upstream query must not leak the reduced arrays.
    view = snap.View(identity, identity, 1280, 800)
    with ExitStack() as stack:
        cad_snap_bounds.register(snap, stack)
        target = targets._meshes[0]
        def interrupt():
            assert len(target.loose_v) < len(target.d.loose_v)
            raise InterruptedError
        targets.mesh_elements = interrupt
        try:
            targets.pick_info(view, np.array([640., 400.]))
        except InterruptedError:
            assert target.loose_v is target.d.loose_v
            report['checks']['query_reset'] = True
        else:
            raise AssertionError('query was not interrupted')
    targets = snap.collect([loose(50000)], mesh_elements=snap.sketch_mesh_elements)
    view = snap.View(identity, identity, 1280, 800)
    mouse = np.array([639., 401.])
    targets.ray_hit(view, mouse)
    query = lambda: targets.pick_info(view, mouse)
    expected, old = run(query, 5)
    with ExitStack() as stack:
        cad_snap_bounds.register(snap, stack)
        first, cold = run(query)
        result, new = run(query, 5)
        assert same(first, expected) and same(result, expected)
        assert new < old
    report['milliseconds']['50001_edges_before_first_hot'] = [old, cold, new]
    assert hooks() == original
    report['checks']['restored'] = True
    output.write_text(json.dumps(report, indent=2), encoding='utf8')
    print('AXISMELD_CAD_SNAP_012_PASS', report)


main()
