# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the actual sidebar and status draw functions without a Blender window."""
import ast
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch


def load_ui(module, functions, **env):
    path = Path(__file__).resolve().parents[2] / 'scripts/startup/bl_ui' / f'space_axismeld_{module}.py'
    tree = ast.parse(path.read_text(encoding='utf8'))
    tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in functions]
    env.update(__package__='bl_ui', _t=lambda context, en, zh: en)
    exec(compile(tree, str(path), 'exec'), env)
    return env


class TrimTest(unittest.TestCase):
    def sidebar(self, mode, width):
        ctx = NS(mode=mode, region=NS(width=width), preferences=NS(system=NS(ui_scale=1)),
                 tool_settings=NS(mesh_select_mode=(True, False, False)),
                 workspace=NS(tools=NS(from_space_view3d_mode=lambda *a, **k: None)))
        ui = Mock()
        ui.panel.return_value = (Mock(), None)
        commands = []
        env = load_ui('modeling_toolkit', {'draw', '_selection'},
                      menubar_runtime=Mock(), _COMPONENTS=[None, None], _MESH=(), _TOOLS=(),
                      _DOMAINS=[('mode.object', 'ICON', 'Object', '')], _CONVERT={},
                      _availability=Mock(return_value={}), _constraints=Mock(), _current_settings=Mock(),
                      _group=lambda *args: commands.append(args[-2][0]),
                      space_axismeld_toolkit_falloff=Mock(), space_axismeld_toolkit_keys=Mock())
        with patch.dict(sys.modules, {'bl_ui': NS(space_axismeld_menubar=Mock())}):
            env['draw'](ui, ctx)
        self.assertEqual(commands, ['Mesh', 'Components', 'Tools'])
        env['space_axismeld_toolkit_falloff'].draw.assert_called_once()
        return ui, env

    def test_selection_first_without_split_or_placeholder(self):
        for mode in ('OBJECT', 'EDIT_MESH'):
            for width in (175, 360):
                with self.subTest(mode=mode, width=width):
                    ui, _ = self.sidebar(mode, width)
                    panels = ['AXISMELD_PT_toolkit_selection'] if mode == 'EDIT_MESH' else []
                    panels.append('AXISMELD_PT_toolkit_more')
                    self.assertEqual([c[0] for c in ui.method_calls], ['panel'] * len(panels))
                    self.assertEqual([c.args[0] for c in ui.panel.call_args_list], panels)

    def test_no_keyboard_footer(self):
        for mode in ('OBJECT', 'EDIT_MESH'):
            _, env = self.sidebar(mode, 280)
            env['space_axismeld_toolkit_keys'].draw.assert_not_called()

    def test_symmetry_header_native_spacing_and_commands(self):
        axes = {'axis.' + k: k for k in 'XYZ'}
        provider = NS(_world=lambda ctx: 'Y', _FIELDS={}, _AXIS_KEYS=axes,
                      _LABELS={'object': ('Object', ''), 'topology': ('Topology', '')},
                      WORLD='world', OPTIONS='options')
        env = load_ui('toolkit_falloff', {'_mirror_controls'}, symmetry=provider, _PAIR=('object', 'topology'))
        for width in (165, 360):
            header, body, layout = Mock(), Mock(), Mock()
            layout.panel.return_value = (header, body)
            ctx = NS(region=NS(width=width), preferences=NS(system=NS(ui_scale=1)))
            button = Mock()
            env['_mirror_controls'](layout, ctx, button, {'active': True})
            row = header.row.return_value
            row.label.assert_called_once_with(icon='MOD_MIRROR')
            self.assertEqual(row.row.return_value.scale_x, .6)
            self.assertEqual([call.args[1] for call in button.call_args_list],
                             [*axes, 'object', 'topology', 'world', 'options'])
            self.assertEqual([call.args[2:] for call in button.call_args_list[:3]],
                             [('X', False), ('Y', True), ('Z', False)])

    def test_selection_lock_alone_owns_default_selection_group(self):
        for mode, locked, visible in [('EDIT_MESH', False, False), ('EDIT_MESH', True, True),
                                      ('OBJECT', False, False), ('OBJECT', True, True), ('EDIT_CURVE', True, False)]:
            with self.subTest(mode=mode, locked=locked):
                masks = NS(SUPPORTED={'OBJECT', 'EDIT_MESH', 'EDIT_CURVE'}, draw=Mock())
                hidden = set() if locked else {'selection_lock'}
                group = Mock(side_effect=lambda row, ctx, index, shown: index in shown)
                env = load_ui('layout', {'_status'}, _top_menu_set=lambda ctx: 'BLENDER',
                              _status_hidden=lambda workspace: hidden.copy(), _source=Mock(), masks=masks,
                              _status_group=group, _STATUS_KEYS={'selection_lock': 2},
                              _STATUS_LABELS={}, _button=Mock(), quick=Mock(),
                              status_snap=NS(current=lambda *a: None, NATIVE='native', BUTTONS=()))
                ctx = NS(mode=mode, workspace={}, tool_settings=NS())
                for key in ('vertex', 'edge', 'face'):
                    hidden.add(key)
                env['_status'](Mock(), ctx)
                self.assertEqual(2 in group.call_args.args[3], visible)
                if visible:
                    self.assertNotIn('selection_lock', masks.draw.call_args.args[3])
                else:
                    masks.draw.assert_not_called()

    def test_status_mask_and_bulk_reset_are_retired(self):
        base = Path(__file__).resolve().parents[2] / 'scripts'
        ui = base / 'startup/bl_ui'
        masks = (ui / 'space_axismeld_masks.py').read_text(encoding='utf8')
        layout = (ui / 'space_axismeld_layout.py').read_text(encoding='utf8')
        self.assertNotIn('pick_mask', layout[layout.index('_STATUS_BUTTONS ='):layout.index('def _status_hidden')])
        self.assertNotIn('AXISMELD_MT_pick_mask', masks[masks.index('def draw(layout, context, source, hidden):'):
                                                        masks.index('from axismeld import trim_domain')])
        self.assertNotIn('reset_pick_mask', masks)
        self.assertNotIn('reset_defaults', (base / 'modules/axismeld/object_picking.py').read_text(encoding='utf8'))
        self.assertIn('axismeld_transform_selection_lock', masks)
        for key in ('root', 'asset', 'image_empties', 'spring_empties', 'selection_handles'):
            self.assertIn('axismeld_pick_' + key, masks)

    def test_legacy_status_data_is_filtered_without_mutating_saved_workspace(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
        try:
            from axismeld.workspace_exchange import _project_legacy
        finally:
            sys.path.pop(0)
        hidden = load_ui('layout', {'_status_hidden'})['_status_hidden']
        prior = {'axismeld_status_hidden': 'pick_mask selection_lock INCREMENT future_key'}
        layout = {'settings': prior}
        _project_legacy(layout)
        self.assertEqual(layout['settings']['axismeld_status_hidden'], 'selection_lock INCREMENT future_key')
        self.assertEqual(hidden(prior), {'selection_lock', 'INCREMENT', 'future_key'})
        self.assertEqual(prior['axismeld_status_hidden'], 'pick_mask selection_lock INCREMENT future_key')

    def test_picking_menu_only_in_maya_object_popover(self):
        ui = Path(__file__).resolve().parents[2] / 'scripts/startup/bl_ui/space_view3d.py'
        panel = next(n for n in ast.parse(ui.read_text(encoding='utf8')).body
                     if isinstance(n, ast.ClassDef) and n.name == 'VIEW3D_PT_object_type_visibility')
        draw = next(n for n in panel.body if isinstance(n, ast.FunctionDef) and n.name == 'draw')
        env = {'__package__': 'bl_ui'}
        exec(compile(ast.Module([draw], type_ignores=[]), str(ui), 'exec'), env)
        for maya, mode in ((True, 'OBJECT'), (False, 'OBJECT'), (True, 'EDIT_MESH')):
            host, ctx = Mock(), NS(space_data=Mock(), mode=mode)
            with patch.dict(sys.modules, {'bl_ui.space_axismeld_layout': NS(is_maya_panel=lambda _: maya)}):
                env['draw'](host, ctx)
            host.draw_ex.assert_called_once_with(ctx, ctx.space_data, True)
            self.assertEqual(host.layout.menu.called, maya and mode == 'OBJECT')


if __name__ == '__main__':
    unittest.main()
