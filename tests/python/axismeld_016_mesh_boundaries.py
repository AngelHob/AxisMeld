# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated factory -b numerical boundaries and same-input timing samples."""
import json
import math
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns

import bmesh
import bpy
from mathutils import Matrix, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_016_modeling import make, coords, check
from axismeld import edge_flow, quad_geometry, pick_walk, normal_toolkit

mesh = bpy.ops.mesh
times = {}


def reject(fn, *args):
    try:
        fn(*args)
    except (TypeError, ValueError, ReferenceError):
        return
    raise AssertionError(fn)


def measure(key, op, prepare=None):
    samples = []
    for _ in range(7):
        if prepare:
            prepare()
        start = perf_counter_ns()
        result = op()
        samples.append((perf_counter_ns() - start)/1.e6)
        assert result and result != {'CANCELLED'}, key
    times[key] = dict(first=samples[0], median=median(samples[1:]), samples=samples)


def main():
    ring = [(math.cos(i*math.tau/7), math.sin(i*math.tau/7), 0) for i in range(7)]
    bm = make(ring, [(i, (i+1) % 7) for i in range(7)])
    before = coords(bm)
    assert mesh.axismeld_straighten_vertices(endpoints=True) == {'CANCELLED'}
    assert mesh.axismeld_circle_vertices(priority=8) == {'CANCELLED'}
    assert mesh.axismeld_circle_vertices(priority=1, priority_count=9) == {'CANCELLED'}
    assert coords(bm) == before
    check(mesh.axismeld_edge_smooth(power=50))
    assert min(e.calc_length() for e in bm.edges) > .001
    before = coords(bm)
    check(mesh.axismeld_straighten_vertices(endpoints=False, mode='PLANE',
                                            lock=(True, False, False), pos3=(0, 0, 1)))
    assert all(p.x == v.co.x and abs(v.co.y) < 1e-6 for p, v in zip(before, bm.verts))
    bm = make([(0, 0, 0), (0, 0, 0), (1, 0, 0)], [(0, 1), (1, 2)])
    assert mesh.axismeld_modeling_capture(target='ANGLE') == {'CANCELLED'}

    n = 65
    half = n//2
    bm = make([(i-half, j, .5*(i == half) + .25*(i == half+1)) for j in range(n) for i in range(n)],
              faces=[(i, i+1, i+n+1, i+n) for i in range(n*(n-1)) if i%n != n-1])
    edges = [bm.edges.get((bm.verts[i], bm.verts[i+n])) for i in range(half, n*(n-1), n)]
    foreign = bmesh.new()
    other = foreign.verts.new((0, 0, 0))
    reject(bmesh.axismeld_quad_relax, {bm.verts[0]: 1., other: 1.}, .5, {})
    reject(bmesh.axismeld_edge_flow, foreign, tuple(edges), 1.)
    reject(bmesh.axismeld_flip_mesh, bm, 4)
    reject(bmesh.axismeld_edge_flow, bm, tuple(edges), float('nan'))
    reject(bmesh.axismeld_transform_components, (), ((0, 0, 0),)*3, (0, 0, 0), 0., 1., 2, -1)
    reject(bmesh.axismeld_sample_normals, [(0, 0, 0)], [(0, 1, 2)], [(0, 0, 1)], [], [], False)
    reject(bmesh.axismeld_quad_relax, {bm.verts[0]: math.nan}, .5, {})
    reject(bmesh.axismeld_quad_relax, {}, math.inf, {})
    reject(bmesh.axismeld_project_corners, {}, tuple(map(tuple, Matrix.Identity(4))), math.inf, 10., 1.)
    reject(bmesh.axismeld_pick_corner, {}, {}, 0., 0., math.inf)
    reject(bmesh.axismeld_box_corners, {}, 0., math.nan, 100., 100.)
    reject(bmesh.axismeld_mirror_corners, [(0, (math.inf, 0., 0.), Vector(), True)], {0}, 0, False)
    foreign.free()
    before = coords(bm)
    weights = {v: 1. for v in bm.verts}
    loops = {(f.index, i): l for f in bm.faces for i, l in enumerate(f.loops)}
    measure('flow_64', lambda: edge_flow.fit_points(bm, edges, .8))
    measure('walk_64', lambda: pick_walk._adjacent(bm, edges, True))
    measure('relax_4225', lambda: quad_geometry.relax_targets(weights, .75))
    measure('flip_4225', lambda: bmesh.axismeld_flip_mesh(bm, 0))
    measure('normals_16384', lambda: normal_toolkit._face_directions(bpy.context, loops, 'SMOOTH'))
    assert coords(bm) == before
    matrix = tuple(map(tuple, Matrix.Identity(4)))
    markers = {(0, i): (Vector((.5, 0, 0)), Vector((0, 0, 1)), Vector()) for i in range(4096)}
    measure('projection_4096', lambda: bmesh.axismeld_project_corners(markers, matrix, 1000, 800, 1.))
    projected = bmesh.axismeld_project_corners(markers, matrix, 1000, 800, 1.)
    assert len(projected) == 4096 and abs(projected[0][3][0] - 518) < .001
    assert bmesh.axismeld_pick_corner({(0, 1): (4., 5., .2), (0, 0): (4., 5., .2)},
                                      {(0, 0): [(0, 1), (0, 0)]}, 4, 5, 10) == (0, 0)
    mesh.select_mode(type='EDGE')
    seed = edges[half]

    def prepare_selection():
        mesh.select_all(action='DESELECT')
        seed.select_set(True)

    measure('ring_16', lambda: mesh.axismeld_select_loop_ring(mode='RING', repeat=16), prepare_selection)
    measure('loop_16', lambda: mesh.axismeld_select_loop_ring(mode='LOOP', repeat=16), prepare_selection)

    n = 513
    points = [(math.cos(i*math.pi/n), math.sin(i*math.pi/n), 0) for i in range(n)]
    bm = make(points, [(i, i+1) for i in range(n-1)])

    def reset():
        for v, p in zip(bm.verts, points):
            v.co = p

    measure('native_relax_513', lambda: mesh.relax_edge_loops(iterations=3), reset)
    measure('edge_smooth_513', lambda: mesh.axismeld_edge_smooth(repeat=3), reset)
    measure('straight_513', lambda: mesh.axismeld_straighten_vertices(equidistant=True), reset)
    measure('circle_513', lambda: mesh.axismeld_circle_vertices(angle=math.pi, diameter=2), reset)
    print('AXM_TIMINGS_MS', json.dumps(times, sort_keys=True))
    print('AXISMELD_016_BOUNDARIES_PASS')


if __name__ == '__main__':
    main()
