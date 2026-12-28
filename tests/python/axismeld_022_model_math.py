# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with python -IB. No Blender, scene, configuration, or UI needed."""

from math import dist
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld.ordered_vertex_math import arrange, face_valid, pairs


IDENTITY = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))


class OrderedGeometry(unittest.TestCase):
    def test_pairing(self):
        self.assertEqual(pairs(6, 'HALVES', False), ((0, 3), (1, 4), (2, 5)))
        self.assertEqual(pairs(6, 'ALTERNATE', False), ((0, 1), (2, 3), (4, 5)))
        for mode in ('HALVES', 'ALTERNATE'):
            for size in (2, 4, 100):
                result = pairs(size, mode, False)
                self.assertEqual(pairs(size, mode, False, limit=3), result[:3])
                self.assertEqual(pairs(size, mode, True), tuple((j, i) for i, j in result))
                self.assertEqual(sorted(i for pair in result for i in pair), list(range(size)))
            for size in (0, 1, 3, 15):
                with self.assertRaisesRegex(ValueError, 'pairs'):
                    pairs(size, mode, False)

    def test_even_endpoints(self):
        points = ((3., 2., 1.), (2., 2., 3.), (0., 8., 1.), (0., -1., -2.))
        self.assertEqual(arrange(points, IDENTITY, 'EVEN'),
                         (points[0], (2., 1., 0.), (1., 0., -1.), points[-1]))

    def test_world_spacing(self):
        points = ((0., 0., 0.), (1., 0., 0.), (1., 1., 0.), (1., 1., 1.))
        # Non-uniform scale, rotation, shear and a sign change.
        linear = ((0., -1., 0.), (-2., .5, 0.), (0., 0., 3.))
        transform = lambda p: tuple(sum(x * y for x, y in zip(row, p)) for row in linear)
        result = arrange(points, linear, 'WORLD')
        expected = [dist(transform(a), transform(b)) for a, b in zip(points, points[1:])]
        for i, p in enumerate(result):
            for x in p:
                self.assertAlmostEqual(x, sum(expected[:i]) / sum(expected))
        reverse = arrange(points[::-1], linear, 'WORLD')
        self.assertEqual(result, reverse[::-1])

    def test_degenerate_input(self):
        a, b = (0., 0., 0.), (1., 0., 0.)
        with self.assertRaisesRegex(ValueError, 'endpoints'):
            arrange((a, b, a), IDENTITY, 'EVEN')
        with self.assertRaisesRegex(ValueError, 'length'):
            arrange((a, a, b), IDENTITY, 'WORLD')
        self.assertEqual(arrange((a, a, b), IDENTITY, 'EVEN')[1], (.5, 0., 0.))
        with self.assertRaisesRegex(ValueError, 'precision'):
            arrange(((16777216., 0., 0.), b, (16777218., 0., 0.)), IDENTITY, 'EVEN')

    def test_face_collapse(self):
        a, b, c, d = (0., 0., 0.), (1., 0., 0.), (1., 1., 0.), (0., 1., 0.)
        self.assertTrue(face_valid((a, b, c, d)))
        self.assertTrue(face_valid((a, b, c, (.5, .25, 0.), d)))
        self.assertFalse(face_valid((a, b, c, b)))
        self.assertFalse(face_valid((a, c, b, d)))
        self.assertFalse(face_valid((a, (.1, .1, 0.), c)))
        self.assertFalse(face_valid((a, (.1, .100000001, 0.), c)))


if __name__ == '__main__':
    unittest.main()
