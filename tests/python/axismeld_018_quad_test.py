# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""MWK Quad Draw increment: deterministic screen geometry, no host imports."""

from itertools import permutations
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld'))
from quad_fill import Obstacles, proposals

RECT = {0: (-180., -40.), 1: (180., -40.), 2: (180., 40.), 3: (-180., 40.)}
RING = tuple(RECT)


class QuadFillTest(unittest.TestCase):
    def test_distant_opposite_edges(self):
        for a, b in ((0, 1), (1, 0)):
            for c, d in ((2, 3), (3, 2)):
                seeds = [(a, b, ()), (c, d, ())]
                self.assertEqual(proposals(RECT, (0, 0), [], seeds), [RING])
                self.assertEqual(proposals(RECT, (0, 0), [], seeds[::-1]), [RING])

    def test_edge_and_dots(self):
        xy = dict(RECT)
        xy.update({4: (-40, -41), 5: (10, -49)})
        # The first pair does not enclose the cursor. Try combinations beyond that pair.
        self.assertIn(RING, proposals(xy, (0, 0), [], [(0, 1, [4, 5, 2, 3])]))

    def test_equivalent_orders(self):
        for order in permutations(RING):
            self.assertEqual(proposals(RECT, (0, 0), order, [])[0], RING)

    def test_triangle_and_strict_interior(self):
        xy = {0: (-4, -2), 1: (4, -2), 2: (0, 5)}
        self.assertEqual(proposals(xy, (0, 0), tuple(xy), []), [(0, 1, 2)])
        for mouse in ((0, -2), (4, -2), (2, 1.5), (0, 8)):
            self.assertFalse(proposals(xy, mouse, tuple(xy), []))

    def test_convex_only(self):
        for point in ((0, 0), (10, -5), (180, -40), (0, -40)):
            xy = dict(RECT)
            xy[2] = point
            self.assertNotIn(RING, proposals(xy, (-80, -1), RING, []))

    def clear(self, extra, edges=(), hidden=()):
        xy = {**RECT, **extra}
        return Obstacles([RING], xy, edges, lambda v: v not in hidden).clear(RING)

    def test_shared_contacts(self):
        self.assertTrue(self.clear({4: (-214, -63), 5: (205, 71)},
                                   [(0, 1), (3, 2), (1, 2), (4, 0), (2, 5)]))
        self.assertFalse(self.clear({}, [(0, 2)]))

    def test_skipped_vertex_or_entire_face(self):
        for point in ((0, 40), (0, 0), (180, 40), (-180, 13)):
            self.assertFalse(self.clear({4: point}))
            self.assertTrue(self.clear({4: point}, hidden={4}))
        small = {4: (-10, 18), 5: (10, 18), 6: (0, 30)}
        self.assertFalse(self.clear(small, [(4, 5), (5, 6), (6, 4)]))

    def test_crossing_beyond_search_radius(self):
        for x in (-180, -120, 15, 180):
            extra = {4: (x, -300), 5: (x, 300)}
            self.assertFalse(self.clear(extra, [(4, 5)]))
            self.assertTrue(self.clear(extra, [(4, 5)], hidden={4, 5}))
        self.assertTrue(self.clear({4: (181, -300), 5: (181, 300)}, [(4, 5)]))
        self.assertFalse(self.clear({4: (200, -40)}, [(0, 4)]))

    def test_no_far_visibility_queries(self):
        xy = {**RECT, **{i: (200+i, 400+i) for i in range(4, 5000)}}
        obs = Obstacles([RING], xy, ((i-1, i) for i in range(5, 5000)), self.fail)
        self.assertTrue(obs.clear(RING))
        self.assertEqual(len(obs.points), 4)
        self.assertFalse(obs.edges)


if __name__ == '__main__':
    unittest.main(verbosity=2)
