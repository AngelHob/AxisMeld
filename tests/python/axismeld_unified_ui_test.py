# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Non-GUI contract for animation hosts, translated captions and menu destinations."""
from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
sys.path.insert(0, str(Path(__file__).parent))
from axismeld import menubar_actions, translations, translations_maya
from axismeld.workspace_menu_catalog import build_workspace_menubar, routes
from axismeld_menubar_ui_test import Layout, load_ui


class UnifiedMenuTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = build_workspace_menubar()

    def setUp(self):
        self.ui, lazy = load_ui()
        self.enterContext(patch.dict(sys.modules, lazy))
        self.ui._CATALOG = self.catalog
        self.ui._NODES.clear()
        self.ui._index(self.catalog['menus'])
        self.ui._MENU_NAMES = {key: 'host.' + key for key in self.ui._NODES}
        self.ctx = NS(mode='OBJECT', area=NS(type='VIEW_3D'), workspace=NS(name='Layout'),
                      window_manager=NS(axismeld_viewport_menus='ANIMATION',
                                        keyconfigs=NS(active=NS(name='AxisMeld_Maya_2026'))))

    def test_animation_hosts_match_blender_modes_and_leave_every_maya_row(self):
        for key, host, modes in (
                ('menubar.animation.key', 'VIEW3D_MT_object_animation', {'OBJECT', 'POSE'}),
                ('menubar.animation.visualize', 'VIEW3D_MT_pose_motion', {'POSE'})):
            original = deepcopy(self.ui._NODES[key]['children'])
            for mode in ('OBJECT', 'POSE', 'EDIT_MESH', 'EDIT_ARMATURE', 'SCULPT'):
                self.ctx.mode = mode
                nodes = self.ui._menu_nodes(self.ctx, key)
                # Menu composition is stable while the host reflects its native mode poll.
                native = nodes.pop(1)
                self.assertEqual(native['kind'], 'animation_native')
                self.assertEqual(self.ui._caption_context(native), '*')
                layout = Layout()
                self.ui._draw_item(layout, self.ctx, native)
                self.assertEqual(layout.log[0][:2], ('menu', host))
                self.assertEqual(layout.log[0][-1], mode in modes)
                self.assertEqual(nodes, original)
                self.assertEqual(self.ui._NODES[key]['children'], original)

    def test_other_editors_presets_and_menu_sets_do_not_gain_rows(self):
        key = 'menubar.animation.key'
        for area, preset, style in (('VIEW_3D', 'Blender', 'ANIMATION'),
                                    ('IMAGE_EDITOR', 'AxisMeld_Maya_2026', 'ANIMATION'),
                                    ('VIEW_3D', 'AxisMeld_Maya_2026', 'BLENDER'),
                                    ('VIEW_3D', 'AxisMeld_Maya_2026', 'RIGGING'),
                                    ('VIEW_3D', 'AxisMeld_Maya_2026', 'MAYA')):
            self.ctx.area.type = area
            self.ctx.window_manager.axismeld_viewport_menus = style
            self.ctx.window_manager.keyconfigs.active.name = preset
            self.assertEqual(self.ui._menu_nodes(self.ctx, key), self.ui._NODES[key]['children'])

    def test_workspace_context_is_limited_to_actual_maya_rows(self):
        context = translations_maya.WORKSPACE_CONTEXT
        terms = translations_maya.WORKSPACE_LABELS
        seen = {row.get('label') for row in self.ui._NODES.values()
                if self.ui._caption_context(row) == context}
        # The native sidebar context menu shares this translation context,
        # but its button does not belong to the Python workspace catalog.
        sidebar = 'Jump to Sidebar Tab…'
        native_menu = ROOT / 'source/blender/editors/interface/interface_context_menu.cc'
        self.assertIn(f'CTX_IFACE_("{context}", "{sidebar}")', native_menu.read_text(encoding='utf8'))
        self.assertEqual(terms[sidebar], '跳转到侧栏页签…')
        properties = ROOT / 'scripts/startup/bl_ui/space_properties.py'
        self.assertIn('("show_properties_common", "Common",', properties.read_text(encoding='utf8'))
        self.assertEqual(terms['Common'], '常用')
        self.assertEqual(seen, set(terms) - {sidebar, 'Common'})
        for label, target in terms.items():
            self.assertEqual(translations.TRANSLATIONS['zh_HANS'][context, label], target)
            native = {'origin': 'blender_extension', 'kind': 'native', 'label': label}
            self.assertNotEqual(self.ui._caption_context(native), context)
        for source, chinese in (('Surfaces', '曲面'), ('Control', '控制'), ('Key', '关键帧'),
                                ('Graph Editor', '曲线图编辑器'), ('Normalize Weights', '归一化权重'),
                                ('Stereo', '立体')):
            self.assertEqual(terms[source], chinese)
        layout = Layout()
        self.ui.draw_selected_menu_set(layout, self.ctx)
        self.assertEqual(layout.log[0][2]['text'], 'Key')
        self.assertEqual(layout.log[0][2]['text_ctxt'], context)

    def test_destination_hints_never_hide_the_reason_an_action_is_unavailable(self):
        expected = {key for key in menubar_actions.ACTIONS if key.startswith(('properties.', 'editor.'))}
        direct = {'editor.geometry_groups', 'editor.shader_groups', 'editor.trax', 'editor.sequencer',
                  'editor.viewport', 'editor.shape', 'editor.nodes', 'editor.assets'}
        self.assertEqual(len(expected), 24)
        self.assertEqual(set(self.ui._ACTION_HINTS), expected - direct)
        hints = {**self.ui._ACTION_HINTS, **{key: menubar_actions.ACTIONS[key]['reason'] for key in direct}}
        self.assertEqual(set(self.ui._SET_HINTS), set(self.catalog['sets']))
        for message in (*hints.values(), *self.ui._SET_HINTS.values()):
            self.assertIn(message, translations.ZH_HANS)
        roots = set().union(*self.catalog['sets'].values())
        reachable = routes(self.catalog, sorted(roots))
        rows = [row for row in self.ui._NODES.values() if row['id'] in reachable
                and row['kind'] == 'action' and row.get('action_key') in expected]
        self.assertEqual({row['action_key'] for row in rows}, expected)
        for node in rows:
            key = node['action_key']
            for enabled, reason in ((False, 'Source missing'), (True, '')):
                self.ui.menubar_runtime.available = Mock(return_value=(enabled, reason))
                layout = Layout()
                self.ui._draw_item(layout, self.ctx, node)
                _, _, _, props, active = next(r for r in layout.log if r[0] == 'operator')
                self.assertEqual((props.kind, props.key, active), ('action', key, enabled))
                self.assertEqual(props.reason, hints[key] if enabled else reason, node['id'])

    def test_tool_target_is_a_read_only_transient_query(self):
        prop = self.ui.WM_OT_axismeld_menubar_execute.__annotations__['axismeld_tool_target']
        self.assertEqual(prop['options'], {'HIDDEN', 'SKIP_SAVE'})
        self.assertNotIn('set', prop)
        self.ui.menubar_runtime.is_tool_target = Mock(return_value=True)
        self.ui.bpy.context = self.ctx
        self.assertTrue(prop['get'](NS(kind='command', key='transform.move', token='captured')))
        self.ui.menubar_runtime.is_tool_target.assert_called_once_with(
            self.ctx, 'command', 'transform.move', 'captured')


if __name__ == '__main__':
    unittest.main()
