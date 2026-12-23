# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Menu projection and launch boundaries. No real browser, credentials, clipboard or network."""
import copy
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import feedback
from axismeld.workspace_menu_catalog import build_workspace_menubar
from axismeld_menubar_ui_test import Layout, load_ui


class HelpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ui, lazy = load_ui()
        cls.enterClassContext(patch.dict(sys.modules, lazy))
        cls.context = SimpleNamespace(preferences=SimpleNamespace(
            view=SimpleNamespace(use_translate_interface=False)))
        cls.root = next(n for n in build_workspace_menubar()['menus'] if n['id'] == 'menubar.help')
        cls.ui._NODES[cls.root['id']] = cls.root

    def test_visible_help(self):
        original = copy.deepcopy(self.root)
        rows = self.ui._menu_nodes(self.context, 'menubar.help')
        self.assertEqual([r['label'] for r in rows], [
            'Find', 'Search', 'Learn', 'Interactive Tutorials', 'Blender Help', 'Scripting Reference',
            'Support', 'Services and Support', 'Feedback', 'Diagnostics'])
        self.assertEqual(self.root, original)
        layout = Layout()
        for r in rows:
            if r['label'] in {'Search', 'Feedback'}:
                self.ui._draw_item(layout, self.context, r)
        self.assertEqual([(r[1], r[-1]) for r in layout.log], [
            ('wm.search_operator', True), ('wm.axismeld_feedback', True)])

    def test_confirmation_is_local(self):
        with patch.object(feedback, 'open_editor') as launch, patch.object(
                self.ui, '_feedback_chinese', return_value=True):
            wm = SimpleNamespace(invoke_props_dialog=lambda op, **kw: {'RUNNING_MODAL'})
            self.assertEqual(self.ui.WM_OT_axismeld_feedback().invoke(SimpleNamespace(window_manager=wm), None),
                             {'RUNNING_MODAL'})
            launch.assert_not_called()

    def test_failure_and_retry(self):
        messages = []
        op = self.ui.WM_OT_axismeld_feedback()
        op.report = lambda level, message: messages.append((level, message))
        with patch.object(feedback, 'open_editor', side_effect=[False, True]) as launch:
            self.assertEqual(op.execute(self.context), {'CANCELLED'})
            self.assertEqual(op.execute(self.context), {'FINISHED'})
            self.assertEqual(launch.call_count, 2)
        self.assertEqual(len(messages), 1)

    def test_template(self):
        for chinese in (True, False):
            url = urlsplit(feedback.issue_url(chinese))
            self.assertEqual((url.scheme, url.netloc, url.path),
                             ('https', 'github.com', '/AngelHob/AxisMeld/issues/new'))
            query = parse_qs(url.query)
            self.assertEqual(list(query), ['body'])
            body, = query['body']
            self.assertIn('截图' if chinese else 'Screenshots', body)
            self.assertEqual(body.count('### '), 4)

    def test_browser(self):
        browser = Path('test browser/msedge.exe')
        with patch.object(feedback, '_windows_browser', return_value=browser), patch.object(
                feedback.subprocess, 'Popen') as launch, patch.object(feedback.webbrowser, 'open_new') as default:
            self.assertTrue(feedback.open_editor(True))
            launch.assert_called_once_with([str(browser), '--app=' + feedback.issue_url(True)],
                                           cwd=browser.parent, close_fds=True)
            default.assert_not_called()
            launch.side_effect = OSError()
            default.return_value = True
            self.assertTrue(feedback.open_editor(False))
            default.assert_called_once_with(feedback.issue_url(False))


if __name__ == '__main__':
    unittest.main()
