# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise add-on shelf identities, disabled buttons and viewport origin without Blender."""
from contextlib import contextmanager
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_shelf_separator_test import Layout, load_shelf, menu_modules
from axismeld import shelf_config, shelf_plugins


TAB = '常用插件'
PACKAGE = 'bl_ext.local.sample'
KEY = f'sidebar:{PACKAGE}:VIEW3D_PT_sample:曲面'
BUTTON = 'wm.axismeld_shelf_plugin'


def pointer(**kw):
    obj = NS(**kw)
    obj.as_pointer = lambda: id(obj)
    return obj


def window():
    view = pointer(type='WINDOW', width=720, height=480)
    area = pointer(type='VIEW_3D', width=720, height=480, x=0, y=0, regions=[view, pointer(type='UI')])
    return pointer(screen=pointer(areas=[area]), scene=pointer(), view_layer=pointer(), workspace={})


class PluginShelf(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'shelves.json'
        self.s = load_shelf(self.path)
        self.path.write_text(json.dumps(dict(schema_version=1, shelves={**self.s._DEFAULTS, TAB: []})))
        self.primary, self.second = window(), window()
        self.ctx = NS(maya=True, chinese=True, area=None, workspace={}, window=self.primary,
                      scene=self.primary.scene, axismeld_shelf_tab=TAB, temp_override=self.override,
                      window_manager=NS(windows=[self.primary, self.second], axismeld_shelf=TAB))
        self.base = type('Panel', (), {})
        self.s.bpy.types = NS(Panel=self.base)
        self.registry = vars(self.s.bpy.types)
        self.sample = self.panel('VIEW3D_PT_sample')
        self.addon = NS(__addon_enabled__=True)
        self.dock = NS(_sidebar=lambda area: area.regions[1], _current=lambda area: None,
                       show_plugin_category=self.show)
        modules = patch.dict(sys.modules, {PACKAGE: self.addon, 'other': NS(__addon_enabled__=True),
                                         'bl_ui': NS(space_axismeld_dock=self.dock)})
        modules.start()
        self.addCleanup(modules.stop)
        self.assertEqual(self.s.pages()[TAB], [])

    def panel(self, name, module=PACKAGE + '.ui', category='曲面', **extra):
        panel = type(name, (self.base,), dict(__module__=module, bl_rna=NS(identifier=name), is_registered=True,
                                             bl_space_type='VIEW_3D', bl_region_type='UI',
                                             bl_category=category, **extra))
        self.registry[name] = panel
        return panel

    @contextmanager
    def override(self, **fields):
        with patch.dict(vars(self.ctx), fields):
            yield

    def show(self, win, area, destination, check):
        self.check = check
        return check(self.ctx)

    def draw(self, pin=False):
        layout = Layout()
        if pin:
            self.s.AXISMELD_MT_shelf_plugins.draw(NS(layout=layout), self.ctx)
        else:
            self.s.draw_items(layout, self.ctx, None)
        row, = (entry for entry in layout.log if entry[:2] == ('operator', BUTTON))
        op = row[3]
        if pin:
            op.axismeld_shelf_index = -1
        else:
            op.pin = False
        op.report = lambda level, message: self.fail(message)
        return op, row[4]

    def execute(self, op):
        return self.s.WM_OT_axismeld_shelf_plugin.execute(op, self.ctx)

    def pin(self):
        op, enabled = self.draw(pin=True)
        self.assertTrue(enabled)
        self.assertEqual(op.axismeld_shelf_key, KEY)
        self.assertEqual(self.execute(op), {'FINISHED'})
        self.assertEqual(self.s.pages()[TAB], [KEY])
        self.assertFalse(self.draw(pin=True)[1])
        self.assertEqual(self.execute(op), {'CANCELLED'})

    def test_registration_and_collision(self):
        self.panel('VIEW3D_PT_z')
        self.panel('VIEW3D_PT_child', 'other', bl_parent_id='VIEW3D_PT_sample')
        self.panel('VIEW3D_PT_not_registered', 'other').is_registered = False
        self.panel('VIEW3D_PT_old', 'other')
        del self.registry['VIEW3D_PT_old']
        self.pin()
        click, enabled = self.draw()
        self.assertTrue(enabled)
        foreign = self.panel('VIEW3D_PT_conflict', 'other')
        self.assertFalse(self.draw()[1])
        self.assertIn('分类', self.draw()[0].hint)
        self.assertEqual(self.execute(click), {'CANCELLED'})
        foreign.is_registered = False
        self.assertTrue(self.draw()[1])
        self.sample.bl_category = '不同分类'
        self.assertFalse(self.draw()[1])  # Another panel by this owner cannot silently replace the anchor.
        self.sample.bl_category = '曲面'
        self.sample.bl_owner_id = 'other'
        self.assertFalse(self.draw()[1])
        self.sample.bl_owner_id = PACKAGE
        self.assertTrue(self.draw()[1])
        self.panel('VIEW3D_PT_builtin', 'bl_ui.space_view3d')
        self.assertFalse(self.draw()[1])

    def test_disabled_restart_and_remove(self):
        self.pin()
        self.assertEqual(json.loads(self.path.read_bytes())['schema_version'], 5)
        self.addon.__addon_enabled__ = False
        self.s._reload()
        op, enabled = self.draw()
        self.assertFalse(enabled)
        self.assertIn('停用', op.hint)
        self.assertEqual(self.execute(op), {'CANCELLED'})
        self.assertFalse(self.addon.__addon_enabled__)
        del sys.modules[PACKAGE]
        self.sample.is_registered = False
        self.panel('VIEW3D_PT_replacement', 'other')
        self.assertEqual(self.execute(op), {'CANCELLED'})
        self.assertFalse(self.draw()[1])
        self.ctx.axismeld_shelf_index, self.ctx.axismeld_shelf_key = 0, KEY
        layout = Layout()
        with menu_modules():
            self.s.AXISMELD_MT_shelf_button.draw(NS(layout=layout), self.ctx)
        remove, = (row[3] for row in layout.log if row[:2] == ('operator', 'wm.axismeld_shelf_edit')
                   and row[3].action == 'remove' and row[4])
        self.assertEqual(self.s.WM_OT_axismeld_shelf_edit.execute(remove, self.ctx), {'FINISHED'})
        self.assertEqual(self.s.pages()[TAB], [])
        self.assertEqual(json.loads(self.path.read_bytes())['schema_version'], 1)
        remove.action, remove.revision = 'restore', self.s._revision_token()
        self.assertEqual(self.s.WM_OT_axismeld_shelf_edit.execute(remove, self.ctx), {'FINISHED'})
        self.assertFalse(self.draw()[1])

    def test_source_and_retry(self):
        self.pin()
        click, _ = self.draw()
        self.assertEqual(self.execute(click), {'FINISHED'})
        with self.override(window=self.second, scene=self.second.scene, area=self.second.screen.areas[0]):
            self.assertEqual(self.execute(click), {'CANCELLED'})
            self.assertFalse(self.check(self.ctx))
        area = self.primary.screen.areas[0]
        with self.override(area=area):
            self.assertTrue(self.check(self.ctx))
            self.addon.__addon_enabled__ = False
            self.assertFalse(self.check(self.ctx))
            self.addon.__addon_enabled__ = True
            self.ctx.workspace['axismeld_layout_locked'] = 1
            self.assertFalse(self.check(self.ctx))
            self.ctx.workspace.clear()
            self.assertTrue(self.check(self.ctx))
            self.s._reload()
            self.assertFalse(self.check(self.ctx))
        self.assertEqual(self.execute(click), {'CANCELLED'})
        click, _ = self.draw()
        self.primary.screen.areas[:] = self.second.screen.areas
        self.assertEqual(self.execute(click), {'CANCELLED'})
        with self.override(maya=False):
            self.assertFalse(self.s.WM_OT_axismeld_shelf_plugin.poll(self.ctx))
            self.assertFalse(self.s.AXISMELD_MT_shelf_plugins.poll(self.ctx))

    def test_legacy_profiles_round_trip_without_rewriting_other_buttons(self):
        styled = shelf_config.appearance('move', label='移动')
        popup = shelf_config.with_popup(styled, ['selection.clear'], self.s._ALLOWED)
        double = shelf_config.with_double_click(popup, 'selection.select_all', self.s._ALLOWED)
        for version, item in enumerate(('move', styled, popup, double), 1):
            with self.subTest(version=version):
                pages = {**self.s._DEFAULTS, TAB: [item]}
                original = json.dumps(dict(schema_version=version, shelves=pages)).encode()
                self.path.write_bytes(original)
                self.s._reload()
                self.assertEqual(self.s.pages(), pages)
                self.assertEqual(self.path.read_bytes(), original)
                op, enabled = self.draw(pin=True)
                self.assertTrue(enabled)
                self.assertEqual(self.execute(op), {'FINISHED'})
                self.assertEqual(self.path.with_suffix('.json.bak').read_bytes(), original)
                self.s._reload()
                self.assertEqual(self.s.pages()[TAB], [item, KEY])
                remove = NS(tab=TAB, action='remove', index=1, expected=KEY, revision=self.s._revision_token())
                self.assertEqual(self.s.WM_OT_axismeld_shelf_edit.execute(remove, self.ctx), {'FINISHED'})
                self.assertEqual(json.loads(self.path.read_bytes()), json.loads(original))

    def test_filters_and_stale_pin(self):
        menu, _ = self.draw(pin=True)
        self.addon.__addon_enabled__ = False
        self.assertEqual(self.execute(menu), {'CANCELLED'})
        self.addon.__addon_enabled__ = True
        hidden = NS(use_filter_by_owner=True, owner_ids=[NS(name='other')])
        self.assertIsNotNone(shelf_plugins.Catalog(self.s.bpy.types, hidden).reason(KEY))
        hidden.owner_ids.append(NS(name=PACKAGE))
        self.assertIsNone(shelf_plugins.Catalog(self.s.bpy.types, hidden).reason(KEY))
        self.sample.bl_category = 'Item'
        self.assertFalse(self.draw(pin=True)[1])
        self.assertEqual(self.execute(menu), {'CANCELLED'})
        self.assertEqual(self.s.pages()[TAB], [])

    def test_strict_format(self):
        allowed = self.s._ALLOWED
        page = self.path.with_suffix('.axmshelf')
        item = shelf_config.appearance(KEY, label='工具')
        with self.assertRaises(ValueError):
            shelf_config.export_page(page, TAB, [item], allowed, legacy=True)
        shelf_config.export_page(page, TAB, [item], allowed)
        self.assertEqual(shelf_config.read_page(page, allowed)[:2], (TAB, [item]))
        invalid = ('sidebar:../fixture:VIEW3D_PT_identifier:名称', 'sidebar:bl_ui:VIEW3D_PT_identifier:名称',
                   'sidebar:bad.name:VIEW3D_PT_identifier:名称', 'sidebar:valid:eval():名称', KEY + '\x00',
                   KEY + '\u202e', KEY + '长' * 22, dict(item, code='anything'), dict(item, double_click='eval'))
        for bad in invalid:
            with self.subTest(item=bad), self.assertRaises(ValueError):
                shelf_config.export_page(self.path.with_name('bad.axmshelf'), TAB, [bad], allowed)
        for version in range(1, 5):
            page.write_text(json.dumps(dict(schema_version=version, name=TAB, items=[KEY])))
            with self.assertRaises(ValueError):
                shelf_config.read_page(page, allowed)
        drop = NS(key=KEY, destination=TAB, source=-1, copy_index=-1)
        self.assertEqual(self.s.WM_OT_axismeld_shelf_drop.execute(drop, self.ctx), {'CANCELLED'})
        self.assertFalse(self.s._bindable(KEY))
        self.assertEqual(self.s.pages()[TAB], [])


class PluginReveal(unittest.TestCase):
    def test_no_visible_panel_and_superseded_request(self):
        from axismeld_channel_targets_test import MenuTargets
        from contextlib import nullcontext

        fixture = MenuTargets()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        dock = fixture.dock
        win = window()
        area = win.screen.areas[0]
        space = pointer(show_region_ui=False)
        area.spaces, area.tag_redraw = NS(active=space), lambda: None
        sidebar = area.regions[1]
        sidebar.width = 270
        sidebar.active_panel_category = 'Item'
        sidebar.is_property_readonly = lambda name: False
        draws, timers, notices, validations = [], [], [], []
        dock.bpy.types.SpaceView3D = NS(
            draw_handler_add=lambda callback, *args: draws.append(callback) or callback,
            draw_handler_remove=lambda handle, kind: draws.remove(handle))
        dock.bpy.app.timers = NS(register=lambda callback, **kwargs: timers.append(callback))
        manager = NS(windows=[win], popup_menu=lambda callback, **kwargs: notices.append(kwargs['title']))
        ctx = dock.bpy.context = NS(window=win, area=area, region=sidebar, window_manager=manager,
                                   workspace={}, temp_override=lambda **kw: nullcontext())

        def validate(context, *, live=True):
            validations.append(live)
            return True

        with patch.object(dock, '_activate', return_value=False) as activate:
            self.assertTrue(dock.show_plugin_category(win, area, KEY, validate))
            self.assertTrue(space.show_region_ui)
            ctx.region = pointer(type='UI', width=270)
            draws[0]()
            for _ in range(10):
                self.assertEqual(timers[0](), .04)
            self.assertEqual(validations, [True])
            ctx.region = sidebar
            draws[0]()
            self.assertIsNone(timers.pop()())
            self.assertFalse(space.show_region_ui)
            self.assertEqual(validations, [True, False, True])
            self.assertIn('曲面', notices[0])
            self.assertFalse(draws or dock._pending or dock._plugin_draws)
            self.assertTrue(dock.show_plugin_category(win, area, KEY, validate))
            draws[0]()
            sidebar.active_panel_category = 'View'
            self.assertIsNone(timers.pop()())
            self.assertTrue(space.show_region_ui)
            self.assertEqual(len(notices), 1)
            self.assertEqual(activate.call_count, 1)
            self.assertTrue(dock.show_plugin_category(win, area, KEY, validate))
            draws[0]()
            self.assertIsNone(timers.pop()())
            self.assertTrue(space.show_region_ui)
            self.assertEqual(sidebar.active_panel_category, 'View')
            self.assertEqual(len(notices), 2)
            space.show_region_ui = False
            self.assertTrue(dock.show_plugin_category(win, area, KEY, validate))
            for _ in range(23):
                self.assertEqual(timers[0](), .04)
            self.assertIsNone(timers.pop()())
            self.assertFalse(space.show_region_ui)
            self.assertEqual(len(notices), 3)
            self.assertFalse(draws or dock._pending or dock._plugin_draws)


if __name__ == '__main__':
    unittest.main()
