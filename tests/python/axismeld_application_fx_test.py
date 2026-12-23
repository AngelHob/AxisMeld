# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""FX navigation must only change the requested Properties editor or explicitly open a window."""
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import application_fx as fx, menubar_runtime as runtime, property_navigation as navigation
from axismeld import translations, workflows


class FX(unittest.TestCase):
    def setUp(self):
        self.obj = NS(session_uid=1, type='MESH', hide_select=False, visible_get=lambda **kwargs: True,
                      modifiers=[])
        self.ctx = NS(window=NS(as_pointer=lambda: 2), workspace=NS(session_uid=3),
                      scene=NS(session_uid=4), screen=NS(session_uid=5), mode='OBJECT',
                      window_manager=NS(is_interface_locked=False))
        self.space = NS(use_pin_id=False, pin_id=None, as_pointer=lambda: 6,
                        show_properties_physics=True, show_properties_scene=True, show_properties_particles=True)
        self.area = NS(as_pointer=lambda: 7, spaces=NS(active=self.space))
        self.source = NS(view_layer=NS(objects=NS(active=self.obj)),
                         area=NS(spaces=NS(active=NS(as_pointer=lambda: 8))))
        self.calls = []
        self.windows = []

        def open_editor(*args, editor):
            self.windows.append(editor)
            return {'FINISHED'}

        def set_tab(source, area, tab, search):
            self.assertIs(source, self.source)
            self.assertIs(area, self.area)
            self.calls.append((tab, search))
            return {'FINISHED'}

        self.enterContext(patch.dict(sys.modules, {
            'bpy': NS(ops=NS(screen=NS(axismeld_open_editor=open_editor))),
            'bl_ui': NS(space_axismeld_layout=NS(is_maya=lambda ctx: True))}))
        self.enterContext(patch.object(runtime, 'source_token', lambda c: 'view'))
        self.enterContext(patch.object(navigation, '_plan', lambda ctx, key: ((self.source, self.area), '')))
        self.enterContext(patch.object(navigation, '_set_tab', set_tab))
        self.enterContext(patch.object(translations, 'iface', lambda text: text))

    def test_empty_source_cannot_authorize_properties_navigation(self):
        key = 'fx.cloth'
        with self.assertNoLogs(fx.__name__), patch.object(runtime, 'source_token', return_value=''):
            self.assertFalse(fx.capture(self.ctx, key)[0])
            self.assertEqual(fx.run(self.ctx, key, 'forged'), {'CANCELLED'})
        self.assertFalse(self.calls)

    def test_only_exceptions_report_diagnostics(self):
        key = 'fx.cloth'
        stamp = fx.capture(self.ctx, key)[0]
        with self.assertNoLogs(fx.__name__):
            self.assertEqual(fx.run(self.ctx, key, 'stale'), {'CANCELLED'})
            self.assertFalse(fx.capture(self.ctx, 'fx.cache')[0])
        with patch.object(navigation, '_plan', side_effect=RuntimeError('unexpected')):
            with self.assertLogs(fx.__name__) as logged:
                self.assertFalse(fx.capture(self.ctx, key)[0])
            self.assertIn(key, logged.output[0])
        with patch.object(navigation, '_set_tab', side_effect=ValueError('unexpected')):
            with self.assertLogs(fx.__name__) as logged:
                self.assertEqual(fx.run(self.ctx, key, stamp), {'CANCELLED'})
            self.assertIn(key, logged.output[0])

    def test_scope_and_coverage(self):
        keys = []
        for root, en, zh, rows in fx.contributions():
            self.assertIn(root, (*workflows.MENU_ROOTS['FX'], 'menubar.cache'))
            self.assertTrue(en and zh and rows)
            for kind, key, label in rows:
                self.assertEqual(kind, 'fx')
                self.assertTrue(label and fx.ITEMS[key][1])
                keys.append(key)
        self.assertCountEqual(keys, list(fx.ITEMS))
        self.assertEqual(len(keys), 14)

    def test_geometry_and_physics_cache_need_existing_modifiers(self):
        for key, kind in (('fx.nodes_cache', 'NODES'), ('fx.cache', 'CLOTH')):
            self.assertFalse(fx.capture(self.ctx, key)[0])
            self.obj.modifiers.append(NS(type=kind))
            stamp, reason = fx.capture(self.ctx, key)
            self.assertTrue(stamp and not reason)
            self.obj.modifiers.clear()
            self.assertEqual(fx.run(self.ctx, key, stamp), {'CANCELLED'})
        self.assertFalse(self.calls or self.windows)

    def test_stale_pointer_pin_hidden_tab_and_key_replay(self):
        key = 'fx.cloth'
        stamp = fx.capture(self.ctx, key)[0]
        self.assertTrue(stamp)
        for block, field, value in ((self.obj, 'session_uid', 10), (self.obj, 'hide_select', True),
                                    (self.area, 'as_pointer', lambda: 20), (self.space, 'pin_id', self.obj),
                                    (self.space, 'show_properties_physics', False)):
            with patch.object(block, field, value):
                self.assertEqual(fx.run(self.ctx, key, stamp), {'CANCELLED'})
        self.assertEqual(fx.run(self.ctx, 'fx.fluid', stamp), {'CANCELLED'})
        self.assertFalse(self.calls or self.windows)

    def test_native_navigation_does_not_invoke_simulation(self):
        self.obj.modifiers.extend([NS(type='CLOTH'), NS(type='NODES')])
        for key, (_, _, tab, query) in fx.ITEMS.items():
            stamp, reason = fx.capture(self.ctx, key)
            self.assertTrue(stamp and not reason, (key, reason))
            self.assertEqual(fx.run(self.ctx, key, stamp), {'FINISHED'})
            if tab == 'WINDOW':
                self.assertEqual(self.windows[-1], query)
            else:
                self.assertEqual(self.calls[-1], (tab, query))
        self.assertEqual(len(self.windows), 2)
        self.assertEqual(len(self.calls), 12)


if __name__ == '__main__':
    unittest.main()
