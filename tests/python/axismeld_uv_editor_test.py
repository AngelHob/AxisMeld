# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline checks for the UV editor contribution. No Blender import or host required."""
import ast
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_hotbox_geometry_fixture import view_page
from axismeld.workflows import uv
from axismeld.uv_editor.marking_layout import DIRECTIONS, Ring


class EditorCatalog(unittest.TestCase):
    def test_statistics(self):
        from axismeld.uv_editor.metrics import coincident, coverage, overlapping_edges
        self.assertEqual(coincident([(0, (0, 0)), (1, (1, 0)), (2, (0, 0))]), {0, 2})
        hits = overlapping_edges([(0, (0, 0), (1, 1)), (1, (2, 2), (.4, .4)), (2, (2, 2), (3, 3)),
                                  (3, (0, 1), (1, 0)), (4, (0, 0), (0, 0))])
        self.assertEqual(hits, {0, 1})
        a, b = [(0, 0), (1, 0), (0, 1)], [(1, 1), (1, 0), (0, 1)]
        self.assertAlmostEqual(coverage([a, b], (0, 1), (0, 1)), 100)
        self.assertAlmostEqual(coverage([a, a[::-1]], (0, 1), (0, 1)), 50, delta=.06)
        self.assertAlmostEqual(coverage([a, b], (0, 2), (0, 2)), 25)
        self.assertEqual(coverage([a], (1, 2), (1, 2)), 0)
        self.assertEqual(coverage([a], (1, 1), (0, 1)), 0)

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

    def test_uv_menu_workflows(self):
        # The editor can offer additional native commands. Removing an entry
        # from its expected menu should still fail even if its operator exists.
        workflows = {
            'edit': 'copy paste unmap pin invert_pin unpin unpin_all reset_ui',
            'create': 'assign_checker smart camera normal cylinder planar sphere best_plane contour',
            'select': ('all none inverse components back front overlap nonoverlap boundary unmapped path_tool '
                       'grow loop_grow shrink loop_shrink filter convert'),
            'cut_sew': 'auto_seams create_shell grid_shell split sew separate merge move_sew stitch',
            'modify': ('align_selected cycle distribute_points flip straight match_grid match_uvs normalize turn '
                       'symmetrize unitize space_shells gather layout layout_along orient orient_edge randomize '
                       'snap_stack snap_pair stack stack_orient similar unstack map_border optimize straight_border '
                       'straight_shell straight_uv unfold warp_image'),
            'tools': ('toggle_tools pick move_tool rotate_tool scale_tool lattice move_shell smooth smudge tweak '
                      'optimize_tool unfold_tool cut_brush grab pin_tool pinch sew_tool smear symmetry_brush'),
            'view': 'wire shade distortion shell_border border grid view_bar shelf hud isolation view_all '
                    'view_selected view_back view_forward',
            'image': 'show_image dim unfiltered rgb rgba alpha image_range image_ratio pixel_snap measure '
                     'snapshot external colors exposure gamma view_transform',
            'textures': 'checker texture_links',
            'sets': 'manage_sets copy_sets new_set remove_set rename_set sharing auto_load links',
            'help': 'find find_menu help whats_new references',
        }
        self.assertEqual(workflows.keys(), uv.MENUS.keys())
        for name, commands in workflows.items():
            with self.subTest(menu=name):
                self.assertLessEqual(set(commands.split()), set(uv.MENUS[name][2]))
        for name, commands in {
                'sharing': 'select_instances share_instances instance',
                'hud': 'hud_isolate uv_position stats',
                'isolation': 'isolate add_isolate remove_isolate clear_isolate',
                'filter': 'by_image to_faces contained',
                'extra_uv': 'rectangularize box_project follow_quads pixels lightmap',
        }.items():
            self.assertLessEqual(set(commands.split()), set(uv.SUBMENUS[name][2]))
        self.assertLessEqual({'show_texture', 'copy_to_set', 'activate_sets', 'active_mesh', 'show_link'},
                             uv.TOOLKIT_ACTIONS.keys())

    def test_uv_defaults_are_scoped(self):
        shortcuts = {(key, mods): action for key, mods, action in uv.SHORTCUTS}
        self.assertEqual([shortcuts[f'F{key}', ''] for key in range(9, 13)], list(uv.MASKS[:-1]))
        self.assertEqual(shortcuts['F12', 'A'], 'island')
        self.assertEqual(shortcuts['TAB', ''], 'drag')
        self.assertEqual(shortcuts['F', 'C'], 'find')
        self.assertEqual(shortcuts['Z', 'A'], 'view_back')
        self.assertEqual(shortcuts['Y', 'A'], 'view_forward')
        self.assertEqual(shortcuts['DEL', ''], 'unmap')
        self.assertFalse({('Z', 'C'), ('Y', 'C'), ('S', 'C')} & shortcuts.keys())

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

    def test_marking_matches_views(self):
        # Views index 9 mirrors NW into the undrawn NE slot.
        indices = (0, 9, 1, 2, 3, 4, 5, 6)
        for scale in (1, 1.25, 1.5, 2):
            for text in (32, 72, 180):
                def measure(key):
                    return 60 if key == 'AxisMeld' else text
                anchor = (750 - 50 * scale, 450 - 19 * scale, 100 * scale, 38 * scale)
                bounds = (0, 0, 1500, 900)
                items = view_page(anchor, [], lambda _: text, bounds, scale)['items']
                origin = (750 / scale, 450 / scale)
                for name, entries in uv.RINGS.items():
                    with self.subTest(name=name, scale=scale, text=text):
                        ring = Ring(origin, tuple(v / scale for v in bounds), entries,
                                    uv.RING_LISTS.get(name, ()), measure)
                        x, y = origin
                        self.assertEqual(ring.center, ('', x, y, 100, 24))
                        self.assertIsNone(ring.hit(x, y + 12))
                        self.assertIsNotNone(ring.hit(x, y + 12.01))
                        self.assertTrue(all(row.height == 18 for row in ring.rows))
                        for direction, b, index in zip(DIRECTIONS, ring.buttons, indices):
                            vx, vy, vw, vh = items[index]
                            self.assertAlmostEqual(b.height * scale, vh)
                            self.assertAlmostEqual(b.y * scale, vy + vh / 2)
                            sign = int('E' in direction) - int('W' in direction)
                            # Compare inner edges: radial widths vary, Views widths are uniform.
                            self.assertAlmostEqual((b.x - sign * b.width / 2) * scale,
                                                   vx + (1 - sign) * vw / 2)
                            decorated = b.key.startswith((':', '/')) or b.key in uv.RINGS['components'].values()
                            expected = text + (36 if decorated else 16) if b.key else 0
                            self.assertEqual(b.width, max(84, expected))
                            dx = sign * 40
                            dy = (int('N' in direction) - int('S' in direction)) * 40
                            self.assertEqual(ring.hit(x + dx, y + dy, blind=True), b if b.key else None)
                            if b.key:
                                self.assertEqual(ring.hit(b.x, b.y + 10.5), b)
                                self.assertFalse(b.contains(b.x, b.y + 10.51))
                                # The first companion row owns the extended south ray.
                                point = x + 1.5 * (b.x - x), y + 1.5 * (b.y - y)
                                expected = ring.rows[0] if direction == 'S' and ring.rows else b
                                self.assertEqual(ring.hit(*point), expected)

    def test_marking_geometry(self):
        bounds = (0, 0, 850, 550)
        for name, entries in uv.RINGS.items():
            for press in ((420, 290), (4, 5), (843, 541)):
                for title_width in (45, 72):
                    def measure(key):
                        return title_width if key == 'AxisMeld' else len(key) * 7
                    ring = Ring(press, bounds, entries, uv.RING_LISTS.get(name, ()), measure)
                    with self.subTest(name=name, press=press, width=title_width):
                        self.assertIsNone(ring.hit(*press, blind=True))
                        x, y = ring.center.x, ring.center.y
                        self.assertIsNone(ring.hit(x, y))
                        self.assertIsNone(ring.hit(x + 24, y))
                        boxes = dict(zip(DIRECTIONS, ring.buttons))
                        for a, b, expected in [('NW', 'NE', 24), ('W', 'E', 56), ('SW', 'SE', 24)]:
                            gap = boxes[b].x - boxes[b].width / 2 - boxes[a].x - boxes[a].width / 2
                            self.assertEqual(gap, title_width + expected)
                            point = x + gap / 2 - 1, boxes[a].y
                            self.assertFalse(any(b.contains(*point) for b in boxes.values()))
                            self.assertIn(ring.hit(*point).key, entries.values())
                        for b in (*ring.buttons, *ring.rows):
                            self.assertGreaterEqual(b.x - b.width / 2, 0)
                            self.assertLessEqual(b.x + b.width / 2, bounds[2])
                            if b.key:
                                self.assertEqual(ring.hit(b.x, b.y), b)
                            else:
                                self.assertIn(ring.hit(b.x, b.y).key, entries.values())
                        if press == (420, 290):
                            for direction, point in [('E', (x + 295, y)), ('N', (x, y + 186))]:
                                b = boxes[direction]
                                self.assertEqual(ring.hit(*point, blind=True), b if b.key else None)
                                if b.key:
                                    self.assertEqual(ring.hit(*point), b)
                                else:
                                    self.assertIn(ring.hit(*point).key, entries.values())
        with self.assertRaises(ValueError):
            Ring((30, 30), (0, 0, 110, 90), uv.RINGS['components'], (), len)

    def test_unique_bilingual_entries(self):
        for key, (english, chinese, icon, operator, props) in uv.EDITOR_ACTIONS.items():
            with self.subTest(key=key):
                self.assertTrue(english and chinese and icon)
                self.assertNotEqual(english, chinese)
                self.assertTrue(operator.startswith('uv.'))
                self.assertIsInstance(props, dict)
        self.assertEqual(uv.ROOTS, ('modeling.uv',))
        self.assertEqual(uv.SHELVES[50][2], '@UV @IMAGE_EDITOR')

    def test_alignment_matches_uv_coordinates(self):
        for name, axis, position in (
                ('left', 'X', 'MIN'), ('mean_u', 'X', 'MEAN'), ('right', 'X', 'MAX'),
                ('bottom', 'Y', 'MIN'), ('mean_v', 'Y', 'MEAN'), ('top', 'Y', 'MAX')):
            self.assertEqual(uv.EDITOR_ACTIONS[name][3:],
                             ('uv.align', {'axis': 'ALIGN_' + axis, 'position_mode': position}))

    def test_mesh_busy_modal_ownership(self):
        path = ROOT / 'scripts/modules/axismeld/uv_editor/geometry.py'
        tree = ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
        function = next(node for node in tree.body
                        if isinstance(node, ast.FunctionDef) and node.name == 'mesh_busy')
        namespace = {}
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), 'exec'), namespace)
        mesh_busy = namespace['mesh_busy']

        marking = SimpleNamespace(bl_idname='UV_OT_axismeld_uv_marking')
        first = SimpleNamespace(modal_operators=[marking])
        second = SimpleNamespace(modal_operators=[])
        context = SimpleNamespace(window_manager=SimpleNamespace(windows=[first, second]))
        self.assertFalse(mesh_busy(context))
        for identifier in ('UV_OT_axismeld_uv_marking_extra', 'UV_OT_axismeld_uv_stitch',
                           'UV_OT_pack_islands', 'TRANSFORM_OT_translate', 'MESH_OT_extrude_region',
                           'SCULPT_OT_brush_stroke', 'GIZMOGROUP_OT_gizmo_tweak'):
            with self.subTest(identifier=identifier):
                second.modal_operators = [SimpleNamespace(bl_idname=identifier)]
                self.assertTrue(mesh_busy(context))

    def test_native_actions_and_modal_boundaries(self):
        self.assertEqual(uv.EDITOR_ACTIONS['shell'][3:], ('uv.select_linked', {'delimit': ()}))
        self.assertFalse({'mark', 'clear', 'bounded', 'island_seams'} &
                         (uv.TOOLKIT_ACTIONS.keys() | uv.EDITOR_ACTIONS.keys()))
        for menu in ('cut_sew', 'select'):
            self.assertIn('uv_seams', uv.MENUS[menu][2])
        self.assertEqual(uv.EDITOR_ACTIONS['overlap'][3:], ('uv.select_overlap', {'extend': False}))
        self.assertEqual(uv.EDITOR_ACTIONS['pinned'][3], 'uv.select_pinned')
        self.assertEqual(uv.EDITOR_ACTIONS['cut'][3], 'uv.rip_move')
        self.assertEqual(uv.EDITOR_ACTIONS['stitch'][3], 'uv.axismeld_uv_stitch')
        self.assertEqual({uv.EDITOR_ACTIONS[key][3] for key in uv.INVOKE_ACTIONS},
                         {'uv.rip_move', 'uv.axismeld_uv_stitch', 'uv.axismeld_uv_automatic', 'uv.pack_islands',
                          'uv.axismeld_uv_pack_pixels'})
        self.assertEqual({props['method'] for *_, op, props in uv.EDITOR_ACTIONS.values()
                          if op == 'uv.axismeld_uv_unwrap'},
                         {'ANGLE_BASED', 'CONFORMAL', 'MINIMUM_STRETCH'})


if __name__ == '__main__':
    unittest.main()
