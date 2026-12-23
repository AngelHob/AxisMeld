# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A shelf draw shares a captured source, never an eligibility result."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_shelf_separator_test import Layout, load_shelf


class ShelfDrawTest(unittest.TestCase):
    def setUp(self):
        self.shelf = load_shelf(None)
        self.ctx = SimpleNamespace()
        self.items = ['#soft', '|', '#hard', '#angle']
        self.shelf._COMMANDS = {key: dict(kind='command', command=key[1:]) for key in self.items if key != '|'}
        self.shelf.active = lambda ctx: 'Test'
        self.shelf.pages = lambda: {'Test': self.items}
        self.shelf._label = lambda key, ctx: key
        self.shelf._drag_token = lambda tab: tab
        self.runtime = self.shelf.menubar_runtime = Mock()
        self.runtime.available.side_effect = lambda ctx, kind, cmd, token: (bool(token) and cmd != 'hard', '')

    def draw(self):
        layout = Layout()
        self.shelf.draw_items(layout, self.ctx, None)
        return [(row[3].token, row[4]) for row in layout.log if row[0] == 'operator']

    def test_recapture_on_next_draw_and_check_each_button(self):
        for view in ('window-a', 'window-b'):
            self.runtime.source_token.return_value = view
            self.assertEqual(self.draw(), [(view, True), (view, False), (view, True)])
        self.assertEqual(self.runtime.source_token.call_count, 2)
        self.assertEqual(self.runtime.available.call_count, 6)

    def test_missing_source_retries_and_separator_does_not_resolve(self):
        self.items[:] = ['|']
        self.assertEqual(self.draw(), [])
        self.runtime.source_token.assert_not_called()
        self.items[:] = ['#soft', '#angle']
        self.runtime.source_token.side_effect = ('', 'window')
        self.assertEqual(self.draw(), [('', False), ('window', True)])


if __name__ == '__main__':
    unittest.main()
