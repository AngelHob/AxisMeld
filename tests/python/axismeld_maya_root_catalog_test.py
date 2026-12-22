# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Compare the serialized AxisMeld catalog with the captured Maya 2026.2 press roots."""
import json
from pathlib import Path
import sys
from typing import NamedTuple
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import hotbox_catalog, hotbox_runtime

ARCHIVE = ROOT / 'docs/reference/2026-11-24-mwk-maya/catalog.json'
TOOLS = {'12-w-first-lmb': 'tools.move', '12-e-first-lmb': 'tools.rotate', '12-r-first-lmb': 'tools.scale'}
MODELING = {'18-create-shift-rmb': 'context.create', '19-object-shift-rmb': 'context.modeling_object',
            '20-face-shift-rmb': 'context.modeling_face'}
MESH_RMB = ('16-unselected-hit-rmb', '17-selected-blank-rmb')


class Item(NamedTuple):
    label: str
    submenu: bool = False
    options: bool = False


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


class MayaRootCatalogTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        menus = json.loads(ARCHIVE.read_text(encoding='utf-8'))['menus']
        cls.native = {menu['case']: menu['native'] for menu in menus}
        if len(cls.native) != len(menus):
            raise AssertionError('Duplicate Maya capture case')
        snapshot = hotbox_runtime.make_snapshot(generation=1)
        serialized = json.loads(hotbox_runtime.serialize_snapshot(snapshot))
        cls.nodes = {node['id']: node for node in walk(serialized['menus'])}

    def native_root(self, case):
        # Keep radial placements separate from the ordered list. An option box
        # belongs to the immediately preceding body in the original mixed stream.
        ring, rows = {}, []
        sequence = self.native[case]['root_sequence']
        for index, row in enumerate(sequence):
            direction = row['direction']
            if row['option_box']:
                self.assertGreater(index, 0)
                body = sequence[index - 1]
                self.assertFalse(body['divider'] or body['option_box'] or body['submenu'])
                self.assertEqual(body['direction'], direction)
                continue
            if row['divider']:
                self.assertIsNone(direction)
                rows.append(None)
                continue
            options = index + 1 < len(sequence) and sequence[index + 1]['option_box']
            item = Item(row['label'], row['submenu'], options)
            if direction is None:
                rows.append(item)
            else:
                self.assertNotIn(direction, ring)
                ring[direction] = item
        return ring, rows

    def axis_item(self, node):
        if node['kind'] == 'separator':
            return None
        if node['kind'] == 'menu':
            # Menu descendants named ".options" can be ordinary radial actions.
            return Item(node['label'], submenu=True)
        if node['children']:
            option, = node['children']
            self.assertEqual(option['id'], node['id'] + '.options')
            self.assertEqual(option['label'], 'Options')
            self.assertIn(option['kind'], {'disabled', 'command'})
            self.assertFalse(option['children'])
        return Item(node['label'], options=bool(node['children']))

    def check_root(self, case, root, companion):
        ring, rows = self.native_root(case)
        # Keep the Maya captures literal. Pin the few different radial actions to
        # their directions and compare the ordered rows including every option cell.
        radial = {
            '12-w-first-lmb': {'SE': ('Keep Spacing', 'Keep Spacing (X Grid)')},
            '12-e-first-lmb': {'SE': ('Discrete Rotate', 'Affect Rotate')},
            '12-r-first-lmb': {'E': ('Snap Scale', 'Affect Scale'),
                               'SE': ('Relative', 'Relative Scale Factor (This View)')},
        }
        for direction, (original, adapted) in radial.get(case, {}).items():
            self.assertEqual(ring[direction], Item(original))
            ring[direction] = Item(adapted)
        labels = {
            '12-e-first-lmb': {
                'Rotate Center': 'Rotate Center (Shared Tool Settings)',
                'Relative': 'Relative Angle (This View)',
            },
            '12-r-first-lmb': {
                'Scale Center': 'Scale Center (Shared Tool Settings)',
                'Prevent Negative Scale': 'Prevent Flip While Scaling',
            },
            '18-create-shift-rmb': {
                'Spherical Harmonics': 'Spherical Harmonics (Four Waves)',
                'Ultra Shape': 'Ultra Shape (Superformula)',
                'SVG': 'Import SVG…',
            },
            '19-object-shift-rmb': {
                'Unsmooth': 'Unsmooth...',
                'Subdiv Proxy': 'Create Independent Smooth Wire Preview',
                'Project Curve on mesh': 'Curve Shrinkwrap Projection',
                'Split mesh with projected curve': 'Split Mesh with Projected Curve on Copy...',
                'Retopologize': 'Retopologize as Wire Copy',
                'Transfer Vertex Order': 'Transfer Vertex Order to Copy',
            },
            '20-face-shift-rmb': {
                'Assign Invisible Faces': 'Subdivision Hole Copy',
                'Remesh': 'Remesh Selected Faces as Wire Copy...',
                'Mirror': 'Mirror Faces',
            },
        }
        for original, adapted in labels.get(case, {}).items():
            index, = (i for i, item in enumerate(rows) if item and item.label == original)
            rows[index] = rows[index]._replace(label=adapted)
        if case in TOOLS:
            tool = root.removeprefix('tools.')
            self.assertEqual(rows[-1], Item(tool.title() + ' Options'))
            rows.insert(-1, Item(tool.title() + ' Step Snap (This View)'))
            step = self.nodes[companion + '.step']
            self.assertEqual((step['command'], step['indicator']), (f'tool_snap.{tool}_step', 'checkbox'))
        if case == '19-object-shift-rmb':
            self.assertEqual(ring.pop('NW'), Item('Sculpt Tool', options=True))
        if case in MESH_RMB:
            self.assertEqual(self.nodes['context.component_menu.make_live']['command'], 'snap.live_target')
            # Only the captured name is redacted. The native operator replaces
            # this exact placeholder with the target's name before drawing.
            self.assertEqual(rows[0], Item('<object>...'))
            self.assertEqual(self.nodes[companion]['children'][0]['id'], 'context.component_menu.object')
            rows[0] = Item('Object...')
            # Consecutive API dividers form a single visible group boundary.
            self.assertEqual(rows.count(None), 10)
            rows = [item for i, item in enumerate(rows) if item is not None or not i or rows[i - 1] is not None]
            self.assertEqual(rows.count(None), 7)
        self.assertEqual(self.nodes[root]['presentation'], 'radial')
        self.assertEqual(self.nodes[companion]['presentation'], 'list')
        self.assertEqual({n['direction']: self.axis_item(n) for n in self.nodes[root]['children']}, ring)
        self.assertEqual([self.axis_item(n) for n in self.nodes[companion]['children']], rows)

    def test_native_press_inventory_includes_61_independent_options(self):
        self.assertEqual(set(self.native), {*TOOLS, *MODELING, *MESH_RMB, '12-q-first-lmb', '15-empty-rmb'})
        all_rows = []
        for case, native in self.native.items():
            with self.subTest(case=case):
                self.assertEqual(native['status'], 'observed_press_root')
                rows = native['root_sequence']
                self.assertEqual([r['source_index'] for r in rows], list(range(len(rows))))
                all_rows.extend(rows)
        self.assertEqual(len(all_rows), 306)
        bodies = [r for r in all_rows if not r['option_box']]
        self.assertEqual(len(all_rows) - len(bodies), 61)
        self.assertEqual(sum(r['direction'] is not None for r in bodies), 68)
        self.assertEqual(sum(r['direction'] is None for r in bodies), 177)
        self.assertEqual(sum(r['divider'] for r in bodies), 43)

    def test_transform_tool_roots(self):
        for case, root in TOOLS.items():
            with self.subTest(case=case):
                self.check_root(case, root, root + '_menu')

    def test_mesh_under_cursor_and_selected_mesh_fallback(self):
        for selected, case in enumerate(MESH_RMB):
            with self.subTest(case=case):
                self.assertEqual(self.native[case]['selection_count'], selected)
                self.check_root(case, 'context.components', 'context.component_menu')

    def test_creation_object_and_face_shift_rmb(self):
        for case, root in MODELING.items():
            with self.subTest(case=case):
                self.check_root(case, root, root + '_menu')

    def test_disabled_checked_creation_setting(self):
        row, = (r for r in self.native['18-create-shift-rmb']['root_sequence']
                if r['label'] == 'Exit On Completion')
        self.assertEqual((row['enabled']['value'], row['checkbox']['value']), (False, True))
        item = self.nodes['context.create_menu.exit_on_completion']
        # The capture predates interactive creation. AxisMeld has a command
        # whose availability depends on Interactive Creation at runtime.
        self.assertEqual((item['kind'], item['command'], item['enabled'], item['indicator'], item['checked']),
                         ('command', 'mesh.primitive_exit', True, 'checkbox', True))

    def test_missing_adapters_keep_distinct_body_and_options_gaps(self):
        for identifier, label, command in (
                ('context.modeling_object_menu.project_curve', 'Curve Shrinkwrap Projection', 'curve.project_mesh'),
                ('context.modeling_face_menu.invisible', 'Subdivision Hole Copy', 'mesh.subdiv_hole_copy')):
            with self.subTest(identifier=identifier):
                main = self.nodes[identifier]
                self.assertEqual(self.axis_item(main), Item(label, options=True))
                for suffix in ('', '.options'):
                    item = self.nodes[identifier + suffix]
                    self.assertEqual((item['kind'], item['enabled'], item['command']),
                                     ('command', True, command + suffix))

        # For unimplemented pairs both gaps still need distinct explanations.
        for identifier, label in (
                ('context.modeling_object_menu.mapping.planar', 'Planar Map'),
                ('context.modeling_object_menu.mapping.camera', 'Camera-Based Map')):
            with self.subTest(identifier=identifier):
                main = self.nodes[identifier]
                self.assertEqual(self.axis_item(main), Item(label, options=True))
                option = self.nodes[identifier + '.options']
                for item in (main, option):
                    self.assertEqual((item['kind'], item['enabled'], item['command']), ('disabled', False, ''))
                    self.assertTrue(item['reason'])
                self.assertNotEqual(main['reason'], option['reason'])

    def test_q_matches_select_tool_popup_and_keeps_selection_commands_reachable(self):
        self.check_root('12-q-first-lmb', 'tools.select', 'tools.select_menu')
        root = self.nodes['tools.select']
        directions = {n['direction']: n for n in root['children']}
        self.assertTrue(all(n['enabled'] for n in root['children']))
        for direction, suffix in (('W', 'paint'), ('E', 'lasso')):
            self.assertEqual(directions[direction]['id'], 'tools.select.' + suffix)
            self.assertEqual(directions[direction]['command'], 'selection.' + suffix)
        self.assertEqual(directions['N']['id'], 'tools.select.symmetry')
        select = directions['S']
        self.assertEqual(select['id'], 'tools.select.select')
        commands = {n['label']: n['command'] for n in select['children'] if n['enabled']}
        self.assertEqual(commands['Marquee'], 'selection.marquee')
        self.assertEqual(commands['Clear Selection'], 'selection.clear')

    def test_empty_rmb_matches_maya_with_an_explicit_tool_completion_gap(self):
        ring, rows = self.native_root('15-empty-rmb')
        self.assertEqual(ring, {'N': Item('Complete Tool'), 'S': Item('Select All')})
        self.assertFalse(rows)
        native = self.native['15-empty-rmb']
        self.assertEqual((native['context'], native['selection_count']), ('selectSuperContext', 0))
        self.assertTrue(all(r['enabled']['value'] is True for r in native['root_sequence']))

        menus = hotbox_catalog.default_catalog(include_empty_rmb=True)
        settings = dict(hotbox_runtime.DEFAULT_SETTINGS)
        settings.pop('zone_buttons')
        snapshot = hotbox_runtime.make_snapshot(generation=1, menus=menus, settings=settings)
        serialized = json.loads(hotbox_runtime.serialize_snapshot(snapshot))
        nodes = {node['id']: node for node in walk(serialized['menus'])}
        root = nodes['context.empty']
        self.assertIn(root, nodes['internal.marking']['children'])
        self.assertEqual(root['presentation'], 'radial')
        self.assertNotIn('context.empty_menu', nodes)
        self.assertEqual({n['direction']: self.axis_item(n) for n in root['children']}, ring)
        self.assertEqual([n['direction'] for n in root['children']],
                         [r['direction'] for r in native['root_sequence']])
        south, north = root['children']
        self.assertEqual((south['id'], south['kind'], south['enabled'], south['command']),
                         ('context.empty.select_all', 'command', True, 'selection.select_all'))
        self.assertEqual((north['id'], north['kind'], north['enabled'], north['command']),
                         ('context.empty.complete_tool', 'disabled', False, ''))
        self.assertTrue(north['reason'])


if __name__ == '__main__':
    unittest.main()
