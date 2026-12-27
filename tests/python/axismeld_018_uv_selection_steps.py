# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One step on hand-labelled grids and cuts. No Blender process needed."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld.uv_editor.selection_steps import along, layer, sides


def grid(width=5, height=4, skip=()):
    return [((x, y), ((x, y), (x+1, y), (x+1, y+1), (x, y+1)))
            for x in range(width) for y in range(height) if (x, y) not in skip]


def row(x0, x1, y=2):
    return {(x, y) for x in range(x0, x1)}


def edges(x0, x1, y=2):
    return {frozenset(((x, y), (x+1, y))) for x in range(x0, x1)}


class SelectionSteps(unittest.TestCase):
    def test_uv_and_face_layer(self):
        for mode in ('VERTEX', 'FACE'):
            seed = {(2, 2)}
            expanded = layer(grid(), mode, seed, False)
            self.assertEqual(expanded, {(x, y) for y in range(1, 4) for x in range(1, 4)})
            self.assertEqual(layer(grid(), mode, expanded, True), seed)
            self.assertEqual(seed, {(2, 2)})

    def test_shrink_at_open_boundary(self):
        data = grid(3, 3)
        self.assertEqual(layer(data, 'FACE', {f for f, _ in data}, True), {(1, 1)})
        self.assertEqual(layer(data, 'VERTEX', {p for _, pts in data for p in pts}, True),
                         {(1, 1), (1, 2), (2, 1), (2, 2)})
        self.assertEqual(len(layer(data, 'EDGE', {e for _, pts in data for e in sides(pts)}, True)), 12)

    def test_edges_share_a_point(self):
        start = edges(1, 2)
        self.assertEqual(len(layer(grid(), 'EDGE', start, False)), 7)
        self.assertEqual(layer(grid(), 'EDGE', layer(grid(), 'EDGE', start, False), True), start)

    def test_each_domain_retains_direction(self):
        for mode, seed, expected in (
            ('VERTEX', row(2, 4), row(1, 5)), ('EDGE', edges(1, 2), edges(0, 3)),
            ('FACE', row(1, 3), row(0, 4)),
        ):
            expanded = along(grid(), mode, seed, False)
            self.assertEqual(expanded, expected)
            self.assertEqual(along(grid(), mode, expanded, True), seed)

    def test_no_corner_turn_or_isolated_guess(self):
        self.assertEqual(along(grid(), 'EDGE', edges(0, 1, 0), False), edges(0, 2, 0))
        for shrink in (True, False):
            self.assertEqual(along(grid(), 'VERTEX', {(1, 1), (2, 2)}, shrink), {(1, 1), (2, 2)})

    def test_cut_and_hidden_gap(self):
        data = grid(skip={(2, i) for i in range(4)})
        self.assertEqual(along(data, 'FACE', row(0, 2), False), row(0, 2))
        self.assertEqual(along(data, 'EDGE', edges(0, 2), False), edges(0, 2))
        split = [('a', (0, 1, 2, 3)), ('b', (4, 5, 6, 7))]
        self.assertEqual(layer(split, 'VERTEX', {1}, False), {0, 1, 2, 3})

    def test_pole_and_nonmanifold(self):
        data = [(i, (0, 1, i+2)) for i in range(4)]
        seed = {frozenset((0, 1))}
        self.assertEqual(along(data, 'EDGE', seed, False), seed)
        self.assertEqual(layer(data, 'EDGE', {e for _, pts in data for e in sides(pts)}, True), set())


if __name__ == '__main__':
    unittest.main()
