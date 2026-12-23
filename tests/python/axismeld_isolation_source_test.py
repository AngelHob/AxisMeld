# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UI source regression without a host process. Run with ordinary Python."""
import importlib.util
import json
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace as NS
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
TOKEN = 'a' * 32
OTHER = 'b' * 32


class Item(NS):
    def as_pointer(self):
        return id(self)

    @property
    def session_uid(self):
        return id(self)

    def __eq__(self, other):
        return self is other

    def __ne__(self, other):
        return self is not other


class Operator:
    source = token = name = ''
    action = 'CREATE'
    kind = 'ISOLATE'
    auto_name = toggle = False
    proof = ''

    def report(self, flags, message):
        self.warning = message


class Layout:
    def __init__(self, ui):
        self.ui = ui
        self.buttons = []
        self.context_string_set = Mock()
        self.label = Mock()
        self.separator = Mock()
        self.menu = Mock()

    def row(self, **kwargs):
        return self

    def operator(self, key, **kwargs):
        op = NS() if key == 'view3d.localview' else getattr(self.ui, 'VIEW3D_OT_' + key.split('.')[1])()
        self.buttons.append(op)
        return op


def load_ui():
    dock = NS(_panel_token=lambda c, a: ':'.join(str(i.as_pointer()) for i in
                                               (c.window, c.screen, a, a.spaces.active)))
    layout = NS(is_maya_panel=lambda c: True, _source=None, _t=lambda c, en, zh: en)
    package = ModuleType('bl_ui')
    package.__path__ = [str(ROOT / 'scripts/startup/bl_ui')]
    props = NS(BoolProperty=dict, EnumProperty=dict, FloatProperty=dict, FloatVectorProperty=dict,
               CollectionProperty=dict, IntProperty=dict, PointerProperty=dict, StringProperty=dict)
    bpy = NS(types=NS(Panel=object, UIList=object, Menu=object, Operator=Operator, PropertyGroup=object, Object=object),
             props=props,
             app=NS(handlers=NS(persistent=lambda fn: fn)), ops=Mock(), data=NS())
    modules = {
        'bl_ui': package,
        'bl_ui.space_axismeld_cad': NS(classes=()),
        'bl_ui.space_axismeld_menubar': NS(_shortcut_context=None),
        'bl_ui.space_axismeld_shelf': NS(panel_row=lambda row, context, command: None),
        'bpy.props': bpy.props, 'bl_ui.space_axismeld_layout': layout, 'bl_ui.space_axismeld_dock': dock,
        'bpy': bpy, 'bpy.types': bpy.types, 'axismeld.viewport_presets': NS(),
        'axismeld.modeling_common_ops': NS(viewport_filter_checked=None, viewport_grid_property=None),
    }
    stub = patch.dict(sys.modules, modules)
    stub.start()
    unittest.addModuleCleanup(stub.stop)
    spec = importlib.util.spec_from_file_location('bl_ui.space_axismeld_view',
                                                  ROOT / 'scripts/startup/bl_ui/space_axismeld_view.py')
    ui = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ui)
    return ui


