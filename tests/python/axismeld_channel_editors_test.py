# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline Channel Box Edit routing, with real source_view and menu token checks."""

from contextlib import contextmanager
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import channel_actions, menubar_actions


class Item:
    def __init__(self, **values):
        self.__dict__.update(values)

    def as_pointer(self):
        return id(self)


class Context(Item):
    @contextmanager
    def temp_override(self, **kwargs):
        previous = vars(self).copy()
        self.__dict__.update(kwargs)
        self.screen = self.window.screen
        try:
            yield
        finally:
            vars(self).clear()
            vars(self).update(previous)


class Editors(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.c = Context(mode='OBJECT', scene=Item(), view_layer=Item(), region=None,
                         active_object=Item(session_uid=1, active_material_index=0, active_material=None),
                         preferences=NS(view=NS(border_width=1), system=NS(ui_scale=1)))
        self.view = self.viewport()
        self.parent = Item(parent=None, scene=self.c.scene, view_layer=self.c.view_layer, screen=self.view.id_data)
        self.c.window_manager = Item(windows=[self.parent])
        self.c.area = Item(type='PROPERTIES', x=400, y=0, width=250, height=300,
                           spaces=NS(active=Item(context='AXISMELD_CHANNEL', use_pin_id=False)),
                           regions=[Item(type='NAVIGATION_BAR', alignment='RIGHT', width=30, height=300)],
                           axismeld_tool_source=lambda: self.view)
        self.c.window = self.parent
        self.c.screen = self.parent.screen
        self.c.screen.areas.append(self.c.area)
        self.dock = NS(_CHANNEL='Channel Box', _current=lambda area: 'Channel Box',
                       _channel_token=lambda c: 'token', _channel_stamp=lambda c, token: repr((0, 0, 1)),
                       _channel_view=lambda c, token: (0, 0, 1), _attribute_token=lambda c: 'attr',
                       _attribute_pages=lambda c: ['OBJECT', 'MATERIAL'])
        bpy = NS(context=self.c, ops=NS(ui=NS(axismeld_attribute_tab=lambda *a, **kw: self.record(kw['page']))))
        ui = NS(__name__='bl_ui', __spec__=None, __path__=[str(ROOT / 'scripts/startup/bl_ui')],
                space_axismeld_dock=self.dock)
        modules = {'bl_ui': ui, 'bl_ui.space_axismeld_layout': NS(_t=lambda c, en, zh: en),
                   'bpy': bpy, 'bpy.types': NS(Operator=object), 'bpy.props': NS(StringProperty=lambda **kw: ''),
                   'axismeld.translations': NS(tip=str),
                   'axismeld.connection_editor': NS(KEY='window.connection_editor',
                                                    run=lambda c, target_axis: self.record(target_axis))}
        self.enterContext(patch.dict(sys.modules, modules))
        self.enterContext(patch.object(channel_actions, 'fields', return_value=[('location', 0)]))
        self.enterContext(patch.object(menubar_actions, 'available', return_value=(True, '')))
        self.enterContext(patch.object(menubar_actions, 'run', side_effect=lambda c, key: self.record(key)))
        self.enterContext(patch.object(menubar_actions, 'object_target', return_value='subject'))
        from bl_ui import space_axismeld_channel_editors
        self.editors = space_axismeld_channel_editors

    def viewport(self):
        region = Item(type='WINDOW', width=400, height=300)
        view = Item(type='VIEW_3D', x=0, y=0, width=400, height=300, axismeld_active_view_region=region,
                    regions=[region], axismeld_attribute_detached=False, axismeld_channel_detached=False)
        view.id_data = Item(areas=[view])
        return view

    def detach(self):
        self.parent.screen.areas.remove(self.c.area)
        self.c.screen = Item(areas=[self.c.area])
        self.c.window = Item(parent=self.parent, screen=self.c.screen, scene=self.c.scene, view_layer=self.c.view_layer)
        self.c.window_manager.windows.append(self.c.window)

    def record(self, name):
        self.calls.append((name, self.c.window, self.c.area))
        return {'RUNNING_MODAL'}

    def draw(self):
        buttons = []

        def operator(*args, **kwargs):
            buttons.append(self.editors.UI_OT_axismeld_channel_editor())
            return buttons[-1]

        self.editors.draw(NS(separator=lambda: None, row=lambda: NS(operator=operator)), self.c, 'token', (0, 0, 1))
        return {op.key: op for op in buttons}

    def check_routes(self):
        window, host = self.c.window, self.c.area
        buttons = self.draw()
        self.assertEqual(set(buttons), {'window.drivers', 'editor.graph', 'window.channel_control',
                                        'window.connection_editor', 'properties.attribute', 'window.shading_group'})
        for key, op in buttons.items():
            self.assertEqual(op.execute(self.c), {'FINISHED'})
            if op.page:
                self.assertEqual(self.calls.pop(), (op.page, window, host))
            else:
                name = ('location', 0) if key == 'window.connection_editor' else key
                self.assertEqual(self.calls.pop(), (name, self.parent, self.view))
            self.assertEqual((self.c.window, self.c.area), (window, host))
        self.assertEqual(buttons['properties.attribute'].page, 'OBJECT')
        self.assertEqual(buttons['window.shading_group'].page, 'MATERIAL')

    def test_main(self):
        self.check_routes()

    def test_floating(self):
        self.detach()
        self.check_routes()

    def test_lost_and_replaced(self):
        self.detach()
        buttons = self.draw()
        self.assertEqual(len(buttons), 6)
        self.view = None
        self.assertFalse(self.draw())
        for op in buttons.values():
            self.assertEqual(op.execute(self.c), {'CANCELLED'})
        self.view = self.viewport()
        self.view.id_data = self.parent.screen
        self.parent.screen.areas.append(self.view)
        for op in buttons.values():
            self.assertEqual(op.execute(self.c), {'CANCELLED'})
        self.assertFalse(self.calls)

    def test_changed_material(self):
        self.detach()
        op = self.draw()['window.shading_group']
        self.c.active_object.active_material = Item(session_uid=99)
        self.assertEqual(op.execute(self.c), {'CANCELLED'})
        self.assertFalse(self.calls)


if __name__ == '__main__':
    unittest.main()
