# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Space selection-set launchers use fixed IDs and native menu dispatch."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import hotbox_runtime as runtime, hotbox_sets as sets, menubar_runtime
from axismeld.commands import PRESET_NAME


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


class Tests(unittest.TestCase):
    def setUp(self):
        view = NS(type='VIEW_3D')
        self.context = NS(area=view, space_data=view, region=NS(type='WINDOW'), mode='OBJECT',
                          scene=NS(is_editable=True, library=None, override_library=None),
                          window_manager=NS(keyconfigs=NS(active=NS(name=PRESET_NAME))))
        self.ops = Mock()
        for op in (self.ops.object.axismeld_quick_set, self.ops.mesh.axismeld_component_set):
            op.return_value = {'RUNNING_MODAL'}
        self.ops.object.axismeld_set_editor.return_value = {'FINISHED'}
        self.ops.wm.call_menu.return_value = {'INTERFACE'}
        self.ops.pose.selection_set_add_and_assign.return_value = {'FINISHED'}
        bar = NS(_engine_title=lambda context: 'Renderer',
                 _MENU_NAMES={'maya.common.select.quick_select_sets': 'AXISMELD_MT_native'})
        modules = {'axismeld.adapter': NS(), 'bpy': NS(ops=self.ops),
                   'bl_ui': NS(space_axismeld_menubar=bar), 'bl_ui.space_axismeld_menubar': bar}
        for change in (patch.dict(sys.modules, modules),
                       patch.object(menubar_runtime, 'source_token', return_value='source-handle'),
                       patch.object(runtime, 'recent', runtime.RecentCommands())):
            change.start()
            self.addCleanup(change.stop)

    def test_only_runtime_copy_and_center_mapping(self):
        original = runtime.default_catalog()
        self.context.preferences = NS(view=NS(use_translate_interface=True, language='zh_HANS'))
        for mode in ('OBJECT', 'EDIT_MESH', 'POSE', 'EDIT_CURVE'):
            self.context.mode = mode
            menus = runtime.default_catalog()
            sets.insert(self.context, menus)
            rows = {n['id']: n for n in walk(menus)}
            self.assertEqual(rows['m3.object.create_collection']['command'], 'object.create_collection')
            commands = [n['command'] for n in rows.values() if n['command'] in sets.COMMANDS]
            if mode == 'EDIT_CURVE':
                self.assertEqual(menus, original)
                continue
            self.assertCountEqual(commands, sets.COMMANDS)
            anchor = 'maya.common.select.quick_select_sets'
            self.assertEqual(rows[anchor]['kind'], 'menu')
            self.assertEqual(rows[anchor]['children'][0]['label'], '选择集成员…')
            runtime.hotbox_zones.attach(None, menus, runtime.DEFAULT_SETTINGS)
            value = runtime.make_snapshot(generation=1, menus=menus)
            value['settings']['center_buttons']['LEFTMOUSE'] = anchor
            self.assertNotIn('source-handle', runtime.serialize_snapshot(value))
        self.assertEqual(runtime.default_catalog(), original)

    @patch('axismeld.translations.iface', lambda message: message)
    def test_complete_snapshot_and_forged_commands(self):
        import axismeld
        self.context.scene.transform_orientation_slots = [NS(use=False, type='GLOBAL') for _ in range(4)]
        self.context.workspace = NS(tools=NS(from_space_view3d_mode=lambda *args, **kwargs: None))
        self.context.preferences = NS(view=NS(show_developer_ui=False))
        self.context.active_object = NS(name='Cube', type='MESH')
        self.context.selected_objects = (self.context.active_object,)
        from axismeld import surface_axis
        adapter = NS(surface_axis=surface_axis, available=lambda *args, **kwargs: (False, 'Unavailable mode'))
        adapter.modeling_adapter = NS(available=adapter.available, command_state=lambda *args: None)
        # Keep catalog construction and resolution live, stub only host-dependent providers.
        polygon = NS(allowed=lambda *a, cache: False, unavailable_reason=lambda *a, cache: 'Unavailable mode',
                     state=lambda *a, cache: None)
        attach = runtime.hotbox_zones.attach
        state = runtime.viewport_actions.command_state

        def viewport_state(ctx, key):
            view = runtime.viewport_actions
            if key in {view.PREVIEW_MATERIAL, view.SCENE_WORLD, view.SEQUENCE_TIME}:
                return state(ctx, key)
            return None

        with (patch.object(runtime.hotbox_zones, 'attach', lambda ctx, menus, cfg: attach(None, menus, cfg)),
              patch.object(axismeld, 'adapter', adapter, create=True),
              patch.object(axismeld, 'polygon_display', polygon, create=True),
              patch.object(axismeld, 'pick_angle', NS(available=adapter.available), create=True),
              # A viewport without a live Blender tool registry has no mode-specific entries.
              patch.object(runtime.toolbox_tools, '_mode_source', return_value=None),
              patch.object(runtime.hotbox_uv, 'available', adapter.available),
              patch.object(runtime.hotbox_generate, 'available', adapter.available),
              patch.object(runtime.pane_renderer, 'available', adapter.available),
              patch.object(runtime.edit_by_type, 'available', adapter.available),
              patch.object(runtime.edit_keys, 'available', adapter.available),
              patch.object(axismeld, 'svg_creation', NS(label=lambda ctx: 'Import SVG…'), create=True),
              patch.dict(sys.modules, {'bl_ui.space_axismeld_layout': NS(_t=lambda ctx, en, zh: en)}),
              patch.object(runtime, 'target_provider', return_value=adapter),
              patch.object(runtime, 'snapshot_targets', return_value=()),
              patch.multiple(runtime.tool_actions, available=adapter.available, state=lambda *a: None),
              patch.multiple(runtime.custom_axis, available=adapter.available, state=lambda *a: None),
              patch.object(runtime.menubar_visibility, '_query', return_value=(False, 'Source window is unavailable', False)),
              patch.object(runtime.window_preferences, 'available', adapter.available),
              patch.object(runtime.menubar_actions, 'available', adapter.available),
              patch.multiple(runtime.viewport_actions, available=adapter.available, command_state=viewport_state),
              patch.object(runtime.viewport_hud, 'command_state', return_value=None)):
            snapshot = json.loads(runtime.snapshot(self.context))
        launchers = [n for n in walk(snapshot['menus']) if n['command'] in sets.COMMANDS]
        self.assertCountEqual([n['command'] for n in launchers if n['enabled']], sets.COMMANDS)
        launchers[0]['command'] += '.user'
        with self.assertRaisesRegex(ValueError, 'unknown command ID'):
            runtime.validate_snapshot(snapshot)

    def test_dispatch_uses_registered_menus(self):
        for mode in ('OBJECT', 'EDIT_MESH'):
            self.context.mode = mode
            create = self.ops.object.axismeld_quick_set if mode == 'OBJECT' else self.ops.mesh.axismeld_component_set
            self.assertEqual(runtime.dispatch(self.context, sets.CREATE), {'RUNNING_MODAL'})
            create.assert_called_once_with('INVOKE_DEFAULT', action='CREATE', source='source-handle')
            self.assertEqual(runtime.dispatch(self.context, sets.SELECT), {'INTERFACE'})
            self.ops.wm.call_menu.assert_called_with('INVOKE_DEFAULT', name='AXISMELD_MT_native')
            self.assertEqual(runtime.dispatch(self.context, sets.EDITOR), {'FINISHED'})
            self.ops.object.axismeld_set_editor.assert_called_with('INVOKE_DEFAULT', source='source-handle')
        self.context.mode = 'POSE'
        owner = dict(is_editable=True, library=None, override_library=None)
        self.context.object = NS(type='ARMATURE', mode='POSE', data=NS(users=1, **owner),
                                 selection_sets=[], **owner)
        self.context.selected_pose_bones_from_active_object = ()
        self.assertEqual(runtime.dispatch(self.context, sets.CREATE), {'FINISHED'})
        self.ops.pose.selection_set_add_and_assign.assert_called_once_with('INVOKE_DEFAULT', True)
        self.assertEqual(runtime.dispatch(self.context, sets.SELECT), {'INTERFACE'})
        self.ops.wm.call_menu.assert_called_with('INVOKE_DEFAULT', name='POSE_MT_selection_sets_select')
        self.assertEqual(runtime.dispatch(self.context, sets.EDITOR), {'FINISHED'})
        self.ops.object.axismeld_set_editor.assert_called_with('INVOKE_DEFAULT', source='source-handle')
        self.context.objects_in_mode = (object(), object())
        self.ops.pose.axismeld_pose_set.return_value = {'FINISHED'}
        with patch.object(sets.pose_sets, 'signature', return_value='active-rig'):
            self.assertEqual(runtime.dispatch(self.context, sets.CREATE), {'FINISHED'})
        self.ops.pose.axismeld_pose_set.assert_called_once_with(
            'EXEC_DEFAULT', True, action='CREATE', source='source-handle', owners='active-rig')
        self.assertEqual(runtime.dispatch(self.context, sets.SELECT), {'INTERFACE'})
        self.ops.wm.call_menu.assert_called_with('INVOKE_DEFAULT', name='AXISMELD_MT_native')
        self.ops.pose.selection_set_add_and_assign.assert_called_once()
        self.assertFalse(runtime.recent.items())

    def test_recheck_context_and_exact_commands(self):
        native = ROOT / 'source/blender/editors/space_view3d/view3d_axismeld_hotbox_model.cc'
        for command in sets.COMMANDS:
            self.assertEqual(native.read_text('utf8').count('"' + command + '"'), 1)
            self.assertEqual(runtime.command_policy(command), (True, False))
            self.assertEqual(runtime.dispatch(self.context, command + '.custom'), {'CANCELLED'})
            for obj, field, value in ((self.context, 'mode', 'SCULPT'), (self.context.region, 'type', 'HEADER'),
                                      (self.context.window_manager.keyconfigs.active, 'name', 'Blender')):
                with patch.object(obj, field, value):
                    self.assertEqual(runtime.dispatch(self.context, command), {'CANCELLED'})
            runtime.recent.record(command)
        self.context.scene.library = 'library'
        self.assertEqual(runtime.dispatch(self.context, sets.CREATE), {'CANCELLED'})
        self.assertFalse(runtime.recent.items())
        self.assertFalse(self.ops.mock_calls)


if __name__ == '__main__':
    unittest.main()
