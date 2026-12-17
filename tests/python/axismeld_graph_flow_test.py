# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check transform search rollback without importing Blender."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import graph_flow as flow


def curve(path='location', axis=0):
    return SimpleNamespace(data_path=path, array_index=axis)


class GraphFlow(unittest.TestCase):
    def setUp(self):
        self.sheet = SimpleNamespace(filter_fcurve_name='My filter', use_filter_invert=True,
                                     use_multi_word_filter=True, show_only_selected=True)
        self.saved = flow.search(self.sheet)
        self.frame = Mock(return_value=True)

    def run_filter(self, curves):
        return flow.apply(self.sheet, 'location', 'X', '位置', lambda: curves, self.frame)

    def test_component_and_localized_label(self):
        self.assertTrue(self.run_filter([curve(), curve('pose.bones["a.b"].location')]))
        self.frame.assert_called_once_with()
        self.assertEqual(flow.search(self.sheet), ('X 位置', False, False))
        self.assertTrue(self.sheet.show_only_selected)

    def test_quaternion_order(self):
        for index, axis in enumerate('WXYZ'):
            fc = curve('rotation_quaternion', index)
            self.assertTrue(flow.matches(fc, 'rotation_quaternion', axis))
            self.assertTrue(flow.matches(fc, 'rotation_quaternion', ''))

    def test_no_match_or_ambiguous(self):
        for items in ([], [curve(), curve('delta_location')], [curve(axis=1)],
                      [curve('pose.bones["X Location"].scale')], [curve('["X Location"]')]):
            self.assertFalse(self.run_filter(items))
            self.assertEqual(flow.search(self.sheet), self.saved)
        self.frame.assert_not_called()

    def test_invalid_target(self):
        for prop, axis in (('scale', 'XY'), ('location', 'W'), ('other', '')):
            self.assertFalse(flow.apply(self.sheet, prop, axis, 'Other', list, self.frame))
        self.assertEqual(flow.search(self.sheet), self.saved)

    def test_frame_cancelled(self):
        self.frame.return_value = False
        self.assertFalse(self.run_filter([curve()]))
        self.assertEqual(flow.search(self.sheet), self.saved)

    def test_frame_exception(self):
        self.frame.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            self.run_filter([curve()])
        self.assertEqual(flow.search(self.sheet), self.saved)

    def test_switch_restore_empty(self):
        self.run_filter([curve()])
        flow.apply(self.sheet, 'scale', '', 'Scale', lambda: [curve('scale', 1)], self.frame)
        self.assertEqual(flow.search(self.sheet), ('Scale', False, False))
        flow.restore(self.sheet, self.saved, list, self.frame)
        self.assertEqual(flow.search(self.sheet), self.saved)
        self.assertEqual(self.frame.call_count, 2)


if __name__ == '__main__':
    unittest.main()
