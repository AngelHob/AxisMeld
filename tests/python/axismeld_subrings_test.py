# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Audit every direction-to-menu transition. No Blender or active preferences needed."""
import re
import sys
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))

from axismeld import context_hotbox, hotbox_catalog, hotbox_runtime, hotbox_zones, marking_profile
from axismeld.workflows import uv


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


def catalog():
    menus = hotbox_catalog.default_catalog(include_empty_rmb=True)
    personal = marking_profile.default_menus()
    for src, dest in zip(marking_profile.CUSTOM, marking_profile.CUSTOM[1:]):
        personal[src]['actions']['E'] = dest
    hotbox_zones.attach(None, menus, {
        'marking_menus': personal, 'center_buttons': {'LEFTMOUSE': marking_profile.CUSTOM[0]}})
    return menus


def branches():
    for node in walk(catalog()):
        if node.get('presentation') == 'radial':
            for child in node['children']:
                if child['kind'] == 'menu':
                    yield child


def report():
    for child in branches():
        directions = ', '.join(row.get('direction', '') for row in child['children'])
        yield child['id'], child['direction'], directions, '目录'
    for root, rows in uv.RINGS.items():
        for direction, action in rows.items():
            if action.startswith(':'):
                yield 'UV Editor / ' + root + ' / ' + action[1:], direction, ', '.join(uv.RINGS[action[1:]]), '目录'
    native = ROOT / 'source/blender/editors/space_view3d'
    mesh = (native / 'view3d_axismeld_mesh_menus.cc').read_text(encoding='utf8')
    for key, direction in re.findall(r'\{"(tools\.[^"]+)", "([NESW]+)", [^\n]+Action::Branch\}', mesh):
        yield key, direction, ', '.join(re.findall(r'\{"' + re.escape(key) + r'\.[^"]+", "([NESW]+)"', mesh)), '源码'
    for key, direction in (('tools.crease.sets', 'N'), ('tools.loopcut.count', 'SE'),
                           ('tools.offset_loop.amount', 'SE')):
        yield key, direction, '依当前工具参数', '源码'


class Subrings(unittest.TestCase):
    def test_maya_workspace_rows_parse_in_every_hotbox(self):
        from axismeld.workflows.workspaces import WORKSPACE_COMMANDS
        model = ROOT / 'source/blender/editors/space_view3d/view3d_axismeld_hotbox_model.cc'
        native = set(re.findall(r'"(workspace\.[a-z0-9_]+)"', model.read_text('utf8')))
        self.assertFalse(set(WORKSPACE_COMMANDS) - native)

    def test_radial_submenus(self):
        rings = list(branches())
        self.assertGreaterEqual(len(rings), 42)
        for item in rings:
            with self.subTest(id=item['id']):
                self.assertEqual(item.get('presentation'), 'radial')
                directions = [child['direction'] for child in item['children']]
                self.assertTrue(directions)
                self.assertEqual(len(directions), len(set(directions)))
                self.assertTrue(set(directions) <= set(marking_profile.DIRECTIONS))
        self.assertTrue({'context.components.uv', 'context.convert.uv', 'context.modeling_object.normals',
                         'context.modeling_edge.normals', 'zone.east.attributes', 'zone.custom1.E.E.E'}
                        <= {item['id'] for item in rings})

    def test_uv_editor_radials_and_native_sources(self):
        for source, turn, destinations, kind in report():
            self.assertIn(turn, marking_profile.DIRECTIONS, source)
            self.assertTrue(destinations, source)
        paths = {name for name, _, _, kind in report() if kind == '源码'}
        self.assertTrue({'tools.bevel.segments', 'tools.bevel.miter', 'tools.append.uv', 'tools.append.limit',
                         'tools.append.divisions', 'tools.crease.sets', 'tools.loopcut.count',
                         'tools.offset_loop.amount'} <= paths)

    def test_uv_commands_are_pinned_to_rows(self):
        snapshot = hotbox_runtime.make_snapshot(generation=1)
        rows = {node['id']: node for node in walk(snapshot['menus'])}
        hotbox_runtime.serialize_snapshot(snapshot)
        for key in context_hotbox.UV_ROWS:
            self.assertEqual(rows[key]['command'], key)
            self.assertEqual(hotbox_runtime.dispatch(None, key), {'CANCELLED'})
            rows[key]['command'] = 'selection.clear'
            with self.assertRaises(ValueError):
                hotbox_runtime.serialize_snapshot(snapshot)
            rows[key]['command'] = key


if __name__ == '__main__':
    if '--table' in sys.argv:
        for row in report():
            print('| ' + ' | '.join(row) + ' |')
    else:
        unittest.main()
