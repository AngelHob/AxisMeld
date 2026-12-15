# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent inventories from Maya 2026 MEL and resources/MayaStrings."""
from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'modules'))
from axismeld import hotbox_catalog, tool_hotbox, translations


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


class ToolContentTest(unittest.TestCase):
    def setUp(self):
        self.nodes = {n['id']: n for n in walk(hotbox_catalog.default_catalog())}

    def labels(self, identifier):
        return [n['label'] if n['kind'] != 'separator' else '|'
                for n in self.nodes[identifier]['children']]

    def test_native_lower_lists_in_exact_order(self):
        constraints = ['Selection Constraints', 'Transform Constraints']
        common = constraints + ['|', 'Shift Extrude', 'Shift Duplicate', '|']
        expected = {
            'select': constraints,
            'move': common + ['Preserve UVs', 'Preserve Children', 'Tweak Mode',
                              'Update Triad', '|', 'Move Options'],
            'rotate': common + ['Rotate Center', 'Free Rotate', 'Preserve UVs',
                                'Preserve Children', 'Tweak Mode', 'Relative', '|', 'Rotate Options'],
            'scale': common + ['Scale Center', 'Prevent Negative Scale', 'Preserve UVs',
                               'Preserve Children', 'Tweak Mode', '|', 'Scale Options'],
        }
        for tool, labels in expected.items():
            with self.subTest(tool=tool):
                self.assertEqual(self.labels('tools.' + tool + '_menu'), labels)
                self.assertEqual(self.labels('tools.' + tool + '.select_menu'),
                                 ['Automatic Camera-Based Selection'])

    def test_constraints_and_centers_are_complete(self):
        for tool in ('select', 'move', 'rotate', 'scale'):
            p = 'tools.' + tool + '_menu'
            self.assertEqual(self.labels(p + '.selection_constraints'),
                             ['Off', 'Angle', 'Border', 'Edge Loop', 'Edge Ring', 'Shell', 'UV Edge Loop'])
            self.assertEqual(self.labels(p + '.transform_constraints'),
                             ['Off', 'Edge Slide', 'Surface Slide', '|', 'Along Normals'])
        self.assertEqual(self.labels('tools.rotate_menu.center'), ['Default', 'Object', 'Manip', 'Selection'])
        self.assertEqual(self.labels('tools.scale_menu.center'), ['Default', 'Object', 'Manip'])

    def test_exact_labels_without_replacing_existing_direction_commands(self):
        expected = {
            'select': {'N': 'Symmetry', 'S': 'Select', 'W': 'Paint Select', 'E': 'Lasso'},
            'move': {'N': 'Symmetry', 'S': 'Select', 'W': 'World', 'NW': 'Object',
                     'NE': 'Component', 'SW': 'Axis', 'E': 'Snap', 'SE': 'Keep Spacing'},
            'rotate': {'N': 'Symmetry', 'S': 'Select', 'W': 'World', 'NW': 'Object',
                       'NE': 'Component', 'SW': 'Custom', 'E': 'Gimbal', 'SE': 'Discrete Rotate'},
            'scale': {'N': 'Symmetry', 'S': 'Select', 'W': 'World', 'NW': 'Object',
                      'NE': 'Component', 'SW': 'Axis', 'E': 'Snap Scale', 'SE': 'Relative'},
        }
        for tool, labels in expected.items():
            self.assertEqual({n['direction']: n['label'] for n in self.nodes['tools.' + tool]['children']}, labels)
            self.assertEqual({n['direction']: n['label']
                              for n in self.nodes['tools.' + tool + '.select']['children']},
                             {'N': 'Preselection Highlight', 'NE': 'Highlight Nearest Component',
                              'E': 'Highlight Backfaces', 'SE': 'Asset Centric', 'NW': 'Marquee',
                              'W': 'Camera-Based Selection', 'SW': 'Clear Selection', 'S': 'Soft Select'})
            self.assertEqual(self.labels('tools.' + tool + '.symmetry'),
                             ['Symmetry', 'World', 'Object', 'Topology', 'X Axis', 'Y Axis', 'Z Axis'])
            self.assertEqual(self.labels('tools.' + tool + '.select.soft'),
                             ['Object', 'Soft Select', 'Volume', 'Surface', 'Global', 'Color Feedback'])
        for tool in ('move', 'rotate', 'scale'):
            for name in ('world', 'object', 'normal'):
                self.assertEqual(self.nodes[f'tools.{tool}.{name}']['command'], f'orientation.{tool}.{name}')
        self.assertEqual(self.nodes['tools.select.select.camera']['kind'], 'disabled')
        self.assertEqual(self.nodes['tools.move.spacing']['kind'], 'disabled')
        self.assertEqual({n['direction'] for n in self.nodes['tools.move.snap']['children']}, {'E', 'SE', 'SW'})
        self.assertNotIn('tools.move.snap.relative', self.nodes)
        for tool in ('move', 'rotate', 'scale'):
            self.assertEqual(self.nodes[f'common.modify.view_orientations.{tool}']['command'],
                             f'orientation.{tool}.view')

    def test_q_constraints_have_independent_disabled_states(self):
        for suffix, expected in (('selection_constraints', ['radio'] * 7),
                                 ('transform_constraints', ['radio'] * 3 + ['checkbox'])):
            parent = self.nodes['tools.select_menu.' + suffix]
            self.assertEqual(parent['presentation'], 'list')
            self.assertTrue(parent['enabled'])
            choices = [n for n in parent['children'] if n['kind'] != 'separator']
            self.assertEqual([n['indicator'] for n in choices], expected)
            for node in choices:
                self.assertEqual((node['kind'], node['enabled'], node['command'], node['checked']),
                                 ('disabled', False, '', False))
        for retired in ('tools.select.drag', 'tools.select.camera', 'tools.select_menu.automatic'):
            self.assertNotIn(retired, tool_hotbox.UNAVAILABLE_INDICATORS)

    def test_snap_relative_mode_is_a_nonradial_child_list(self):
        # Maya2026 translateMarkingMenuImpl.mel:133-138 has no radialPosition.
        self.assertEqual(self.labels('tools.move.snap_menu'), ['Relative Mode'])
        item = self.nodes['tools.move.snap_menu']['children'][0]
        self.assertEqual(item['id'], 'tools.move.snap_menu.relative')
        self.assertNotIn('direction', item)
        self.assertFalse(item['children'])
        self.assertEqual((item['kind'], item['enabled'], item['command'],
                          item['indicator'], item['checked']), ('disabled', False, '', 'checkbox', False))
        self.assertNotIn('tools.move.snap.relative', tool_hotbox.UNAVAILABLE_INDICATORS)

    def test_exact_companion_and_unavailable_state_contract(self):
        expected = {f'tools.{name}': f'tools.{name}_menu' for name in ('select', 'move', 'rotate', 'scale')}
        expected.update({f'tools.{name}.select': f'tools.{name}.select_menu'
                         for name in ('select', 'move', 'rotate', 'scale')})
        expected['tools.move.snap'] = 'tools.move.snap_menu'
        self.assertEqual(tool_hotbox.COMPANION_ROOTS, expected)
        for identifier in expected.values():
            self.assertEqual(self.nodes[identifier]['presentation'], 'list')
        actual = {n['id']: n['indicator'] for n in self.nodes.values()
                  if n['id'].startswith('tools.') and n.get('indicator')}
        self.assertEqual(actual, tool_hotbox.UNAVAILABLE_INDICATORS)
        self.assertTrue(actual)
        for identifier in actual:
            n = self.nodes[identifier]
            self.assertEqual((n['kind'], n['enabled'], n['command'], n['checked']),
                             ('disabled', False, '', False))
            self.assertTrue(n['reason'])
        self.assertFalse(any(n['id'].endswith('.options') and n['children']
                             for n in self.nodes.values() if n['id'].startswith('tools.')))
        for tool in ('move', 'scale'):
            p = f'tools.{tool}.axis'
            self.assertEqual(self.labels(p), ['Normal', 'Parent', 'Along Rotation Axis', 'Live Object Axis', 'Custom'])
            self.assertNotIn(p + '.tool', self.nodes)
        for p in ('tools.move.axis.custom', 'tools.scale.axis.custom', 'tools.rotate.axis'):
            self.assertEqual(self.labels(p), ['Custom', 'Set to Component', 'Set To Point',
                                             'Set To Edge', 'Set To Face', 'Set To Object', 'Reset'])
            self.assertEqual(self.nodes[p + '.custom']['indicator'], 'checkbox')

    def test_every_disabled_tool_item_has_its_documented_plan_and_translation(self):
        # Section 4 of 2026-09-11-tool-marking-menus.md. Enumerate the planned
        # branches independently of the reason lookup and translated captions.
        expected = {}
        def group(plan, *parents):
            for parent in parents:
                for item in walk((self.nodes[parent],)):
                    if item['kind'] == 'disabled':
                        self.assertNotIn(item['id'], expected)
                        expected[item['id']] = plan

        for tool in ('select', 'move', 'rotate', 'scale'):
            root = 'tools.' + tool
            menu = root + '_menu.'
            group('M1-P01', root + '.symmetry')
            group('M1-P03', root + '.select.camera', root + '.select_menu.automatic')
            group('M1-P07', *(root + '.select.' + name for name in
                              ('options', 'closest', 'backfaces', 'container', 'soft')))
            group('M1-P08', menu + 'transform_constraints',
                  *(menu + 'selection_constraints.' + name for name in
                    ('off', 'angle', 'border', 'loop', 'ring', 'shell')))
            group('M1-P09', menu + 'selection_constraints.uv_loop')
            if tool != 'select':
                group('M1-P06', root + '.axis')
                group('M1-P08', *(menu + name for name in
                                  ('extrude', 'duplicate', 'preserve_children', 'tweak')))
                group('M1-P09', menu + 'preserve_uv')
        group('M1-P04', 'tools.move.spacing')
        group('M1-P05', 'tools.move.snap', 'tools.move.snap_menu', 'tools.rotate.discrete',
              'tools.rotate_menu.relative', 'tools.scale.discrete', 'tools.scale.relative')
        group('M1-P08', 'tools.move_menu.update_triad', 'tools.rotate_menu.center',
              'tools.rotate_menu.free_rotate', 'tools.scale_menu.center', 'tools.scale_menu.negative')
        self.assertEqual(Counter(expected.values()), {
            'M1-P01': 28, 'M1-P03': 8, 'M1-P04': 1, 'M1-P05': 8,
            'M1-P06': 29, 'M1-P07': 40, 'M1-P08': 62, 'M1-P09': 7})
        actual = {key: node['reason'] for key, node in self.nodes.items()
                  if key.startswith('tools.') and node['kind'] == 'disabled'}
        self.assertEqual(set(actual), set(expected))
        for key, plan in expected.items():
            with self.subTest(item=key):
                reason = actual[key]
                self.assertTrue(reason.startswith(plan + ': '), reason)
                translated = translations.ZH_HANS[reason]
                self.assertTrue(translated.startswith(plan + '：'), translated)
                self.assertRegex(translated, r'[\u4e00-\u9fff]')
                self.assertNotIn(reason, {'M1-P08: Maya state not adapted', 'M1-P08: Maya tool adapter pending'})

    def test_tool_reasons_explain_distinct_settings_in_both_languages(self):
        for key, english, chinese in (
                ('tools.move.spacing', 'spacing', '间距'),
                ('tools.select.select.camera', 'camera', '摄影机'),
                ('tools.rotate.axis.reset', 'axis', '轴'),
                ('tools.select.select.soft.toggle', 'soft selection', '软选择'),
                ('tools.rotate_menu.preserve_uv', 'UV', '保持 UV'),
                ('tools.scale_menu.selection_constraints.uv_loop', 'UV', 'UV 循环边'),
                ('tools.move_menu.extrude', 'extrusion', '挤出'),
                ('tools.move_menu.duplicate', 'duplication', '复制')):
            with self.subTest(item=key):
                reason = self.nodes[key]['reason']
                self.assertIn(english.lower(), reason.lower())
                self.assertIn(chinese, translations.ZH_HANS[reason])

    def test_controls_inventory_and_views_style_are_separate(self):
        self.assertEqual(self.labels('center.controls'),
                         ['Show Modeling', 'Show Rigging', 'Show Animation', 'Show FX',
                          'Show All', 'Hide All', 'Show Rendering', 'Show Common Menus',
                          'Show Pane Specific Menus', 'Show Custom Menu Set Menus',
                          'Set Transparency', 'Hotbox Style', '|', 'Window Options'])
        self.assertIn('center.controls.buttons',
                      {n['id'] for n in self.nodes['internal.blender']['children']})
        self.assertEqual(self.nodes['center.controls.buttons']['label'],
                         'AxisMeld Center Mouse Buttons')
        for domain in ('modeling', 'rigging', 'animation', 'fx', 'rendering'):
            title = 'FX' if domain == 'fx' else domain.title()
            self.assertEqual(self.labels('center.controls.' + domain),
                             [title + ' Only', 'Show/Hide ' + title])
        style = ['Zones and Menu Rows', 'Zones Only', 'Center Zone Only']
        self.assertEqual(self.labels('views.style'), style)
        self.assertEqual(self.labels('center.controls.style'), style + ['|', 'Center Zone RMB Popups'])
        self.assertEqual(self.labels('center.controls.window'), ['Show Main Menubar', 'Show Pane Menubars'])
        self.assertEqual(self.labels('center.controls.transparency'), ['0%', '25%', '50%', '75%', '100%'])
        self.assertEqual(self.nodes['views.side']['label'], 'Side View')
        self.assertNotIn('views.camera', self.nodes)
        actual = {n['id']: n['indicator'] for n in self.nodes.values()
                  if n['id'].startswith('center.controls.') and n.get('indicator')}
        self.assertEqual(actual, hotbox_catalog.CONTROL_UNAVAILABLE_INDICATORS)
        self.assertEqual(len(actual), 8)
        for identifier in actual:
            n = self.nodes[identifier]
            self.assertEqual((n['kind'], n['enabled'], n['command'], n['checked']),
                             ('disabled', False, '', False))


if __name__ == '__main__':
    unittest.main()
