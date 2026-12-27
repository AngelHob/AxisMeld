# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pure UV shell ownership cases."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld.uv_editor.shell_components import touched


class ShellSeeds(unittest.TestCase):
    groups = [{0, 1, 2, 3, 4}, {4, 5, 6, 7}, {7, 8, 9, 10}]

    def test_shared_point_does_not_propagate(self):
        self.assertEqual(touched(self.groups, {1}), {0})
        self.assertEqual(touched(self.groups, self.groups[0]), {0})

    def test_distinct_seeds_and_duplicates(self):
        self.assertEqual(touched(self.groups, {1, 8}), {0, 2})
        self.assertEqual(touched(self.groups, self.groups[0] | {5}), {0, 1})
        self.assertEqual(touched(self.groups, set()), set())

    def test_ambiguous_initial_pick(self):
        self.assertEqual(touched(self.groups, {4}), {0, 1})

    def test_outline_reapplication(self):
        borders = [{1, 2, 3, 4}, {4, 5, 7}, {7, 9, 10}]
        self.assertEqual(touched(self.groups, borders[0], borders), {0})
        self.assertEqual(touched(self.groups, borders[0] | {6}, borders), {0, 1})

    def test_seam_copies(self):
        left = {(3, (0., 0.)), (4, (1., 0.))}
        right = {(3, (1., 0.)), (4, (2., 0.))}
        self.assertEqual(touched([left, right], {(3, (0., 0.))}), {0})


if __name__ == '__main__':
    unittest.main()
