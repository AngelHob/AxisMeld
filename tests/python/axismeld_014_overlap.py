# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bounded history self-intersection query vs. the original polygon-pair predicate."""

import json
import os
from pathlib import Path
from random import Random
from time import perf_counter

import bmesh
import bpy
from mathutils.bvhtree import BVHTree


assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
output = Path(os.environ['AXISMELD_TEST_ARTIFACTS']) / 'overlap.json'
assert not output.exists()
checks = {}


def compare(name, tree, expected=None):
    hit = tree.axismeld_intersects_self()
    original = any(a != b for a, b in tree.overlap(tree))
    assert hit is original and (expected is None or hit is expected), (name, hit, original, expected)
    checks[name] = hit


def sheets(count):
    """Every horizontal face cuts every vertical face, with no shared vertices."""
    coords, faces = [], []
    for i in range(count):
        offset = (i + .5) / count - .5
        start = len(coords)
        coords.extend([(-2, -2, offset), (2, -2, offset), (0, 2, offset),
                       (offset, -2, -2), (offset, -2, 2), (offset, 2, 0)])
        faces.extend([(start, start + 1, start + 2), (start + 3, start + 4, start + 5)])
    return BVHTree.FromPolygons(coords, faces, all_triangles=True)


compare('empty', BVHTree.FromPolygons([], []), False)
quad = [(0, 0, 0), (1, 0, .2), (1, 1, 0), (0, 1, .1)]
compare('single-triangle', BVHTree.FromPolygons(quad, [[0, 1, 2]]), False)
compare('shared-edge', BVHTree.FromPolygons(quad, [[0, 1, 2], [2, 3, 0]]), False)
compare('triangulated-face', BVHTree.FromPolygons(quad, [[0, 1, 2, 3]]), False)
compare('crossing', sheets(3), True)

bm = bmesh.new()
try:
    bmesh.ops.create_cube(bm, size=2)
    compare('bmesh-cube', BVHTree.FromBMesh(bm), False)
    other = bmesh.ops.create_cube(bm, size=1)
    bmesh.ops.translate(bm, verts=other['verts'], vec=(.9, .8, .7))
    compare('bmesh-crossing-quads', BVHTree.FromBMesh(bm), True)
finally:
    bm.free()

rng = Random(1248)
for i in range(32):
    coords = [tuple(rng.uniform(-1, 1) for _ in range(3)) for _ in range(22)]
    faces = [rng.sample(range(len(coords)), 3) for _ in range(2 + i // 2)]
    compare(f'random-{i}', BVHTree.FromPolygons(coords, faces, all_triangles=True, epsilon=i % 2 * 1e-5))

# The regression fixture must never call overlap() here: it would construct millions of pairs.
count = 2700
tree = sheets(count)
start = perf_counter()
assert tree.axismeld_intersects_self() is True
elapsed = perf_counter() - start
print('dense crossing: triangles', 2 * count, 'seconds', elapsed, flush=True)
output.write_text(json.dumps(dict(comparisons=checks, denseTriangles=count * 2, seconds=elapsed)), 'utf8')
print('AXISMELD_014_OVERLAP_PASS', len(checks), flush=True)
