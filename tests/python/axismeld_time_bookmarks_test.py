# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check named marker intervals, wrapping and frame boundaries."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import time_bookmarks as marks


class Bookmarks(unittest.TestCase):
    def setUp(self):
        def marker(start, length, camera=None):
            return NS(name=marks.encode('same', length) if length else 'same', frame=start, camera=camera)

        self.scene = NS(timeline_markers=[marker(-10, 11), marker(2, 1), marker(7, 5), marker(7, 3),
                                          marker(3, 0), marker(5, 2, object()), marker(100, 2)],
                        frame_current=7, frame_subframe=0, use_preview_range=False, frame_start=1, frame_end=8,
                        frame_preview_start=3, frame_preview_end=5, lock_frame_selection_to_range=False,
                        bl_rna=NS(properties={'frame_current': NS(hard_min=-100, hard_max=100)}))
        self.entries = marks.intervals(self.scene)

    def test_encoding(self):
        self.assertEqual(marks.encode('落地', 12), '[AM+12f] 落地')
        self.assertEqual(marks.decode('[AM+12f] 落地'), ('落地', 12))
        self.assertEqual(marks.decode(marks.encode('a' * 55, 1)), ('a' * 55, 1))
        for name, length in ((' ', 1), ('a' * 56, 1), ('落' * 19, 1), ('a', True), ('a', 2097150)):
            with self.assertRaises(ValueError):
                marks.encode(name, length)

    def test_exact_prefix(self):
        for text in ('[12f] Name', '[AM+０f] A', '[AM+０１f] A', '[AM+01f] A', '[AM+0f] A',
                     '[AM+-2f] B', '[AM+12f]  B', '[AM+12f] B ', '[AM+12f] ', '[AM+12f]A',
                     '[AM+2097150f] A', 'A [AM+1f] A', '[am+2f] A', '[AM+12F] A', '[AM+1f] A\nB'):
            self.assertIsNone(marks.decode(text), text)

    def test_filter_boundaries(self):
        self.assertEqual(self.entries, [(-10, 0, 'same'), (2, 2, 'same'), (7, 11, 'same'), (7, 9, 'same')])

    def test_overlap(self):
        self.assertEqual(marks.current(self.entries, 9), self.entries[-1])
        self.assertEqual(marks.current(self.entries, 9.5), self.entries[-2])
        self.assertIsNone(marks.current(self.entries, 11.5))

    def test_wrap(self):
        self.assertEqual(marks.jump(self.scene, self.entries, True), -10)
        self.assertEqual(marks.jump(self.scene, self.entries, False), 2)
        self.scene.frame_current = -10
        self.assertEqual(marks.jump(self.scene, self.entries, False), 7)

    def test_range_lock(self):
        self.scene.lock_frame_selection_to_range = True
        self.assertEqual(marks.jump(self.scene, self.entries, True), 2)
        self.scene.use_preview_range = True
        self.assertIsNone(marks.jump(self.scene, self.entries, True))

    def test_subframe(self):
        self.scene.frame_subframe = .5
        self.assertEqual(marks.jump(self.scene, self.entries, False), 7)

    def test_move_and_bind(self):
        self.scene.timeline_markers[0].frame += 1
        self.assertEqual(marks.intervals(self.scene)[0], (-9, 1, 'same'))
        self.scene.timeline_markers[0].camera = object()
        self.assertEqual(marks.intervals(self.scene), self.entries[1:])


if __name__ == '__main__':
    unittest.main()
