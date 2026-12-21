# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import copy
import json
import math
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'modules'))

from axismeld.commands import COMMANDS
from axismeld_expected_hotbox import CATALOG_WINDOWS, FILE, FILE_OPTIONS, UV, WINDOWS
from axismeld import hotbox_catalog
from axismeld import hotbox_runtime
from axismeld.hotbox_catalog import default_catalog
from axismeld.hotbox_profiles import (HOTBOX_PROFILE_FILENAMES, load_hotbox_profiles,
                                      resolve_hotbox, save_hotbox_user)
from axismeld.profiles import resolve_profiles


def nodes(catalog):
    pending = list(catalog)
    while pending:
        node = pending.pop(0)
        yield node
        pending[0:0] = node['children']


def node_by_id(catalog, identifier):
    return next(node for node in nodes(catalog) if node['id'] == identifier)


def menu_node(identifier, children=()):
    return {'id': identifier, 'kind': 'menu', 'label': identifier, 'command': '',
            'enabled': True, 'reason': '', 'children': list(children)}


class HotboxCatalogTest(unittest.TestCase):
    def test_only_reviewed_file_leaves_are_bound_with_one_shortcut_and_no_replay(self):
        catalog = default_catalog()
        file_menu = node_by_id(catalog, 'common.file')
        bound = {n['id']: n['command'] for n in nodes((file_menu,)) if n['command']}
        self.assertEqual(bound, FILE)
        windows = node_by_id(catalog, 'common.windows')
        self.assertEqual({n['id']: n['command'] for n in nodes((windows,)) if n['command']}, CATALOG_WINDOWS)
        from axismeld import menubar_actions
        animation = node_by_id(catalog, 'maya.common.windows.animation_editors')
        animation['children'] = menubar_actions.clip_rows(animation['children'], hotbox=True)
        self.assertEqual({n['id']: n['command'] for n in nodes((windows,)) if n['command']}, WINDOWS)
        for identifier, command in bound.items():
            if command == 'file.create_reference':
                key = COMMANDS[command]
                self.assertEqual((key.key, key.ctrl, key.alt, key.shift), ('R', True, False, False))
            elif command in COMMANDS:
                self.assertIsNone(COMMANDS[command].key)
            self.assertIn(command, hotbox_runtime.SUPPORTED_COMMANDS)
            self.assertEqual(hotbox_catalog.command_policy(command), (True, False))
            for option in node_by_id(catalog, identifier)['children']:
                self.assertEqual(option['id'], identifier + '.options')
                expected = FILE_OPTIONS.get(option['id'], '')
                self.assertEqual((option['command'], option['enabled']), (expected, bool(expected)))
        self.assertNotIn('wm.open_mainfile', hotbox_runtime.SUPPORTED_COMMANDS)
        self.assertNotIn('file.new', hotbox_runtime.SUPPORTED_COMMANDS)

    def test_selection_actions_have_verified_keys_and_explicit_contracts(self):
        expected = ('selection.select_all', 'selection.grow', 'selection.shrink')
        expected_differences = {
            'selection.select_all':
                'Blender selects eligible objects, mesh components, curve, surface or lattice points, '
                'edit bones or pose bones. '
                'Maya DAG/UFE rules are not reproduced.',
            'selection.grow':
                'Uses Blender native topology traversal; Maya GrowPolygonSelectionRegion equivalence is not claimed.',
            'selection.shrink':
                'Uses Blender native topology traversal; Maya ShrinkPolygonSelectionRegion equivalence is not claimed.',
        }
        for identifier in expected:
            with self.subTest(identifier=identifier):
                self.assertEqual(COMMANDS[identifier].key,
                                 {'selection.select_all': 'A', 'selection.grow': 'PERIOD',
                                  'selection.shrink': 'COMMA'}[identifier])
                self.assertEqual(COMMANDS[identifier].status, 'adapted')
                self.assertEqual(COMMANDS[identifier].difference,
                                 expected_differences[identifier])
                self.assertEqual(hotbox_catalog.command_policy(identifier), (True, True))

    def test_new_view_commands_are_declared_without_default_keybindings(self):
        self.assertTrue(all(COMMANDS[key].key is None
                            for key in ('view.left', 'view.back', 'view.bottom')))

    def test_defaults_and_atomic_layer(self):
        common = next(row for row in default_catalog() if row['id'] == 'common')
        self.assertEqual([node['label'] for node in common['children']], [
            'File', 'Edit', 'Create', 'Select', 'Modify', 'Display', 'Windows'])
        good = {'schema_version': 1, 'settings': {'transparency': 50}}
        bad = {'schema_version': 1, 'settings': {'style': 'center', 'transparency': 101}}
        value, errors = resolve_hotbox([('studio', good), ('user', bad)])
        self.assertEqual(value['settings']['transparency'], 50)
        self.assertEqual(value['settings']['style'], 'rows')
        self.assertEqual(len(errors), 1)

    def test_catalog_has_canonical_rows_and_top_level_order(self):
        catalog = default_catalog()
        self.assertEqual([row['id'] for row in catalog], [
            'common', 'pane', 'center', 'modeling', 'context.modeling_object_menu', 'context.create_menu',
            'context.component_menu', 'context.modeling_vertex_menu', 'context.modeling_edge_menu',
            'context.modeling_face_menu', 'tools.select_menu', 'tools.move_menu', 'tools.rotate_menu',
            'tools.scale_menu', 'tools.select.select_menu', 'tools.move.select_menu',
            'tools.rotate.select_menu', 'tools.scale.select_menu', 'tools.move.snap_menu',
            'context.convert_menu', 'internal'])
        expected = {
            'common': ['File', 'Edit', 'Create', 'Select', 'Modify', 'Display', 'Windows'],
            'pane': ['View', 'Shading', 'Lighting', 'Show', 'Renderer', 'Panels'],
            'center': ['Recent Commands', 'AxisMeld', 'Hotbox Controls'],
            'modeling': [
                'Mesh', 'Edit Mesh', 'Mesh Tools', 'Mesh Display', 'Curves', 'Surfaces',
                'Deform', 'UV', 'Generate'],
        }
        self.assertEqual({row['id']: [child['label'] for child in row['children']]
                          for row in catalog if row['id'] in expected}, expected)

    def test_catalog_preserves_core_commands_in_real_maya_paths_without_inventing_uv_commands(self):
        catalog = default_catalog()
        for identifier, command in (
                ('maya.common.select.object_component', 'selection.toggle_component'),
                ('maya.common.select.grow', 'selection.grow'),
                ('maya.common.select.shrink', 'selection.shrink'),
                ('maya.common.select.all', 'selection.select_all'),
                ('maya.common.select.deselect_all', 'selection.clear'),
                ('context.components.vertex', 'selection.vertex_mode'),
                ('context.components.edge', 'selection.edge_mode'),
                ('context.components.face', 'selection.face_mode')):
            self.assertEqual(node_by_id(catalog, identifier)['command'], command)
        self.assertNotIn('context.components',
                         {n['id'] for n in nodes((node_by_id(catalog, 'common.select'),))})
        self.assertIn('context.components',
                      {n['id'] for n in node_by_id(catalog, 'internal.marking')['children']})
        for tool in ('move', 'rotate', 'scale'):
            self.assertEqual(node_by_id(catalog, 'maya.common.modify.transformation_tools.' +
                                        tool + '_tool')['command'], 'transform.' + tool)
        self.assertEqual([node['command'] for node in node_by_id(catalog, 'pane.view')['children']
                          if node['kind'] == 'command'], [
            'view.select_camera', 'view.lock_camera', 'view.create_camera_from_view', 'view.cycle_through_cameras',
            'view.undo_view_change', 'view.redo_view_change', 'view.default_view',
            'view.look_at_selection', 'view.center_selected', 'view.frame_all', 'view.focus_selected',
            'view.frame_children', 'view.align_camera_to_polygon', 'view.camera_attribute_editor', 'view.sequence_time'])
        self.assertEqual([node['command'] for node in node_by_id(catalog, 'pane.shading')['children']
                          if node['kind'] == 'command'], [
            'view.wireframe', 'view.shaded', 'view.shaded_selected', 'view.flat_shade_all',
            'view.flat_shade_selected', 'view.mesh_bounds', 'view.use_default_material', 'display.wire_overlay',
            'display.xray', 'view.x_ray_joints', 'view.x_ray_active_components', 'view.cycle_rig_display',
            'display.backface_culling', 'view.smooth_wireframe', 'view.hardware_texturing',
            'view.hardware_fog', 'view.depth_of_field', 'view.apply_shading'])
        uv = node_by_id(catalog, 'modeling.uv')
        self.assertEqual(uv['kind'], 'menu')
        self.assertTrue(uv['enabled'])
        self.assertTrue(uv['children'])
        self.assertEqual({n['id']: n['command'] for n in nodes((uv,)) if n['command']}, UV)
        for row in nodes((uv,)):
            if row['id'] in UV:
                self.assertEqual((row['kind'], row['enabled']), ('command', True), row['id'])
                if row['id'].endswith('.options'):
                    parent = node_by_id(catalog, row['id'].removesuffix('.options'))
                    self.assertIn(row, parent['children'])
            elif row['kind'] not in {'menu', 'separator'}:
                self.assertEqual((row['command'], row['enabled']), ('', False), row['id'])
        for identifier in ('views.left', 'views.back', 'views.bottom',
                           'pane.panels.left', 'pane.panels.back', 'pane.panels.bottom'):
            self.assertTrue(node_by_id(catalog, identifier)['enabled'])

    def test_layout_control_prefix_cannot_be_injected_as_catalog_node(self):
        value = hotbox_runtime.make_snapshot(generation=1)
        value['menus'][0]['children'][0]['id'] = '@scroll:common:next'
        with self.assertRaisesRegex(ValueError, 'reserved'):
            hotbox_runtime.validate_snapshot(value)

    def test_catalog_ids_are_unique_and_copies_do_not_share_mutable_nodes(self):
        first = default_catalog()
        identifiers = [node['id'] for node in nodes(first)]
        self.assertEqual(len(identifiers), len(set(identifiers)))
        first[0]['children'][0]['label'] = 'Changed'
        self.assertEqual(default_catalog()[0]['children'][0]['label'], 'File')

    def test_views_and_controls_have_fixed_order_and_setting_values(self):
        catalog = default_catalog()
        expected_views = [
            'view.perspective', 'view.side', 'view.bottom', 'view.front',
            'view.back', 'view.top', 'view.left']
        for identifier in ('views', 'pane.panels.views'):
            menu = node_by_id(catalog, identifier)
            self.assertEqual([node['command'] for node in menu['children']
                              if node['kind'] == 'command'], expected_views)
        for identifier in ('views.style', 'center.controls.style'):
            menu = node_by_id(catalog, identifier)
            self.assertEqual([(node['label'], node['command'], node['value'])
                              for node in menu['children'] if node['kind'] == 'setting'], [
                ('Zones and Menu Rows', 'style', 'rows'),
                ('Zones Only', 'style', 'zones'),
                ('Center Zone Only', 'style', 'center'),
            ] + ([('Center Zone RMB Popups', 'center_rmb_popups', 'toggle')]
                 if identifier == 'center.controls.style' else []))
        self.assertEqual([n['kind'] for n in node_by_id(catalog, 'views.style')['children']],
                         ['setting', 'setting', 'setting'])
        self.assertEqual([n['id'] for n in node_by_id(catalog, 'center.controls.style')['children'][3:]],
                         ['center.controls.style.separator.popups', 'center.controls.style.rmb_popups'])
        rows = [node_by_id(catalog, 'center.controls.rows.' + name)
                for name in ('common', 'pane', 'modeling')]
        self.assertEqual([(node['label'], node['command'], node['value'])
                          for node in rows], [
            ('Show Common Menus', 'row.common', 'toggle'),
            ('Show Pane Specific Menus', 'row.pane', 'toggle'),
            ('Show/Hide Modeling', 'row.modeling', 'toggle'),
        ])
        transparency = node_by_id(catalog, 'center.controls.transparency')
        self.assertEqual([node['value'] for node in transparency['children']],
                         ['0', '25', '50', '75', '100'])
        recent = node_by_id(catalog, 'center.recent')
        self.assertEqual((recent['kind'], recent['children']), ('menu', []))
        buttons = node_by_id(catalog, 'center.controls.buttons')
        for button, label in (('LEFTMOUSE', 'Left Mouse Button'),
                              ('MIDDLEMOUSE', 'Middle Mouse Button'),
                              ('RIGHTMOUSE', 'Right Mouse Button')):
            choices = node_by_id(buttons['children'], f'center.controls.buttons.{button.lower()}')
            self.assertEqual(choices['label'], label)
            self.assertIn((f'center.{button}', 'none'),
                          [(node['command'], node['value']) for node in choices['children']])
            self.assertIn((f'center.{button}', 'pane.shading'),
                          [(node['command'], node['value']) for node in choices['children']])

    def test_hotbox_profile_names_are_separate_from_legacy_keybinding_files(self):
        self.assertEqual(HOTBOX_PROFILE_FILENAMES,
                         ('hotbox_studio.json', 'hotbox_user.json'))

    def test_preferences_can_display_every_strictly_valid_center_menu_target(self):
        choices = dict(hotbox_catalog.registered_menu_choices())
        self.assertEqual(choices['none'], 'Disabled')
        self.assertEqual(set(choices) - {'none'}, hotbox_runtime.MENU_IDS)

    def test_file_layers_load_atomically_and_user_write_is_validated_delta_only(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'hotbox_studio.json').write_text(json.dumps({
                'schema_version': 1, 'settings': {'style': 'zones', 'transparency': 50}}),
                encoding='utf-8')
            (root / 'hotbox_user.json').write_text(json.dumps({
                'schema_version': 1, 'settings': {'transparency': 75}}), encoding='utf-8')
            value, errors = load_hotbox_profiles(root, session={
                'schema_version': 1, 'settings': {'center_buttons': {'RIGHTMOUSE': None}}})
            self.assertEqual(errors, [])
            self.assertEqual(value['settings']['style'], 'zones')
            self.assertEqual(value['settings']['transparency'], 75)
            self.assertIsNone(value['settings']['center_buttons']['RIGHTMOUSE'])

            target = copy.deepcopy(value['settings'])
            target['transparency'] = 50
            target['center_buttons']['RIGHTMOUSE'] = 'pane.shading'
            saved = save_hotbox_user(root, target)
            self.assertEqual(saved, {'schema_version': 1, 'settings': {
                'center_buttons': {'RIGHTMOUSE': 'pane.shading'}}})
            self.assertEqual(json.loads((root / 'hotbox_user.json').read_text(encoding='utf-8')), saved)
            self.assertEqual(list(root.glob('.hotbox_user.json.*.tmp')), [])

    def test_invalid_existing_user_file_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / 'hotbox_user.json'
            original = '{"schema_version":1,"settings":{"style":"bad"}}'
            path.write_text(original, encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'existing hotbox_user.json'):
                save_hotbox_user(root, hotbox_runtime.make_snapshot(generation=1)['settings'])
            self.assertEqual(path.read_text(encoding='utf-8'), original)

    def test_command_policy_is_narrow_and_explicit(self):
        for command in ('view.perspective', 'view.side', 'view.bottom', 'view.front',
                        'view.back', 'view.top', 'view.left', 'view.focus_selected',
                        'view.frame_all', 'view.wireframe', 'view.shaded'):
            with self.subTest(command=command):
                self.assertEqual(hotbox_catalog.command_policy(command), (False, True))
        for command in ('view.toggle_quad', 'selection.toggle_component',
                        'selection.vertex_mode', 'selection.edge_mode', 'selection.face_mode',
                        'transform.move', 'transform.rotate', 'transform.scale'):
            with self.subTest(command=command):
                self.assertEqual(hotbox_catalog.command_policy(command), (True, True))
        for command in ('hotbox.open', 'style', 'uv.project_planar', 'unknown'):
            with self.subTest(command=command):
                self.assertEqual(hotbox_catalog.command_policy(command), (True, False))

    def test_settings_merge_rows_and_each_center_button(self):
        layers = [
            ('studio', {'schema_version': 1, 'settings': {
                'style': 'zones', 'rows': ['common', 'modeling'],
                'center_buttons': {'LEFTMOUSE': None, 'RIGHTMOUSE': 'pane.panels'},
            }}),
            ('user', {'schema_version': 1, 'settings': {
                'transparency': 75, 'center_buttons': {'MIDDLEMOUSE': 'common.select'},
            }}),
        ]
        original = copy.deepcopy(layers)
        value, errors = resolve_hotbox(layers)
        defaults = resolve_hotbox([])[0]['settings']
        self.assertEqual(value['settings'], {
            'center_rmb_popups': False, 'zone_buttons': defaults['zone_buttons'],
            'marking_menus': defaults['marking_menus'],
            'style': 'zones',
            'transparency': 75,
            'appearance': {'theme_background': True, 'background': [64, 64, 64],
                           'brightness': -13, 'text': [160, 160, 160], 'placeholder': [0, 0, 0],
                           'theme_hover_text': True, 'hover_text': [255, 255, 255]},
            'rows': ['common', 'modeling'],
            'center_buttons': {
                'LEFTMOUSE': None,
                'MIDDLEMOUSE': 'common.select',
                'RIGHTMOUSE': 'pane.panels',
            },
        })
        self.assertEqual(errors, [])
        self.assertEqual(layers, original)

    def test_strict_invalid_layers_each_roll_back_atomically(self):
        invalid_settings = [
            {'extra': 1},
            {'style': 'menuRows'},
            {'transparency': True},
            {'transparency': 24},
            {'rows': ['modeling', 'common']},
            {'rows': ['common', 'common']},
            {'rows': ['center']},
            {'center_buttons': {'BUTTON4MOUSE': 'views'}},
            {'center_buttons': {'LEFTMOUSE': 'missing.menu'}},
            {'center_buttons': {'LEFTMOUSE': 7}},
        ]
        for settings in invalid_settings:
            with self.subTest(settings=settings):
                value, errors = resolve_hotbox([
                    ('studio', {'schema_version': 1, 'settings': {'transparency': 50}}),
                    ('user', {'schema_version': 1, 'settings': settings}),
                ])
                self.assertEqual(value['settings']['transparency'], 50)
                self.assertNotIn('extra', value['settings'])
                self.assertEqual(len(errors), 1)
                self.assertIn('user:', errors[0])

    def test_hotbox_layers_do_not_change_legacy_keybinding_schema(self):
        legacy = {'schema_version': 1, 'bindings': {'transform.move': {'type': 'T'}}}
        result = resolve_profiles([('user', legacy)])
        self.assertEqual(result.bindings['transform.move']['type'], 'T')
        self.assertEqual(result.diagnostics, [])

    def test_snapshot_roundtrip_is_strict_and_copy_safe(self):
        self.assertNotIn('bpy', sys.modules)
        first = hotbox_runtime.make_snapshot(generation=7)
        payload = hotbox_runtime.serialize_snapshot(first)
        parsed = json.loads(payload)
        self.assertEqual(set(parsed), {'schema_version', 'generation', 'settings', 'menus'})
        self.assertEqual(parsed['schema_version'], 1)
        self.assertEqual(parsed['generation'], 7)
        self.assertEqual(parsed['settings']['transparency'], 25)
        self.assertEqual([row['id'] for row in parsed['menus']],
                         [row['id'] for row in first['menus']])
        parsed['settings']['center_buttons']['RIGHTMOUSE'] = None
        parsed['menus'][0]['children'][0]['label'] = 'Changed'
        second = hotbox_runtime.make_snapshot(generation=8)
        self.assertEqual(second['settings']['center_buttons']['RIGHTMOUSE'], 'views')
        self.assertEqual(second['menus'][0]['children'][0]['label'], 'File')

    def test_snapshot_rejects_unknown_fields_types_ids_commands_and_values(self):
        cases = []

        def changed(mutator):
            value = hotbox_runtime.make_snapshot(generation=1)
            mutator(value)
            return value

        cases.extend((
            changed(lambda value: value.update(extra=True)),
            changed(lambda value: value.__setitem__('schema_version', True)),
            changed(lambda value: value.__setitem__('generation', True)),
            changed(lambda value: value.__setitem__('generation', 0)),
            changed(lambda value: value.__setitem__('generation', math.nan)),
            changed(lambda value: value['settings'].__setitem__('transparency', True)),
            changed(lambda value: value['menus'][0].__setitem__('extra', 'field')),
            changed(lambda value: value['menus'][0].update(
                kind='command', command='view.frame_all', children=[])),
            changed(lambda value: value['menus'][0].__setitem__('id', '公共')),
            changed(lambda value: value['menus'][0].__setitem__('label', 'x' * 129)),
            changed(lambda value: node_by_id(value['menus'], 'maya.pane.view.frame_all').__setitem__(
                'command', 'unknown.command')),
            changed(lambda value: node_by_id(value['menus'], 'maya.pane.view.frame_all').__setitem__(
                'value', 'not-empty')),
            changed(lambda value: node_by_id(value['menus'], 'views.style.rows').__setitem__(
                'value', 'invalid-style')),
            changed(lambda value: node_by_id(value['menus'],
                    'center.controls.buttons.rightmouse.pane_shading').__setitem__(
                        'value', 'missing.menu')),
            changed(lambda value: value['settings']['center_buttons'].__setitem__(
                'RIGHTMOUSE', 'missing.menu')),
        ))
        duplicate = changed(lambda value: node_by_id(value['menus'], 'pane').__setitem__('id', 'common'))
        cases.append(duplicate)
        for value in cases:
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    hotbox_runtime.validate_snapshot(value)

    def test_snapshot_rejects_setting_option_for_menu_missing_from_current_tree(self):
        value = hotbox_runtime.make_snapshot(generation=1)
        pane = node_by_id(value['menus'], 'pane')
        pane['children'] = [child for child in pane['children']
                            if child['id'] != 'pane.shading']
        with self.assertRaisesRegex(ValueError, 'unresolved menu ID'):
            hotbox_runtime.validate_snapshot(value)

    def test_snapshot_accepts_exact_4096_nodes_and_rejects_one_more(self):
        value = hotbox_runtime.make_snapshot(generation=1)
        current = len(list(nodes(value['menus'])))
        self.assertLess(current, 4096)
        value['menus'][0]['children'].extend(menu_node(f'limit.{i}')
                                             for i in range(4096 - current))
        self.assertEqual(len(list(nodes(value['menus']))), 4096)
        hotbox_runtime.validate_snapshot(value)
        value['menus'][0]['children'].append(menu_node('limit.extra'))
        with self.assertRaisesRegex(ValueError, '4096'):
            hotbox_runtime.validate_snapshot(value)

    def test_snapshot_rejects_cycles_excess_depth_node_count_and_size(self):
        cycle = hotbox_runtime.make_snapshot(generation=1)
        cycle['menus'][0]['children'] = [cycle['menus'][0]]
        with self.assertRaisesRegex(ValueError, 'cycle'):
            hotbox_runtime.validate_snapshot(cycle)

        too_deep = hotbox_runtime.make_snapshot(generation=1)
        child = menu_node('depth.8')
        for depth in range(7, 0, -1):
            child = menu_node(f'depth.{depth}', [child])
        too_deep['menus'][0]['children'] = [child]
        with self.assertRaisesRegex(ValueError, 'depth'):
            hotbox_runtime.validate_snapshot(too_deep)

        too_many = hotbox_runtime.make_snapshot(generation=1)
        too_many['menus'][0]['children'] = [menu_node(f'many.{index}') for index in range(4097)]
        with self.assertRaisesRegex(ValueError, '4096'):
            hotbox_runtime.validate_snapshot(too_many)

        too_large = hotbox_runtime.make_snapshot(generation=1)
        node_by_id(too_large['menus'], 'common.file')['reason'] = 'x' * (1024 * 1024)
        self.assertEqual(hotbox_runtime.MAX_JSON_BYTES, 1024 * 1024)
        self.assertEqual(hotbox_runtime.MAX_WORKFLOW_BYTES, 1024 * 1024)
        with self.assertRaisesRegex(ValueError, 'active hotbox menu budget'):
            hotbox_runtime.serialize_snapshot(too_large)


if __name__ == '__main__':
    unittest.main()
