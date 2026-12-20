# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Full catalog boundary and actual tool-state regressions."""
from copy import deepcopy
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'modules'))
import axismeld
from axismeld import hotbox_catalog, hotbox_runtime, translations


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


class ContentRuntimeTest(unittest.TestCase):
    def test_all_companions_survive_complete_bounded_snapshot(self):
        snap = hotbox_runtime.make_snapshot(generation=1)
        self.assertEqual(len(snap['menus']), 21)
        self.assertIn('context.convert_menu', {row['id'] for row in snap['menus']})
        self.assertLessEqual(len(list(walk(snap['menus']))), 4096)
        self.assertLessEqual(len(hotbox_runtime.serialize_snapshot(snap).encode()), 1024 * 1024)
        for change in ('unknown', 'duplicate', 'reorder', 'missing'):
            bad = deepcopy(snap)
            if change == 'unknown':
                bad['menus'][-1]['id'] = 'untrusted.root'
            elif change == 'duplicate':
                bad['menus'].append(deepcopy(bad['menus'][-1]))
            elif change == 'reorder':
                bad['menus'][-1], bad['menus'][-2] = bad['menus'][-2], bad['menus'][-1]
            else:
                bad['menus'].pop(0)
            with self.subTest(change=change), self.assertRaises(ValueError):
                hotbox_runtime.serialize_snapshot(bad)

    def test_disabled_states_have_exact_ids_styles_and_false_values(self):
        snap = hotbox_runtime.make_snapshot(generation=1)
        nodes = {n['id']: n for n in walk(snap['menus'])}
        checkbox = nodes['tools.move_menu.preserve_children']
        radio = nodes['tools.select_menu.selection_constraints.uv_loop']
        self.assertEqual((checkbox['kind'], radio['kind']), ('disabled', 'disabled'))
        self.assertEqual((checkbox['indicator'], checkbox['checked']), ('checkbox', False))
        self.assertEqual((radio['indicator'], radio['checked']), ('radio', False))
        self.assertTrue(nodes['context.create_menu.exit_on_completion']['checked'])
        for identifier, change in ((checkbox['id'], 'checked'), (radio['id'], 'style'),
                                   (checkbox['id'], 'id')):
            bad = deepcopy(snap)
            node = next(n for n in walk(bad['menus']) if n['id'] == identifier)
            if change == 'checked':
                node['checked'] = True
            elif change == 'style':
                node['indicator'] = 'checkbox'
            else:
                node['id'] = 'tools.select.unregistered_state'
            with self.subTest(change=change), self.assertRaises(ValueError):
                hotbox_runtime.serialize_snapshot(bad)

    def test_selection_angle_keeps_its_radio_outside_the_option_cell(self):
        snap = hotbox_runtime.make_snapshot(generation=1)
        rows = {node['id']: node for node in walk(snap['menus'])}
        for tool in ('select', 'move', 'rotate', 'scale'):
            key = 'tools.' + tool + '_menu.selection_constraints.angle'
            item = rows[key]
            self.assertEqual((item['command'], item['indicator'], item['checked']),
                             ('selection.constraint_angle', 'radio', False))
            option, = item['children']
            self.assertEqual(option['command'], 'selection.constraint_angle.options')
            self.assertNotIn('indicator', option)
        for option, style in ((False, 'checkbox'), (True, 'radio')):
            bad = deepcopy(snap)
            target = key + ('.options' if option else '')
            item = next(node for node in walk(bad['menus']) if node['id'] == target)
            item.update(indicator=style, checked=False)
            with self.assertRaises(ValueError):
                hotbox_runtime.serialize_snapshot(bad)

    def test_live_orientation_inheritance_and_marquee_checkbox(self):
        source = {n['id']: n for n in walk(hotbox_catalog.default_catalog())}
        ids = ('tools.move.world', 'tools.move.object', 'tools.select.select.marquee',
               'tools.move.select.marquee')
        context = NS(selected_objects=(), scene=NS(transform_orientation_slots=[NS(type='LOCAL', use=True),
                         NS(type='GLOBAL', use=False)]), mode='OBJECT',
                     workspace=NS(tools=NS(from_space_view3d_mode=lambda mode, create=False:
                                          NS(idname='builtin.select_box'))))
        from axismeld import surface_axis
        adapter = NS(surface_axis=surface_axis, available=lambda *_, cache=None: (True, ''))
        with patch.dict(sys.modules, {'axismeld.adapter': adapter}):
            nodes = hotbox_runtime._apply_runtime_capabilities(context, [deepcopy(source[i]) for i in ids])
        self.assertEqual([(n.get('indicator'), n.get('checked')) for n in nodes],
                         [('checkbox', False), ('checkbox', True),
                          ('checkbox', True), ('checkbox', True)])
        context.scene.transform_orientation_slots[1].use = True
        with patch.dict(sys.modules, {'axismeld.adapter': adapter}):
            nodes = hotbox_runtime._apply_runtime_capabilities(context, [deepcopy(source[i]) for i in ids[:2]])
        self.assertEqual([n['checked'] for n in nodes], [True, False])
        context.workspace.tools.from_space_view3d_mode = lambda mode, create=False: NS(idname='builtin.select_lasso')
        with patch.dict(sys.modules, {'axismeld.adapter': adapter}):
            nodes = hotbox_runtime._apply_runtime_capabilities(context, [deepcopy(source[i]) for i in ids[2:]])
        self.assertEqual([n['checked'] for n in nodes], [False, False])


