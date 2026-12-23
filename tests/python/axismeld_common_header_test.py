# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise Common header placement and its existing operators without Blender."""

from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace as NS
import unittest
from unittest.mock import patch


class Layout:
    def __init__(self, parent=None):
        self.parent = parent
        self.calls = parent.calls if parent else []
        self.context = {}
        self.rows = []
        self.gaps = []
        self.options = []

    def separator(self, *, factor):
        self.gaps.append(factor)

    def popover(self, *, panel, text):
        self.options.append((panel, text))

    def row(self, **kwargs):
        child = Layout(self)
        self.rows.append(child)
        return child

    def prop(self, owner, name, **kwargs):
        self.calls.append(NS(row=self, owner=owner, name=name, **kwargs))

    def context_string_set(self, key, value):
        self.context[key] = value

    def operator(self, name, **kwargs):
        op = NS(row=self, name=name, **kwargs)
        self.calls.append(op)
        return op


class CommonHeaderTest(unittest.TestCase):
    def setUp(self):
        scripts = Path(__file__).resolve().parents[2] / 'scripts'
        types = NS(Operator=object, Menu=object, GizmoGroup=object)
        ui = ModuleType('bl_ui')
        ui.__path__ = [str(scripts / 'startup' / 'bl_ui')]
        modules = patch.dict(sys.modules, {
            'bpy': NS(types=types), 'bpy.types': types,
            'bpy.props': NS(EnumProperty=dict, StringProperty=dict),
            'mathutils': NS(Matrix=object, Vector=object),
            'bl_ui': ui,
            'bl_ui.space_axismeld_channel_preview': NS(),
            'bl_ui.space_axismeld_layout': NS(_t=None, is_maya_panel=lambda c: c.maya),
            'bl_ui.space_axismeld_dock': NS(_panel_token=lambda c, a: 'panel', _CHANNEL='channel',
                                            _current=lambda area: 'channel'),
        })
        modules.start()
        self.addCleanup(modules.stop)
        with patch.object(sys, 'path', [str(scripts / 'modules'), *sys.path]):
            import bl_ui.space_axismeld_channel_controls as controls
        self.controls = controls
        view = NS(context='AXISMELD_CHANNEL', use_pin_id=False, show_region_header=True, show_properties_common=True)
        area = NS(type='PROPERTIES', spaces=NS(active=view), axismeld_channel_detached=False)
        self.context = NS(space_data=view, area=area, region=NS(width=340), mode='OBJECT',
                          screen=NS(show_fullscreen=False), maya=True, preferences=NS(system=NS(ui_scale=1.0)))

    def test_search_and_buttons_share_one_row(self):
        header, panel = Layout(), Layout()
        self.assertTrue(self.controls.draw_common_search(header, self.context))
        self.controls.draw(panel, self.context)
        self.assertEqual(panel.rows, [])
        search, mode, speed, curve = header.calls
        self.assertIs(search.owner, self.context.space_data)
        self.assertEqual(search.name, 'search_filter')
        self.assertEqual((mode.icon, speed.text, curve.icon), ('MOUSE_MMB_DRAG', '1×', 'IPO_LINEAR'))
        for button, action in zip((mode, speed, curve), ('MODE', 'SPEED', 'CURVE')):
            self.assertIs(button.row.parent.parent, search.row.parent)
            self.assertEqual((button.name, button.action), ('ui.axismeld_channel_controls', action))
            self.assertEqual(button.row.context['axismeld_control_action'], action)
            self.assertEqual(button.row.context['axismeld_control_source'], button.source)
        with patch.object(self.controls, 'save') as save:
            invoke = self.controls.UI_OT_axismeld_channel_controls.invoke
            self.assertEqual(invoke(speed, self.context, NS(shift=True)), {'FINISHED'})
            save.assert_called_once_with(self.context, self.controls.Settings(speed=0.1))

    def test_outer_gaps_and_options_stay_in_the_same_header_group(self):
        for width in (200, 279, 450, 720):
            with self.subTest(width=width):
                self.context.region.width = width
                header = Layout()
                self.assertTrue(self.controls.draw_common_search(header, self.context))
                line, = header.rows
                self.assertEqual(line.options, [('PROPERTIES_PT_options', '')])
                left, right = line.gaps
                self.assertGreater(left, 0)
                self.assertEqual(left, right)
                search, mode, speed, curve = header.calls
                self.assertGreaterEqual(search.row.ui_units_x, 2)
                self.assertEqual((mode.row.ui_units_x, curve.row.ui_units_x), (1.0, 1.0))

    def test_scaled_narrow_header_with_manipulators_off(self):
        self.context.preferences.system.ui_scale = 2.0
        self.context.region.width = 400
        header = Layout()
        with patch.object(self.controls, 'settings', return_value=self.controls.Settings(mode='OFF')):
            self.assertTrue(self.controls.draw_common_search(header, self.context))
        search, mode, speed, curve = header.calls
        self.assertEqual((mode.icon, speed.icon, speed.text), ('CANCEL', 'TIME', ''))
        self.assertEqual([b.row.enabled for b in (mode, speed, curve)], [True, False, False])
        self.assertGreaterEqual(search.row.ui_units_x, 2)
        self.assertLessEqual(search.row.ui_units_x + mode.row.parent.ui_units_x, 6)

    def test_native_search_fallback(self):
        for owner, attr, value in ((self.context, 'maya', False),
                                   (self.context.screen, 'show_fullscreen', True),
                                   (self.context.space_data, 'show_properties_common', False),
                                   (self.context.space_data, 'context', 'OBJECT'),
                                   (self.context.space_data, 'use_pin_id', True)):
            with patch.object(owner, attr, value):
                header = Layout()
                self.assertFalse(self.controls.draw_common_search(header, self.context))
                self.assertEqual(header.rows, [])

    def test_hidden_header_and_legacy_view_keep_panel_row(self):
        for owner, attr, value in ((self.context.space_data, 'show_region_header', False),
                                   (self.context.area, 'type', 'VIEW_3D')):
            with patch.object(owner, attr, value):
                panel = Layout()
                self.assertFalse(self.controls.draw_common_search(Layout(), self.context))
                self.controls.draw(panel, self.context)
                self.assertEqual([b.action for b in panel.calls], ['MODE', 'SPEED', 'CURVE'])


if __name__ == '__main__':
    unittest.main()
