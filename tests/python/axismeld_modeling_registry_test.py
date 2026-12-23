# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""M3 boundary tests: complete menu registry, bounded JSON and isolated keymaps."""
from pathlib import Path
import json
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld.commands import COMMANDS, baseline_bindings
from axismeld import hotbox_runtime
from axismeld.hotbox_catalog import command_policy, default_catalog
from axismeld.modeling_registry import SPECS, CATEGORIES, keymap_targets
from axismeld.modeling_schema import NativeCall
from axismeld.keymap import generate_keymaps


def nodes():
    pending = list(default_catalog())
    while pending:
        entry = pending.pop()
        yield entry
        pending.extend(entry['children'])


class ModelingRegistryTest(unittest.TestCase):
    def test_all_twelve_categories_are_real_native_lists(self):
        catalog = {node['id']: node for node in nodes()}
        for identifier in CATEGORIES.values():
            entry = catalog[identifier]
            self.assertEqual(entry['kind'], 'menu')
            self.assertEqual(entry['presentation'], 'list')
            self.assertTrue(entry['enabled'])
            self.assertTrue(entry['children'])

    def test_every_command_has_fixed_metadata_and_reachable_menu(self):
        reachable = {node['command'] for node in nodes() if node['kind'] == 'command'}
        self.assertEqual(set(SPECS) - reachable, set())
        for identifier, spec in SPECS.items():
            self.assertIn(identifier, COMMANDS)
            self.assertIn(identifier, hotbox_runtime.SUPPORTED_COMMANDS)
            self.assertTrue(spec.source, identifier)
            self.assertTrue(spec.difference, identifier)
            self.assertIn(spec.classification, {'adapted', 'blender'})
            self.assertEqual(command_policy(identifier), (True, spec.replayable))
            for call in spec.calls:
                self.assertRegex(call.operator, r'^[a-z_][a-z_0-9]*\.[a-z_][a-z_0-9]*$')
                self.assertTrue(call.modes)

    def test_duplicate_whole_leaves_component_and_modal_commands_available(self):
        whole = SPECS['mesh.duplicate_whole']
        self.assertEqual(whole.section, ('Components',))
        self.assertEqual(whole.category, 'Edit Mesh')
        self.assertEqual(whole.requires, 'vertices')
        self.assertIsNone(whole.key)
        self.assertEqual(len(whole.calls), 1)
        self.assertEqual(whole.calls[0].modes, ('EDIT_MESH',))
        self.assertEqual(whole.calls[0].operator, 'object.axismeld_duplicate_from_edit')
        self.assertTrue(whole.calls[0].undo)
        duplicate = SPECS['edit.duplicate']
        self.assertEqual((duplicate.key, duplicate.ctrl, duplicate.shift, duplicate.alt), ('D', True, False, False))
        self.assertEqual({mode: call.operator for call in duplicate.calls for mode in call.modes}, {
            'OBJECT': 'object.duplicate', 'EDIT_MESH': 'object.axismeld_duplicate_from_edit',
            'EDIT_CURVE': 'curve.duplicate', 'EDIT_SURFACE': 'curve.duplicate',
        })
        self.assertEqual(duplicate.calls[1], whole.calls[0])
        self.assertEqual(dict(duplicate.calls[0].kwargs), {'linked': False})
        local = SPECS['mesh.duplicate_components']
        self.assertEqual((local.category, local.section), ('Edit Mesh', ('Components',)))
        self.assertIsNone(local.key)
        self.assertEqual(local.requires, 'selection')
        self.assertEqual(len(local.calls), 1)
        self.assertEqual(local.calls[0].operator, 'mesh.duplicate')
        self.assertEqual(local.calls[0].modes, ('EDIT_MESH',))
        self.assertFalse(local.calls[0].invoke)
        self.assertTrue(local.calls[0].undo)
        self.assertEqual(SPECS['mesh.duplicate_faces'].calls[0].operator, 'mesh.duplicate')
        self.assertIn('mesh.duplicate_move', {call.operator for call in SPECS['edit.duplicate_move'].calls})

    def test_only_explicit_immediate_edits_accept_a_handoff(self):
        actual = {(command, mode, call.operator)
                  for command, spec in SPECS.items() for call in spec.calls
                  if call.finish_edit for mode in call.modes}
        self.assertEqual(actual, {
            ('edit.duplicate', 'EDIT_MESH', 'object.axismeld_duplicate_from_edit'),
            ('mesh.duplicate_whole', 'EDIT_MESH', 'object.axismeld_duplicate_from_edit'),
            ('mesh.duplicate_components', 'EDIT_MESH', 'mesh.duplicate'),
        })
        for overrides in ({'invoke': True}, {'undo': False}):
            with self.assertRaises(ValueError):
                NativeCall('mesh.duplicate', ('EDIT_MESH',), finish_edit=True, **overrides)

    def test_native_allowlist_exactly_matches_registry(self):
        text = (ROOT / 'source/blender/editors/space_view3d/view3d_axismeld_modeling_commands.inc').read_text()
        self.assertEqual(set(re.findall(r'"([a-z0-9_.]+)"', text)), set(SPECS))

    def test_full_snapshot_is_bounded_and_round_trips(self):
        snapshot = hotbox_runtime.make_snapshot(generation=1)
        payload = hotbox_runtime.serialize_snapshot(snapshot)
        self.assertLessEqual(len(payload.encode()), hotbox_runtime.MAX_JSON_BYTES)
        self.assertLess(len(list(nodes())), hotbox_runtime.MAX_NODES)

    def test_display_state_cannot_become_executable_parameters(self):
        snapshot = hotbox_runtime.make_snapshot(generation=1)
        command = next(node for node in snapshot['menus'][0]['children'] if node['id'] == 'common.select')
        leaf = {'id': 'm3.test.state', 'kind': 'command', 'command': 'selection.select_all',
                'label': 'State', 'enabled': True, 'reason': '', 'children': [],
                'indicator': 'radio', 'checked': False}
        command['children'].append(leaf)
        hotbox_runtime.serialize_snapshot(snapshot)
        leaf['checked'] = 'True'
        with self.assertRaisesRegex(ValueError, 'indicator'):
            hotbox_runtime.serialize_snapshot(snapshot)
        leaf['checked'] = True
        leaf['indicator'] = 'operator_path'
        with self.assertRaisesRegex(ValueError, 'indicator'):
            hotbox_runtime.serialize_snapshot(snapshot)

    def test_placeholder_never_dispatches_and_has_unique_plan(self):
        from axismeld.modeling_gaps import GAPS
        self.assertEqual(len({item['plan'] for item in GAPS}), len(GAPS))
        for node in nodes():
            if node['id'].startswith('gap.'):
                self.assertFalse(node['enabled'])
                self.assertEqual(node['command'], '')
                self.assertIn('M3-P-', node['reason'])

    def test_coverage_has_no_unreviewed_or_unimplemented_native_adapters(self):
        from axismeld.modeling_gaps import GAPS
        coverage = json.loads((ROOT / 'docs/maya-mapping/2026-09-14-m3-modeling-coverage.json').read_text(encoding='utf8'))
        self.assertEqual({entry['id'] for entry in coverage['native_commands']}, set(SPECS))
        retired = coverage['retired_native_commands']
        self.assertEqual(len(retired), 44)
        self.assertEqual({row['id'] for row in retired},
                         {'sculpt.' + name + suffix for suffix in ('', '.options') for name in (
                             'sculpt', 'smooth', 'relax', 'grab', 'pinch', 'flatten', 'foamy', 'scrape',
                             'wax', 'knife', 'smear', 'bulge', 'freeze', 'fill', 'spray', 'repeat', 'imprint',
                             'detail_filter', 'clone_target', 'erase_target', 'smooth_target', 'mask_target')})
        self.assertTrue(all(row['manual_status'] == '待人工测试' for row in retired))
        self.assertFalse(any(key.startswith('sculpt.') or key in {'object.modeling_sculpt',
                                                                  'object.modeling_sculpt_options'}
                             for key in COMMANDS))
        for key in ('mesh.conform', 'mesh.flip', 'deform.sculpt', 'deform.paint_blend_shape',
                    'surface.sculpt_mesh_copy', 'tool.mesh_knife', 'tool.mesh_poly_build'):
            self.assertIn(key, SPECS)
        rows = coverage['maya_actions']
        self.assertEqual(len({row['identity'] for row in rows}), len(rows))
        plans = set()
        for row in rows:
            self.assertNotEqual(row.get('availability'), 'native_adapter_pending', row['identity'])
            if row['scope'] == 'in_scope':
                self.assertIn(row['classification'], {'adapted', 'planned'})
                if row['classification'] == 'adapted':
                    self.assertTrue(row['commands'])
                else:
                    for field in ('plan', 'reason', 'dependency', 'acceptance'):
                        self.assertTrue(row[field], (row['identity'], field))
                    self.assertNotIn(row['plan'], plans)
                    plans.add(row['plan'])
        self.assertEqual(plans, {gap['plan'] for gap in GAPS})

    def test_modal_and_history_policy(self):
        for identifier, spec in SPECS.items():
            if any(call.invoke for call in spec.calls):
                self.assertFalse(spec.replayable, identifier)
        self.assertEqual(COMMANDS['selection.vertex_mode'].key, 'F9')
        self.assertFalse(command_policy('edit.adjust_last_operation')[1])

    def test_curve_keymaps_preserve_native_qwer_and_uv(self):
        base = [(name, {'space_type': space, 'region_type': 'WINDOW'},
                 {'items': [('native.test', {'type': 'Q', 'value': 'PRESS'}, None)]})
                for name, space in [('Curve', 'EMPTY'), ('Lattice', 'EMPTY'), ('UV Editor', 'EMPTY')]]
        result = generate_keymaps(base, baseline_bindings())
        self.assertEqual(result[2], base[2])
        for name, _args, content in result[:2]:
            self.assertIn(base[0][2]['items'][0], content['items'])
            tools = {'tool.select': 'Q', 'transform.move': 'W', 'transform.rotate': 'E',
                     'transform.scale': 'R', 'tool.recent': 'Y', 'context.tool_hotbox': 'RIGHTMOUSE',
                     'context.component_hotbox': 'RIGHTMOUSE'}
            if name == 'Curve':
                tools['tool.component_mask'] = 'Q'
                tools['context.modeling_hotbox'] = 'RIGHTMOUSE'
            seen = {}
            for operator, event, data in content['items']:
                if operator == 'wm.axismeld_command':
                    command = dict(data['properties'])['command']
                    if command in tools:
                        self.assertEqual(event['value'], 'PRESS')
                        self.assertEqual({m for m in ('shift', 'ctrl', 'alt', 'oskey', 'hyper') if event.get(m)},
                                         {'tool.component_mask': {'shift'}, 'context.modeling_hotbox': {'shift'},
                                          'context.tool_hotbox': {'ctrl', 'shift'}}.get(command, set()))
                        self.assertNotIn(command, seen)
                        seen[command] = event['type']
                    else:
                        self.assertIn(command, SPECS)
                        self.assertIn(name, keymap_targets(command))
            self.assertEqual(seen, tools)
            self.assertLess(next(i for i, (_, event, _) in enumerate(content['items']) if event['type'] == 'Q'),
                            content['items'].index(base[0][2]['items'][0]))

    def test_unbound_bone_commands_are_optional_in_existing_profiles(self):
        from axismeld.profiles import resolve_profiles
        for command in ('selection.visible_bones', 'display.bone_names'):
            profile = resolve_profiles()
            self.assertFalse(profile.diagnostics)
            self.assertNotIn(command, profile.bindings)
            assigned = resolve_profiles([('user', {'schema_version': 1, 'bindings': {command: {'type': 'F19'}}})])
            self.assertFalse(assigned.diagnostics)
            self.assertEqual(assigned.bindings[command]['type'], 'F19')

    def test_default_aliases_follow_remap_disable_and_global_conflict_checks(self):
        from axismeld.keymap import binding_events, validate_global_bindings
        bindings = baseline_bindings()
        aliases = [event for command, event in binding_events(bindings) if command == 'edit.redo']
        self.assertEqual([event['type'] for event in aliases], ['Z', 'Y'])
        conflict = [('Screen', {'space_type': 'EMPTY', 'region_type': 'WINDOW'},
                     {'items': [('native.conflict', {'type': 'Y', 'value': 'PRESS', 'ctrl': True}, None)]})]
        with self.assertRaisesRegex(ValueError, 'global input conflict: edit.redo'):
            validate_global_bindings(conflict, bindings)
        for value in (None, {'type': 'F13', 'value': 'PRESS'}):
            bindings['edit.redo'] = value
            self.assertEqual([event for command, event in binding_events(bindings) if command == 'edit.redo'], [value])
        from axismeld.profiles import resolve_profiles
        for owner, alias in (('edit.redo', {'type': 'Y', 'ctrl': True}),
                             ('display.frame_selected_all', {'type': 'F', 'ctrl': True, 'shift': True})):
            document = {'schema_version': 1, 'bindings': {'selection.grow': alias}}
            rejected = resolve_profiles([('user', document)])
            self.assertTrue(rejected.diagnostics)
            self.assertIn('input conflict', rejected.diagnostics[0])
            document['bindings'][owner] = None
            accepted = resolve_profiles([('user', document)])
            self.assertFalse(accepted.diagnostics)
            self.assertEqual(accepted.bindings['selection.grow']['type'], alias['type'])
        from types import SimpleNamespace
        from axismeld.keymap import addon_conflicts
        item = SimpleNamespace(active=True, type='Y', any=False, ctrl=True, shift=False,
                               alt=False, oskey=False, idname='addon.action')
        maps = [SimpleNamespace(name=name, is_modal=False, keymap_items=[item])
                for name in ('Curve', 'Lattice', 'UV Editor')]
        conflicts = addon_conflicts(SimpleNamespace(keymaps=maps), baseline_bindings())
        self.assertEqual(len(conflicts), 2)
        self.assertTrue(all('edit.redo' in conflict and 'UV Editor' not in conflict for conflict in conflicts))


if __name__ == '__main__':
    unittest.main()
