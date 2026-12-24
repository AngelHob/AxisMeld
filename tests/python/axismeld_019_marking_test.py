# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#73. UV editor equivalents of the native ring probes, without a Blender process."""
from collections import Counter
from math import cos, radians, sin
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld.uv_editor.marking_layout import DIRECTIONS, Ring


def menu(slots, *, origin=(600, 450), rows=(), wide=80):
    return Ring(origin, (0, 0, 1200, 900), {key: key for key in slots}, rows,
                lambda key: wide if key == 'NE' else 80)


def pick(ring, dx, dy):
    button = ring.hit(ring.center.x + dx, ring.center.y + dy)
    return button.key if button else None


class DisplayedRing(unittest.TestCase):
    def test_four_and_two_directions_cover_the_whole_circle(self):
        for slots in [('N', 'E', 'S', 'W'), ('E', 'S')]:
            ring = menu(slots)
            angles = [radians(i + .5) for i in range(360)]
            hits = Counter(pick(ring, 240 * cos(a), 240 * sin(a)) for a in angles)
            self.assertEqual(hits, {slot: 360 // len(slots) for slot in slots})

    def test_diagonal_ownership_depends_on_layout(self):
        ring = menu(('N', 'E', 'S', 'W'))
        self.assertEqual(pick(ring, 95, 40), 'E')
        self.assertEqual(pick(ring, 39, 40), 'N')
        self.assertEqual(pick(ring, 40, 40), 'E')
        self.assertIsNone(pick(ring, 0, 0))
        self.assertIsNone(ring.hit(640, 490, blind=True))
        self.assertEqual(pick(menu(DIRECTIONS), 250, 32), 'E')
        self.assertEqual(pick(menu(DIRECTIONS, wide=180), 250, 32), 'NE')

    def test_real_button_intercepts_and_releases_a_ray(self):
        for origin in [(600, 450), (4, 5), (1196, 895)]:
            ring = menu(DIRECTIONS, origin=origin)
            self.assertIsNone(ring.hit(*origin, blind=True))
            self.assertIsNone(pick(ring, 0, 0))
            sign = -1 if origin[1] > 800 else 1
            self.assertEqual([pick(ring, 5 * i, sign * 6 * i) for i in (5, 9, 20, 9, 5)],
                             ['NE', 'N', 'NE', 'N', 'NE'] if sign > 0 else ['SE', 'S', 'SE', 'S', 'SE'])

    def test_two_stage_turn_and_list_priority(self):
        for distance in [80, 125, 420]:
            ring = menu(('E', 'S'), origin=(600 + distance, 450))
            for dy in (36, 50, 80, 260):
                self.assertEqual(pick(ring, 0, -dy), 'S')
            self.assertEqual(pick(ring, -100, 99), 'S')
            self.assertEqual(pick(ring, -100, 101), 'E')
            self.assertEqual(pick(ring, 100, -101), 'S')
            self.assertEqual(pick(ring, 100, -99), 'E')
        ring = menu(('N', 'E', 'S', 'W'), rows=('first', 'last'))
        self.assertEqual(pick(ring, 0, -83), 'first')
        self.assertEqual(pick(ring, 0, -101), 'last')
        self.assertEqual(pick(ring, 0, -190), 'S')
        self.assertIsNone(ring.hit(-1, 450))


if __name__ == '__main__':
    unittest.main()
