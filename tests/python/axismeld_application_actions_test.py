# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline checks for the fixed application menu projection."""

from contextlib import nullcontext
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import (
    application_actions as app, hotbox_generate, menubar_runtime as runtime,
    modeling_registry, viewport_actions as view, workspace_menu_catalog,
)


def walk(node):
    yield node
    for child in node.get('children', ()):
        yield from walk(child)
    if node.get('options'):
        yield from walk(node['options'])


class ApplicationActions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = tuple(app.contributions())
        cls.keys = {key for *_, entries in cls.groups for kind, key, label in entries}
        cls.catalog = workspace_menu_catalog.build_workspace_menubar()

    def test_all_and_only_reviewed_commands_have_a_unique_entry(self):
        self.assertEqual(self.groups, tuple(app.contributions()))
        self.assertEqual(sum(len(g[-1]) for g in self.groups), len(self.keys))
        self.assertEqual(self.keys, app.COMMANDS.union(view.COMMANDS))
        self.assertFalse(self.keys.intersection(modeling_registry.SPECS))
        roots = {'application.drawing'}.union(*self.catalog['sets'].values())
        for owner, en, zh, entries in self.groups:
            self.assertIn(owner, roots)
            self.assertTrue(en and zh and entries)
            for kind, key, label in entries:
                self.assertEqual(kind, 'command')
                self.assertNotIn(label, ('', 'Options', key))
                self.assertIs(runtime._backend(kind, key), view if key in view.COMMANDS else app)
        self.assertFalse(self.keys.intersection(
            node.get('command') for root in self.catalog['menus'] if root['id'] in roots
            for node in walk(root) if node['kind'] == 'command'))

    def test_generate_matches_real_binding_and_separate_options(self):
        root = next(r for r in self.catalog['menus'] if r['id'] == 'modeling.generate')
        source = {node['id']: node for node in walk(root)}
        registered = {key for owner, _, _, entries in self.groups if owner == 'application.drawing'
                      for _, key, _ in entries}
        self.assertEqual(registered, hotbox_generate.COMMANDS)
        for row, key in hotbox_generate.ROWS.items():
            # The archive changed only the unsupported item type. Check original
            # identifier, operation, indicator and children against the binding.
            self.assertEqual(hotbox_generate.binding(dict(source[row], kind='item'))[0], key)
            self.assertIs(app._provider(key), hotbox_generate)
            if key.endswith('.options'):
                self.assertIn(key.removesuffix('.options'), registered)

    def test_filters_and_tool_state_use_the_correct_provider(self):
        self.assertEqual({k for k in self.keys if k.startswith('playblast.')}, set(view.playblast_display.ROWS))
        for key in app.tool_actions.COMMANDS:
            self.assertIs(app._provider(key), app.tool_actions)
        for key in app.custom_axis.COMMANDS:
            self.assertIs(app._provider(key), app.custom_axis)
        ctx = SimpleNamespace(mode='OBJECT', space_data=SimpleNamespace(axismeld_pick_image_empties=True))
        self.assertEqual(app.command_state(ctx, 'selection.mask_image_planes'), ('checkbox', True))
        self.assertFalse(app.available(ctx, 'mode.object')[0])
        with patch.object(app.tool_actions, 'state', return_value=('radio', False)) as state:
            self.assertEqual(app.command_state(ctx, 'selection.soft'), ('radio', False))
            state.assert_called_once_with(ctx, 'selection.soft')

    def test_object_actions_and_pies_preserve_their_existing_handlers(self):
        expected = {
            'modeling.mesh': ('object.modeling_fill_holes', 'object.modeling_extrude',
                              'object.modeling_remesh_options'),
            'modeling.mesh_display': ('object.modeling_edge_display', 'object.modeling_harden_edges',
                                      'object.modeling_soften_edges', 'object.modeling_edge_angle',
                                      'object.modeling_edge_angle_options'),
            'modeling.mesh_tools': ('tool.object_mesh_loopcut', 'tool.object_mesh_offset_loop'),
            'common.modify': ('view.orientations_pie', 'view.pivot_pie'),
        }
        from axismeld import interaction_keys, object_modeling_hotbox
        from unittest.mock import Mock
        backend = Mock()
        context = object()
        with patch('axismeld.adapter', backend, create=True):
            for owner, keys in expected.items():
                self.assertIn((owner, keys), [(root, tuple(k for _, k, _ in items))
                                              for root, _, _, items in self.groups])
                for key in keys:
                    self.assertIn(key, object_modeling_hotbox.OBJECT_BOUND_COMMANDS | interaction_keys.VIEW_TIME)
                    app.available(context, key)
                    backend.available.assert_called_with(context, key)
                    app.run(context, key)
                    backend.run.assert_called_with(context, key)

    def test_aliases_and_held_sessions_do_not_get_duplicate_buttons(self):
        from axismeld import interaction_keys, mask_menu, object_modeling_hotbox, viewport_time
        aliases = set(object_modeling_hotbox.OBJECT_BOUND_COMMANDS) - {
            'object.modeling_fill_holes', 'object.modeling_extrude', 'object.modeling_remesh_options',
            'object.modeling_edge_display', 'object.modeling_harden_edges', 'object.modeling_soften_edges',
            'object.modeling_edge_angle', 'object.modeling_edge_angle_options',
            'tool.object_mesh_loopcut', 'tool.object_mesh_offset_loop',
        }
        aliases.update(viewport_time.ACTIONS)
        aliases.update({'file.create_reference', interaction_keys.TOGGLE_PIVOT})
        self.assertFalse(self.keys.intersection(aliases))
        self.assertIn(mask_menu.PIVOT, self.keys)
        for key in (*mask_menu.TOOLS, *interaction_keys.PERSONAL, *interaction_keys.ARRANGEMENTS):
            self.assertIsNone(app._provider(key))

    def test_no_trigger_target_or_native_release_submission(self):
        for key in (*view.PANE_ACTIONS, *view.NAVIGATION_ROWS, *view.IMAGE_ROWS, view.CAMERA_ATTRIBUTES,
                    view.COPY_PANEL, view.DETACH_PANEL, *view.PANEL_EDITORS, 'hotbox.open', 'context.select_target',
                    'transform.edit_pivot', 'time.virtual_slider', 'create.repeat_under_mouse', 'generate.unlisted'):
            self.assertNotIn(key, self.keys)
            self.assertIsNone(app._provider(key))
            self.assertEqual(app.run(None, key), {'CANCELLED'})

    def test_poll_exceptions_have_diagnostics_but_disabled_commands_do_not(self):
        ctx = SimpleNamespace(mode='OBJECT')
        key = 'selection.soft'
        with self.assertNoLogs(app.__name__), patch.object(app.tool_actions, 'available', return_value=(False, 'No')):
            self.assertEqual(app.available(ctx, key), (False, 'No'))
        for method, query in (('available', app.available), ('state', app.command_state)):
            with patch.object(app.tool_actions, method, side_effect=RuntimeError('unexpected')):
                with self.assertLogs(app.__name__) as logged:
                    value = query(ctx, key)
                self.assertIn(key, logged.output[0])
                self.assertFalse(value[0] if value else value)

    def test_source_and_poll_rechecked_before_single_dispatch(self):
        context = object()
        provider = app.tool_actions
        args = (context, 'command', 'selection.soft', 'token')
        with patch.dict(sys.modules, {'bpy': SimpleNamespace(context=context)}), \
                patch.object(runtime, '_from_token', return_value=object()) as source, \
                patch.object(runtime, '_override', return_value=nullcontext()), \
                patch.object(provider, 'available', return_value=(True, '')) as poll, \
                patch.object(provider, 'run', return_value={'FINISHED'}) as submit:
            self.assertEqual(runtime.available(*args), (True, ''))
            poll.return_value = False, 'Selection changed'
            self.assertEqual(runtime.run(*args), {'CANCELLED'})
            poll.return_value = True, ''
            source.return_value = None
            self.assertEqual(runtime.run(*args), {'CANCELLED'})
            self.assertEqual(runtime.run(*args[:-1]), {'CANCELLED'})
            submit.assert_not_called()
            source.return_value = object()
            self.assertEqual(runtime.run(*args), {'FINISHED'})
            source.assert_called_with(context, 'token', True)
            submit.assert_called_once_with(context, 'selection.soft')


if __name__ == '__main__':
    unittest.main()
