# SPDX-License-Identifier: GPL-2.0-or-later
"""Screenshot order and honest capability boundaries for Maya companion alignment."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import hotbox_catalog, hotbox_runtime


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


class MayaCompanionAlignmentTest(unittest.TestCase):
    def test_full_json_preserves_unknown_reasons_at_exact_1mib_boundary(self):
        value = hotbox_runtime.make_snapshot(generation=1)
        node = next(n for n in walk(value['menus']) if n['id']=='common.file')
        node['reason'] = 'x'
        base = len(hotbox_runtime.serialize_snapshot(value).encode('utf-8'))
        node['reason'] = 'x' * (1 + hotbox_runtime.MAX_JSON_BYTES-base)
        payload = hotbox_runtime.serialize_snapshot(value)
        self.assertEqual(len(payload.encode('utf-8')), 1024*1024)
        wire = deepcopy(value)
        self.assertIn('marking_menus', value['settings'])
        del wire['settings']['marking_menus']
        self.assertEqual(json.loads(payload), wire)
        node['reason'] += 'x'
        with self.assertRaisesRegex(ValueError, 'hotbox menu budget'):
            hotbox_runtime.serialize_snapshot(value)

    def test_creation_screenshot_order_grouping_and_options(self):
        nodes = {node['id']: node for node in walk(hotbox_catalog.default_catalog())}
        menu = nodes['context.create_menu']
        self.assertEqual(menu['presentation'], 'list')
        self.assertEqual([n['label'] for n in menu['children'] if n['kind'] != 'separator'], [
            'Platonic Solid', 'Pyramid', 'Prism', 'Pipe', 'Helix', 'Gear', 'Soccer Ball',
            'Super Ellipse', 'Spherical Harmonics (Four Waves)', 'Ultra Shape (Superformula)',
            'Type', 'Import SVG…', 'Quad Draw Tool', 'Interactive Creation', 'Exit On Completion',
            'Polygon Display All'])
        self.assertEqual([i for i, n in enumerate(menu['children']) if n['kind'] == 'separator'], [7, 14, 17])
        shapes = ('platonic', 'pyramid', 'prism', 'pipe', 'helix', 'gear', 'soccer_ball',
                  'super_ellipse', 'spherical_harmonics', 'ultra_shape')
        with_options = {shape: 'mesh.create_' + shape for shape in shapes}
        with_options['quad_draw'] = 'tool.empty_poly_build'
        for suffix, command in with_options.items():
            leaf = nodes['context.create_menu.' + suffix]
            self.assertEqual((leaf['kind'], leaf['enabled'], leaf['command']), ('command', True, command))
            self.check_option(leaf, command + '.options')
        for suffix, command in (('type', 'object.create_text'), ('svg', 'file.import_svg')):
            leaf = nodes['context.create_menu.' + suffix]
            self.assertEqual((leaf['command'], bool(leaf['children'])), (command, False))

    def check_option(self, leaf, command):
        option, = leaf['children']
        self.assertEqual((option['id'], option['kind'], option['enabled'], option['command']),
                         (leaf['id'] + '.options', 'command', True, command))

    def test_creation_radial_options_and_object_22_rows(self):
        nodes = {node['id']: node for node in walk(hotbox_catalog.default_catalog())}
        for leaf in nodes['context.create']['children']:
            self.check_option(leaf, leaf['command'] + '.options')
        root = nodes['context.modeling_object']
        body = {n['id'].split('.')[-1]: n for n in root['children'] if n['kind'] != 'menu' and n['children']}
        options = {'weld': 'tool.mesh_target_weld.options', 'knife': 'tool.mesh_knife.options',
                   'loopcut': 'tool.mesh_loopcut.options', 'append': 'tool.mesh_append.options'}
        self.assertEqual(body.keys(), options.keys())
        for suffix, command in options.items():
            self.check_option(body[suffix], command)
        rows = nodes['context.modeling_object_menu']['children']
        self.assertEqual(sum(n['kind'] != 'separator' for n in rows), 22)

    def test_normals_secondary_ring(self):
        nodes = {node['id']: node for node in walk(hotbox_catalog.default_catalog())}
        normals = nodes['context.modeling_object.normals']
        self.assertEqual((normals['kind'], normals['presentation']), ('menu','radial'))
        self.assertEqual([n['direction'] for n in normals['children']], ['S','SE','E','NE'])
        self.assertEqual([n['label'] for n in normals['children']],
                         ['Toggle Soft Edge Display','Harden Edge','Soften/Harden Edges','Soften Edge'])
        self.assertTrue(all(n['kind']=='command' and n['command'] for n in normals['children']))
        self.assertEqual(normals['children'][2]['children'][0]['id'], normals['id']+'.angle.options')
        self.assertEqual(normals['children'][2]['children'][0]['command'], 'object.modeling_edge_angle_options')

    def test_only_matching_creation_workflow_indicators_are_accepted(self):
        value = hotbox_runtime.make_snapshot(generation=1)
        nodes = {n['id']: n for n in walk(value['menus'])}
        for suffix, command, checked in (('interactive_creation', 'mesh.primitive_interactive', False),
                                         ('exit_on_completion', 'mesh.primitive_exit', True)):
            node = nodes['context.create_menu.' + suffix]
            self.assertEqual((node['kind'], node['enabled'], node['command'], node['indicator'], node['checked']),
                             ('command', True, command, 'checkbox', checked))
        hotbox_runtime.serialize_snapshot(value)
        # Disabled placeholders may occur in older snapshots, but cannot be made actionable as-is.
        legacy = deepcopy(value)
        placeholder = next(n for n in walk(legacy['menus']) if n['id'] == 'context.create_menu.exit_on_completion')
        placeholder.update(kind='disabled', command='', enabled=False)
        hotbox_runtime.validate_snapshot(legacy)
        placeholder['enabled'] = True
        with self.assertRaises(ValueError):
            hotbox_runtime.validate_snapshot(legacy)
        for field, bad in (('id', 'context.create_menu.unknown'), ('indicator', 'radio'),
                           ('command', 'mesh.primitive_interactive'), ('checked', 1)):
            with self.subTest(field=field):
                copy = deepcopy(value)
                node = next(n for n in walk(copy['menus']) if n['id'] == 'context.create_menu.exit_on_completion')
                node[field] = bad
                with self.assertRaises(ValueError):
                    hotbox_runtime.validate_snapshot(copy)


if __name__ == '__main__':
    unittest.main()
