# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Current-mode Space tools and secondary ring placement, without a UI."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import hotbox_catalog as catalog, hotbox_runtime as runtime, toolbox_tools as tools


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


class ModeTools(unittest.TestCase):
    def setUp(self):
        self.ctx = NS(area=NS(type='VIEW_3D'), region=NS(type='WINDOW', width=1400), mode='EDIT_MESH',
                      preferences=NS(system=NS(ui_scale=1)),
                      workspace=NS(tools=NS(from_space_view3d_mode=lambda *a, **kw: NS(idname='addon.tool'))))
        self.tools = [('builtin.move', 'Move'), ('builtin.bevel', 'Bevel'), ('addon.tool', 'Test Tool')]
        layout = NS(_toolbox_origin=lambda ctx: (ctx, ctx.mode), _toolbox_fixed={'builtin.move'},
                    _toolbox_catalog=lambda ctx: self.tools)
        self.enterContext(patch.dict(sys.modules, {'bl_ui': NS(space_axismeld_layout=layout)}))

    def test_live_registered_items_and_stale_dispatch(self):
        doc = runtime.make_snapshot(generation=1)
        node = tools.insert_mode_menu(self.ctx, doc['menus'])
        runtime.serialize_snapshot(doc)
        pane = next(n for n in doc['menus'] if n['id'] == 'pane')
        self.assertIs(pane['children'][-1], node)
        self.assertEqual([n['label'] for n in node['children']],
                         ['Search Tools in Current Mode', 'Bevel', 'Test Tool'])
        plugin = node['children'][-1]
        self.assertTrue(plugin['checked'])
        self.assertEqual(tools.resolve_mode_tool(self.ctx, plugin['command']), ('EDIT_MESH', 'addon.tool'))
        self.ctx.mode = 'OBJECT'
        self.assertIsNone(tools.resolve_mode_tool(self.ctx, plugin['command']))
        self.ctx.mode = 'EDIT_MESH'
        self.tools.pop()
        self.assertIsNone(tools.resolve_mode_tool(self.ctx, plugin['command']))
        plugin['command'] = 'object.delete'
        with self.assertRaises(ValueError):
            runtime.serialize_snapshot(doc)

    def test_narrow_and_long_catalog_search(self):
        self.ctx.region.width = 560
        self.tools.extend((f'addon.{i}', 'A' * 250) for i in range(200))
        doc = runtime.make_snapshot(generation=2)
        node = tools.insert_mode_menu(self.ctx, doc['menus'])
        runtime.serialize_snapshot(doc)
        panel = next(n for n in walk(doc['menus']) if n['id'] == 'pane.panels')
        self.assertIs(panel['children'][0], node)
        self.assertEqual(len(node['children']), 129)
        self.assertEqual(tools.resolve_mode_tool(self.ctx, node['children'][0]['command']), ('EDIT_MESH', ''))
        panel['children'].append(node['children'].pop())
        with self.assertRaises(ValueError):
            runtime.serialize_snapshot(doc)

    def test_all_secondary_radial_nodes(self):
        menus = catalog.default_catalog()
        secondary = [child for parent in walk(menus) if parent.get('presentation') == 'radial'
                     for child in parent['children'] if child['kind'] == 'menu']
        ordinary = [n for n in secondary if n.get('presentation') != 'radial']
        self.assertEqual([n['id'] for n in ordinary], ['context.components.uv'])
        self.assertTrue(all(not child['enabled'] for child in ordinary[0]['children']))
        for node in secondary:
            if node not in ordinary:
                directions = [c['direction'] for c in node['children']]
                self.assertEqual(len(directions), len(set(directions)), node['id'])
        for root in ('vertex', 'edge', 'face', 'object'):
            node = next(n for n in secondary if n['id'] == 'context.modeling_' + root + '.normals')
            self.assertEqual({c['direction'] for c in node['children']}, {'NE', 'E', 'SE', 'S'})
            if root in {'edge', 'object'}:
                angle = next(n for n in node['children'] if n['direction'] == 'E')
                self.assertEqual(angle['children'][0]['label'], 'Options')


if __name__ == '__main__':
    unittest.main()
