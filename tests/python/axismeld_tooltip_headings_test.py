# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the actual localized button factories without a graphics context."""
import ast
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
UI = ROOT / 'scripts/startup/bl_ui'


def translate(ctx, en, zh):
    return zh if ctx.chinese else en


def ui_functions(file, names):
    path = UI / file
    tree = ast.parse(path.read_text('utf8'))
    methods = [node for node in tree.body if isinstance(node, ast.ClassDef)
               and node.name == 'VIEW3D_OT_axismeld_status_snap']
    tree.body = [node for node in tree.body if getattr(node, 'name', '') in names]
    if methods:
        method = next(f for f in methods[0].body if getattr(f, 'name', '') == 'description')
        method.decorator_list.clear()
        tree.body.append(method)
    scope = dict(__package__='bl_ui', _t=translate, is_maya_panel=lambda ctx: True)
    exec(compile(tree, str(path), 'exec'), scope)
    return NS(**scope)


class Layout:
    def __init__(self):
        self.context = {}

    def row(self, **kwargs):
        return self

    def context_string_set(self, key, value):
        self.context[key] = value

    def operator(self, operator, **kwargs):
        self.op = NS(operator=operator, **kwargs)
        return self.op


class TooltipTest(unittest.TestCase):
    def test_isolation_uses_contextual_title_and_original_native_options(self):
        view = ui_functions('space_axismeld_view.py', {'isolate'})
        for language, title, body in [
                (False, 'Isolate Select', 'Toggle isolation of the selection in this viewport.'),
                (True, '独立显示', '在当前视口中切换选区的独立显示。')]:
            for icon in (True, False):
                for active in (True, False):
                    with self.subTest(language=language, icon=icon, active=active):
                        layout = Layout()
                        ctx = NS(chinese=language, mode='EDIT_MESH', space_data=NS(
                            local_view=object() if active else None, axismeld_isolate_counts=lambda: (2, 6)))
                        view.isolate(layout, ctx, icon_only=icon)
                        self.assertEqual(layout.context['axismeld_help'], title + ' (Ctrl+1)')
                        self.assertEqual(layout.context['axismeld_isolate_tip'], body)
                        self.assertEqual(layout.op.operator, 'view3d.localview')
                        self.assertIs(layout.op.frame_selected, False)
                        self.assertIs(layout.op.allow_empty, True)
                        self.assertEqual(layout.op.depress, icon and active)
                        self.assertTrue(layout.op.text.startswith(title) if not icon else not layout.op.text)
                        if active and not icon:
                            self.assertIn('2/6', layout.op.text)

    def test_snap_button_title_matches_first_line_once(self):
        snap = ui_functions('space_axismeld_status_snap.py', {'_caption', '_button'})
        tree = ast.parse((UI / 'space_axismeld_status_snap.py').read_text('utf8'))
        targets = next(n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == '_TARGETS')
        snap._caption.__globals__['_TARGETS'] = ast.literal_eval(targets.value)
        with patch.dict(sys.modules, {'bl_ui.space_axismeld_layout': NS(_t=translate)}):
            for zh in (False, True):
                for key, letter in [('GRID', 'X'), ('CURVE', 'C'), ('VERTEX', 'V')]:
                    ctx, layout = NS(chinese=zh), Layout()
                    snap._button(layout, ctx, key, None, 'source')
                    title = layout.context['axismeld_help']
                    self.assertTrue(title.endswith(' · ' + letter))
                    self.assertEqual(layout.op.target, key)
                    lines = snap.description(None, ctx, layout.op).splitlines()
                    self.assertEqual(lines[0], title)
                    self.assertEqual(lines.count(title), 1)
                    self.assertTrue(lines[1])
                    self.assertNotIn('Viewport Snapping', lines)


if __name__ == '__main__':
    unittest.main()
