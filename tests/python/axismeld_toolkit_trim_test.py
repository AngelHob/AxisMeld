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
        env = load_ui('modeling_toolkit', {'draw', '_selection', '_components'},
                      menubar_runtime=Mock(), _COMPONENTS=[None, None], _MESH=(), _TOOLS=(),
                      _DOMAINS=[('mode.object', 'ICON', 'Object', '')], _CONVERT={},
                      _availability=Mock(return_value={}), _constraints=Mock(), _current_settings=Mock(),
                      _group=lambda *args: commands.append(args[-2][0]),
                      space_axismeld_toolkit_falloff=Mock(), space_axismeld_toolkit_keys=Mock())
        with patch.dict(sys.modules, {'bl_ui': NS(space_axismeld_menubar=Mock())}):
            env['draw'](ui, ctx)
        self.assertEqual(commands, ['Mesh', 'Components', 'Tools'])
        env['space_axismeld_toolkit_falloff'].draw.assert_not_called()
        env['_constraints'].assert_called_once()
        return ui, env

    def test_selection_first_without_split_or_placeholder(self):
        for mode in ('OBJECT', 'EDIT_MESH'):
            for width in (175, 360):
                with self.subTest(mode=mode, width=width):
                    ui, _ = self.sidebar(mode, width)
                    panels = ['AXISMELD_PT_toolkit_selection'] if mode == 'EDIT_MESH' else []
                    self.assertEqual([c[0] for c in ui.method_calls], ['panel'] * len(panels))
                    self.assertEqual([c.args[0] for c in ui.panel.call_args_list], panels)

    def test_trimmed_commands_still_in_top_menus(self):
        scripts = Path(__file__).resolve().parents[2] / 'scripts'
        path = scripts / 'startup/bl_ui/space_axismeld_modeling_toolkit.py'
        tree = ast.parse(path.read_text(encoding='utf8'))
        shown = {row[0] for node in tree.body if isinstance(node, ast.Assign)
                 and node.targets[0].id in {'_MESH', '_COMPONENTS', '_TOOLS'}
                 for row in ast.literal_eval(node.value)}
        removed = {'mesh.boolean_difference', 'mesh.connect_path', 'tool.mesh_offset_loop',
                   'tool.mesh_crease', 'tool.mesh_loopcut'}
        self.assertTrue(removed.isdisjoint(shown))
        self.assertTrue({'mesh.extrude_region', 'mesh.bevel_edges', 'mesh.bridge', 'tool.mesh_knife',
                         'tool.mesh_target_weld', 'tool.mesh_poly_build'} <= shown)
        sys.path.insert(0, str(scripts / 'modules'))
        try:
            from axismeld.menubar_catalog import build_menubar, _walk
            self.assertTrue(removed <= {n.get('command') for n in _walk(build_menubar()['menus'])})
        finally:
            sys.path.pop(0)

    def test_button_order_fold_state_and_options(self):
        scripts = Path(__file__).resolve().parents[2] / 'scripts'
        path = scripts / 'startup/bl_ui/space_axismeld_modeling_toolkit.py'
        tree = ast.parse(path.read_text(encoding='utf8'))
        groups = {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                  and n.targets[0].id in {'_MESH', '_COMPONENTS', '_TOOLS'}}
        sys.path.insert(0, str(scripts / 'modules'))
        try:
            from axismeld import modeling_registry, maya_options
        finally:
            sys.path.pop(0)
        from functools import cache
        ui = load_ui('modeling_toolkit', {'_group', '_components', '_component_option', '_toolkit_option'},
                     modeling_adapter=modeling_registry, OPTION_COMMANDS=maya_options.OPTION_COMMANDS,
                     cache=cache, ToolSelectPanelHelper=Mock(), space_axismeld_toolkit_modeling=Mock(),
                     _SETTINGS={}, _shelf_keys=lambda: {}, **groups)
        ctx = NS(mode='EDIT_MESH', tool_settings=NS(mesh_select_mode=(False, False, True)))
        for title, labels in (('Mesh', ['Combine', 'Separate', 'Smooth', 'Boolean']),
                              ('Components', ['Extrude', 'Bevel', 'Smart Extrude', 'Smart Bevel', 'Add Divisions', 'Bridge']),
                              ('Tools', ['Multi-Cut', 'Target Weld', 'Connect', 'Quad Draw'])):
            commands = groups['_' + title.upper()]
            self.assertEqual([row[1] for row in commands], labels)
            for key, _, _, icon in commands:
                self.assertIn(key, modeling_registry.SPECS)
                self.assertTrue(icon)
                if icon.startswith("ops."):
                    self.assertTrue((scripts.parent / "release/datafiles/icons" / (icon + ".dat")).is_file(), icon)
            for opened in (True, False):
                layout, header, body = Mock(), Mock(), Mock()
                layout.panel.return_value = header, body if opened else None
                ui['_group'](layout, ctx, {}, 'source', (title, ''), commands)
                layout.panel.assert_called_once_with('AXISMELD_PT_toolkit_' + title.lower(), default_closed=False)
                self.assertEqual(header.operator.call_count, int(title == 'Components'))
                if not opened:
                    body.grid_flow.assert_not_called()
                    continue
                grid = body.grid_flow.return_value
                self.assertEqual(body.grid_flow.call_args.kwargs['columns'], 2)
                self.assertTrue(body.grid_flow.call_args.kwargs['even_columns'])
                self.assertTrue(body.grid_flow.call_args.kwargs['row_major'])
                self.assertEqual([c.kwargs['text'] for c in grid.row.return_value.operator.call_args_list], labels)
                grid.row.return_value.row.assert_not_called()
        for vertex in (True, False):
            ctx.tool_settings.mesh_select_mode = (vertex, False, not vertex)
            self.assertEqual([ui['_component_option'](key) for key, *_ in ui['_components'](ctx)],
                             ['mesh.extrude_region.options', 'mesh.bevel_vertices.options' if vertex else
                              'mesh.bevel_edges.options', None, None, 'mesh.subdivide.options', 'mesh.bridge.options'])

    def test_native_header_axes_before_auto_merge(self):
        path = Path(__file__).resolve().parents[2] / 'scripts/startup/bl_ui/space_view3d.py'
        tree = ast.parse(path.read_text(encoding='utf8'))
        panel = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'VIEW3D_HT_tool_header')
        tree.body = [n for n in panel.body if isinstance(n, ast.FunctionDef)
                     and n.name in {'draw', 'draw_mode_settings'}]
        env = {}
        exec(compile(tree, str(path), 'exec'), env)
        obj, settings = object(), object()
        view = NS(compact=lambda ctx: True, draw_menus=Mock())
        with patch.dict(sys.modules, {'bl_ui': NS(space_axismeld_view=view)}):
            for mode in ('OBJECT', 'EDIT_MESH'):
                layout = Mock()
                header = NS(layout=layout)
                header.draw_mode_settings = lambda ctx, **kw: env['draw_mode_settings'](header, ctx, **kw)
                env['draw'](header, NS(mode=mode, object=obj, tool_settings=settings))
                if mode == 'OBJECT':
                    layout.row.assert_not_called()
                    continue
                row = layout.row.return_value
                row.label.assert_called_once_with(icon='MOD_MIRROR')
                sub = row.row.return_value
                self.assertEqual(sub.scale_x, .6)
                self.assertEqual([(c.args, c.kwargs) for c in sub.prop.call_args_list],
                                 [((obj, 'use_mesh_mirror_' + axis.lower()), dict(text=axis, toggle=True))
                                  for axis in 'XYZ'])
                layout.prop.assert_called_once_with(settings, 'use_mesh_automerge', text='')
                layout.popover_group.assert_not_called()

    def test_toolkit_pages_follow_the_view(self):
        ui = load_ui('dock', {'_toolkit_visible'}, is_maya=lambda c: c.maya,
                     NORMAL_PAGE='Normal Toolkit', NURBS_PAGE='NURBS Proto', nurbs_available=lambda: True)
        pages = ('Modeling Toolkit', 'Normal Toolkit', 'NURBS Proto')
        cad = NS(active=lambda c: c.cad)
        with patch.dict(sys.modules, {'bl_ui': NS(space_axismeld_cad=cad)}):
            for mode, active, maya, expected in (
                    ('OBJECT', False, True, pages[:2]), ('EDIT_MESH', False, True, pages[:2]),
                    ('EDIT_CURVE', False, True, pages[:1]), ('EDIT_MESH', True, True, pages[2:]),
                    ('OBJECT', True, False, ()), ('EDIT_MESH', False, False, ())):
                ctx = NS(mode=mode, cad=active, maya=maya)
                self.assertEqual(tuple(p for p in pages if ui['_toolkit_visible'](ctx, p)), expected)

    def test_cad_scope_preserves_original_panel_poll_and_restores_it(self):
        from contextlib import ExitStack
        path = Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/cad_runtime.py'
        tree = ast.parse(path.read_text(encoding='utf8'))
        tree.body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == '_panel_scope']
        env = dict(_maya=lambda c: c.maya)
        exec(compile(tree, str(path), 'exec'), env)

        class Upstream:
            bl_category = 'NURBS Proto'

            @classmethod
            def poll(cls, context):
                return context.valid

        class Panel(Upstream):
            pass

        cad = NS(active=lambda c: c.cad)
        with patch.dict(sys.modules, {'bl_ui': NS(space_axismeld_cad=cad)}), ExitStack() as stack:
            env['_panel_scope'](Panel, stack)
            for maya in (True, False):
                for enabled in (True, False):
                    for valid in (True, False):
                        ctx = NS(maya=maya, cad=enabled, valid=valid)
                        self.assertEqual(Panel.poll(ctx), maya and enabled and valid)
                        self.assertEqual(Upstream.poll(ctx), valid)
        self.assertNotIn('poll', vars(Panel))

    def test_normal_groups_fold_independently(self):
        scripts = Path(__file__).resolve().parents[2] / 'scripts'
        path = scripts / 'startup/bl_ui/space_axismeld_dock.py'
        tree = ast.parse(path.read_text(encoding='utf8'))
        panel = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'VIEW3D_PT_axismeld_normals')
        tree.body = [n for n in panel.body if isinstance(n, ast.FunctionDef) and n.name == 'draw']
        env = dict(__package__='bl_ui')
        exec(compile(tree, str(path), 'exec'), env)
        source = scripts / 'modules/axismeld/normal_menu.py'
        groups = next(ast.literal_eval(n.value) for n in ast.parse(source.read_text(encoding='utf8')).body
                      if isinstance(n, ast.Assign) and n.targets[0].id == 'GROUPS')
        keys = ('selection', 'vertex_face', 'edge', 'face', 'hard_edge', 'transfer', 'fixed', 'display')
        self.assertEqual(tuple(row[0] for row in groups), keys)
        toolkit = NS(GROUPS=groups, draw=Mock())
        env['normal_toolkit'] = toolkit
        modules = {'bl_ui.space_axismeld_layout': NS(_t=lambda ctx, en, zh: en)}
        with patch.dict(sys.modules, modules):
            for closed in keys:
                layout = Mock()
                layout.panel.side_effect = [(Mock(), None if k == closed else Mock()) for k in keys]
                toolkit.draw.reset_mock()
                env['draw'](NS(layout=layout), NS())
                self.assertEqual([c.args[0] for c in layout.panel.call_args_list],
                                 ['AXISMELD_PT_normals_' + k for k in keys])
                self.assertEqual([c.args[2] for c in toolkit.draw.call_args_list], [k for k in keys if k != closed])
                self.assertTrue(all(c.args[0].operator_context == 'INVOKE_REGION_WIN'
                                    for c in toolkit.draw.call_args_list))

    def test_no_keyboard_footer(self):
        for mode in ('OBJECT', 'EDIT_MESH'):
            _, env = self.sidebar(mode, 280)
            env['space_axismeld_toolkit_keys'].draw.assert_not_called()

    def test_mirror_icon_keeps_world_mesh_and_topology_options(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
        try:
            from axismeld import symmetry
        finally:
            sys.path.pop(0)
        editable = dict(is_editable=True, library=None, override_library=None)
        mesh = NS(name='Plane', is_editmode=True, is_property_readonly=lambda prop: False,
                  users=1, use_mirror_x=False, use_mirror_y=True, use_mirror_z=False,
                  use_mirror_topology=False, **editable)
        ob = NS(type='MESH', data=mesh, **editable)
        ctx = NS(mode='EDIT_MESH', area=NS(type='VIEW_3D'), region=NS(type='WINDOW'),
                 objects_in_mode_unique_data=[ob], objects_in_mode=[ob], edit_object=ob,
                 space_data=NS(axismeld_world_mirror_axis='Y'))
        popup = Mock(return_value={'INTERFACE'})
        with patch.dict(sys.modules, {'bpy': NS(ops=NS(wm=NS(call_panel=popup)))}):
            self.assertEqual(symmetry.run(ctx, symmetry.OPTIONS), {'FINISHED'})
        popup.assert_called_once_with('EXEC_DEFAULT', name='VIEW3D_PT_axismeld_mesh_mirror', keep_open=True)
        layout = Mock()
        symmetry.draw_options(ctx, layout)
        row = layout.row.return_value
        self.assertEqual(row.prop_enum.call_args.args[2], 'LOCAL')
        self.assertEqual([call.args[2] for call in row.row.return_value.prop_enum.call_args_list], list('XYZ'))
        self.assertEqual([call.args[1] for call in row.prop.call_args_list],
                         ['use_mirror_x', 'use_mirror_y', 'use_mirror_z'])
        self.assertEqual(row.row.return_value.prop.call_args.args[1], 'use_mirror_topology')
        self.assertNotIn('Turn off soft selection', str(layout.mock_calls))

    def test_symmetry_header_native_spacing_and_commands(self):
        axes = {'axis.' + k: k for k in 'XYZ'}
        provider = NS(_world=lambda ctx: 'Y', _FIELDS={}, _AXIS_KEYS=axes,
                      _LABELS={'object': ('Object', ''), 'topology': ('Topology', '')},
                      WORLD='world', OPTIONS='options')
        env = load_ui('toolkit_falloff', {'_mirror_controls'}, symmetry=provider)
        for width in (165, 360):
            layout = Mock()
            ctx = NS(region=NS(width=width), preferences=NS(system=NS(ui_scale=1)))
            button = Mock()
            env['_mirror_controls'](layout, ctx, button, {'active': True})
            layout.panel.assert_not_called()
            row = layout.row.return_value
            self.assertEqual(row.alignment, 'LEFT')
            self.assertEqual(row.row.return_value.ui_units_x, 3.3)
            self.assertEqual(button.call_args_list[0].args, (row, 'options', '', False, 'MOD_MIRROR'))
            self.assertEqual([call.args[1] for call in button.call_args_list], ['options', *axes])
            self.assertEqual([call.args[2:] for call in button.call_args_list[1:]],
                             [('X', False), ('Y', True), ('Z', False)])

    def test_legacy_snap_group_leaves_no_handle_or_leading_separator(self):
        for hidden in ('', 'snap_native', 'INCREMENT view_grid', 'snap_native INCREMENT view_grid'):
            with self.subTest(hidden=hidden):
                ui = Mock()
                row = ui.row.return_value.row.return_value
                snap = Mock()
                snap.current.return_value = 'GRID'
                keys = dict(snap_native=3, INCREMENT=3, view_grid=3, pivot=4, quick=6)
                env = load_ui('layout', {'_status', '_status_hidden', '_status_group', '_closed'},
                              _top_menu_set=lambda ctx: 'BLENDER', _source=Mock(), _STATUS_KEYS=keys,
                              _STATUS_LABELS={'pivot': ('Pivot', '轴心点')}, _STATUS_SNAP_GROUP=3,
                              _STATUS_GROUPS=[('Group', '组')] * 7, quick=Mock(), status_snap=snap)
                workspace = {'axismeld_status_hidden': hidden, 'axismeld_status_collapsed': 1 << 4}
                ctx = NS(mode='OBJECT', workspace=workspace, tool_settings=NS())
                env['_status'](ui, ctx)
                snap.current.assert_not_called()
                handles = row.row.return_value
                self.assertEqual([c.args[1] for c in handles.context_string_set.call_args_list
                                  if c.args[0] == 'axismeld_status_group'], ['4', '6'])
                self.assertEqual([c.kwargs['icon'] for c in handles.operator.call_args_list],
                                 ['TRIA_RIGHT', 'TRIA_DOWN'])
                row.separator.assert_called_once_with(type='LINE')
                row.prop.assert_not_called()
                env['quick'].draw.assert_called_once_with(row, ctx)
                self.assertEqual(workspace['axismeld_status_hidden'], hidden)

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
                              _STATUS_SNAP_GROUP=3)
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
