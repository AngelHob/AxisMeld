# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Incremental host-independent checks for 0.1.22. No Blender instance or desktop required."""

from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))

from axismeld import viewport_hud
from axismeld.hotbox_catalog import default_catalog
from axismeld.line_spacing import fractions
from axismeld.menubar_catalog import build_menubar
from axismeld.modeling_registry import SPECS


def rows(nodes):
    for row in nodes:
        yield row
        yield from rows(row.get('children', ()))


class PickOrderContract(unittest.TestCase):
    def test_fixed_end_spacing(self):
        self.assertEqual(fractions(2), (0., 1.))
        self.assertEqual(fractions(5), (0., .25, .5, .75, 1.))
        self.assertEqual(fractions(4, iter([1, 2, 1])), (0., .25, .75, 1.))
        self.assertEqual(fractions(3, (1.e308, 1.e308)), (0., .5, 1.))

    def test_malformed_or_unresolvable_spacing(self):
        for count, lengths in [(1, None), (2.5, None), (3, (1,)), (3, (0, 2)), (3, (1, -2)),
                               (3, (1, float('nan'))), (3, (float('inf'), 1)),
                               (3, (1.e100, 1.e-100)), (3, (1.e-200, 1.e200))]:
            with self.subTest(count=count, lengths=lengths), self.assertRaises(ValueError):
                fractions(count, lengths)

    def test_old_host_hud_cannot_clamp_bits(self):
        command = 'display.hud_pick_order'
        prop = NS(hard_max=16383)
        overlay = NS(show_overlays=True, show_text=True)
        view = NS(type='VIEW_3D', axismeld_hud_readouts=67, overlay=overlay, axismeld_viewport_hud=True,
                  bl_rna=NS(properties={'axismeld_hud_readouts': prop}))
        ctx = NS(space_data=view, area=NS(type='VIEW_3D', tag_redraw=lambda: None), region=NS(type='WINDOW'))
        self.assertIsNone(viewport_hud.command_state(ctx, command))
        self.assertEqual(viewport_hud.run(ctx, command), {'CANCELLED'})
        self.assertEqual(view.axismeld_hud_readouts, 67)
        prop.hard_max = 32767
        self.assertEqual(viewport_hud.run(ctx, command), {'FINISHED'})
        self.assertTrue(viewport_hud.pick_numbers_visible(view))
        overlay.show_text = False
        self.assertFalse(viewport_hud.pick_numbers_visible(view))
        self.assertEqual(viewport_hud.run(ctx, command), {'FINISHED'})
        self.assertEqual(view.axismeld_hud_readouts, 67)
        self.assertEqual(viewport_hud.run(ctx, command), {'CANCELLED'})

    def test_hud_extensions_coexist(self):
        for origin, menu in (('menubar', build_menubar()['menus']), ('hotbox', default_catalog())):
            with self.subTest(origin=origin):
                hud, = (r for r in rows(menu) if r['id'] == 'maya.common.display.heads_up_display')
                children = hud['children']
                commands = [r.get('command') for r in children]
                for anchor, addition in (('display.hud_select_details', 'display.hud_pick_order'),
                                         ('display.hud_viewport_renderer', 'display.hud_xgen_info')):
                    self.assertEqual(commands.count(addition), 1, addition)
                    entry = children[commands.index(anchor) + 1]
                    self.assertEqual(entry['command'], addition)
                    self.assertEqual(entry['indicator'], 'checkbox')
                    if origin == 'hotbox':
                        self.assertTrue(entry['enabled'])

    def test_unique_entry_in_each_menu(self):
        keys = {'mesh.arrange_vertices': 'ALIGN_JUSTIFY', 'mesh.match_vertex_pairs': 'SNAP_PERPENDICULAR',
                'display.hud_pick_order': 'SORT_ASC'}
        top = list(rows(build_menubar()['menus']))
        hotbox = list(rows(default_catalog()))
        for key, icon in keys.items():
            with self.subTest(key=key):
                row, = (r for r in top if r.get('command') == key)
                self.assertEqual(row['icon'], icon)
                bound = [r for r in hotbox if r.get('command') == key]
                self.assertTrue(all(r['enabled'] for r in bound))
                if key.startswith('mesh.'):
                    self.assertIn(key, SPECS)
                    self.assertEqual(len(bound), 2)
                    self.assertEqual(sum(r['id'].startswith('context.modeling_vertex_menu.') for r in bound), 1)
                    self.assertIn('m3.' + key, [r['id'] for r in bound])
                else:
                    self.assertEqual([r['id'] for r in bound], [row['id']])
                    self.assertEqual((row['indicator'], bound[0]['indicator']), ('checkbox', 'checkbox'))


if __name__ == '__main__':
    unittest.main()
