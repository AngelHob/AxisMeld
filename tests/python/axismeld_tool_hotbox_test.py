# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
from pathlib import Path
import copy
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'modules'))
from axismeld import custom_axis, hotbox_catalog, hotbox_runtime, mask_menu, tool_actions
from axismeld.commands import COMMANDS, baseline_bindings
from axismeld.tool_hotbox import ANGLE_OPTIONS


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


class ToolHotboxTest(unittest.TestCase):
    def test_tool_roots_are_reachable_with_verified_move_directions(self):
        menus = hotbox_catalog.default_catalog()
        nodes = {n['id']: n for n in walk(menus)}
        for tool in ('select', 'move', 'rotate', 'scale'):
            self.assertIn('tools.' + tool, tuple(nodes))
        self.assertEqual({n['direction']: n['label'] for n in nodes['tools.move']['children']},
                         {'W': 'World', 'NW': 'Object', 'NE': 'Component',
                          'SE': 'Keep Spacing (X Grid)', 'N': 'Symmetry', 'S': 'Select',
                          'E': 'Snap', 'SW': 'Axis'})
        self.assertEqual(nodes['tools.move.spacing']['command'], 'transform.keep_spacing')
        self.assertLessEqual(len(nodes), hotbox_runtime.MAX_NODES)
        self.assertEqual(len(menus), 21)
        self.assertEqual(menus[4]['id'], 'context.modeling_object_menu')
        self.assertEqual(menus[5]['id'], 'context.create_menu')
        self.assertEqual(menus[-3]['id'], 'tools.move.snap_menu')
        self.assertEqual(menus[-2]['id'], 'context.convert_menu')
        self.assertEqual(menus[-1]['id'], 'internal')

    def test_other_tool_slots_match_maya_2026_and_placeholders_never_dispatch(self):
        nodes = {n['id']: n for n in walk(hotbox_catalog.default_catalog())}
        for tool, expected in {
            'select': {'N': 'Symmetry', 'E': 'Lasso', 'S': 'Select', 'W': 'Paint Select'},
            'rotate': {'N': 'Symmetry', 'NE': 'Component', 'E': 'Gimbal',
                       'SE': 'Affect Rotate', 'S': 'Select', 'SW': 'Custom',
                       'W': 'World', 'NW': 'Object'},
            'scale': {'N': 'Symmetry', 'NE': 'Component', 'E': 'Affect Scale',
                      'SE': 'Relative Scale Factor (This View)', 'S': 'Select', 'SW': 'Axis',
                      'W': 'World', 'NW': 'Object'},
        }.items():
            self.assertEqual({n['direction']: n['label'] for n in nodes['tools.' + tool]['children']}, expected)
        self.assertEqual(nodes['tools.rotate.discrete']['command'], 'tool_snap.rotate')
        self.assertEqual(nodes['tools.scale.discrete']['command'], 'tool_snap.scale')
        self.assertEqual(nodes['tools.scale.relative']['command'], 'tool_snap.scale_relative')
        # Only persistent tool selections, Clear and named orientations can be replayed.
        replayable = {'selection.clear', 'selection.marquee', 'selection.paint', 'selection.lasso',
                      'selection.control_points',
                      *(f'orientation.{tool}.{axis}' for tool in ('move', 'rotate', 'scale')
                        for axis in ('world', 'object', 'normal', 'gimbal')),
                      'orientation.move.parent', 'orientation.scale.parent'}
        local = {*tool_actions.COMMANDS, *custom_axis.COMMANDS, *mask_menu.COMMANDS, ANGLE_OPTIONS}
        mask_gaps = {
            'tools.component_mask.parameters.subdiv': 'Subdivision previews have no separate component domain',
            'tools.polygon_mask.uvs': 'UV selection is unavailable in this 3D marking menu',
        }
        for key in mask_gaps:
            self.assertEqual(nodes[key]['kind'], 'disabled')
        bindings = baseline_bindings()
        seen = set()
        for node in nodes.values():
            if not node['id'].startswith('tools.'):
                continue
            if node['kind'] == 'disabled':
                self.assertFalse(node['enabled'])
                self.assertEqual(node['command'], '')
                if node['id'] in mask_gaps:
                    self.assertEqual(node['reason'], mask_gaps[node['id']])
                else:
                    self.assertRegex(node['reason'], r'^M1-P0[1-9]:')
            elif node['kind'] == 'command':
                command = node['command']
                seen.add(command)
                if command in local and command != 'selection.soft':
                    self.assertNotIn(command, bindings)
                else:
                    self.assertIn(command, COMMANDS)
                self.assertIn(command, hotbox_runtime.SUPPORTED_COMMANDS)
                self.assertEqual(hotbox_catalog.command_policy(command), (True, command in replayable), command)
                if command.startswith(('orientation.', 'selection.marquee', 'selection.paint', 'selection.lasso')):
                    self.assertNotIn(command, bindings)
                elif command == 'selection.clear':
                    self.assertEqual(bindings[command]['type'], 'D')
                    self.assertTrue(bindings[command]['alt'])
                elif command == 'selection.soft':
                    self.assertEqual(bindings[command]['type'], 'B')
        self.assertLessEqual(replayable, seen)
        for tool in ('move', 'scale'):
            for suffix, direction, mode in (('rotation', 'NE', 'gimbal'), ('parent', 'W', 'parent')):
                item = nodes[f'tools.{tool}.axis.{suffix}']
                self.assertEqual((item['direction'], item['command']), (direction, f'orientation.{tool}.{mode}'))

    def test_tool_settings_are_plain_final_rows_only_on_transform_companions(self):
        nodes = {n['id']: n for n in walk(hotbox_catalog.default_catalog())}
        command = 'view.tool_settings'
        self.assertEqual({n['id'] for n in nodes.values() if n['command'] == command},
                         {f'tools.{tool}_menu.options' for tool in ('move', 'rotate', 'scale')})
        for tool in ('move', 'rotate', 'scale'):
            menu = f'tools.{tool}_menu'
            self.assertEqual(nodes[menu]['children'][-1], {
                'id': menu + '.options', 'label': tool.title() + ' Options', 'kind': 'command',
                'command': command, 'enabled': True, 'reason': '', 'children': [],
            })
        self.assertNotIn(command, baseline_bindings())
        self.assertEqual(hotbox_catalog.command_policy(command), (True, False))
        snap = hotbox_runtime.make_snapshot(generation=1)
        for change in ('wrong_source', 'wrong_command', 'extra_options'):
            bad = copy.deepcopy(snap)
            rows = {n['id']: n for n in walk(bad['menus'])}
            move = rows['tools.move_menu.options']
            if change == 'wrong_source':
                rows['tools.select.lasso']['command'] = command
            elif change == 'wrong_command':
                move['command'] = 'view.frame_all'
            else:
                move['children'] = [dict(move, id=move['id'] + '.options', command='view.frame_all')]
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'tool settings'):
                hotbox_runtime.serialize_snapshot(bad)

    def test_optional_metadata_round_trip_and_strict_placement(self):
        snap = hotbox_runtime.make_snapshot(generation=1)
        parent = snap['menus'][0]['children'][3]
        parent['presentation'] = 'radial'
        parent['children'] = [child for child in parent['children'] if child['kind'] == 'command'][:3]
        for child, direction in zip(parent['children'], ('N', 'E', 'S')):
            child['direction'] = direction
        hotbox_runtime.serialize_snapshot(snap)
        for change in ('invalid', 'duplicate', 'list', 'root', 'command'):
            bad = copy.deepcopy(snap)
            p = bad['menus'][0]['children'][3]
            if change == 'invalid':
                p['children'][0]['direction'] = 'UP'
            elif change == 'duplicate':
                p['children'][2]['direction'] = 'N'
            elif change == 'list':
                p['presentation'] = 'list'
            elif change == 'root':
                bad['menus'][0]['direction'] = 'N'
            else:
                p['children'][0]['presentation'] = 'list'
            with self.subTest(change=change), self.assertRaises(ValueError):
                hotbox_runtime.serialize_snapshot(bad)

    def test_nested_marking_choices_preserve_maya_slots_and_native_commands(self):
        nodes = {n['id']: n for n in walk(hotbox_catalog.default_catalog())}
        for tool in ('select', 'move', 'rotate', 'scale'):
            p = 'tools.' + tool
            select = nodes[p + '.select']
            self.assertEqual(select['presentation'], 'radial')
            self.assertEqual({n['direction']: n['label'] for n in select['children']},
                             {'N': 'Preselection Highlight', 'NE': 'Highlight Nearest Component',
                              'E': 'Highlight Backfaces', 'SE': 'Pick Nearest Asset Object',
                              'S': 'Soft Select', 'SW': 'Clear Selection',
                              'W': 'Camera-Based Selection', 'NW': 'Marquee'})
            self.assertEqual(nodes[p + '.select.clear']['command'], 'selection.clear')
            self.assertEqual(nodes[p + '.select.container']['command'], 'selection.pick_asset')
            self.assertEqual(nodes[p + '.select.soft']['presentation'], 'radial')
            self.assertEqual(nodes[p + '.symmetry']['presentation'], 'radial')
        for tool in ('move', 'rotate', 'scale'):
            p = 'tools.' + tool
            self.assertEqual(nodes[p + '.world']['command'], f'orientation.{tool}.world')
            self.assertEqual(nodes[p + '.object']['command'], f'orientation.{tool}.object')
            # Recent Commands and keymap labels consume command metadata, not menu labels.
            self.assertEqual(COMMANDS[f'orientation.{tool}.world'].label, 'Global')
            self.assertEqual(COMMANDS[f'orientation.{tool}.object'].label, 'Local')
            self.assertEqual(nodes[p + '.axis']['presentation'], 'radial')
        self.assertEqual(nodes['tools.move.axis.custom']['presentation'], 'radial')
        self.assertEqual(nodes['tools.move.snap']['presentation'], 'radial')
        # Whole expanded tree must survive the real serializer, not only its builder.
        hotbox_runtime.serialize_snapshot(hotbox_runtime.make_snapshot(generation=2))

    def test_radial_child_requires_direction(self):
        snap = hotbox_runtime.make_snapshot(generation=1)
        nodes = {n['id']: n for n in walk(snap['menus'])}
        del nodes['tools.move.symmetry']['direction']
        with self.assertRaises(ValueError):
            hotbox_runtime.serialize_snapshot(snap)

    def test_legacy_snapshot_without_metadata_is_accepted(self):
        snap = hotbox_runtime.make_snapshot(generation=1)
        # Exercise the canonical four-group form with all four tool trees and no zone references.
        nodes = {node['id']: node for node in walk(snap['menus'])}
        snap['settings'].pop('zone_buttons', None)
        snap['menus'] = [nodes[key] for key in ('common', 'pane', 'center', 'modeling')]
        nodes['common.select']['children'].append(nodes['tools.select'])
        nodes['common.modify']['children'].extend(nodes['tools.' + tool] for tool in ('move', 'rotate', 'scale'))
        for node in walk(snap['menus']):
            node.pop('direction', None)
            node.pop('presentation', None)
        self.assertEqual(json.loads(hotbox_runtime.serialize_snapshot(snap))['menus'], snap['menus'])

    def test_complete_catalog_accepts_omitted_optional_layout_metadata(self):
        snap = hotbox_runtime.make_snapshot(generation=1)
        # Masks have fixed directional paths. Preserve UVs and viewport snap toggles
        # require list parents. All other metadata remains optional in the full catalog.
        required_lists = {'tools.move_menu', 'tools.rotate_menu', 'tools.scale_menu', 'tools.move.snap_menu'}
        for node in walk(snap['menus']):
            if node['id'].startswith(('tools.component_mask', 'tools.polygon_mask')):
                continue
            node.pop('direction', None)
            if node['id'] not in required_lists:
                node.pop('presentation', None)
        self.assertEqual(json.loads(hotbox_runtime.serialize_snapshot(snap))['menus'], snap['menus'])

    def test_modern_controls_require_their_authored_parent_layout(self):
        for identifier, message in (
                ('tools.move_menu', 'Preserve UVs'), ('tools.rotate_menu', 'Preserve UVs'),
                ('tools.scale_menu', 'Preserve UVs'), ('tools.move.snap_menu', 'viewport snap toggle'),
                ('tools.polygon_mask', 'selection mask row')):
            with self.subTest(identifier=identifier):
                snap = hotbox_runtime.make_snapshot(generation=1)
                parent = next(n for n in walk(snap['menus']) if n['id'] == identifier)
                del parent['presentation']
                with self.assertRaisesRegex(ValueError, message):
                    hotbox_runtime.serialize_snapshot(snap)


if __name__ == '__main__':
    unittest.main()
