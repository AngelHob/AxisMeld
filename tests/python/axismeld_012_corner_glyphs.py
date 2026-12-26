# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare the original Vertex Face marker geometry with packed C++ buffers."""
from math import cos, floor, hypot, sin, tau
from statistics import median
from time import perf_counter
from types import SimpleNamespace
import json
import sys
import numpy as np

if 'bpy' in sys.modules:
    import bmesh
    from axismeld.face_corners import _glyphs
else:
    # Test a standalone build of the production binding without a running editor.
    import ast
    from pathlib import Path
    sys.path.insert(0, sys.argv[1])
    import glyphcheck as bmesh
    path = Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/face_corners.py'
    tree = ast.parse(path.read_text(encoding='utf8'))
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_glyphs']
    exec(compile(tree, str(path), 'exec'))


_RING = tuple((cos(i * tau / 12), sin(i * tau / 12)) for i in range(12))


def original(session, keys, radius, outline):
    points, faces = [], []
    scale = session.view[-1]
    size = radius * scale
    for key in keys:
        x, y, _ = session.visible[key]
        dx, dy = session.tails[key]
        length = hypot(dx, dy)
        if length > 6 * scale:
            width = (2.9 if outline else 1.7) * scale / length
            extent = 1.0 if outline else .78
            i = len(points)
            points.extend(((x + dx * extent, y + dy * extent, 0.0),
                           (x - dy * width, y + dx * width, 0.0),
                           (x + dy * width, y - dx * width, 0.0)))
            faces.append((i, i + 1, i + 2))
        i = len(points)
        points.extend((x + cx * size, y + cy * size, 0.0) for cx, cy in _RING)
        faces.extend((i, i + j, i + j + 1) for j in range(1, len(_RING) - 1))
    return points, faces


def compare(session, keys, radius, outline):
    points, faces = original(session, keys, radius, outline)
    xyz, idx = _glyphs(session, keys, radius, outline)
    assert xyz.dtype == np.float32 and idx.dtype == np.uint32
    assert all(a.flags.c_contiguous and not a.flags.writeable for a in (xyz, idx))
    assert idx.shape == (len(faces), 3) and xyz.shape == (len(points), 3)
    if keys:
        assert int(idx.max()) < len(xyz)
        assert np.array_equal(idx, np.asarray(faces, dtype=np.uint32))
        assert np.allclose(xyz, np.asarray(points, dtype=np.float32), rtol=0, atol=1e-5)


def check():
    for scale in (1, 1.25, 1.5, 2):
        keys = list(range(5))
        session = SimpleNamespace(view=(scale,), visible={k: (50.25, 35., -.1) for k in keys},
                                  tails=dict(enumerate(((0., 0.), (6 * scale, 0.), (6 * scale + .001, 0.),
                                                        (-9., 4.), (2., -11.)))))
        for size, outline in ((3, False), (4.3, False), (5.55, True), (7.1, True)):
            compare(session, keys, size, outline)
            compare(session, [], size, outline)
    valid = ((1., 2., 3.), (4., 5.))
    for args in (((valid,) * 16385, 3, 1), ((valid,), 0, 1), ((valid,), 1, -1),
                 ((valid,), float('nan'), 1), ((valid,), 3, float('inf')),
                 ((((1., 2., 3.), (float('nan'), 1.)),), 4, 1),
                 ((((1., 2., float('inf')), (0., 0.)),), 4, 1),
                 (((),), 1, 1)):
        try:
            bmesh.axismeld_corner_glyphs(*args, False)
        except (TypeError, ValueError):
            continue
        raise AssertionError('Malformed corner geometry accepted')


def measure(n):
    keys = [(i // 4, i) for i in range(n)]
    session = SimpleNamespace(view=(1.25,), visible={k: (.25 + i % 1600, .75 + i % 900, .1)
                                                    for i, k in enumerate(keys)},
                              tails={k: (9 - i % 7, .25 + i % 9) for i, k in enumerate(keys)})
    compare(session, keys, 3, False)
    result = {}
    for mode, fn in (('original', original), ('packed', _glyphs)):
        samples = []
        for _ in range(7):
            start = perf_counter()
            value = fn(session, keys, 3, False)
            samples.append(round(1000 * (perf_counter() - start), 5))
            del value
        result[mode] = dict(samples=samples, median=median(samples[1:]))
    return result


def check_pick():
    # Reverse insertion order to exercise both depth and key tie breaks.
    visible = {(2, 1): (-3., -4., .8), (1, 1): (-3., -4., .1), (0, 2): (3., 4., .1),
               (3, 4): (-10., -10., .9), (8, 2): (0., -10., .3)}
    tests = 0
    for radius in (4.99, 5., 6., 9., 11.25):
        grid = {}
        for key, (x, y, z) in visible.items():
            grid.setdefault((floor(x/radius), floor(y/radius)), []).append(key)
        for x in (-16., -10., -5., -3., 0., 3., 9., 18.):
            for y in (-16., -10., -5., -4., 0., 4., 9., 18.):
                nearest = min(((x-u)**2 + (y-v)**2, z, k) for k, (u, v, z) in visible.items())
                expected = nearest[-1] if nearest[0] <= radius * radius else None
                assert bmesh.axismeld_pick_corner(visible, grid, x, y, radius) == expected
                tests += 1
        assert bmesh.axismeld_pick_corner({}, {}, 0, 0, radius) is None
    for a, b in ((-3, 3), (3, -3), (-3, -3), (4, 8)):
        for c, d in ((-4, 4), (4, -4), (4, 4), (-10, 4)):
            expected = {k for k, (x, y, z) in visible.items()
                        if min(a, b) <= x <= max(a, b) and min(c, d) <= y <= max(c, d)}
            assert bmesh.axismeld_box_corners(visible, a, c, b, d) == expected
            tests += 1
    print('CORNER_PICK012_PASS', tests, 'plus 5 empty grids')


check_pick()
if '--pick-only' not in sys.argv:
    check()
    print('CORNER_GLYPHS012_PASS', json.dumps({n: measure(n) for n in (1, 64, 1024, 4096, 16384)}))
