# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Installed Blender integration tests; intentionally no source module path injection."""
from pathlib import Path
from collections import Counter
import copy
import json
import sys
import tempfile
import unittest

import bpy
from axismeld import adapter, runtime
from axismeld.commands import MENU_SET_COMMANDS, PRESET_NAME, baseline_bindings, binding_events
from axismeld.keymap import command_operator


def event_signature(event):
    """Compare actual RNA events with declarations, including every modifier."""
    defaults = {'type': None, 'value': 'PRESS', 'ctrl': False, 'shift': False,
                'alt': False, 'oskey': False, 'any': False, 'key_modifier': 'NONE'}
    return tuple(event.get(key, default) if isinstance(event, dict) else getattr(event, key)
                 for key, default in defaults.items())


class InstalledInputTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bpy.utils.keyconfig_init()
        cls.area = next(area for area in bpy.context.screen.areas if area.type == 'VIEW_3D')
        cls.region = next(region for region in cls.area.regions if region.type == 'WINDOW')
        cls.preset = next(Path(directory) / (PRESET_NAME + '.py')
                          for directory in bpy.utils.preset_paths('keyconfig')
                          if (Path(directory) / (PRESET_NAME + '.py')).is_file())

    def setUp(self):
        self.override = bpy.context.temp_override(area=self.area, region=self.region)
        self.override.__enter__()
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.object.select_all(action='DESELECT')
        bpy.ops.mesh.primitive_cube_add()
        self.obj = bpy.context.object

    def tearDown(self):
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.data.objects.remove(self.obj, do_unlink=True)
        self.override.__exit__(None, None, None)

    def test_component_transitions_and_tools(self):
        self.assertTrue(bpy.ops.wm.axismeld_command.poll())
        for command, mode in [('selection.vertex_mode', (True, False, False)),
                              ('selection.edge_mode', (False, True, False)),
                              ('selection.face_mode', (False, False, True))]:
            self.assertEqual(bpy.ops.wm.axismeld_command(command=command), {'FINISHED'})
            self.assertEqual(bpy.context.mode, 'EDIT_MESH')
            self.assertEqual(tuple(bpy.context.tool_settings.mesh_select_mode), mode)
        bpy.ops.wm.axismeld_command(command='selection.toggle_component')
        self.assertEqual(bpy.context.mode, 'OBJECT')
        bpy.ops.wm.axismeld_command(command='selection.toggle_component')
        self.assertEqual(tuple(bpy.context.tool_settings.mesh_select_mode), (False, False, True))
        for mode in ('EDIT', 'OBJECT'):
            bpy.ops.object.mode_set(mode=mode)
            for command, tool in adapter.TOOLS.items():
                for repeat in range(2):
                    self.assertEqual(bpy.ops.wm.axismeld_command(command=command), {'FINISHED'})
                    self.assertEqual(bpy.context.workspace.tools.from_space_view3d_mode(bpy.context.mode).idname, tool)

    def test_real_generator_preserves_unrelated_maps(self):
        data_file = self.preset.parent / 'keymap_data/industry_compatible_data.py'
        industry = bpy.utils.execfile(str(data_file))
        base = industry.generate_keymaps(industry.Params())
        original = copy.deepcopy(base)
        bindings = baseline_bindings()
        from axismeld.keymap import (CONTEXT_HOTBOXES, command_targets, modeling_keymap,
                                    overlaps, generate_keymaps, validate_global_bindings)
        from axismeld.commands import RESERVED_KEYS
        from axismeld.modeling_registry import SPECS as MODELING_SPECS
        from axismeld.object_modeling_hotbox import OBJECT_BOUND_COMMANDS
        validate_global_bindings(base, bindings)
        result = generate_keymaps(base, bindings)
        self.assertEqual(original, base)
        self.assertEqual(len(result), len(base) + 1)
        generated_by_name = {entry[0]: entry for entry in result}
        self.assertEqual(sum(entry[0] == 'AxisMeld Hotbox' for entry in result), 1)
        hotbox = generated_by_name['AxisMeld Hotbox']
        self.assertEqual(hotbox[1], {'space_type': 'VIEW_3D', 'region_type': 'WINDOW'})
        self.assertEqual(hotbox[2]['items'][0][0], 'wm.axismeld_command')
        self.assertEqual(hotbox[2]['items'][0][2]['properties'], [('command', 'hotbox.open')])
        drag_operators = {
            '3D View Tool: Select Box': 'view3d.select_box',
            '3D View Tool: Select Box (fallback)': 'view3d.select_box',
            '3D View Tool: Select Lasso': 'view3d.select_lasso',
            '3D View Tool: Select Lasso (fallback)': 'view3d.select_lasso',
        }
        self.assertTrue(drag_operators.keys() <= generated_by_name.keys())
        for before in base:
            after = generated_by_name[before[0]]
            if before[0] == 'Generic Gizmo Maybe Drag':
                self.assertEqual(after[2]['items'][1:], before[2]['items'])
                self.assertEqual(after[2]['items'][0],
                                 ('transform.axismeld_axis_select', {'type': 'LEFTMOUSE', 'value': 'CLICK'}, None))
            elif before[0] == '3D View Generic':
                self.assertEqual([item[0] for item in after[2]['items'][:2]], ['view3d.axismeld_panel_display'] * 2)
                self.assertEqual(after[2]['items'][2:], before[2]['items'])
            elif not modeling_keymap(before[0], before[1]) and before[0] not in {'Curve', 'Lattice', 'Armature', 'Pose'}:
                self.assertEqual(before, after, before[0])
            else:
                name, args, content = before
                legacy_map = modeling_keymap(name, args)
                scoped = set(MODELING_SPECS) | set(OBJECT_BOUND_COMMANDS) | set(MENU_SET_COMMANDS)
                scoped.update(('view.swap_attribute_channel', 'selection.select_all'))
                owned = [event for command, event in binding_events(bindings)
                         if (command in scoped and name in command_targets(command)) or
                         (legacy_map and command not in scoped and command not in CONTEXT_HOTBOXES)]
                if legacy_map:
                    owned.extend({'type': key} for key in RESERVED_KEYS)
                # Only declared ownership removes a native event. Context sessions retain
                # their exact fallback; mode-scoped shortcuts preserve other contexts.
                native_expected = [item for item in content['items']
                                   if name == 'Pose' or not any(overlaps(item[1], event) for event in owned)]
                if name in drag_operators:
                    # Compare all four real drag events in order. Only the two Maya
                    # modifier modes may differ from Industry Compatible.
                    drag = {'type': 'LEFTMOUSE', 'value': 'CLICK_DRAG'}
                    for index, modifiers, old, new in (
                            (1, {'shift': True}, 'ADD', 'XOR'),
                            (3, {'shift': True, 'ctrl': True}, 'AND', 'ADD')):
                        event = dict(drag, **modifiers)
                        self.assertEqual(native_expected[index], (
                            drag_operators[name], event, {'properties': [('mode', old)]}), name)
                        native_expected[index] = (
                            drag_operators[name], event, {'properties': [('mode', new)]})
                native_actual = [item for item in after[2]['items']
                                 if '.axismeld_' not in item[0]]
                self.assertEqual(native_actual, native_expected, name)
                for item in native_expected:
                    for command, event in binding_events(bindings):
                        if (command not in CONTEXT_HOTBOXES or name not in command_targets(command)
                                or not overlaps(item[1], event)):
                            continue
                        hotbox = ('wm.axismeld_command', dict(event),
                                  {'properties': [('command', command)]})
                        self.assertIn(hotbox, after[2]['items'], (name, command))
                        self.assertLess(after[2]['items'].index(hotbox),
                                        after[2]['items'].index(item), (name, command))

    def test_view_adapter_and_wrong_context(self):
        for command, expected in [('view.wireframe', 'WIREFRAME'), ('view.shaded', 'SOLID')]:
            self.assertEqual(bpy.ops.wm.axismeld_command(command=command), {'FINISHED'})
            self.assertEqual(self.area.spaces.active.shading.type, expected)
        for command in ('view.focus_selected', 'view.frame_all'):
            self.assertEqual(bpy.ops.wm.axismeld_command(command=command), {'FINISHED'})
        for command in ('view.front', 'view.side', 'view.top', 'view.perspective'):
            self.assertEqual(bpy.ops.wm.axismeld_command(command=command), {'FINISHED'})
        self.assertEqual(bpy.ops.wm.axismeld_command(command='hotbox.open'), {'CANCELLED'})
        self.assertFalse(adapter.available(bpy.context, 'uv.cut')[0])
        self.obj.select_set(False)
        self.assertFalse(adapter.available(bpy.context, 'selection.vertex_mode')[0])
        other = next(area for area in bpy.context.screen.areas if area.type == 'PROPERTIES')
        region = next(region for region in other.regions if region.type == 'WINDOW')
        with bpy.context.temp_override(area=other, region=region):
            self.assertFalse(bpy.ops.wm.axismeld_command.poll())

    def test_preset_load_reload_addon_conflict_and_switch_back(self):
        keyconfigs = bpy.context.window_manager.keyconfigs
        old = keyconfigs.active
        addon = keyconfigs.addon or keyconfigs.new('AxisMeldTestAddon')
        keymap = addon.keymaps.new('Mesh', space_type='EMPTY', region_type='WINDOW')
        item = keymap.keymap_items.new('mesh.select_all', 'W', 'PRESS')
        item.properties.action = 'SELECT'
        original = (item.idname, item.type, item.active, item.properties.action)
        try:
            self.assertTrue(bpy.utils.keyconfig_set(str(self.preset)))
            config = keyconfigs.active
            self.assertEqual(config.name, PRESET_NAME)
            first_count = sum(len(km.keymap_items) for km in config.keymaps)
            for repeat in range(2):
                self.assertEqual(bpy.ops.wm.axismeld_reload_profile(), {'FINISHED'})
                self.assertEqual(sum(len(km.keymap_items) for km in config.keymaps), first_count)
            from axismeld.keymap import command_targets
            expected = {}
            for command, event in binding_events(baseline_bindings()):
                expected.setdefault(command, []).append(event_signature(event))
            # These are frozen Maya default aliases, not accidental duplicate entries.
            self.assertCountEqual(expected['edit.redo'], [
                event_signature({'type': 'Z', 'shift': True}),
                event_signature({'type': 'Y', 'ctrl': True}),
            ])
            self.assertEqual(expected['display.frame_selected_all'], [event_signature({'type': 'F', 'shift': True})])
            self.assertEqual(expected['display.frame_children_all'], [
                event_signature({'type': 'F', 'ctrl': True, 'shift': True})])
            for command, events in expected.items():
                actual = {keymap.name: Counter(event_signature(item) for item in keymap.keymap_items
                                              if item.idname == command_operator(command, keymap.name) and
                                              item.properties.command == command)
                          for keymap in config.keymaps}
                actual = {name: events for name, events in actual.items() if events}
                self.assertEqual(actual, {target: Counter(events)
                                          for target in set(command_targets(command))}, command)
            self.assertAlmostEqual(config.preferences.hotbox_tap_seconds, 0.4, places=6)
            prop = config.preferences.bl_rna.properties['hotbox_tap_seconds']
            self.assertAlmostEqual(prop.hard_min, 0.1, places=6)
            self.assertEqual(prop.hard_max, 1.0)
            self.assertEqual(original, (item.idname, item.type, item.active, item.properties.action))
            # Background mode may not provide an addon keyconfig; directly test that case too.
            from axismeld.keymap import addon_conflicts
            self.assertTrue(any('transform.move' in row for row in addon_conflicts(addon, baseline_bindings())))
            keyconfigs.active = old
            self.assertEqual(keyconfigs.active.name, old.name)
        finally:
            keymap.keymap_items.remove(item)
            keyconfigs.active = old

    def test_profile_file_loading_and_baseline_toggle(self):
        old_directory = runtime.profile_directory
        try:
            with tempfile.TemporaryDirectory() as directory:
                runtime.profile_directory = lambda: Path(directory)
                path = Path(directory) / 'user.json'
                content = json.dumps({'schema_version': 1, 'bindings': {'transform.move': {'type': 'T'}}})
                path.write_text(content, encoding='utf-8')
                self.assertTrue(bpy.utils.keyconfig_set(str(self.preset)))
                config = bpy.context.window_manager.keyconfigs.active
                def move_key():
                    return next(item.type for item in config.keymaps['Mesh'].keymap_items
                                if item.idname == 'wm.axismeld_command' and item.properties.command == 'transform.move')
                self.assertEqual(move_key(), 'T')
                config.preferences.use_file_overrides = False
                self.assertEqual(move_key(), 'W')
                config.preferences.use_file_overrides = True
                self.assertEqual(move_key(), 'T')
                self.assertEqual(path.read_text(encoding='utf-8'), content)
        finally:
            runtime.profile_directory = old_directory
            runtime.load()

    def test_export_preserves_semantic_command_properties(self):
        from bl_keymap_utils.io import keyconfig_export_as_data
        keyconfigs = bpy.context.window_manager.keyconfigs
        previous = keyconfigs.active
        try:
            self.assertTrue(bpy.utils.keyconfig_set(str(self.preset)))
            keyconfigs.update()
            runtime.load(session={'schema_version': 1, 'bindings': {
                'view.front': {'type': 'K'},
            }})
            keyconfigs.update()
            with tempfile.TemporaryDirectory() as directory:
                export = Path(directory) / 'AxisMeld_Export_Test.py'
                keyconfig_export_as_data(bpy.context.window_manager, keyconfigs.active, str(export), all_keymaps=True)
                self.assertTrue(bpy.utils.keyconfig_set(str(export)))
                from axismeld.keymap import command_targets
                saved = {(keymap.name, item.idname, item.properties.command) for keymap in keyconfigs.active.keymaps
                         for item in keymap.keymap_items if '.axismeld_' in item.idname and
                         hasattr(item.properties, 'command')}
                self.assertEqual(saved, {(name, command_operator(command, name), command)
                                         for command in set(baseline_bindings()) | {'view.front'}
                                         for name in command_targets(command)})
        finally:
            keyconfigs.active = previous
            exported = keyconfigs.get('AxisMeld_Export_Test')
            if exported:
                keyconfigs.remove(exported)

    def test_panel_display_keeps_the_plain_hotbox_and_non_window_shelf_fallback(self):
        configs = bpy.context.window_manager.keyconfigs
        previous = configs.active
        try:
            configs.active = configs.default
            self.assertFalse(bpy.ops.view3d.axismeld_panel_display.poll())
            self.assertTrue(bpy.utils.keyconfig_set(str(self.preset)))
            configs.update()
            self.assertTrue(bpy.ops.view3d.axismeld_panel_display.poll())
            self.assertEqual(bpy.ops.view3d.axismeld_panel_display(command='hotbox.open'), {'CANCELLED'})
            for region_type in ('HEADER', 'UI', 'TOOLS', 'ASSET_SHELF'):
                region = next(r for r in self.area.regions if r.type == region_type)
                with bpy.context.temp_override(area=self.area, region=region):
                    self.assertFalse(bpy.ops.view3d.axismeld_panel_display.poll(), region_type)
            props = next(a for a in bpy.context.screen.areas if a.type == 'PROPERTIES')
            with bpy.context.temp_override(area=props, region=next(r for r in props.regions if r.type == 'WINDOW')):
                self.assertFalse(bpy.ops.view3d.axismeld_panel_display.poll())

            def matches(config, name, **modifiers):
                expected = event_signature({'type': 'SPACE', **modifiers})
                return [i for i in config.keymaps[name].keymap_items if i.active and event_signature(i) == expected]

            generic = '3D View Generic'
            hotbox = 'AxisMeld Hotbox'
            config = configs.active
            self.assertFalse(matches(config, generic))
            self.assertFalse(matches(config, hotbox, ctrl=True))
            self.assertFalse(matches(config, hotbox, shift=True))
            self.assertEqual([item.properties.command for item in matches(config, hotbox)], ['hotbox.open'])
            zoom, shelf = matches(config, generic, shift=True)
            focus, = matches(config, generic, ctrl=True)
            for item, command in ((zoom, 'view.maximize_panel'), (focus, 'view.focus_panel')):
                self.assertEqual((item.idname, item.properties.command), ('view3d.axismeld_panel_display', command))
                self.assertFalse(item.repeat)
            self.assertEqual(shelf.idname, 'wm.context_toggle')
            self.assertEqual(shelf.properties.data_path, 'space_data.show_region_asset_shelf')
            config = runtime.load(session={'schema_version': 1, 'bindings': {
                'view.maximize_panel': {'type': 'F13'}, 'view.focus_panel': None}})
            configs.update()
            self.assertEqual([(i.type, i.properties.command) for i in config.keymaps[generic].keymap_items
                              if i.idname == 'view3d.axismeld_panel_display'], [('F13', 'view.maximize_panel')])
            self.assertEqual([i.properties.data_path for i in matches(config, generic, shift=True)],
                             ['space_data.show_region_asset_shelf'])
            self.assertFalse(matches(config, generic, ctrl=True))
            self.assertEqual([i.properties.command for i in matches(config, hotbox)], ['hotbox.open'])
        finally:
            runtime.load()
            configs.active = previous

    def test_real_bone_selection_and_shared_weight_paint_fallbacks(self):
        configs = bpy.context.window_manager.keyconfigs
        previous = configs.active
        bpy.ops.object.armature_add(enter_editmode=True)
        rig = bpy.context.object
        try:
            bones = rig.data.edit_bones
            for n, name in enumerate(('Second', 'Locked'), 1):
                bone = bones.new(name)
                bone.head, bone.tail = (n, 0, 0), (n, 0, 1)
            bones['Locked'].hide_select = True
            self.assertTrue(bpy.utils.keyconfig_set(str(self.preset)))
            configs.update()
            for mode, keymap, operation in (('EDIT_ARMATURE', 'Armature', bpy.ops.armature.select_all),
                                            ('POSE', 'Pose', bpy.ops.pose.select_all)):
                if mode == 'POSE':
                    bpy.ops.object.mode_set(mode='POSE')
                self.assertEqual(bpy.context.mode, mode)
                self.assertTrue(bpy.ops.ui.axismeld_swap_attribute_channel.poll())
                self.assertTrue(bpy.ops.pose.axismeld_select_all_bones.poll())
                operation(action='DESELECT')
                item, = [item for item in configs.active.keymaps[keymap].keymap_items
                         if item.idname == 'pose.axismeld_select_all_bones']
                self.assertEqual(item.properties.command, 'selection.select_all')
                self.assertEqual(bpy.ops.pose.axismeld_select_all_bones(command='selection.clear'), {'CANCELLED'})
                for _ in range(2):
                    self.assertEqual(bpy.ops.pose.axismeld_select_all_bones(command=item.properties.command), {'FINISHED'})
                    current = rig.data.edit_bones if mode == 'EDIT_ARMATURE' else rig.pose.bones
                    self.assertEqual({b.name for b in current if b.select}, {'Bone', 'Second'})
                    self.assertEqual(bpy.context.mode, mode)
                configs.active = configs.default
                self.assertFalse(bpy.ops.pose.axismeld_select_all_bones.poll())
                self.assertFalse(bpy.ops.ui.axismeld_swap_attribute_channel.poll())
                configs.active = configs[PRESET_NAME]

            # Blender allows the Pose keymap while weight-painting an armature-bound mesh.
            modifier = self.obj.modifiers.new('Armature', 'ARMATURE')
            modifier.object = rig
            self.obj.select_set(True)
            bpy.context.view_layer.objects.active = self.obj
            bpy.ops.object.mode_set(mode='WEIGHT_PAINT')
            self.assertEqual(bpy.context.mode, 'PAINT_WEIGHT')
            self.assertTrue(bpy.ops.pose.select_all.poll())
            self.assertFalse(bpy.ops.pose.axismeld_select_all_bones.poll())
            self.assertFalse(bpy.ops.ui.axismeld_swap_attribute_channel.poll())
            for shift, action in ((True, 'DESELECT'), (False, 'SELECT')):
                entries = [item for item in configs.active.keymaps['Pose'].keymap_items
                           if event_signature(item) == event_signature({'type': 'A', 'ctrl': True, 'shift': shift})]
                self.assertEqual([item.idname for item in entries], [
                    'pose.axismeld_select_all_bones' if shift else 'ui.axismeld_swap_attribute_channel', 'pose.select_all'])
                self.assertEqual(entries[-1].properties.action, action)
                self.assertEqual(bpy.ops.pose.select_all(action=action), {'FINISHED'})
                self.assertEqual({b.name for b in rig.pose.bones if b.select},
                                 {'Bone', 'Second'} if action == 'SELECT' else set())
        finally:
            configs.active = previous
            bpy.ops.object.mode_set(mode='OBJECT')
            bpy.data.objects.remove(rig, do_unlink=True)

    def test_profile_reload_keeps_the_native_selection_bindings_for_vacated_keys(self):
        configs = bpy.context.window_manager.keyconfigs
        previous = configs.active
        try:
            self.assertTrue(bpy.utils.keyconfig_set(str(self.preset)))
            config = runtime.load(session={'schema_version': 1, 'bindings': {
                'view.swap_attribute_channel': {'type': 'F13'}, 'selection.select_all': None}})
            configs.update()
            for name in ('Object Mode', 'Mesh', 'Armature', 'Pose'):
                items = config.keymaps[name].keymap_items
                self.assertEqual([i.type for i in items if i.idname == 'ui.axismeld_swap_attribute_channel'], ['F13'])
                for shift, action in ((False, 'SELECT'), (True, 'DESELECT')):
                    item, = [i for i in items if event_signature(i) == event_signature(
                        {'type': 'A', 'ctrl': True, 'shift': shift})]
                    self.assertEqual(item.idname, name.split()[0].lower() + '.select_all')
                    self.assertEqual(item.properties.action, action)
        finally:
            runtime.load()
            configs.active = previous

    def test_native_user_keymap_edit_survives_profile_reload(self):
        keyconfigs = bpy.context.window_manager.keyconfigs
        self.assertTrue(bpy.utils.keyconfig_set(str(self.preset)))
        keyconfigs.update()
        def user_move():
            return next(item for item in keyconfigs.user.keymaps['Mesh'].keymap_items
                        if item.idname == 'wm.axismeld_command' and item.properties.command == 'transform.move')
        item = user_move()
        original = item.type
        try:
            item.type = 'U'
            keyconfigs.update()
            runtime.load()
            keyconfigs.update()
            self.assertEqual(user_move().type, 'U')
        finally:
            user_move().type = original
            keyconfigs.update()

    def test_native_hotbox_edit_survives_profile_reload(self):
        from bl_keymap_utils.io import keyconfig_export_as_data
        keyconfigs = bpy.context.window_manager.keyconfigs
        self.assertTrue(bpy.utils.keyconfig_set(str(self.preset)))
        keyconfigs.update()
        config = keyconfigs.active

        def user_hotbox():
            return next(item for item in keyconfigs.user.keymaps['AxisMeld Hotbox'].keymap_items
                        if item.idname == 'wm.axismeld_command' and
                        item.properties.command == 'hotbox.open')

        item = user_hotbox()
        original = item.type
        try:
            item.type = 'F13'
            keyconfigs.update()
            runtime.load()
            keyconfigs.update()
            self.assertEqual(user_hotbox().type, 'F13')
            with tempfile.TemporaryDirectory() as directory:
                export = Path(directory) / 'AxisMeld_Hotbox_Edit_Export.py'
                keyconfig_export_as_data(bpy.context.window_manager, config, str(export), all_keymaps=True)
                self.assertTrue(bpy.utils.keyconfig_set(str(export)))
                saved = next(item for item in keyconfigs.active.keymaps['AxisMeld Hotbox'].keymap_items
                             if item.idname == 'wm.axismeld_command' and
                             item.properties.command == 'hotbox.open')
                self.assertEqual(saved.type, 'F13')
        finally:
            keyconfigs.active = config
            exported = keyconfigs.get('AxisMeld_Hotbox_Edit_Export')
            if exported:
                keyconfigs.remove(exported)
            user_hotbox().type = original
            keyconfigs.update()

    def test_hierarchy_hides_hotbox_after_user_delete_and_profile_reload(self):
        from bl_keymap_utils.keymap_hierarchy import generate

        def hierarchy_names():
            names = set()
            def visit(entries):
                for name, _space_type, _region_type, children in entries:
                    names.add(name)
                    visit(children)
            visit(generate())
            return names

        keyconfigs = bpy.context.window_manager.keyconfigs
        self.assertTrue(bpy.utils.keyconfig_set(str(self.preset)))
        keyconfigs.update()
        active = keyconfigs.active
        user_map = keyconfigs.user.keymaps['AxisMeld Hotbox']
        item = next(item for item in user_map.keymap_items
                    if item.idname == 'wm.axismeld_command' and
                    item.properties.command == 'hotbox.open')
        try:
            user_map.keymap_items.remove(item)
            keyconfigs.update()
            self.assertEqual(len(active.keymaps['AxisMeld Hotbox'].keymap_items), 1)
            self.assertEqual(len(user_map.active().keymap_items), 0)
            self.assertNotIn('AxisMeld Hotbox', hierarchy_names())
            runtime.load()
            keyconfigs.update()
            user_map = keyconfigs.user.keymaps['AxisMeld Hotbox']
            self.assertEqual(len(user_map.active().keymap_items), 0)
            self.assertNotIn('AxisMeld Hotbox', hierarchy_names())
        finally:
            user_map.restore_to_default()
            keyconfigs.update()

    def test_disabled_file_overrides_survive_keyconfig_recreation(self):
        old_directory = runtime.profile_directory
        keyconfigs = bpy.context.window_manager.keyconfigs
        try:
            with tempfile.TemporaryDirectory() as directory:
                runtime.profile_directory = lambda: Path(directory)
                (Path(directory) / 'user.json').write_text(json.dumps({
                    'schema_version': 1, 'bindings': {'transform.move': {'type': 'T'}}}))
                config = runtime.load()
                config.preferences.use_file_overrides = False
                keyconfigs.remove(config)
                recreated = runtime.load()
                self.assertFalse(recreated.preferences.use_file_overrides)
                move = next(item.type for item in recreated.keymaps['Mesh'].keymap_items
                            if item.idname == 'wm.axismeld_command' and item.properties.command == 'transform.move')
                self.assertEqual(move, 'W')
        finally:
            runtime.profile_directory = old_directory
            config = keyconfigs.get(PRESET_NAME)
            if config:
                config.preferences.use_file_overrides = True
            runtime.load()

    def test_final_validation_failure_preserves_working_keyconfig(self):
        keyconfigs = bpy.context.window_manager.keyconfigs
        existing = runtime.load()
        pointer = existing.as_pointer()
        item_count = sum(len(keymap.keymap_items) for keymap in existing.keymaps)
        original_validate = runtime.validate_global_bindings
        try:
            def reject_final_bindings(_base, _bindings):
                raise ValueError('synthetic final collision')
            runtime.validate_global_bindings = reject_final_bindings
            with self.assertRaisesRegex(ValueError, 'synthetic final collision'):
                runtime.load()
            preserved = keyconfigs.get(PRESET_NAME)
            self.assertEqual(preserved.as_pointer(), pointer)
            self.assertEqual(sum(len(keymap.keymap_items) for keymap in preserved.keymaps), item_count)
        finally:
            runtime.validate_global_bindings = original_validate


if __name__ == '__main__':
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(InstalledInputTest)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        raise SystemExit(1)
