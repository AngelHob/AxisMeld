# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV row tests, Python only. Shell-local point identities stand in for UV keys."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/uv_editor'))
from selection_paths import Rows


def cycle(*pts):
    return tuple(frozenset((a, b)) for a, b in zip(pts, pts[1:] + pts[:1]))


def grid(width=5, height=4, cut=()):
    return Rows(((x, y), cycle((x, y), (x+1, y), (x+1, y+1), (x, y+1)))
                for x in range(width) for y in range(height) if (x, y) not in cut)


def h(x, y):
    return frozenset(((x, y), (x+1, y)))


class TestRows(unittest.TestCase):
    def test_boundary_with_hole(self):
        m = grid(cut={(2, 2)})
        self.assertEqual(len(m.border), 22)
        self.assertEqual(m.expand('EDGE', h(0, 0)), m.expand('EDGE', h(2, 2)))
        self.assertEqual(m.expand('EDGE', h(1, 2)), {h(0, 2), h(1, 2)})

    def test_component_rows(self):
        m = grid()
        self.assertEqual(m.expand('EDGE', h(3, 2), h(0, 2)), {h(x, 2) for x in range(4)})
        self.assertEqual(m.expand('EDGE', h(3, 2)), {h(x, 2) for x in range(5)})
        self.assertEqual(m.expand('EDGE', h(2, 3), h(2, 1)), {h(2, y) for y in range(1, 4)})
        self.assertEqual(m.expand('EDGE', h(1, 2), h(1, 1)), {h(1, y) for y in range(5)})
        self.assertEqual(m.expand('VERTEX', (4, 2), (1, 2)), {(x, 2) for x in range(1, 5)})
        self.assertEqual(m.expand('FACE', (3, 1), (0, 1)), {(x, 1) for x in range(4)})
        self.assertIsNone(m.expand('FACE', (3, 1), (1, 2)))
        self.assertIsNone(m.expand('VERTEX', (3, 1), (1, 2)))

    def test_nonmanifold_stop(self):
        m = Rows((i, cycle(0, 1, 2+i*2, 3+i*2)) for i in range(3))
        self.assertEqual(m.expand('EDGE', frozenset((0, 1))), {frozenset((0, 1))})

    def test_cycle(self):
        m = Rows((i, cycle(i, (i+1) % 8, (i+1) % 8 + 8, i+8)) for i in range(8))
        self.assertEqual(m.expand('FACE', 0, 6), {0, 7, 6})
        self.assertEqual(m.expand('FACE', 0, 4), {0, 4})
        self.assertEqual(m.expand('FACE', 0, 7), set(range(8)))


if __name__ == '__main__':
    unittest.main()
