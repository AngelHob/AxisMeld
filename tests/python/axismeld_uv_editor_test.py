# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline checks for the UV editor contribution. No Blender import or host required."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld.workflows import uv
from axismeld.uv_editor.marking_layout import DIRECTIONS, Ring


class EditorCatalog(unittest.TestCase):
    def test_editor_layout(self):
        self.assertEqual([pair[0] for pair in uv.MENUS.values()],
                         ['Edit', 'Create', 'Select', 'Cut/Sew', 'Modify', 'Tools',
                          'View', 'Image', 'Textures', 'UV Sets', 'Help'])
        self.assertEqual([pair[0] for pair in uv.SECTIONS.values()],
                         ['Selection', 'Transform', 'Create', 'Cut and Sew', 'Unfold',
                          'Align and Snap', 'Arrange and Layout', 'UV Sets'])
        self.assertNotIn('manage_materials', uv.MENUS['sets'][2])
        self.assertIn('manage_materials', uv.MENUS['select'][2])
        self.assertEqual(uv.MASKS, ('vertex', 'edge', 'face', 'uv', 'island'))
        self.assertEqual(len(uv.VIEW_BAR), 8)
        for group in (uv.MENUS, uv.SUBMENUS, uv.SECTIONS, uv.TOOLKIT_ACTIONS):
            for key, (en, zh, *_) in group.items():
                with self.subTest(key=key):
                    self.assertTrue(en and zh)
        buttons = uv.TOOLKIT_ACTIONS.keys() | uv.EDITOR_ACTIONS.keys()
        self.assertFalse(uv.TOOLKIT_ACTIONS.keys() & uv.EDITOR_ACTIONS.keys())
        for _, _, keys in uv.MENUS.values():
            self.assertLessEqual(set(keys) - {None}, buttons | uv.SUBMENUS.keys())
        for _, _, keys in uv.SUBMENUS.values():
            self.assertLessEqual(set(keys) - {None}, buttons)
        self.assertLessEqual(set(uv.MASKS + uv.VIEW_BAR), buttons)

    def test_selection_conversions(self):
        self.assertEqual(uv.SUBMENUS['convert'][2], (
            'to_vertices', 'vertex_perimeter', 'to_edges', 'to_loop', 'to_ring', 'contained_edges',
            'to_perimeter', 'direct_faces', 'face_path', 'to_faces', 'contained', 'face_perimeter',
            'to_uv', 'shell', 'to_border', 'uv_perimeter', 'uv_loop',
        ))
        self.assertFalse(set(uv.SUBMENUS['convert'][2]) & set(uv.MASKS))

    def test_hotkey_and_ring_routes(self):
        actions = uv.TOOLKIT_ACTIONS.keys() | uv.EDITOR_ACTIONS.keys()
        keys = [(key, mods) for key, mods, _ in uv.SHORTCUTS]
        keys.extend((key if held == 'NONE' else held, mods) for key, mods, held, _ in uv.MARKING_KEYS)
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(uv.RING_NAMES.keys(), uv.RINGS.keys())
        self.assertLessEqual({command for _, _, command in uv.SHORTCUTS}, actions)
        for name, entries in uv.RINGS.items():
            self.assertLessEqual(entries.keys(), set(DIRECTIONS))
            for item in (*entries.values(), *uv.RING_LISTS.get(name, ()), *uv.CONTEXT_TAIL):
                if item.startswith(':'):
                    self.assertIn(item[1:], uv.RINGS)
                elif item.startswith('/'):
                    self.assertIn(item[1:], uv.SUBMENUS.keys() | uv.MENUS.keys())
                else:
                    self.assertIn(item, actions)
        for name, command in uv.RING_DEFAULTS.items():
            self.assertIn(command, uv.RINGS[name].values())

    def test_marking_geometry(self):
        bounds = (0, 0, 850, 550)
        for name, entries in uv.RINGS.items():
            for press in ((420, 290), (4, 5), (843, 541)):
                for title_width in (45, 72):
                    def measure(key):
                        return title_width if key == 'AxisMeld' else len(key) * 7
                    ring = Ring(press, bounds, entries, uv.RING_LISTS.get(name, ()), measure)
                    with self.subTest(name=name, press=press, width=title_width):
                        self.assertIsNone(ring.hit(*press))
                        x, y = ring.center.x, ring.center.y
                        self.assertIsNone(ring.hit(x, y))
                        self.assertIsNone(ring.hit(x + 24, y))
                        boxes = dict(zip(DIRECTIONS, ring.buttons))
                        for a, b, expected in [('NW', 'NE', 24), ('W', 'E', 56), ('SW', 'SE', 24)]:
                            gap = boxes[b].x - boxes[b].width / 2 - boxes[a].x - boxes[a].width / 2
                            self.assertEqual(gap, title_width + expected)
                            self.assertIsNone(ring.hit(x + gap / 2 - 1, boxes[a].y))
                        for b in (*ring.buttons, *ring.rows):
                            self.assertGreaterEqual(b.x - b.width / 2, 0)
                            self.assertLessEqual(b.x + b.width / 2, bounds[2])
                            self.assertEqual(ring.hit(b.x, b.y), b if b.key else None)
                        if press == (420, 290):
                            self.assertEqual(ring.hit(x + 295, y), boxes['E'] if boxes['E'].key else None)
                            self.assertEqual(ring.hit(x, y + 186), boxes['N'] if boxes['N'].key else None)
        with self.assertRaises(ValueError):
            Ring((30, 30), (0, 0, 110, 90), uv.RINGS['components'], (), len)

    def test_unique_bilingual_entries(self):
        for key, (english, chinese, icon, operator, props) in uv.EDITOR_ACTIONS.items():
            with self.subTest(key=key):
                self.assertTrue(english and chinese and icon)
                self.assertNotEqual(english, chinese)
                self.assertTrue(operator.startswith(('uv.', 'axismeld.uv_')))
                self.assertIsInstance(props, dict)
        self.assertEqual(uv.ROOTS, ('modeling.uv',))
        self.assertEqual(uv.SHELVES[50][2], '@UV @IMAGE_EDITOR')

    def test_alignment_matches_uv_coordinates(self):
        for name, axis, position in (
                ('left', 'X', 'MIN'), ('mean_u', 'X', 'MEAN'), ('right', 'X', 'MAX'),
                ('bottom', 'Y', 'MIN'), ('mean_v', 'Y', 'MEAN'), ('top', 'Y', 'MAX')):
            self.assertEqual(uv.EDITOR_ACTIONS[name][3:],
                             ('uv.align', {'axis': 'ALIGN_' + axis, 'position_mode': position}))

    def test_native_actions_and_modal_boundaries(self):
        self.assertEqual(uv.EDITOR_ACTIONS['shell'][3:], ('uv.select_linked', {'delimit': ()}))
        self.assertFalse({'mark', 'clear', 'bounded', 'island_seams'} &
                         (uv.TOOLKIT_ACTIONS.keys() | uv.EDITOR_ACTIONS.keys()))
        for menu in ('cut_sew', 'select'):
            self.assertIn('uv_seams', uv.MENUS[menu][2])
        self.assertEqual(uv.EDITOR_ACTIONS['overlap'][3:], ('uv.select_overlap', {'extend': False}))
        self.assertEqual(uv.EDITOR_ACTIONS['pinned'][3], 'uv.select_pinned')
        self.assertEqual(uv.EDITOR_ACTIONS['cut'][3], 'uv.rip_move')
        self.assertEqual(uv.EDITOR_ACTIONS['stitch'][3], 'axismeld.uv_stitch')
        self.assertEqual({uv.EDITOR_ACTIONS[key][3] for key in uv.INVOKE_ACTIONS},
                         {'uv.rip_move', 'axismeld.uv_stitch', 'axismeld.uv_automatic', 'uv.pack_islands', 'axismeld.uv_pack_pixels'})
        self.assertEqual({props['method'] for *_, op, props in uv.EDITOR_ACTIONS.values() if op == 'axismeld.uv_unwrap'},
                         {'ANGLE_BASED', 'CONFORMAL', 'MINIMUM_STRETCH'})


if __name__ == '__main__':
    unittest.main()
