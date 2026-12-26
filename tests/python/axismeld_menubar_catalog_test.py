# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Menu organization contracts independent of native drawing and scene state."""
import importlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
sys.path.insert(0, str(Path(__file__).resolve().parent))


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node.get('children', ()))


class MenubarCatalogTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.api = importlib.import_module('axismeld.menubar_catalog')
        except ModuleNotFoundError as error:
            if error.name != 'axismeld.menubar_catalog':
                raise
            cls.api = None

    def setUp(self):
        self.assertIsNotNone(self.api, 'Maya-organized application menubar is not implemented')
        self.catalog = self.api.build_menubar()
        self.menus = {item['id']: item for item in self.catalog['menus']}
        self.nodes = list(walk(self.catalog['menus']))

    def test_five_real_sets_and_topbar_order_are_preserved(self):
        from axismeld.menubar_reference import MENU_SETS
        self.assertEqual(set(self.catalog['sets']), {'MODELING', 'RIGGING', 'ANIMATION', 'FX', 'RENDERING'})
        self.assertNotIn('menubar.flow', self.menus)
        for key, reference in MENU_SETS.items():
            expected = tuple(root for root in reference if root != 'menubar.flow')
            self.assertNotIn('menubar.flow', self.catalog['sets'][key], key)
            self.assertEqual(tuple(self.catalog['sets'][key]), expected, key)
            self.assertTrue(all(identifier in self.menus for identifier in expected))
        self.assertFalse(any(identifier.startswith(('pane.', 'internal.')) for identifier in self.menus))

    def test_blender_properties_are_separate_actions_below_general_editors(self):
        windows = self.menus['common.windows']
        general = next(node for node in windows['children'] if node['label'] == 'General Editors')
        properties = next((node for node in general['children']
                           if node['label'] == 'Blender Object Properties'), None)
        self.assertIsNotNone(properties)
        self.assertEqual([(node['label'], node.get('action_key')) for node in properties['children']],
                         [('Object Transform Properties', 'properties.object_transform'),
                          ('Modifier Properties', 'properties.modifier')])
        expected = {'maya.common.windows.general_editors.attribute_editor': 'properties.attribute',
                    'maya.common.windows.general_editors.channel_box_layer_editor': 'properties.channel',
                    'maya.common.windows.general_editors.tool_settings': 'properties.tool_settings'}
        found = {}
        for node in self.nodes:
            if node['id'] in expected:
                self.assertIn(node, general['children'])
                self.assertEqual(node['kind'], 'action')
                found[node['id']] = node['action_key']
            elif node['label'] in {'Attribute Editor', 'Channel Box / Layer Editor'}:
                self.assertEqual(node['kind'], 'disabled')
                self.assertFalse(node.get('action_key'))
        self.assertEqual(found, expected)

    def test_file_transfer_group_only_exposes_working_formats(self):
        from axismeld import hotbox_catalog

        keys = ['file.import', 'file.export', 'file.export_selection']
        for top, roots in ((True, self.catalog['menus']), (False, hotbox_catalog.default_catalog())):
            menu, = [node for node in walk(roots) if node['id'] == 'common.file']
            rows = menu['children']
            names = [item['id'] for item in rows]
            start = names.index('maya.common.file.import_export') + 1
            stop = names.index('maya.common.file.references')
            group = rows[start:stop]
            self.assertEqual([item['id'].removeprefix('maya.common.file.') for item in group],
                             ['import', 'export_all', 'export_selection'])
            for item, key in zip(group, keys, strict=True):
                self.assertEqual(item['native_key' if top else 'command'], key)
                options = item['options'] if top else item['children'][0]
                self.assertEqual(options['command'], key + '.options')
                self.assertNotEqual(options['kind'], 'disabled')

    def test_set_project_is_a_session_shortcut_in_file(self):
        row, = [item for item in self.menus['common.file']['children']
                if item['id'] == 'maya.common.file.set_project']
        self.assertEqual((row['kind'], row['command'], row['label'], row['icon']),
                         ('command', 'file.set_project', 'Set Project Shortcut (This Session)...', 'FILE_FOLDER'))
        self.assertFalse(row.get('native_key'))

    def test_original_maya_rows_remain_at_their_original_parent_in_order(self):
        from axismeld import bezier_hotbox, distribution_menu, edit_by_type
        from axismeld.menubar_actions import (ACTIONS, ACTION_OPTIONS, CACHE_ROWS, CREATE_BINDINGS,
                                              NODE_MENU_ROWS, SNAPSHOT_ROWS, STEREO_ACTIONS,
                                              STEREO_ROWS, WINDOW_ADAPTERS)
        from axismeld.menubar_reference import REFERENCE_MENUS
        from axismeld.maya_menu_catalog import ADAPTED_LABELS
        from axismeld.modeling_registry import SPECS
        from axismeld.maya_options import OPTION_COMMANDS
        from axismeld_expected_hotbox import CREATE_OPTIONS, FILE, FILE_OPTIONS, MENUBAR_LABELS, WINDOWS
        actual = {item['id']: item for item in self.nodes}
        captured = {item['id']: item for item in walk(REFERENCE_MENUS)}
        labels = {**MENUBAR_LABELS, 'file.set_project': 'Set Project Shortcut (This Session)...',
                  'edit.bake_simulation': 'Bake Selected Visual Transforms…', **edit_by_type.LABELS}
        commands = {row: key for key, row in edit_by_type.ROWS.items() if not row.endswith('.options')}
        commands.update({
            'maya.common.edit.keys.bake_simulation': 'edit.bake_simulation',
            'maya.common.display.transform_display.rotate_pivots': 'display.transform_center',
            'maya.common.select.all_by_type.particles': 'selection.particle_emitters',
            'maya.common.select.all_by_type.rigid_constraints': 'selection.rigid_constraints',
            'maya.modeling.mesh_display.prelight_maya': 'color.prelight',
        })
        # Pre-existing shelf slots keep one-shot tangent edits and native manifold extrusion.
        tangent = 'maya.modeling.curves.bezier_curves.tangent_options.'
        replaced = {'maya.modeling.edit_mesh.smart_extrude': 'menubar.command.mesh.smart_extrude',
                    tangent + 'even_anchor_tangents': 'menubar.command.curve.lock_anchor_tangents',
                    tangent + 'uneven_anchor_tangents': 'menubar.command.curve.unlock_anchor_tangents'}
        commands.update({row: new.removeprefix('menubar.command.') for row, new in replaced.items()})
        # Three aliases have one Blender destination each. Cloud-only services were retired.
        removed = {
            'maya.common.display.transform_display.scale_pivots', 'maya.common.select.all_by_type.nparticles',
            'maya.common.select.all_by_type.dynamic_constraints', 'maya.modeling.generate.cloud_services',
            'maya.modeling.generate.character_generator', 'maya.modeling.generate.recap',
            'maya.menubar.help.services_and_support.autodesk_account', 'menubar.flow',
            'maya.menubar.flow.flow_wedging', 'maya.menubar.flow.flow_wedging.create_new_job',
            'maya.menubar.flow.flow_wedging.open_job_monitor', 'maya.menubar.flow.open_web_monitor',
        }
        # Both File menus keep the three native format rows in the original order.
        file_rows = captured['common.file']['children']
        transfer = [row for row in file_rows if row['id'].startswith('maya.common.file.')]
        suffixes = [row['id'].removeprefix('maya.common.file.') for row in transfer]
        obsolete = [row for row in transfer[suffixes.index('import_export') + 1:suffixes.index('references')]
                    if row['maya_command'] not in {'Import', 'Export', 'ExportSelection'}]
        self.assertEqual(sum(row['kind'] != 'separator' for row in obsolete), 8)
        removed.update(row['id'] for row in walk(obsolete))
        # Retire only the captured Maya sculpt subtree and workspace entries.
        # The polygon knife and the native Blender workspace are distinct.
        sculpt = captured['maya.modeling.mesh_tools.sculpting_tools']
        self.assertEqual(len(sculpt['children']), 23)
        removed.update(row['id'] for row in walk((sculpt,)))
        removed.update({'maya.common.windows.workspaces.pose_sculpting', 'maya.common.windows.workspaces.sculpting'})
        # The Stereo plugin populated the captured menu twice. Only discard a true duplicate.
        stereo = captured['menubar.rendering.stereo']['children']
        self.assertEqual(len(stereo), 12)

        def signature(row):
            return ({k: v for k, v in row.items() if k not in {'id', 'children'}},
                    [signature(c) for c in row.get('children', ())])

        self.assertEqual(list(map(signature, stereo[:6])), list(map(signature, stereo[6:])))
        removed.update(row['id'] for row in walk(stereo[6:]))
        self.assertEqual(captured.keys() - actual.keys(), removed | replaced.keys())
        for row, key in commands.items():
            self.assertEqual(actual[replaced.get(row, row)]['command'], key, row)

        # Expected routes come from registered row/RTC pairs, never the constructed tree.
        actions = {**{pair: key for key, pair in WINDOW_ADAPTERS.items() if key != 'window.home'},
                   **CACHE_ROWS, **SNAPSHOT_ROWS, **distribution_menu.ROWS,
                   **{(row, rtc): key for (_, row, rtc), key in NODE_MENU_ROWS.items()},
                   **{(row, ''): key for row, key in STEREO_ROWS.items()},
                   **{pair: key for pair, key in CREATE_BINDINGS.items() if key in STEREO_ACTIONS}}
        self.assertEqual(actual['maya.common.windows.home']['native_key'], 'help.splash')
        option_actions = {row: key for key, row in ACTION_OPTIONS.items()}

        def compare(reference):
            row = reference['id']
            current = actual[replaced.get(row, row)]
            command = current.get('command') or ''
            label = SPECS[command].label if command in ADAPTED_LABELS else reference['label']
            route = command or FILE.get(reference['id']) or WINDOWS.get(reference['id'])
            rtc = reference.get('maya_command', '')
            if action := actions.get((row, rtc)):
                self.assertEqual((current['kind'], current.get('action_key')), ('action', action), row)
                self.assertFalse(command, row)
                self.assertEqual(current['label'], ACTIONS[action]['label'], row)
            else:
                self.assertEqual(current['label'], bezier_hotbox.MENU_LABELS.get(rtc, labels.get(route, label)), row)
            expected = [child for child in reference.get('children', ()) if child['id'] not in removed]
            expected_ids = [replaced.get(item['id'], item['id']) for item in expected]
            self.assertEqual([item['id'] for item in current['children']
                              if item['id'] in expected_ids], expected_ids)
            for child in expected:
                compare(child)
            if reference.get('options'):
                self.assertIn('options', current)
                option_id = reference['id'] + '.options'
                self.assertEqual(current['options']['id'], option_id)
                self.assertEqual(current['options'].get('action_key'), option_actions.get(option_id), row)
                known = FILE_OPTIONS.get(option_id) or CREATE_OPTIONS.get(option_id)
                if row == 'maya.modeling.mesh_display.prelight_maya':
                    known = 'color.prelight_options'
                if known:
                    self.assertEqual(current['options']['command'], known, reference['id'])
                elif (command + '.options' in OPTION_COMMANDS and
                        reference['id'].startswith(('maya.common.', 'maya.modeling.'))):
                    self.assertEqual(current['options'].get('command'), command + '.options', reference['id'])
                else:
                    self.assertFalse(current['options'].get('command'))
                self.assertFalse(current['options'].get('native_key'))

        for reference in REFERENCE_MENUS:
            if reference['id'] != 'menubar.flow':
                compare(reference)

    def test_unavailable_maya_semantics_are_not_bound_to_different_native_actions(self):
        from axismeld.maya_menu_catalog import UNAVAILABLE_BINDINGS
        rows = [node for node in self.nodes if node.get('maya_command') in UNAVAILABLE_BINDINGS]
        self.assertEqual({node['maya_command'] for node in rows}, set(UNAVAILABLE_BINDINGS))
        for node in rows:
            self.assertEqual(node['kind'], 'disabled', node['label'])
            self.assertFalse(node.get('command'))
            self.assertFalse(node.get('native_key'))
            self.assertTrue(node['reason'])

    def test_all_existing_semantic_commands_are_reachable_in_their_purpose_menu(self):
        from axismeld.modeling_registry import SPECS
        commands = {node.get('command') for node in self.nodes}
        commands.update(node['options'].get('command') for node in self.nodes if node.get('options'))
        self.assertTrue(set(SPECS) <= commands, sorted(set(SPECS) - commands))
        self.assertFalse(any(node['label'] == 'Blender Extensions' for node in self.nodes))
        for root in self.catalog['menus']:
            for node in walk([root]):
                if node.get('origin') == 'blender_extension':
                    self.assertEqual(root['id'], self.api.CATEGORY_ROOTS[SPECS[node['command']].category])

    def test_native_entries_use_known_keys_and_preserve_original_capabilities(self):
        from axismeld.menubar_native import NATIVE_KEYS
        keys = {node['native_key'] for node in self.nodes if node.get('native_key')}
        self.assertEqual(keys, NATIVE_KEYS)
        for root_id, required in {
                'common.file': {'file.open', 'file.import', 'file.export', 'file.export_selection', 'file.recent',
                                'file.save', 'file.save_as', 'file.save_copy', 'file.save_incremental',
                                'file.link', 'file.append', 'file.recover', 'file.external_data'},
                'common.edit': {'edit.undo', 'edit.redo', 'edit.undo_history', 'edit.repeat_history'},
                'common.modify': {'modify.rename', 'modify.batch_rename'},
                'common.windows': {'windows.preferences', 'windows.defaults', 'windows.install_template',
                                   'windows.new', 'windows.new_main', 'windows.workspace_next',
                                   'windows.workspace_previous', 'render.native'},
                'menubar.help': {'help.about', 'help.sysinfo', 'help.manual', 'help.system'},
                'menubar.rendering.render': {'render.image', 'render.animation', 'render.mixdown'},
        }.items():
            contained = {node.get('native_key') for node in walk([self.menus[root_id]])}
            self.assertTrue(required <= contained, (root_id, required - contained))

    def test_menu_ids_are_unique_and_mutating_a_result_does_not_change_the_next(self):
        identifiers = [node['id'] for node in self.nodes]
        self.assertEqual(len(identifiers), len(set(identifiers)))
        self.catalog['menus'][0]['children'].clear()
        self.assertTrue(self.api.build_menubar()['menus'][0]['children'])

    def test_extension_sections_do_not_form_a_flat_unbounded_list(self):
        for node in self.nodes:
            if node.get('origin') == 'blender_section':
                self.assertLessEqual(len(node['children']), 24, node['id'])

    def test_viewport_filter_groups_retain_order_destinations_and_local_view(self):
        from axismeld.modeling_registry import SPECS
        viewport, = [n for n in self.menus['common.display']['children']
                     if n['label'] == 'Viewport' and n.get('origin') == 'blender_section']
        items = viewport['children']
        self.assertEqual([n.get('command') or n['label'] for n in items], [
            'Isolate Select', 'Object Types', 'Overlays', 'display.viewport_all', 'display.viewport_none',
            'Rigging', 'Dynamics', 'display.isolate', 'display.isolate_remove'])
        self.assertEqual([n['command'] for n in items[0]['children']],
                         ['display.isolate_load', 'display.isolate_add', 'display.isolate_subtract'])
        groups = {
            'Object Types': 'mesh camera light surf curve hair empty strokes geometry fx lighting image_planes '
                            'construction_planes subdivison_surfaces hold_outs utilities follicles texture_placements',
            'Overlays': 'grid gizmo outline motion_trails plugins plugin_shapes annotation dimensions clip_ghosts',
            'Rigging': 'joints lattices rigging ik_handles controllers',
            'Dynamics': 'dynamics dynamic_constraints fluids ncloths nrigids nparticles particle_instancers',
        }
        for name, keys in groups.items():
            group, = [n for n in items if n['label'] == name]
            self.assertEqual([n['command'] for n in group['children']],
                             ['display.viewport_' + k for k in keys.split()], name)
        for node in walk(items):
            key = node.get('command') or ''
            if key.startswith('display.viewport_'):
                self.assertEqual((node['kind'], node['id']), ('command', 'menubar.command.' + key))
                call, = SPECS[key].calls
                self.assertEqual((call.operator, dict(call.kwargs)),
                                 ('view3d.axismeld_viewport_filter', {'action': key.removeprefix('display.viewport_').upper()}))

    def test_extensions_belong_to_their_maya_chapter_not_the_last_heading(self):
        # Independent expectations from the actual Maya chapter captions.
        expected = {
            'common.select': {
                None: ('Object Picking', 'Object Relationships', 'Hierarchy', 'Grouped', 'Linked Objects', 'Pattern'),
                'Polygons': ('Mesh Components', 'Similarity Filters'),
                'NURBS Curves': ('Curve and Surface Points',)},
            'common.modify': {
                'Transform': ('Proportional Editing', 'Reset Transformations', 'Apply Transformations', 'Mirror', 'Transform Deltas'),
                'Pivot': ('Pivot', 'Object Origin'), 'Rotate Order': ('Rotation Order',), 'Naming': ('Naming Tools',)},
            'common.display': {'Viewport': ('Viewport Settings', 'Viewport'), 'Object': ('Component Display',)},
            'modeling.mesh': {'Combine': ('Combine Tools',), 'Remesh': ('Remesh',),
                'Transfer': ('Transfer', 'Element Order'), 'Optimize': ('Cleanup Tools',), 'Blender Modifiers': ('Modifiers',)},
            'modeling.edit_mesh': {'Components': ('Extrusion Tools', 'Components', 'Merge Tools', 'Topology',
                                                   'Interactive Topology', 'Creases'),
                                   'Face': ('Face Boolean',), 'Curve': ('Projected Cutting',)},
            'modeling.mesh_tools': {'Tools': ('Tools', 'Immediate Tools',)},
            'modeling.mesh_display': {'Normals': ('Normals', 'Average Normal Tools', 'Edit Normals', 'Face Strength', 'Shading', 'Normal Modifiers'),
                'Vertex Colors': ('Vertex Colors',), 'Vertex Color Sets': ('Color Attributes',),
                'Display Attributes': ('Viewport Analysis', 'Data Marks',)},
            'modeling.curves': {'Modify': ('Geometry',), 'Edit': ('Control Points', 'Topology', 'Bezier Handles', 'Spline Type',)},
            'modeling.surfaces': {'Create': ('Construct',), 'Edit NURBS Surfaces': ('Topology', 'Control Points', 'Geometry',)},
            'modeling.deform': {'Create': ('Blender Deformers',), 'Edit': ('Binding', 'Hook Transforms',),
                'Weights': ('Vertex Groups',), 'Deformer Sets (legacy)': ('Blender Hook Membership',)},
        }
        for root_id, chapters in expected.items():
            actual, heading = {}, None
            for node in self.menus[root_id]['children']:
                if node['kind'] == 'separator' and node['label']:
                    heading = node['label']
                elif node.get('origin') == 'blender_section' and node['kind'] == 'menu':
                    self.assertNotIn(node['label'], actual)
                    actual[node['label']] = heading
            required = {label: chapter for chapter, labels in chapters.items() for label in labels}
            self.assertEqual(actual, required, root_id)

    def test_saving_and_nested_primitives_do_not_leak_into_unrelated_groups(self):
        file_rows = self.menus['common.file']['children']
        labels = [node['label'] for node in file_rows]
        self.assertEqual(labels[labels.index('Save Preferences')+1], 'Save and Recover')
        primitive = next(node for node in self.nodes if node['id'] == 'maya.common.create.polygon_primitives')
        labels = [node['label'] for node in primitive['children']]
        for label in ('Additional Primitives', 'Subdivision Primitives'):
            self.assertLess(labels.index(label), labels.index('Super Shapes'))
            self.assertGreater(labels.index(label), labels.index('Soccer Ball'))
        workspace = next(node for node in self.nodes if node['id'] == 'maya.common.windows.workspaces')
        labels = [node['label'] for node in workspace['children']]
        self.assertEqual(labels[labels.index('Switch Workspace')-1], 'Blender Workspaces')

    def test_naming_has_one_native_entry_for_each_equivalent_semantic_command(self):
        parent = next(node for node in self.menus['common.modify']['children'] if node['label'] == 'Naming Tools')
        for label, semantic, native in (('Rename Active Item...', 'object.rename', 'modify.rename'),
                                        ('Batch Rename...', 'object.batch_rename', 'modify.batch_rename')):
            rows = [node for node in parent['children'] if node['label'] == label]
            self.assertEqual(len(rows), 1, label)
            self.assertEqual(rows[0]['kind'], 'native')
            self.assertEqual(rows[0]['command'], semantic)
            self.assertEqual(rows[0]['native_key'], native)

    def test_blender_deformer_edits_reuse_the_actual_edit_submenus(self):
        root = self.menus['modeling.deform']
        for label, command in (('Blend Shape', 'deform.shape_key_mirror'), ('Lattice', 'deform.lattice_flip_x')):
            parent = next(node for node in root['children'] if node['kind'] == 'menu' and node['label'] == label)
            self.assertIn(command, {node.get('command') for node in walk([parent])})

    def test_unreviewed_extensions_cannot_silently_enter_the_last_chapter(self):
        root = self.menus['common.select']
        before = [node['id'] for node in root['children']]
        with self.assertRaisesRegex(ValueError, 'Missing Maya chapter placement'):
            self.api._section(root, ('Unreviewed Extension',))
        self.assertEqual([node['id'] for node in root['children']], before)


if __name__ == '__main__':
    unittest.main()
