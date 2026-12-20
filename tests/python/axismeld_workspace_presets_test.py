# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline checks for workspace presets, native editor IDs and screen partitions."""
import ast
from itertools import combinations
import json
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import workflows
from axismeld.workflows.workspaces import PRESETS, preset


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
        self.assertEqual(tuple(PRESETS), ('GENERAL', 'MODELING', 'MODELING_EXPERT', 'SCULPTING',
                                         'POSE_SCULPTING', 'UV', 'RIGGING', 'ANIMATION', 'FX',
                                         'RENDERING', 'RENDERING_EXPERT', 'HAIR_CURVES', 'HAIR_GROOM',
                                         'INSTANCING', 'SIMULATION', 'MOTION_GRAPHICS'))
        self.assertEqual(tuple(label[1] for label in PRESETS.values()),
                         ('常规', '建模 - 标准', '建模 - 专家', '雕刻', '姿态雕刻（形态键）',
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
            menu = {'GENERAL': 'MODELING', 'MODELING_EXPERT': 'MODELING', 'SCULPTING': 'MODELING',
                    'POSE_SCULPTING': 'MODELING', 'UV': 'MODELING', 'RENDERING_EXPERT': 'RENDERING',
                    'HAIR_CURVES': 'MODELING', 'HAIR_GROOM': 'MODELING', 'INSTANCING': 'MODELING',
                    'SIMULATION': 'FX', 'MOTION_GRAPHICS': 'ANIMATION'}.get(key, key)
            self.assertEqual(layout['menu'], menu)
        self.assertEqual(preset('GENERAL', 1920, 900)['shelf'], 'Poly Modeling')
        self.assertEqual(preset('MODELING_EXPERT', 1920, 900)['shelf'], 'Poly Modeling')
        self.assertEqual(preset('SCULPTING', 1920, 900)['shelf'], 'Sculpting')
        self.assertEqual(preset('UV', 1920, 900)['shelf'], 'UV Editing')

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
                    self.assertEqual(outliner['spaces'][0]['tools'], key != 'RENDERING_EXPERT')
                    view = area_for(layout, 'VIEW_3D')['spaces'][0]
                    self.assertEqual(view['type'], 'VIEW_3D')
                    self.assertTrue(view['header'] and view['tool_header'])
                    self.assertFalse(view['tools'])

    def test_scaled_general_and_specialist_sidebars(self):
        pages = {'GENERAL': 'Channel Box', 'MODELING': 'Modeling Toolkit', 'SCULPTING': 'Tool', 'UV': '',
                 'RIGGING': 'Channel Box', 'ANIMATION': 'Channel Box',
                 'FX': 'Attribute Editor', 'RENDERING': 'Attribute Editor', 'RENDERING_EXPERT': 'Attribute Editor'}
        for key, page in pages.items():
            for scale in (1, 2):
                layout = preset(key, 1920 * scale, 900 * scale, scale)
                self.assertEqual(area_for(layout, 'OUTLINER')['w'], 310 * scale)
                self.assertEqual(area_for(layout, 'TIMELINE')['h'], 94 * scale)
                view = area_for(layout, 'VIEW_3D')['spaces'][0]
                self.assertEqual(view['sidebar'], page)
                self.assertEqual(view['sidebar_width'], 281)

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
        editors = {'GENERAL': [], 'MODELING': [], 'SCULPTING': [], 'UV': ['UV', 'IMAGE_EDITOR'],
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
                    self.assertEqual([s['type'] for s in area['spaces']], tabs)

    def test_independent_state_and_invalid_input(self):
        layout = preset('GENERAL', 1920, 900)
        area_for(layout, 'VIEW_3D')['spaces'][0]['sidebar'] = 'Item'
        layout['windows'].append({})
        fresh = preset('GENERAL', 1920, 900)
        self.assertEqual(area_for(fresh, 'VIEW_3D')['spaces'][0]['sidebar'], 'Channel Box')
        self.assertEqual(fresh['windows'], [])
        for args in (('Missing', 900, 900), ('FX', 0, 700), ('UV', 800, -1),
                     ('GENERAL', 1.5, 300), ('GENERAL', 300, 32768),
                     ('GENERAL', 800, 700, float('nan')), ('GENERAL', 800, 700, 0)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                preset(*args)


if __name__ == '__main__':
    unittest.main()
