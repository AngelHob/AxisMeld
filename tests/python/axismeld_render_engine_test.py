# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Runtime renderer projection. No Blender, graphics, rendering or network."""
from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_menubar_ui_test import Layout, load_ui

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import menubar_native, translations
from axismeld.menubar_catalog import _walk
from axismeld.workspace_menu_catalog import build_workspace_menubar

ROOT = 'menubar.arnold'
USING = 'maya.menubar.rendering.render.render_using'
LIGHTS = 'maya.menubar.arnold.lights'
UTILITIES = 'maya.menubar.arnold.utilities'


class EngineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = build_workspace_menubar()
        cls.nodes = {row['id']: row for row in _walk(cls.catalog['menus'])}

    def setUp(self):
        self.ui, lazy = load_ui()
        self.enterContext(patch.dict(sys.modules, lazy))
        self.ui._CATALOG = self.catalog
        # load_ui isolates the pre-projection renderer from application-owned menu sets.
        self.ui._APPLICATION_SETS = self.catalog['sets']
        # Keep the compatibility aliases indexed by the actual UI module.
        self.ui._NODES.update(self.nodes)
        legacy = 'menubar.action.editor.shader'
        self.assertEqual(self.ui._NODES[legacy]['action_key'], 'editor.shader')
        self.ui._NODES[legacy] = dict(self.nodes['maya.common.windows.rendering_editors.hypershade'], id=legacy)
        self.ui._MENU_NAMES = {name: name for name, row in self.nodes.items() if row['kind'] == 'menu'}
        self.ctx = SimpleNamespace(window=None,
            scene=SimpleNamespace(render=SimpleNamespace(engine='BLENDER_EEVEE')),
            window_manager=SimpleNamespace(keyconfigs=SimpleNamespace(active=SimpleNamespace(name='AxisMeld_Maya_2026'))))
        labels = {'BLENDER_EEVEE': 'EEVEE', 'BLENDER_WORKBENCH': 'Workbench', 'CYCLES': 'Cycles',
                  'TEST_ENGINE': 'Test Renderer · 3D'}
        self.ui.bpy.types.UILayout = SimpleNamespace(
            enum_item_name=lambda data, prop, value: labels.get(value, '') if prop == 'engine' else '')

    def test_all_menu_sets_follow_scene_and_live_engine_name(self):
        for engine, title in (('BLENDER_EEVEE', 'EEVEE'), ('CYCLES', 'Cycles'),
                              ('BLENDER_WORKBENCH', 'Workbench'), ('TEST_ENGINE', 'Test Renderer · 3D')):
            self.ctx.scene.render.engine = engine
            for name, order in self.catalog['sets'].items():
                self.ctx.window_manager.axismeld_menubar_set = name
                layout = Layout()
                self.assertTrue(self.ui.draw_bar(layout, self.ctx))
                rows = [row for row in layout.log if row[0] == 'menu']
                self.assertEqual([row[1] for row in rows], list(order))
                item = rows[order.index(ROOT)][2]
                self.assertEqual(item['text'], title)
                self.assertFalse(item['translate'])
                self.assertEqual(self.ctx.scene.render.engine, engine)
        self.assertEqual(self.ui._menu_class(ROOT).bl_label, 'Renderer')
        self.assertEqual(self.ui._engine_title(SimpleNamespace()), 'Renderer')

    def test_order_and_existing_bindings(self):
        rows = self.ui._menu_nodes(self.ctx, ROOT)
        self.assertEqual([row.get('native_key') or row.get('action_key') or row['kind'] for row in rows],
                         ['engine_selector', 'render.image', 'render.animation', 'render.view_render',
                          'properties.render', 'separator', 'file.export', 'menu', 'editor.shader',
                          'create.volume', 'menu', 'separator', 'help.manual', 'help.about'])
        self.assertEqual([row['id'] for row in rows if row['kind'] == 'menu'], [LIGHTS, UTILITIES])
        icons = [row['icon'] for row in rows if row['kind'] != 'separator']
        self.assertEqual(len(set(icons)), len(icons))
        lights = self.ui._menu_nodes(self.ctx, LIGHTS)
        self.assertEqual([row.get('action_key') or row.get('command') for row in lights], [
            'object.create_ambient_light', 'create.light_sun', 'create.light_point', 'create.light_spot',
            'create.light_area', 'object.create_volume_light'])
        self.assertEqual([row['kind'] for row in lights], ['command', *(['action'] * 4), 'command'])
        tools = self.ui._menu_nodes(self.ctx, UTILITIES)
        self.assertEqual([row.get('action_key') or row.get('native_key') for row in tools],
                         ['editor.compositor', 'render.play_animation', 'render.lock_interface'])
        for row in rows + lights + tools:
            if row['kind'] == 'separator':
                continue
            self.assertNotIn('Arnold', row['label'])
            self.assertIn(row['label'], translations.ZH_HANS)
            self.assertNotIn('options', row)
            if row['kind'] == 'action':
                self.assertEqual(row['action_key'], self.ui._NODES[row['id']]['action_key'])
            if row['kind'] == 'native':
                self.assertIn(row['native_key'], menubar_native.NATIVE_KEYS)

    def test_both_engine_selectors_use_the_current_scene(self):
        class Selector:
            def prop_menu_enum(self, owner, name, **kw):
                self.result = owner, name

        for menu in (ROOT, 'menubar.rendering.render'):
            row, = [n for n in self.ui._menu_nodes(self.ctx, menu) if n.get('id') == USING]
            self.assertEqual(row['kind'], 'engine_selector')
            layout = Selector()
            self.ui._draw_item(layout, self.ctx, row)
            self.assertEqual(layout.result, (self.ctx.scene.render, 'engine'))
        layout = Layout()
        self.ui.draw_menu(layout, self.ctx, USING)
        self.assertEqual(layout.log, [('prop', (self.ctx.scene.render, 'engine'), {'expand': True})])

    def test_original_capture_and_every_previous_action_survive(self):
        before = deepcopy(self.nodes[ROOT])
        for key in (ROOT, LIGHTS, UTILITIES, USING, 'menubar.rendering.render'):
            self.ui._menu_nodes(self.ctx, key)
        self.assertEqual(self.nodes[ROOT], before)
        self.assertEqual(before['label'], 'Arnold')
        self.assertEqual(self.nodes[USING]['children'][-1]['label'], 'Arnold Renderer')
        # If an actual binding is added to a previously disabled capture, revisit the projection.
        for root in (ROOT, USING):
            self.assertFalse([n['id'] for n in _walk([self.nodes[root]])
                              if n['kind'] not in {'menu', 'disabled', 'separator'}])


if __name__ == '__main__':
    unittest.main()
