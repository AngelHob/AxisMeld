# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only Max triangulation checks without pymxs or a running host."""

from collections import namedtuple
from math import cos, sin, tau
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/exchange'))
import max_corner_normals as normals


Point3 = namedtuple('Point3', 'x y z')


class Runtime:
    def __init__(self, vertices, polygons, triangles, values):
        self.node = NS(baseObject=NS(points=vertices, faces=polygons),
                       mesh=NS(points=list(vertices), faces=triangles))
        self.values = values
        self.queries = []
        self.polyOp = NS(getNumVerts=self.getNumVerts, getNumFaces=self.getNumFaces, getVert=self.getVert,
                         getFaceVerts=lambda obj, i: [v + 1 for v in obj.faces[i - 1]])
        self.meshOp = NS(getFaceRNormals=self.get_normals)

    def getNumVerts(self, obj):
        return len(obj.points)

    def getNumFaces(self, obj):
        return len(obj.faces)

    def getVert(self, obj, i):
        return obj.points[i - 1]

    def getFace(self, mesh, i):
        return Point3(*(float(v + 1) for v in mesh.faces[i - 1]))

    def get_normals(self, mesh, i):
        assert mesh is self.node.mesh
        self.queries.append(i)
        return self.values[i - 1]


class CornerNormals(unittest.TestCase):
    def setUp(self):
        points = [Point3(x, y, 0) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1), (2, 0))]
        self.faces = [[0, 1, 2, 3], [2, 1, 4]]
        a, b, c, d, e, f, g = self.expected = [
            Point3(cos(i), sin(i), 0) for i in range(7)]
        self.rt = Runtime(points, [face[:] for face in self.faces], [(2, 3, 0), (1, 4, 2), (1, 2, 0)],
                          [[c, d, a], [f, g, e], [b, c, a]])
        self.mesh = self.rt.node.mesh

    def read(self):
        return normals.read(self.rt, self.rt.node, self.faces)

    def test_rotated_shuffled_triangles_and_split_shared_edge(self):
        before = repr(self.rt.node)
        for actual, source in zip(self.read(), self.expected, strict=True):
            self.assertIs(actual, source)
        self.assertEqual(sorted(self.rt.queries), [1, 2, 3])
        self.assertEqual(repr(self.rt.node), before)

    def test_corner_conflict_or_invalid_data(self):
        for invalid in ([Point3(0, 0, 1), self.expected[3], self.expected[0]], [],
                        [Point3(0, 0, 0)] * 3, [Point3(float('nan'), 1, 1)] * 3):
            with self.subTest(normals=invalid):
                self.rt.values[0] = invalid
                self.assertRaises(ValueError, self.read)

    def test_unproved_triangles(self):
        for invalid in ([(2, 3, 0), (1, 4, 2)],  # missing triangle
                        [(2, 3, 0), (1, 4, 2), (2, 3, 0)],  # duplicate
                        [(0, 3, 2), (1, 4, 2), (1, 2, 0)],  # wrong winding
                        [(2, 3, 0), (1, 4, 2), (0, 1, 3)],  # incompatible diagonals
                        [(2, 3, 0), (1, 4, 2), (1, 1, 0)],
                        [(2, 3, 0), (1, 4, 2), (1, 2, 0.5)]):
            with self.subTest(triangles=invalid):
                self.mesh.faces = invalid
                self.assertRaises(ValueError, self.read)

    def test_numbering_and_source_must_match(self):
        self.mesh.points.reverse()
        self.assertRaises(ValueError, self.read)
        self.mesh.points.pop()
        self.assertRaises(ValueError, self.read)
        self.mesh.points = self.rt.node.baseObject.points
        self.faces[0].reverse()
        self.assertRaises(ValueError, self.read)

    def test_large_fan_no_recursive_or_repeated_queries(self):
        size = 4096
        points = [Point3(cos(tau * i / size), sin(tau * i / size), 0) for i in range(size)]
        face = list(range(size))
        up = Point3(0, 0, 1)
        rt = Runtime(points, [face], [(0, i, i + 1) for i in range(1, size - 1)], [[up] * 3] * (size - 2))
        self.assertEqual(normals.read(rt, rt.node, [face]), [up] * size)
        self.assertEqual(sorted(rt.queries), list(range(1, size - 1)))


if __name__ == '__main__':
    unittest.main()
