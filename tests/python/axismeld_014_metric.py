# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent world-space oracle and per-query timings for Object.axismeld_quad_closest_point."""
import json
import math
import os
from pathlib import Path
import random
import statistics
import time

import bpy
from mathutils import Vector

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C = bpy.context
SEED = 140827
rng = random.Random(SEED)
report = {'seed': SEED, 'cases': {}}


def record(name, **values):
    report['cases'][name] = values
    (ROOT / 'metric.json').write_text(json.dumps(report, indent=2, allow_nan=False), 'utf8')
    print('METRIC', name, values, flush=True)


def obj(name, points=None, faces=()):
    mesh = None
    if points is not None:
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(points, [], faces)
        mesh.update()
    ob = bpy.data.objects.new(name, mesh)
    C.scene.collection.objects.link(ob)
    return ob


def evaluated(ob):
    C.view_layer.update()
    return ob.evaluated_get(C.evaluated_depsgraph_get())


# Plain Python doubles. Orthogonal projection inside a triangle, clamped segments outside.
# No BVH, Blender nearest-point routines, local-space metric, or native barycentric code.
def sub(a, b):
    return a[0] - b[0], a[1] - b[1], a[2] - b[2]


def add(a, v, f):
    return a[0] + f * v[0], a[1] + f * v[1], a[2] + f * v[2]


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def project(q, a, b, c):
    edges = ((a, sub(b, a)), (b, sub(c, b)), (c, sub(a, c)))
    n = cross(edges[0][1], sub(c, a))
    n2 = dot(n, n)
    assert n2 > 0
    p = add(q, n, dot(n, sub(a, q)) / n2)
    if not all(dot(n, cross(v, sub(p, start))) >= 0 for start, v in edges):
        p = min((add(start, v, min(1., max(0., dot(sub(q, start), v) / dot(v, v))))
                 for start, v in edges), key=lambda x: math.dist(x, q))
    return math.dist(p, q), p, tuple(d / math.sqrt(n2) for d in n)


def world_triangles(ob):
    rows = tuple(tuple(row) for row in ob.matrix_world)[:3]
    points = [tuple(dot(r, v.co) + r[3] for r in rows) for v in ob.data.vertices]
    return [tuple(points[i] for i in tri.vertices) for tri in ob.data.loop_triangles]


def compare(name, ob, queries, *, shear=False):
    mesh = evaluated(ob)
    linear = mesh.matrix_world.to_3x3()
    sign = -1 if linear.determinant() < 0 else 1
    cosine = max(abs(linear.col[i].normalized().dot(linear.col[j].normalized()))
                 for i, j in ((0, 1), (0, 2), (1, 2)))
    assert (cosine > .05) == shear, (name, cosine)
    tris = world_triangles(mesh)
    assert tris
    errors, normals = [], []
    for i, q in enumerate(queries):
        q = tuple(Vector(q))  # Match RNA's float32 input, then use double precision in the oracle.
        solutions = sorted((project(q, *tri) for tri in tris), key=lambda item: item[0])
        distance, expected, normal = solutions[0]
        target = mesh if i % 2 else ob
        ok, point, direction = target.axismeld_quad_closest_point(q)
        assert ok, (name, i, q, expected)
        error = math.dist(point, expected)
        tolerance = 3e-5 * max(1., distance, math.dist(expected, (0, 0, 0)))
        assert error <= tolerance, (name, i, q, tuple(point), expected, error, tolerance)
        assert abs(math.dist(point, q) - distance) <= tolerance
        assert abs(direction.length - 1.) < 1e-5
        errors.append(error)
        # A shared edge can legitimately return either incident triangle's normal.
        if len(solutions) == 1 or solutions[1][0] - distance > tolerance:
            normal_error = math.dist(direction, tuple(sign * x for x in normal))
            assert normal_error < 3e-5, (name, i, normal_error, tuple(direction), normal)
            normals.append(normal_error)
    assert normals
    record(name, triangles=len(tris), queries=len(errors), max_error=max(errors),
           normal_queries=len(normals), max_normal_error=max(normals), shear_cosine=cosine, sign=sign)


