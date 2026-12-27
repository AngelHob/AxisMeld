# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""python -I -B tests/python/axismeld_019_session.py"""

from pathlib import Path
import runpy
from types import SimpleNamespace
import unittest

Settings = runpy.run_path(str(Path(__file__).resolve().parents[2] /
                               'scripts/modules/axismeld/edit_session.py'))['Settings']


def popup(**explicit):
    return SimpleNamespace(properties=SimpleNamespace(is_property_set=explicit.__contains__), **explicit)


class CommandSettings(unittest.TestCase):
    def test_explicit_arguments_and_read_only_snapshot(self):
        session = Settings()
        session.remember(distance=.125, weight=False)
        stale = session.values
        stale['distance'] = 777
        dialog = popup(weight=True)
        session.begin(dialog)
        self.assertEqual(dialog.distance, .125)
        self.assertIs(dialog.weight, True)
        self.assertIs(session.values['weight'], False)

    def test_distinct_domains_and_windows(self):
        vertices, edges = Settings(), Settings()
        first, second = popup(), popup()
        self.assertFalse(vertices.current(first))
        vertices.begin(first)
        edges.begin(second)
        vertices.remember(method='PATH')
        self.assertFalse(vertices.current(first))
        self.assertTrue(edges.current(second))
        vertices.begin(first)
        self.assertEqual(first.method, 'PATH')
        vertices.reset()
        self.assertFalse(vertices.current(first))
        self.assertIsNone(vertices.values)

    def test_invalid_save_preserves_revision(self):
        options = Settings()
        options.remember(cuts=5)
        before = popup()
        options.begin(before)
        for candidate in (None, object(), [], (1,), {}, float('inf'), float('nan'), float('-inf')):
            with self.assertRaises(ValueError):
                options.remember(cuts=1, bad=candidate)
        with self.assertRaises(ValueError):
            options.remember()
        self.assertEqual(options.values, {'cuts': 5})
        self.assertTrue(options.current(before))


if __name__ == '__main__':
    unittest.main()
