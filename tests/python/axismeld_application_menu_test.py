# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with Python, without a graphics device."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))

from axismeld import application_actions, application_menu as menu, application_subjects
from axismeld.workspace_menu_catalog import build_workspace_menubar


class Menus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = build_workspace_menubar()
        cls.catalog = deepcopy(cls.source)
        cls.roots = menu.install(cls.catalog, (application_actions, application_subjects))
        cls.nodes = {node['id']: node for node in cls.catalog['menus']}

    def test_sets_share_seven_roots_and_help(self):
        self.assertEqual(tuple(self.roots), ('MODELING', 'RIGGING', 'ANIMATION', 'FX', 'RENDERING'))
        for group, roots in self.roots.items():
            self.assertEqual([self.nodes[k]['label'] for k in roots[:7]],
                             ['File', 'Edit', 'Create', 'Select', 'Modify', 'Display', 'Windows'])
            self.assertEqual(roots[-1], 'menubar.help')
            self.assertEqual(len(roots), len(set(roots)))
            for special, owner in [('modeling.uv', 'MODELING'), ('menubar.cache', 'FX'),
                                   ('menubar.arnold', 'RENDERING'), ('menubar.mash', 'FX')]:
                self.assertEqual(special in roots, group == owner)
        self.assertEqual(self.catalog['sets'], self.source['sets'])
        self.assertTrue(set().union(*self.source['sets'].values()) <= set().union(*self.roots.values()))

    def test_every_route_persists(self):
        def leaves(trees):
            for n in trees:
                yield n
                yield from leaves(n.get('children', ()))
                if n.get('options'):
                    yield from leaves([n['options']])
        before = list(leaves(self.source['menus']))
        after = list(leaves(self.catalog['menus']))
        # Only the four deliberately regrouped branches can retire a visible ID.
        # The menubar indexes the complete source first for saved shelves.
        current = {n['id'] for n in after}
        for root in self.source['menus']:
            if root['id'] not in {'common.create', 'modeling.curves', 'modeling.surfaces', 'menubar.fx.nhair'}:
                self.assertTrue({n['id'] for n in leaves([root])} <= current)
        from axismeld import cad_catalog as cad
        hidden = {child['id'] for n in before
                  if n['id'] in cad.HIDDEN_ROWS or n.get('command') in cad.REPLACEMENTS.keys() | cad.RETIRED
                  for child in leaves([n])}
        missing = {n['id'] for n in before if n['kind'] not in {'separator', 'menu'}} - current
        self.assertFalse(missing - hidden)
        self.assertFalse(hidden & current)
        extra = [n for n in after if n['id'].startswith('application.')]
        self.assertEqual(len({n['id'] for n in extra}), len(extra))
        for provider in (application_actions, application_subjects):
            expected = {(kind, key) for *_, rows in provider.contributions() for kind, key, _ in rows}
            self.assertTrue(expected <= {(n['kind'], n.get('command')) for n in extra})
        for owner in menu.EXTENSIONS:
            self.assertTrue(self.nodes[owner]['children'])

    def test_editor_links_and_normal_toolkit(self):
        def group_keys(key):
            return {n.get('action_key') for n in self.nodes[key]['children']}
        self.assertTrue({'editor.geometry_nodes'} <= group_keys('application.geometry'))
        self.assertTrue({'editor.compositor', 'editor.sequencer'} <= group_keys('application.compositing'))
        self.assertTrue({'editor.dopesheet', 'editor.nla', 'editor.graph'} <= group_keys('application.actions'))
        toolkit = next(n for n in self.nodes['modeling.mesh_display']['children'] if n['id'] == 'application.normals')
        self.assertEqual(len(toolkit['children']), 8)
        self.assertEqual({n['command'] for g in toolkit['children'] for n in g['children'] if n['kind'] == 'normal_transfer'},
                         {'UV', 'WORLD', 'MIRROR', 'CLEAR'})
        self.assertEqual(len(menu.GESTURES), 20)

    def test_curve_and_surface_commands_have_one_visible_home(self):
        self.assertNotIn('application.cad', self.roots['MODELING'])
        from axismeld import cad_catalog as cad
        from axismeld.modeling_registry import SPECS

        def rows(node):
            yield node
            for child in node.get('children', ()):
                yield from rows(child)

        active = [row for root in set().union(*self.roots.values()) for row in rows(self.nodes[root])]
        commands = [n['command'] for n in active if n['kind'] == 'cad']
        self.assertCountEqual(commands, list(cad.ITEMS))
        self.assertEqual(len(set((item[3], tuple(sorted(cad.PARAMETERS.get(k, {}).items())))
                                 for k, item in cad.ITEMS.items())), len(commands))
        self.assertTrue(cad.REPLACEMENTS.keys() <= SPECS.keys())
        self.assertTrue(set(cad.REPLACEMENTS.values()) <= set(commands))
        self.assertTrue(cad.RETIRED <= SPECS.keys())
        for name, groups in cad.SECTIONS.items():
            owned = [n['command'] for n in rows(self.nodes['modeling.' + name]) if n['kind'] == 'cad']
            self.assertEqual(owned, [k for _, _, keys in groups for k in keys])
        self.assertNotIn('surface.loft_linear', {n.get('command') for n in active})
        self.assertFalse({row['id'] for row in active} & cad.HIDDEN_ROWS)
        visible_native = {n.get('command') for root in ('modeling.curves', 'modeling.surfaces')
                          for n in rows(self.nodes[root]) if n['kind'] == 'command'}
        self.assertFalse(visible_native & (cad.REPLACEMENTS.keys() | cad.RETIRED))
        self.assertTrue({'curve.extrude', 'surface.duplicate', 'surface.nurbs_weight'} <= visible_native)
        self.assertEqual(sum(n.get('command') == 'curve.pen' for n in active), 1)
        self.assertEqual({k: cad.PARAMETERS[k]['operation'] for k in commands if k.startswith('cad_boolean_')},
                         {'cad_boolean_union': 'UNION', 'cad_boolean_difference': 'DIFFERENCE',
                          'cad_boolean_intersection': 'INTERSECTION'})
        self.assertTrue(cad.PARAMETERS['cad_rebuild_curve']['keep_originals'])
        self.assertEqual([n['kind'] for n in active if n['kind'] == 'nurbs_panel'], ['nurbs_panel'])

    def test_native_topics(self):
        for key, topic in [('mesh.bevel', 'mesh'), ('pose.select_all', 'pose'),
                           ('sculpt.brush_stroke', 'sculpt'), ('paint.weight_set', 'weights'),
                           ('paint.vertex_color_set', 'colors'), ('object.constraint_add', 'constraint'),
                           ('anim.driver_add', 'drivers'), ('animation.extra', 'other'),
                           ('ptcache.bake', 'cache'), ('wm.obj_import', 'exchange')]:
            self.assertEqual(menu.topic_for(key), topic, key)
        for forbidden in ['wm.axismeld_command', 'view3d.axismeld_hotbox', 'nproto.loft',
                          'bad', '.call_me', 'mesh.', 'mesh.any.extra', 'Mesh.odd', '__import__.system']:
            self.assertIsNone(menu.topic_for(forbidden))
        self.assertTrue(set(row.owner for row in menu.TOPICS.values()) <= set().union(*self.roots.values()))

    def test_reject_unknown_owner(self):
        class Bad:
            @staticmethod
            def contributions():
                yield 'missing', 'A', '甲', (('command', 'a', 'A'),)
        with self.assertRaises(ValueError):
            menu.install(deepcopy(self.source), (Bad,))


if __name__ == '__main__':
    unittest.main()