def oracle_cases():
    points = []
    for _ in range(53):
        a = tuple(rng.uniform(-2., 2.) for _ in range(3))
        while True:
            ab, ac = [tuple(rng.uniform(-.8, .8) for _ in range(3)) for _ in range(2)]
            n = cross(ab, ac)
            if dot(n, n) > .06:
                break
        points.extend((a, add(a, ab, 1.), add(a, ac, 1.)))
    ob = obj('Oracle', points, [(i, i + 1, i + 2) for i in range(0, len(points), 3)])
    parent = obj('Parent')
    parent.rotation_euler = (.14, -.38, .57)
    parent.location = (.37, -.27, .21)
    ob.parent = parent
    ob.location = (.31, -.5, .22)
    ob.rotation_euler = (.21, -.46, .74)
    queries = [tuple(rng.uniform(-3., 3.) for _ in range(3)) for _ in range(96)]
    for name, ps, scale in (
            ('non_uniform', (1, 1, 1), (.33, 1.75, 3.2)),
            ('mirrored', (1, 1, 1), (-2.1, .46, 1.2)),
            ('shear', (1, 2, .45), (1, .6, 1.1)),
            ('mirrored_shear', (1, -1.7, .61), (.51, 1.2, 1.4))):
        parent.scale = ps
        ob.scale = scale
        compare(name, ob, queries, shear='shear' in name)
    # The local closest triangle is at x=.125. The world closest one is at y=2.
    trap = obj('Metric inversion',
               [(.125, -1, -1), (.125, 1, -1), (.125, 0, 1),
                (-.5, 2, -1), (.5, 2, -1), (0, 2, 1)], [(0, 1, 2), (3, 4, 5)])
    trap.scale = (-4, .0001, 1)
    compare('wide_radius', trap, [(0, 0, 0), (.01, 0, .125), (0, .0002, 0)])
    # The evaluated surface has different topology and positions from the original.
    modified = obj('Solidify', [(-1, -1, 0), (1, -1, 0), (0, 1, 0)], [(0, 1, 2)])
    modified.modifiers.new('Thickness', 'SOLIDIFY').thickness = .4
    modified.scale = (2., .5, -1.)
    assert len(evaluated(modified).data.polygons) > 1
    compare('evaluated', modified, [(0, 0, .41), (0, .1, -.1), (0, -.1, .45)])


def invalid_cases():
    tri = [(0, 0, 0), (1, 0, 0), (0, 1, 0)]
    singular = obj('Singular', tri, [(0, 1, 2)])
    singular.scale.z = 0
    regular = obj('Finite', tri, [(0, 1, 2)])
    invalid = {
        'empty': obj('Empty mesh', []),
        'other': obj('Not a mesh'),
        'singular': singular,
        'collinear': obj('Collinear', [(0, 0, 0), (1, 0, 0), (2, 0, 0)], [(0, 1, 2)]),
    }
    for name, ob in invalid.items():
        ok, point, normal = evaluated(ob).axismeld_quad_closest_point((.1, .3, .7))
        assert not ok and not point.length and not normal.length, (name, ok, point, normal)
    for value in (math.nan, math.inf):
        ok, point, normal = evaluated(regular).axismeld_quad_closest_point((value, 0, 0))
        assert not ok and not point.length and not normal.length, (value, ok, point, normal)
    record('invalid', rejected=list(invalid) + ['nan', 'infinity'])


def benchmark():
    nx, ny = 256, 160
    points = [(x / nx * 2 - 1, y / ny * 2 - 1, 0.) for y in range(ny + 1) for x in range(nx + 1)]
    faces = []
    for y in range(ny):
        for x in range(nx):
            a = y * (nx + 1) + x
            b = a + nx + 1
            faces.extend(((a, a + 1, b), (b, a + 1, b + 1)))
    grid = obj('Dense', points, faces)
    grid.scale = (-2., .5, 1.25)
    mesh = evaluated(grid)
    assert len(mesh.data.loop_triangles) == 81920
    query = mesh.axismeld_quad_closest_point
    for stage, n, height in (('near', 1024, .01), ('far', 24, 6.)):
        cases = [(rng.uniform(-1.8, 1.8), rng.uniform(-.45, .45), height) for _ in range(n + 1)]
        us = []
        for x, y, z in cases:
            origin = (x, y, z)
            start = time.perf_counter_ns()
            ok, point, normal = query(origin)
            us.append((time.perf_counter_ns() - start) / 1000)
            assert ok and math.dist(point, (x, y, 0)) < 5e-6 and normal.z > .99999, (origin, point, normal)
        first, warm = us[0], sorted(us[1:])
        record('81920_' + stage, triangles=len(faces), warm_queries=n, height=height, first_us=first,
               mean_us=statistics.fmean(warm), median_us=statistics.median(warm),
               p95_us=warm[math.ceil(n * .95) - 1], max_us=max(warm))


oracle_cases()
invalid_cases()
benchmark()
print('AXISMELD_014_METRIC_PASS', flush=True)
