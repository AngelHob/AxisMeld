# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline checks for workspace presets, native editor IDs and screen partitions."""
import ast
from itertools import combinations
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import workflows, workspace_exchange
from axismeld.workflows.workspaces import PRESETS, WORKSPACE_COMMANDS, WORKSPACE_MENU, preset, window_items


def editor_ids():
    path = ROOT / 'scripts/startup/bl_ui/space_axismeld_layout.py'
    groups = next(ast.literal_eval(node.value) for node in ast.parse(path.read_text(encoding='utf8')).body
                  if isinstance(node, ast.Assign) and node.targets[0].id == '_GROUPS')
    return {key for _, _, group in groups for key, *_ in group}


def area_for(layout, editor):
    return next(area for area in layout['main']['areas']
                if any(space['type'] == editor for space in area['spaces']))


class WorkspacePresetTest(unittest.TestCase):
    def test_labels_menu_and_shelf_sources(self):
        self.assertEqual(tuple(PRESETS), ('GENERAL', 'MODELING', 'MODELING_EXPERT',
                                         'UV', 'RIGGING', 'ANIMATION', 'FX',
                                         'RENDERING', 'RENDERING_EXPERT', 'HAIR_CURVES', 'HAIR_GROOM',
                                         'INSTANCING', 'SIMULATION', 'MOTION_GRAPHICS'))
        self.assertEqual(tuple(label[1] for label in PRESETS.values()),
                         ('常规', '建模 - 标准', '建模 - 专家',
                          'UV 编辑', '绑定', '动画', '特效', '渲染 - 标准', '渲染 - 专家',
                          '毛发曲线（着色与数据）', '毛发梳理', '实例与分布', '模拟（节点与曲线图）',
                          '运动图形（着色器与曲线图）'))
        self.assertEqual(len(set(en for en, _ in PRESETS.values())), len(PRESETS))
        shelves = {name for name, _, _ in workflows.SHELVES}
        for key in PRESETS:
            layout = preset(key, 1920, 900)
            self.assertEqual(layout['builtin'], key)
            self.assertEqual(layout['windows'], [])
            self.assertIn(layout['menu'], workflows.MENU_ROOTS)
            self.assertIn(layout['shelf'], shelves)
            menu = {'GENERAL': 'MODELING', 'MODELING_EXPERT': 'MODELING',
                    'UV': 'MODELING', 'RENDERING_EXPERT': 'RENDERING',
                    'HAIR_CURVES': 'MODELING', 'HAIR_GROOM': 'MODELING', 'INSTANCING': 'MODELING',
                    'SIMULATION': 'FX', 'MOTION_GRAPHICS': 'ANIMATION'}.get(key, key)
            self.assertEqual(layout['menu'], menu)
        self.assertEqual(preset('GENERAL', 1920, 900)['shelf'], 'Poly Modeling')
        self.assertEqual(preset('MODELING_EXPERT', 1920, 900)['shelf'], 'Poly Modeling')
        self.assertEqual(preset('HAIR_GROOM', 1920, 900)['shelf'], 'Curves')
        for key in ('SCULPTING', 'POSE_SCULPTING'):
            with self.assertRaises(ValueError):
                preset(key, 1920, 900)
        self.assertEqual(preset('UV', 1920, 900)['shelf'], 'UV Editing')

    def test_retired_sculpt_layouts_keep_custom_shape_key_editors(self):
        rules = dict(packed=json.dumps, menus=workflows.MENU_ROOTS,
                     shelves={name for name, _, _ in workflows.SHELVES}, status_keys=set(), bar_mask=0)
        for key in ('SCULPTING', 'POSE_SCULPTING'):
            self.assertNotIn('workspace.' + key.lower(), WORKSPACE_COMMANDS)
            source = WORKSPACE_MENU + '.' + key.lower()
            self.assertNotIn(source, {node['id'] for node in window_items([{'id': source}])})
            saved = preset('ANIMATION', 1920, 900)
            saved.update(settings={}, builtin=key, shelf='Sculpting')
            tabs = area_for(saved, 'DOPESHEET_EDITOR')['spaces']
            next(page for page in tabs if page['type'] == 'DOPESHEET_EDITOR').update(shape_keys=True, channels=True)
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / 'Pose.axmworkspace'
                raw = json.dumps(dict(format='AxisMeld.Workspace', version=1, name='Pose', layout=saved)).encode()
                path.write_bytes(raw)
                _, restored, _ = workspace_exchange.read(path, **rules)
                self.assertEqual(path.read_bytes(), raw)
                self.assertNotIn('builtin', restored)
                self.assertEqual(restored['shelf'], 'Poly Modeling')
                self.assertEqual(restored['main'], saved['main'])
                exported = path.with_name('Copy.axmworkspace')
                workspace_exchange.export(exported, 'Pose', saved, **rules)
                self.assertEqual(workspace_exchange.read(exported, **rules)[1], restored)
                self.assertEqual(saved['builtin'], key)
                saved['builtin'] += '_UNKNOWN'
                with self.assertRaises(workspace_exchange.config.WorkspaceError):
                    workspace_exchange.export(path.with_name('Bad.axmworkspace'), 'Bad', saved, **rules)

    def test_exact_screen_cover_and_registered_editors(self):
        targets = editor_ids()
        # Odd dimensions, fractional scale, portrait, short, narrow and high DPI.
        sizes = ((1920, 900, 1), (1575, 769, 1.25), (3456, 1897, 1.75),
                 (720, 1280, 1), (1024, 580, 1.5), (1280, 420, 1), (480, 300, 1),
                 (640, 480, 2), (200, 150, 1), (32767, 32767, 6), (1600, 902, 0.5))
        for key in PRESETS:
            for width, height, scale in sizes:
                with self.subTest(key=key, width=width, height=height, scale=scale):
                    layout = preset(key, width, height, scale)
                    self.assertEqual(layout, json.loads(json.dumps(layout, allow_nan=False)))
                    main = layout['main']
                    self.assertEqual((main['width'], main['height']), (width, height))
                    areas = main['areas']
                    self.assertEqual(sum(a['w'] * a['h'] for a in areas), width * height)
                    for a, b in combinations(areas, 2):
                        self.assertTrue(a['x'] + a['w'] <= b['x'] or b['x'] + b['w'] <= a['x'] or
                                        a['y'] + a['h'] <= b['y'] or b['y'] + b['h'] <= a['y'])
                    for area in areas:
                        self.assertTrue(all(type(area[k]) is int for k in ('x', 'y', 'w', 'h')))
                        self.assertGreaterEqual(min(area['x'], area['y']), 0)
                        self.assertGreaterEqual(min(area['w'], area['h']), 3)
                        self.assertLessEqual(area['x'] + area['w'], width)
                        self.assertLessEqual(area['y'] + area['h'], height)
                        spaces = area['spaces']
                        self.assertTrue(spaces)
                        self.assertTrue({s['type'] for s in spaces} <= targets)
                        if len(spaces) > 1:
                            self.assertEqual([s['rank'] for s in spaces], list(range(1, len(spaces) + 1)))
                        else:
                            self.assertNotIn('rank', spaces[0])
                    for area in areas:
                        for space in area['spaces']:
                            self.assertIs(space['bottom'], False)
                    if key == 'MODELING_EXPERT':
                        self.assertEqual(len(areas), 1)
                        self.assertEqual(len(areas[0]['spaces']), 1)
                        view = areas[0]['spaces'][0]
                        self.assertEqual(view['type'], 'VIEW_3D')
                        self.assertTrue(view['header'] and view['tool_header'])
                        self.assertFalse(view['tools'] or view['sidebar'])
                        continue
                    timeline = area_for(layout, 'TIMELINE')
                    self.assertEqual((timeline['x'], timeline['y'], timeline['w']), (0, 0, width))
                    outliner = area_for(layout, 'OUTLINER')
                    self.assertEqual(outliner['x'], 0)
                    self.assertNotIn('tools', outliner['spaces'][0])
                    self.assertEqual(outliner['spaces'], [
                        {'type': 'OUTLINER', 'header': True, 'bottom': False, 'rank': 1},
                        {'type': 'VIEW_3D', 'sidebar': 'Tool', 'tools': False, 'detached': True, 'bottom': False, 'rank': 2},
                    ])
                    self.assertEqual([s for a in layout['main']['areas'] for s in a['spaces']
                                      if s['type'] == 'VIEW_3D' and s.get('sidebar') == 'Tool'],
                                     [outliner['spaces'][1]])
                    self.assertEqual(layout['main'].get('toolbox', True), key != 'RENDERING_EXPERT')
                    view = area_for(layout, 'VIEW_3D')['spaces'][0]
                    self.assertEqual(view['type'], 'VIEW_3D')
                    self.assertTrue(view['header'] and view['tool_header'])
                    self.assertFalse(view['tools'])

    def test_tool_tab_exchange_and_inactive_outliner(self):
        for key in PRESETS:
            with self.subTest(key=key):
                layout = preset(key, 1024, 600)
                workspace_exchange._screen(layout['main'])
                if key == 'MODELING_EXPERT':
                    self.assertFalse(any(s.get('detached') for a in layout['main']['areas']
                                         for s in a['spaces']))
                    continue
                group = area_for(layout, 'OUTLINER')
                # Capture writes the active page first, independently of its visual rank.
                group['spaces'].reverse()
                restored = json.loads(json.dumps(layout))
                workspace_exchange._screen(restored['main'])
                tool, outline = area_for(restored, 'OUTLINER')['spaces']
                self.assertEqual((tool['sidebar'], tool['detached'], tool['rank']), ('Tool', True, 2))
                self.assertEqual((outline['type'], outline['rank']), ('OUTLINER', 1))

    def test_scaled_general_and_specialist_sidebars(self):
        side_by_side = {'UV': '', 'RENDERING_EXPERT': 'Attribute Editor',
                        'HAIR_CURVES': 'Attribute Editor', 'INSTANCING': 'Modeling Toolkit'}
        for key in PRESETS:
            if key == 'MODELING_EXPERT':
                continue
            for scale in (1, 1.25, 2):
                with self.subTest(key=key, scale=scale):
                    width = round(1920 * scale)
                    layout = preset(key, width, round(900 * scale), scale)
                    self.assertEqual(area_for(layout, 'OUTLINER')['w'],
                                     round((310 if key == 'RENDERING_EXPERT' else 266) * scale))
                    self.assertEqual(area_for(layout, 'TIMELINE')['h'], round(94 * scale))
                    view = area_for(layout, 'VIEW_3D')
                    self.assertEqual(view['spaces'][0]['sidebar_width'], 281)
                    self.assertEqual(view['spaces'][0]['sidebar'], side_by_side.get(key, ''))
                    properties = [s for a in layout['main']['areas'] for s in a['spaces']
                                  if s['type'] == 'PROPERTIES']
                    if key in side_by_side:
                        self.assertLess(view['x'] + view['w'], width)
                        if key in {'RENDERING_EXPERT', 'HAIR_CURVES'}:
                            self.assertEqual(properties, [{'type': 'PROPERTIES', 'header': True, 'bottom': False, 'rank': 2}])
                        else:
                            self.assertFalse(properties)
                        continue
                    right = area_for(layout, 'PROPERTIES')
                    self.assertEqual(properties, [{'type': 'PROPERTIES', 'header': True,
                                                   'navigation_right': True, 'properties_tool': False,
                                                   'common_page': True, 'bottom': False}])
                    self.assertEqual(right['spaces'], properties)
                    self.assertEqual(right['x'], view['x'] + view['w'])
                    self.assertEqual(right['x'] + right['w'], width)
                    self.assertEqual(right['w'], round(281 * scale))
                    self.assertEqual((right['y'], right['h']), (view['y'], view['h']))

    def test_rightmost_threshold_and_companion_order(self):
        # Widths 804 and 805 leave 579 and 580 pixels after the Outliner.
        small = preset('GENERAL', 804, 600)
        self.assertEqual([a['spaces'][0]['type'] for a in small['main']['areas']],
                         ['VIEW_3D', 'OUTLINER', 'TIMELINE'])
        edge = preset('GENERAL', 805, 600)
        self.assertEqual(area_for(edge, 'PROPERTIES')['w'], 268)
        self.assertEqual(area_for(edge, 'VIEW_3D')['w'], 312)
        companions = {'RIGGING': ['DRIVERS'],
                      'HAIR_GROOM': ['ASSETS'], 'SIMULATION': ['GeometryNodeTree', 'GRAPH_EDITOR'],
                      'HAIR_CURVES': ['ShaderNodeTree', 'SPREADSHEET'],
                      'RENDERING_EXPERT': ['IMAGE_EDITOR', 'TEXT_EDITOR']}
        for key, expected in companions.items():
            for height in (360, 900):
                with self.subTest(key=key, height=height):
                    layout = preset(key, 960, height)
                    view = area_for(layout, 'VIEW_3D')
                    right = area_for(layout, 'PROPERTIES')
                    self.assertEqual(right['x'] + right['w'], 960)
                    self.assertEqual(right['w'], 281)
                    self.assertIs(right['spaces'][0]['navigation_right'], True)
                    self.assertIs(right['spaces'][0]['properties_tool'], False)
                    group = area_for(layout, expected[0])
                    if height == 360:
                        self.assertIs(group, view)
                        pages = group['spaces'][1:]
                    else:
                        self.assertEqual(group['y'] + group['h'], view['y'])
                        self.assertEqual(group['x'] + group['w'], 960)
                        pages = group['spaces']
                    self.assertEqual([s['type'] for s in pages], expected)

    def test_properties_exchange_fields_are_optional_typed_and_scoped(self):
        screen = preset('GENERAL', 1024, 600)['main']
        page = next(a['spaces'][0] for a in screen['areas'] if a['spaces'][0]['type'] == 'PROPERTIES')
        self.assertIs(page.pop('common_page'), True)
        for field in ('properties_tool', 'navigation_right'):
            del page[field]
        workspace_exchange._screen(screen)
        for field in ('properties_tool', 'navigation_right'):
            for value in (True, False):
                page[field] = value
                workspace_exchange._screen(screen)
            page[field] = 1
            with self.assertRaises(workspace_exchange.config.WorkspaceError):
                workspace_exchange._screen(screen)
            del page[field]
            screen['areas'][0]['spaces'][0][field] = True
            with self.assertRaises(workspace_exchange.config.WorkspaceError):
                workspace_exchange._screen(screen)
            del screen['areas'][0]['spaces'][0][field]

    def test_reference_editor_is_optional_and_only_on_outliners(self):
        screen = preset('GENERAL', 1024, 600)['main']
        pages = {p['type']: p for area in screen['areas'] for p in area['spaces']}
        workspace_exchange._screen(screen)
        for value in (True, False):
            pages['OUTLINER']['reference_editor'] = value
            workspace_exchange._screen(screen)
        for editor, value in (('OUTLINER', 1), ('OUTLINER', None), ('VIEW_3D', True)):
            pages[editor]['reference_editor'] = value
            with self.assertRaises(workspace_exchange.config.WorkspaceError):
                workspace_exchange._screen(screen)
            del pages[editor]['reference_editor']

    def test_container_mode_is_optional_and_area_scoped(self):
        screen = preset('GENERAL', 1024, 600)['main']
        area = area_for({'main': screen}, 'OUTLINER')
        for mode in (0, 1, 2):
            area['container'] = mode
            workspace_exchange._screen(screen)
        for mode in (-1, 3, True, 'TAB'):
            area['container'] = mode
            with self.assertRaises(workspace_exchange.config.WorkspaceError):
                workspace_exchange._screen(screen)
        area.pop('container')
        area['spaces'][0]['container'] = 2
        with self.assertRaises(workspace_exchange.config.WorkspaceError):
            workspace_exchange._screen(screen)

    def test_common_dividers_require_properties_navigation_and_valid_order(self):
        screen = preset('GENERAL', 1024, 600)['main']
        page = next(a['spaces'][0] for a in screen['areas'] if a['spaces'][0]['type'] == 'PROPERTIES')
        page.update(common_layer_split=2425, common_modifier_split=5148)
        workspace_exchange._screen(screen)
        page['navigation_right'] = False
        workspace_exchange._screen(screen)
        for updates in ({'common_layer_split': 5148}, {'common_modifier_split': 2000},
                        {'common_layer_split': True}, {'common_modifier_split': 10000},
                        {'common_page': 'TRUE'}, {'navigation_right': 0}):
            before = page.copy()
            page.update(updates)
            with self.assertRaises(workspace_exchange.config.WorkspaceError):
                workspace_exchange._screen(screen)
            page.update(before)

        del page['navigation_right']
        with self.assertRaises(workspace_exchange.config.WorkspaceError):
            workspace_exchange._screen(screen)

    def test_common_visibility_does_not_change_native_tab_mask(self):
        screen = preset('GENERAL', 1024, 600)['main']
        page = next(a['spaces'][0] for a in screen['areas'] if a['spaces'][0]['type'] == 'PROPERTIES')
        page.update(properties_visible_tabs=0, properties_tool=False)
        self.assertNotIn('common_visible', page)
        workspace_exchange._screen(screen)
        for value in (False, True):
            page['common_visible'] = value
            workspace_exchange._screen(screen)
            self.assertEqual(page['properties_visible_tabs'], 0)
        for value in (0, 1, 'True', None):
            page['common_visible'] = value
            with self.assertRaises(workspace_exchange.config.WorkspaceError):
                workspace_exchange._screen(screen)
        del page['common_visible']
        area_for({'main': screen}, 'VIEW_3D')['spaces'][0]['common_visible'] = False
        with self.assertRaises(workspace_exchange.config.WorkspaceError):
            workspace_exchange._screen(screen)

    def test_properties_visible_tabs_mask(self):
        screen = preset('GENERAL', 1024, 600)['main']
        page = next(a['spaces'][0] for a in screen['areas'] if a['spaces'][0]['type'] == 'PROPERTIES')
        for mask, tool in ((0, False), (1, False), (16384, True), (2097151, True), (2080767, False)):
            page.update(properties_visible_tabs=mask, properties_tool=tool)
            workspace_exchange._screen(screen)
            page['properties_tool'] = not tool
            with self.assertRaises(workspace_exchange.config.WorkspaceError):
                workspace_exchange._screen(screen)
            del page['properties_tool']
            workspace_exchange._screen(screen)
        for invalid in (-1, 2097152, 4294967295, 1.0, True, None):
            page['properties_visible_tabs'] = invalid
            with self.assertRaises(workspace_exchange.config.WorkspaceError):
                workspace_exchange._screen(screen)
        del page['properties_visible_tabs']
        screen['areas'][0]['spaces'][0]['properties_visible_tabs'] = 0
        with self.assertRaises(workspace_exchange.config.WorkspaceError):
            workspace_exchange._screen(screen)

    def test_render_expert_image_first(self):
        for width in (1920, 960):
            layout = preset('RENDERING_EXPERT', width, 900)
            self.assertEqual(layout['shelf'], 'Poly Modeling')
            result, view = area_for(layout, 'IMAGE_EDITOR'), area_for(layout, 'VIEW_3D')
            self.assertEqual(result['spaces'][0]['type'], 'IMAGE_EDITOR')
            if width == 1920:
                self.assertEqual(result['x'], view['x'] + view['w'])
            else:
                self.assertEqual(result['y'] + result['h'], view['y'])

    def test_uv_side_by_side_and_stacked(self):
        wide = preset('UV', 1920, 900)
        uv = area_for(wide, 'UV')
        view = area_for(wide, 'VIEW_3D')
        self.assertEqual(view['x'] + view['w'], uv['x'])
        self.assertGreater(uv['w'], view['w'])
        self.assertEqual(uv['spaces'][0]['sidebar'], 'Tool')
        narrow = preset('UV', 960, 900)
        self.assertEqual(area_for(narrow, 'UV')['x'], area_for(narrow, 'VIEW_3D')['x'])
        self.assertLess(area_for(narrow, 'UV')['y'], area_for(narrow, 'VIEW_3D')['y'])

    def test_full_width_graph_leaves_enough_room_for_toolbox(self):
        tall = preset('ANIMATION', 1920, 900)
        short = preset('ANIMATION', 1280, 610)
        self.assertEqual(area_for(tall, 'GRAPH_EDITOR')['w'], 1920)
        self.assertEqual(area_for(short, 'GRAPH_EDITOR')['x'], area_for(short, 'OUTLINER')['w'])

    def test_small_window_keeps_all_tabs_and_active_view(self):
        editors = {'GENERAL': [], 'MODELING': [], 'UV': ['UV', 'IMAGE_EDITOR'],
                   'RIGGING': ['DRIVERS', 'PROPERTIES'],
                   'ANIMATION': ['GRAPH_EDITOR', 'DOPESHEET_EDITOR', 'NLA_EDITOR'],
                   'FX': ['GeometryNodeTree', 'SPREADSHEET'],
                   'RENDERING': ['ShaderNodeTree', 'CompositorNodeTree', 'IMAGE_EDITOR'],
                   'RENDERING_EXPERT': ['IMAGE_EDITOR', 'PROPERTIES', 'TEXT_EDITOR']}
        for key, tabs in editors.items():
            with self.subTest(key=key):
                small = preset(key, 640, 360)
                view = area_for(small, 'VIEW_3D')['spaces']
                self.assertEqual(view[0]['sidebar'], '')
                self.assertEqual([s['type'] for s in view], ['VIEW_3D', *tabs])
                large = preset(key, 1920, 900)
                if tabs:
                    area = area_for(large, tabs[0])
                    expected = ['DRIVERS'] if key == 'RIGGING' else tabs
                    self.assertEqual([s['type'] for s in area['spaces']], expected)

    def test_independent_state_and_invalid_input(self):
        layout = preset('GENERAL', 1920, 900)
        area_for(layout, 'VIEW_3D')['spaces'][0]['sidebar'] = 'Item'
        area_for(layout, 'PROPERTIES')['spaces'][0]['navigation_right'] = False
        layout['windows'].append({})
        fresh = preset('GENERAL', 1920, 900)
        self.assertEqual(area_for(fresh, 'VIEW_3D')['spaces'][0]['sidebar'], '')
        self.assertEqual(fresh['windows'], [])
        self.assertIs(area_for(fresh, 'PROPERTIES')['spaces'][0]['navigation_right'], True)
        for args in (('Missing', 900, 900), ('FX', 0, 700), ('UV', 800, -1),
                     ('GENERAL', 1.5, 300), ('GENERAL', 300, 32768),
                     ('GENERAL', 800, 700, float('nan')), ('GENERAL', 800, 700, 0)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                preset(*args)

    def test_object_hierarchy_flags_only_apply_to_complete_outliner_pages(self):
        screen = preset('GENERAL', 1024, 600)['main']
        page = area_for({'main': screen}, 'OUTLINER')['spaces'][0]
        workspace_exchange._screen(screen)  # Legacy layout, no filter flags.
        page.update(use_filter_object=True, use_filter_children=True, use_filter_collection=False,
                    use_filter_object_content=False)
        workspace_exchange._screen(screen)
        for override in ({'type': 'VIEW_3D'}, {'use_filter_children': 1}, {'use_filter_collection': 'yes'}):
            original = page.copy()
            page.update(override)
            with self.assertRaises(workspace_exchange.config.WorkspaceError):
                workspace_exchange._screen(screen)
            page.update(original)
        del page['use_filter_object_content']
        with self.assertRaises(workspace_exchange.config.WorkspaceError):
            workspace_exchange._screen(screen)


if __name__ == '__main__':
    unittest.main()