class ToolSettingsRuntimeTest(unittest.TestCase):
    def setUp(self):
        self.lookup = Mock()
        self.context = NS(area=NS(type='VIEW_3D'), region=NS(type='WINDOW'), mode='OBJECT', selected_objects=(),
                          workspace=NS(tools=NS(from_space_view3d_mode=self.lookup)),
                          window_manager=NS(keyconfigs=NS(active=NS(name=hotbox_runtime.PRESET_NAME))))
        self.view = Mock(return_value={'FINISHED'})
        self.view.poll.return_value = True
        # Capture the actual adapter call without providing a tool switching operator.
        spec = importlib.util.spec_from_file_location(
            'axismeld._tool_settings_test_adapter', Path(axismeld.__file__).with_name('adapter.py'))
        self.adapter = importlib.util.module_from_spec(spec)
        bpy = NS(ops=NS(view3d=NS(axismeld_view=self.view)))
        with patch.dict(sys.modules, {'bpy': bpy, 'bpy.props': NS(EnumProperty=Mock()),
                                      'bpy.types': NS(Operator=object)}):
            spec.loader.exec_module(self.adapter)
        host = patch.object(axismeld, 'adapter', self.adapter, create=True)
        host.start()
        self.addCleanup(host.stop)

    def test_only_the_matching_active_tool_can_open_its_options(self):
        source = {n['id']: n for n in walk(hotbox_catalog.default_catalog())}
        tools = {'move': '移动', 'rotate': '旋转', 'scale': '缩放'}
        rows = [source[f'tools.{tool}_menu.options'] for tool in tools]
        for mode in ('OBJECT', 'EDIT_MESH'):
            self.context.mode = mode
            for active in (*tools, 'select_box', 'transform', None):
                with self.subTest(mode=mode, active=active):
                    self.lookup.return_value = NS(idname='builtin.' + active) if active else None
                    nodes = hotbox_runtime._apply_runtime_capabilities(self.context, deepcopy(rows))
                    self.lookup.assert_called_with(mode, create=False)
                    for tool, row in zip(tools, nodes, strict=True):
                        self.assertEqual(row['enabled'], tool == active)
                        if tool == active:
                            self.assertEqual(row['reason'], '')
                        else:
                            self.assertEqual(row['reason'], f'Activate the {tool.title()} tool first')
                            self.assertEqual(translations.ZH_HANS[row['reason']], f'请先启用{tools[tool]}工具')
        self.view.assert_not_called()

    def test_dispatch_rechecks_the_tool_view_and_poll_without_recording_history(self):
        command = 'view.tool_settings'
        recent = hotbox_runtime.RecentCommands()
        recent.record('view.top')
        with patch.object(hotbox_runtime, 'recent', recent):
            for tool in ('move', 'rotate', 'scale'):
                self.lookup.return_value = NS(idname='builtin.' + tool)
                self.view.reset_mock()
                self.assertEqual(hotbox_runtime.dispatch(self.context, command), {'FINISHED'})
                self.view.assert_called_once_with('EXEC_DEFAULT', action='TOOL_SETTINGS')
            self.view.reset_mock()
            self.lookup.return_value = NS(idname='builtin.select_box')
            self.assertEqual(hotbox_runtime.dispatch(self.context, command), {'CANCELLED'})
            self.assertEqual(translations.ZH_HANS[self.adapter.available(self.context, command)[1]],
                             '请先启用移动、旋转或缩放工具')
            self.lookup.return_value = NS(idname='builtin.move')
            self.context.region.type = 'UI'
            self.assertEqual(hotbox_runtime.dispatch(self.context, command), {'CANCELLED'})
            self.context.region.type = 'WINDOW'
            self.view.poll.return_value = False
            self.assertFalse(self.adapter.available(self.context, command, source_id='tools.move_menu.options')[0])
            self.assertEqual(hotbox_runtime.dispatch(self.context, command), {'CANCELLED'})
            self.view.assert_not_called()
        self.assertEqual(recent.items(), ('view.top',))


if __name__ == '__main__':
    unittest.main()
