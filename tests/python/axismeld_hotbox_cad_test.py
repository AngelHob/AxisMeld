# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Only the live Space menu is adapted. Exercise the normal serializer and validator."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
import axismeld
from axismeld import hotbox_runtime as runtime


def walk(nodes):
    for node in nodes:
        yield node
        yield from walk(node['children'])


def index(nodes):
    return {node['id']: node for node in walk(nodes)}


class CadSpace(unittest.TestCase):
    def setUp(self):
        for module, method in ((runtime.viewport_actions, 'insert_lists'), (runtime.hotbox_sets, 'insert'),
                               (runtime.hotbox_edit, 'insert'), (runtime.hotbox_tear, 'attach')):
            self.enterContext(patch.object(module, method, return_value=None))
        zones = runtime.hotbox_zones.attach
        self.enterContext(patch.object(runtime.hotbox_zones, 'attach', lambda ctx, *args: zones(None, *args)))
        self.enterContext(patch.object(runtime, '_apply_runtime_capabilities', lambda ctx, menus, **kw: menus))
        self.enterContext(patch.object(runtime, '_settings', deepcopy(runtime._settings)))
        self.enterContext(patch.object(runtime, '_next_generation', return_value=3))

    def snapshot(self, chinese=False, space=True):
        view = SimpleNamespace(use_translate_interface=chinese, language='zh_HANS')
        ctx = SimpleNamespace(preferences=SimpleNamespace(view=view))
        return json.loads(runtime.snapshot(ctx, include_workflows=space))

    def test_old_ids_new_labels_gears_and_non_space_isolation(self):
        baseline = runtime.make_snapshot(generation=2)
        catalog = SimpleNamespace(
            ITEMS={'cad_loft': ('Loft Test', '放样测试', '', 'nproto.loft')},
            REPLACEMENTS={'surface.loft_linear': 'cad_loft', 'curve.sweep_copy': 'cad_loft'},
            RETIRED={'surface.fillet_blend'}, NATIVE_CAPTIONS={},
            HIDDEN_ROWS={'maya.modeling.surfaces.attach_without_moving', 'maya.modeling.curves.add_points_tool'})
        with patch.object(axismeld, 'cad_catalog', catalog, create=True):
            for chinese in (False, True):
                rows = index(self.snapshot(chinese)['menus'])
                loft = rows['m3.surface.loft_linear']
                self.assertEqual(loft['label'], '放样测试' if chinese else 'Loft Test')
                self.assertEqual(loft['command'], 'surface.loft_linear')
                self.assertFalse(loft['children'])
                for key in ('m3.surface.loft_linear.options', 'm3.curve.sweep_copy', 'm3.surface.fillet_blend',
                            'm3.curve.extrude', 'maya.modeling.surfaces.attach_without_moving'):
                    self.assertNotIn(key, rows)
                self.assertIn('m3.surface.attach_segments.options', rows)
                self.assertIn('maya.modeling.curves.extend.extend_curve.options', rows)
                self.assertIn('maya.common.create.curve_tools.bezier_curve_tool.options', rows)
            other = index(self.snapshot(space=False)['menus'])
            self.assertIn('m3.curve.sweep_copy', other)
            self.assertIn('m3.surface.loft_linear.options', other)
            self.assertIn('m3.surface.fillet_blend', other)
        self.assertEqual(baseline, runtime.make_snapshot(generation=2))

    def test_live_catalog_uses_one_body_per_replacement_and_keeps_native_controls(self):
        from axismeld import cad_catalog as cad
        for chinese in (False, True):
            rows = index(self.snapshot(chinese)['menus'])
            roots = [rows[k] for k in ('modeling.curves', 'modeling.surfaces', 'common.create')]
            shown = {}
            for node in walk(roots):
                key = node['command']
                self.assertNotIn(key.removesuffix('.options'), cad.RETIRED)
                if key in cad.REPLACEMENTS:
                    target = cad.REPLACEMENTS[key]
                    self.assertNotIn(target, shown)
                    shown[target] = key
                    self.assertEqual(node['label'], cad.ITEMS[target][int(chinese)])
                    self.assertFalse(node['children'])
            self.assertEqual(set(shown), set(cad.REPLACEMENTS.values()))
            self.assertEqual(shown['cad_sweep'], 'surface.sweep_profile')
            primary = {item['command'] for item in rows['modeling.surfaces']['children']}
            self.assertTrue({'surface.sweep_profile', 'surface.birail2', 'surface.circular_fillet'} <= primary)
            for key in ('curve.pen', 'curve.extrude', 'surface.revolve', 'surface.attach_segments'):
                body, = [r for r in walk(roots) if r['command'] == key]
                self.assertEqual(body['label'], cad.NATIVE_CAPTIONS[key])
                self.assertEqual(body['children'][0]['command'], key + '.options')

    def test_empty_submenu_cannot_break_saved_center_target(self):
        former = 'maya.modeling.surfaces.birail'
        runtime._settings['center_buttons']['LEFTMOUSE'] = former
        catalog = SimpleNamespace(ITEMS={}, REPLACEMENTS={}, HIDDEN_ROWS=set(), NATIVE_CAPTIONS={},
                                  RETIRED={'surface.birail1', 'surface.birail2', 'surface.birail3'})
        with patch.object(axismeld, 'cad_catalog', catalog, create=True):
            data = self.snapshot()
        rows = index(data['menus'])
        self.assertNotIn(former, rows)
        self.assertEqual(data['settings']['center_buttons']['LEFTMOUSE'], 'modeling.surfaces')
        self.assertEqual(runtime._settings['center_buttons']['LEFTMOUSE'], former)
        children = rows['modeling.surfaces']['children']
        for a, b in zip(children, children[1:]):
            self.assertFalse(a['kind'] == b['kind'] == 'separator')


if __name__ == '__main__':
    unittest.main()
