# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline checks for Maya viewport controls and workspace button settings."""

import ast
import json
from pathlib import Path
import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import panel_icon_bar as bar, workspace_exchange
from axismeld.workflows.workspaces import preset


def visible(workspace):
    mask = bar.state(workspace)[1]
    return {name for name in bar.BUTTONS if mask & bar.bit(name)}


class ViewportButtonsTest(unittest.TestCase):
    def test_old_hidden_bits_do_not_enable_camera_buttons(self):
        default = {'grid', 'overlays', 'gizmos', 'shading', 'wire', 'cavity', 'dof',
                   'isolate', 'xray', 'exposure', 'gamma', 'transform'}
        self.assertEqual(visible({}), default)
        self.assertFalse(bar.has_camera_group(bar.state({})[1]))
        for old in range(4):
            # The first two bits used to mean hidden. Keep custom grid and fog choices.
            settings = {bar.CUSTOM: old | (1 << 8), bar.EXTRA: 1 << 5, bar.COLLAPSED: 1 << 2}
            before = settings.copy()
            self.assertEqual(visible(settings), default - {'grid'} | {'fog'})
            self.assertEqual(bar.state(settings)[0], (1 << 2) | (1 << 3))
            self.assertEqual(settings, before)
            self.assertTrue(bar.change(settings, 'SLOT', 1, 'grid'))
            self.assertEqual(visible(settings), default | {'fog'})

    def test_restore_camera_controls_and_workspace_exchange(self):
        for name in ('camera', 'projection', 'select_camera'):
            settings = {}
            self.assertTrue(bar.change(settings, 'SLOT', 0, name))
            self.assertTrue(bar.has_camera_group(bar.state(settings)[1]))
            self.assertEqual(visible(settings), visible({}) | {name})
            self.assertTrue(bar.change(settings, 'FOLD', 0))
            self.assertTrue(bar.state(settings)[0] & 1)
            layout = preset('GENERAL', 1920, 900)
            layout['settings'] = bar.capture(settings)
            workspace_exchange._validate(layout, packed=json.dumps, menus={'MODELING'},
                                         shelves={'Poly Modeling'}, status_keys=set(), bar_mask=0)
            restored = {}
            bar.restore(restored, json.loads(json.dumps(layout['settings'])))
            self.assertEqual(bar.state(restored), bar.state(settings))
            self.assertTrue(bar.change(restored, 'RESET_GROUP', 0))
            self.assertEqual(restored, {})
        self.assertTrue(bar.change(settings, 'ALL', 0))
        self.assertEqual(visible(settings), set(bar.BUTTONS))
        self.assertTrue(bar.change(settings, 'RESET', 0))
        self.assertEqual(settings, {})

    def test_mode_menus_hide_uv_only_on_request(self):
        from types import SimpleNamespace

        path = ROOT / 'scripts/startup/bl_ui/space_view3d.py'
        cls = next(node for node in ast.parse(path.read_text(encoding='utf8')).body
                   if isinstance(node, ast.ClassDef) and node.name == 'VIEW3D_MT_editor_menus')
        method = next(node for node in cls.body if getattr(node, 'name', '') == 'draw_mode_menus')
        method.decorator_list = []
        scope = {'i18n_contexts': SimpleNamespace(operator_default='')}
        exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), 'exec'), scope)
        context = SimpleNamespace(mode='EDIT_MESH', edit_object=SimpleNamespace(type='MESH'),
                                  active_object=None, tool_settings=None)
        items = []
        layout = SimpleNamespace(menu=lambda kind, **kwargs: items.append(kind),
                                 template_node_operator_asset_root_items=lambda: None)
        scope['draw_mode_menus'](layout, context)
        expected = items.copy()
        self.assertIn('VIEW3D_MT_uv_map', expected)
        items.clear()
        scope['draw_mode_menus'](layout, context, show_uv=False)
        self.assertEqual(items, [name for name in expected if name != 'VIEW3D_MT_uv_map'])

    def test_folded_groups_draw_directly(self):
        path = ROOT / 'scripts/startup/bl_ui/space_axismeld_panel_bar.py'
        cls = next(node for node in ast.parse(path.read_text(encoding='utf8')).body
                   if isinstance(node, ast.ClassDef) and node.name == 'PanelBar')
        method = next(node for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == 'group')
        scope = {'config': bar}
        exec(compile(ast.Module([method], type_ignores=[]), str(path), 'exec'), scope)
        ui = Mock()
        toolbar = SimpleNamespace(mask=bar.state({})[1], fold=127, has_buttons=False)
        for index, (_, _, names) in enumerate(bar.GROUPS):
            self.assertEqual(scope['group'](toolbar, ui, index), visible({}).intersection(names))
        ui.row.assert_not_called()
        self.assertNotIn('GRIP_V', ast.unparse(method))

    def test_native_selection_modes(self):
        path = ROOT / 'scripts/startup/bl_ui/space_axismeld_view.py'
        method = next(node for node in ast.parse(path.read_text(encoding='utf8')).body
                      if isinstance(node, ast.FunctionDef) and node.name == '_selection_modes')
        scope = {}
        exec(compile(ast.Module([method], type_ignores=[]), str(path), 'exec'), scope)
        for name in ('select_box', 'select_lasso', 'select_circle', 'move', 'other'):
            layout, ctx = Mock(), Mock()
            ctx.mode = 'EDIT_MESH'
            tool = ctx.workspace.tools.from_space_view3d_mode.return_value
            tool.idname = 'builtin.' + name
            scope['_selection_modes'](layout, ctx)
            if name.startswith('select_'):
                tool.operator_properties.assert_called_once_with('view3d.' + name)
                layout.row.return_value.prop.assert_called_once_with(
                    tool.operator_properties.return_value, 'mode', text='', expand=True, icon_only=True)
            else:
                layout.row.assert_not_called()

    def test_header_and_color_controls(self):
        path = ROOT / 'scripts/startup/bl_ui/space_axismeld_view.py'
        functions = {node.name: node for node in ast.parse(path.read_text(encoding='utf8')).body
                     if isinstance(node, ast.FunctionDef)}
        self.assertEqual(ast.unparse(functions['draw_menus'].body[0]), 'layout.template_header()')
        menus = functions['draw_menus']
        self.assertEqual(ast.unparse(menus.body[1]), '_draw_mode_switch(layout, context)')
        self.assertIn("VIEW3D_MT_editor_menus.draw_mode_menus(row, context, show_uv=", ast.unparse(menus))
        self.assertIn('VIEW3D_HT_header.draw_mode_switch(', ast.unparse(functions['_draw_mode_switch']))
        header = functions['draw_buttons']
        self.assertEqual(ast.unparse(header.body[1].body[1]), '_draw_mode_switch(layout, context)')
        self.assertNotIn('object.mode_set', ast.unparse(header))
        self.assertIn("if context.mode != 'EDIT_MESH':\n        row.template_header_3D_mode()", ast.unparse(header))
        self.assertLess(ast.unparse(header).index('_selection_modes(layout, context)'),
                        ast.unparse(header).index('bar = panel_bar.PanelBar(context)'))
        self.assertEqual(ast.unparse(header).count('_draw_mode_switch('), 1)
        self.assertIsInstance(header.body[1], ast.If)
        self.assertEqual(ast.unparse(header.body[1].test), 'not context.space_data.show_region_tool_header')
        calls = [ast.unparse(n) for n in sorted(
            (n for n in ast.walk(header) if isinstance(n, ast.Call)), key=lambda n: n.lineno)]
        self.assertEqual(calls[0], 'layout.template_header()')
        self.assertEqual(calls.count('layout.template_header()'), 1)
        self.assertLess(calls.index('row.template_header_3D_mode()'),
                        calls.index('VIEW3D_HT_header.draw_xform_template(layout, context)'))
        spacers = [i for i, call in enumerate(calls) if call == 'layout.separator_spacer()']
        self.assertEqual(len(spacers), 2)
        self.assertGreater(calls.index('bar.group(colors, 6)'), spacers[1])
        self.assertNotIn("bar.button(row, 'wire')", calls)
        self.assertEqual(calls[spacers[0]+1:spacers[1]],
                         ['VIEW3D_HT_header.draw_xform_template(layout, context)'])
        self.assertEqual(calls[-1],
                         'VIEW3D_HT_header.draw_viewport_controls(layout, context, slots=controls, panel_bar=bar)')
        self.assertNotIn('layout.ui_units_x', ast.unparse(header))
        self.assertNotIn('layout.scale_x', ast.unparse(header))
        preview = functions['_preview_colors']
        widths = {ast.unparse(n.targets[0]): ast.literal_eval(n.value) for n in ast.walk(preview)
                  if isinstance(n, ast.Assign) and ast.unparse(n.targets[0]).endswith('.ui_units_x')}
        self.assertEqual(widths, {'number.ui_units_x': 2.35, 'transform.ui_units_x': 5.6})
        fields, = ([item[0] for item in ast.literal_eval(n.iter)] for n in preview.body if isinstance(n, ast.For))
        self.assertEqual(fields, ['exposure', 'gamma'])


if __name__ == '__main__':
    unittest.main()
