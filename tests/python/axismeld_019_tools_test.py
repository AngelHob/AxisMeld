# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Input and command contracts for #96 and #97. Geometry requires the window test."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'scripts/modules'), str(ROOT / 'tools/utils')]
import axismeld_input_audit as audit
from axismeld import keymap, translations_ui
from axismeld.commands import baseline_bindings
from axismeld.hotbox_catalog import default_catalog
from axismeld.modeling_registry import SPECS


class ToolBindingsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = audit.load_base()
        cls.original = {name: data['items'] for name, _, data in base}
        cls.maps = {name: data['items'] for name, _, data in keymap.preset_keymaps(base, baseline_bindings())}

    def test_gesture_and_bevel_modal_bindings_stay_native(self):
        for name in ('Gesture Polyline', 'Bevel Modal Map'):
            self.assertEqual(self.maps[name], self.original[name])
        self.assertEqual({e['type']: op for op, e, _ in self.maps['Bevel Modal Map'] if op.startswith('VALUE_')},
                         {'A': 'VALUE_OFFSET', 'S': 'VALUE_SEGMENTS', 'P': 'VALUE_PROFILE'})

    def test_alt_navigation_and_wheel_input(self):
        rows = self.maps['3D View']
        actual = {event['type']: dict(data['properties'])['command'] for op, event, data in rows
                  if op == 'wm.axismeld_command' and event.get('alt') and event['value'] == 'PRESS'
                  and not any(event.get(key) for key in ('ctrl', 'shift', 'oskey')) and
                  event['type'] in {'LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE'}}
        self.assertEqual(actual, dict(LEFTMOUSE='view.orbit', MIDDLEMOUSE='view.pan', RIGHTMOUSE='view.dolly'))
        wheel = {e['type']: dict(data['properties'])['delta'] for op, e, data in rows
                 if op == 'view3d.zoom' and e['type'] in {'WHEELINMOUSE', 'WHEELOUTMOUSE'} and not e.get('alt')}
        self.assertEqual(wheel, {'WHEELINMOUSE': 1, 'WHEELOUTMOUSE': -1})

    def test_bevel_command_separate_from_toolbar_strokes(self):
        edge, = SPECS['mesh.bevel_edges'].calls
        vertex, = SPECS['mesh.bevel_vertices'].calls
        self.assertEqual((edge.operator, edge.invoke, edge.undo, dict(edge.kwargs)),
                         ('mesh.bevel', True, True, {'affect': 'EDGES'}))
        self.assertEqual(dict(vertex.kwargs)['affect'], 'VERTICES')
        strokes = {e['type'] for op, e, data in self.maps['3D View Tool: Edit Mesh, Bevel']
                   if op == 'mesh.bevel' and dict(data['properties']).get('release_confirm')}
        self.assertEqual(strokes, {'LEFTMOUSE', 'MIDDLEMOUSE'})

    def test_polygon_hint_and_native_undo(self):
        def walk(nodes):
            for node in nodes:
                yield node
                yield from walk(node['children'])
        row, = (node for node in walk(default_catalog()) if node['id'] == 'context.create.polygon')
        call, = SPECS[row['command']].calls
        self.assertEqual((row['direction'], call.operator, call.invoke, call.undo),
                         ('N', 'mesh.axismeld_create_polygon', True, True))
        translated = translations_ui.ZH_HANS[row['reason']]
        for word in ('Alt', '右键', '回车', 'Esc'):
            self.assertIn(word, translated)


if __name__ == '__main__':
    unittest.main()