class IsolationSource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        paths = patch.object(sys, 'path', [str(ROOT / 'scripts/modules'), *sys.path])
        paths.start()
        cls.addClassCleanup(paths.stop)
        cls.ui = load_ui()

    def setUp(self):
        self.iso = self.ui.isolation
        raw = json.dumps({'version': 1, 'sets': [[TOKEN, '书签:A', 1], [OTHER, 'B', 0]]})
        self.a, self.b = [Item(axismeld_isolate_bookmarks=raw, is_editable=True, library=None,
                               override_library=None) for _ in range(2)]
        self.data = self.ui.bpy.data
        self.data.scenes, self.data.objects = [self.a, self.b], []
        view = Item(local_view=Item())
        area = Item(type='VIEW_3D', spaces=NS(active=view))
        win = Item(screen=Item(), scene=self.a, view_layer=Item())
        self.c = Item(**vars(win), window=win, area=area, space_data=view, mode='OBJECT', region=Item(),
                      window_manager=NS(invoke_props_dialog=Mock(return_value={'RUNNING_MODAL'}), popup_menu=Mock()))
        self.layout = Layout(self.ui)
        self.ui.VIEW3D_MT_axismeld_isolation_bookmarks.draw(NS(layout=self.layout), self.c)
        self.auto, self.create, self.recall, self.edit = self.layout.buttons[:4]
        self.assertTrue(self.auto.auto_name)
        self.assertFalse(self.create.auto_name)
        self.assertEqual(self.auto.source, self.create.source)

    def switch(self, key, value):
        setattr(self.c.window, key, value)
        setattr(self.c, key, value)

    def assert_stale(self, *ops):
        before = [scene.axismeld_isolate_bookmarks for scene in self.data.scenes]
        with patch.object(self.iso, 'change') as change, patch.object(self.iso, 'edit') as edit, \
                patch.object(self.iso, 'current') as current:
            for op in ops:
                self.assertEqual(op.execute(self.c), {'CANCELLED'})
                self.assertTrue(op.warning)
            change.assert_not_called()
            edit.assert_not_called()
            current.assert_not_called()
        self.assertEqual(before, [scene.axismeld_isolate_bookmarks for scene in self.data.scenes])

    def test_copy(self):
        with patch.object(self.iso, 'current', return_value=[Item()]):
            for op in (self.create, self.edit):
                self.assertEqual(op.invoke(self.c, None), {'RUNNING_MODAL'})
        self.switch('scene', self.b)
        for self.edit.action in ('RENAME', 'UPDATE', 'DELETE'):
            self.assert_stale(self.auto, self.create, self.edit, self.recall)
        self.assertEqual(self.edit.invoke(self.c, None), {'CANCELLED'})

    def test_panel(self):
        for key in ('screen', 'view_layer'):
            old = getattr(self.c, key)
            self.switch(key, Item())
            self.assert_stale(self.edit, self.recall)
            self.switch(key, old)
        for owner, key in ((self.c, 'window'), (self.c, 'area'), (self.c.space_data, 'local_view')):
            with patch.object(owner, key, Item(**vars(getattr(owner, key)))):
                self.assert_stale(self.edit, self.recall)
        with patch.object(self.c, 'space_data', Item(local_view=Item())):
            layout = Layout(self.ui)
            self.ui.VIEW3D_MT_axismeld_isolation_bookmarks.draw(NS(layout=layout), self.c)
        self.assert_stale(*layout.buttons)

    def test_rename_and_update(self):
        self.assertEqual(self.edit.invoke(self.c, None), {'RUNNING_MODAL'})
        self.iso.edit(self.data, self.a, 'RENAME', token=TOKEN, name='external')
        for self.edit.action in ('RENAME', 'UPDATE', 'DELETE'):
            self.assert_stale(self.edit, self.recall)
        self.assertEqual(self.edit.invoke(self.c, None), {'CANCELLED'})
        self.iso.edit(self.data, self.a, 'RENAME', token=TOKEN, name='书签:A')
        self.iso.edit(self.data, self.a, 'UPDATE', token=TOKEN)
        self.assert_stale(self.edit, self.recall)

    def test_reused_local_view_and_undo(self):
        # Object addresses and local bits may be reused after a rapid local-view toggle.
        with patch.object(self.c.space_data, 'axismeld_isolate_session', 17, create=True):
            self.assert_stale(self.edit, self.recall)
        self.ui._reset_checks(self.a)
        self.assert_stale(self.edit, self.recall)

    def test_same_panel_and_unrelated_row(self):
        self.c.region = Item()
        self.iso.edit(self.data, self.a, 'RENAME', token=OTHER, name='different')
        with patch.object(self.iso, 'change', return_value=0) as change:
            self.assertEqual(self.recall.execute(self.c), {'FINISHED'})
            change.assert_called_once_with(self.c, 'BOOKMARK', TOKEN, toggle=True, proof=self.recall.proof)
        self.assertEqual(self.edit.invoke(self.c, None), {'RUNNING_MODAL'})
        self.assertEqual(self.edit.name, '书签:A')
        self.edit.name = 'new'
        self.assertEqual(self.edit.execute(self.c), {'FINISHED'})
        self.assertEqual(self.iso.bookmarks(self.a)[0][1], 'new')
        self.assertEqual(self.iso.bookmarks(self.b)[0][1], '书签:A')

    def test_direct(self):
        op = self.ui.VIEW3D_OT_axismeld_isolation_bookmark()
        op.token, op.name, op.action = TOKEN, 'direct', 'RENAME'
        self.assertEqual(op.execute(self.c), {'FINISHED'})
        self.assertEqual(self.iso.bookmarks(self.a)[0][1], 'direct')
        self.assertEqual(op.invoke(self.c, None), {'RUNNING_MODAL'})
        self.switch('scene', self.b)
        self.assert_stale(op)
        with patch.object(self.iso, 'change', return_value=0) as change:
            self.assertEqual(self.ui.VIEW3D_OT_axismeld_isolation_recall().execute(self.c), {'FINISHED'})
            change.assert_called_once_with(self.c, 'PREVIOUS', '')

    def test_isolate_menu(self):
        layout = Layout(self.ui)
        with patch.object(self.iso, 'has_previous', return_value=True):
            self.ui.VIEW3D_MT_axismeld_isolate.draw(NS(layout=layout), self.c)
        native, *ops = layout.buttons
        self.assertEqual(vars(native), {'allow_empty': True, 'frame_selected': False})
        self.assertEqual(len(ops), 4)
        self.switch('view_layer', Item())
        self.assert_stale(*ops)

    def test_hotbox(self):
        self.ui.panel_action(self.c, 'BOOKMARK', execute=True)
        call = self.ui.bpy.ops.view3d.axismeld_isolation_bookmark.call_args
        self.assertEqual(call.kwargs['source'], self.create.source)
        self.ui.open_named_list(self.c, 'display.isolation_list')
        draw = self.c.window_manager.popup_menu.call_args.args[0]
        layout = Layout(self.ui)
        draw(NS(layout=layout), self.c)
        self.assertEqual(layout.buttons[0].source, self.recall.source)
        self.assertTrue(layout.buttons[0].toggle and self.recall.toggle)
        self.assertEqual(layout.buttons[0].proof, self.recall.proof)
        self.switch('scene', self.b)
        self.assert_stale(*layout.buttons)
        late = Layout(self.ui)
        draw(NS(layout=late), self.c)
        self.assertFalse(late.buttons)
        late.label.assert_called_once()


if __name__ == '__main__':
    unittest.main()
