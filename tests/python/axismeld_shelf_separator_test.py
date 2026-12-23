# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the shelf menu and edit operator with a temporary v1 profile, without a window."""
import importlib.util
import json
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from axismeld_menubar_ui_test import Layout

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import shelf_config


def menu_modules():
    # Button menus resolve keyboard bindings lazily during draw.
    return patch.dict(sys.modules, {
        'axismeld.adapter': SimpleNamespace(TOOLS={'tool.move': 'builtin.move'}),
        'axismeld.hotkey_keyboard': SimpleNamespace(can_open_bindings=lambda *args: False),
    })


def load_shelf(path):
    bar = SimpleNamespace(_NODES={}, _SHELF_OPTIONS={}, section_row=lambda layout, context: layout)
    layout = SimpleNamespace(
        _PRIMITIVES={}, _TOOLS={'move': ('Move', '移动')}, _TARGETS={},
        _SHELVES=(('Poly Modeling', '建模', '| move | | move |'),),
        _t=lambda ctx, en, zh: zh if ctx.chinese else en, _button=None, is_maya=lambda ctx: ctx.maya)
    props = SimpleNamespace(BoolProperty=dict, IntProperty=dict, StringProperty=dict)
    marking = SimpleNamespace(classes=(), draw=lambda *args: None, _menu_source=lambda *args: None)
    modules = {'bl_ui': SimpleNamespace(space_axismeld_menubar=bar, space_axismeld_shelf_marking=marking),
               'bl_ui.space_axismeld_layout': layout, 'bpy': SimpleNamespace(),
               'bpy.types': SimpleNamespace(Menu=object, Operator=object), 'bpy.props': props}
    spec = importlib.util.spec_from_file_location(
        'bl_ui.space_axismeld_shelf', ROOT / 'scripts/startup/bl_ui/space_axismeld_shelf.py')
    shelf = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(shelf)
    shelf.path = lambda: path
    return shelf


class SeparatorTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.file = Path(directory.name) / 'shelves.json'
        self.backup = self.file.with_suffix('.json.bak')
        self.shelf = load_shelf(self.file)
        self.tab = '测试架'
        self.ctx = SimpleNamespace(
            maya=True, chinese=False, area=None, axismeld_shelf_tab=self.tab,
            window_manager=SimpleNamespace(windows=[], axismeld_shelf=self.tab))
        self.warnings = []
        self.items = ['|', 'move', '|', '|', '|', 'move', '|']
        self.pages = {**self.shelf._DEFAULTS, self.tab: self.items, 'Only': ['|']}
        self.file.write_text(json.dumps(dict(schema_version=1, shelves=self.pages)), encoding='utf8')

    def menu(self, index, key='|'):
        self.ctx.axismeld_shelf_index = index
        self.ctx.axismeld_shelf_key = key
        layout = Layout()
        with menu_modules():
            self.shelf.AXISMELD_MT_shelf_button.draw(SimpleNamespace(layout=layout), self.ctx)
        return [(entry[2]['text'], entry[3], entry[4]) for entry in layout.log
                if entry[:2] == ('operator', 'wm.axismeld_shelf_edit')]

    def execute(self, op):
        op.report = lambda _level, message: self.warnings.append(message)
        return self.shelf.WM_OT_axismeld_shelf_edit.execute(op, self.ctx)

    def verify(self, expected):
        self.assertEqual(list(self.shelf.pages().items()), list(expected.items()))
        self.assertEqual(list(shelf_config.load(self.file, self.shelf._DEFAULTS, self.shelf._ALLOWED).items()),
                         list(expected.items()))

    def drag(self):
        # Capture the drawn row, as the native middle-button handler does at press.
        values = {}
        with patch.object(Layout, 'context_string_set', lambda row, k, v: values.update({k: v}), create=True), \
                patch.object(self.shelf, '_button', lambda *a, **kw: None):
            self.shelf.draw_items(Layout(), self.ctx, None)
        self.assertEqual(values['axismeld_shelf_tab'], self.tab)
        return SimpleNamespace(key='move', source=1, index=-1, origin='', destination='',
                               drag_token=values.get('axismeld_shelf_drag', ''))

    def drop(self, op):
        op.report = lambda level, message: self.warnings.append(message)
        return self.shelf.WM_OT_axismeld_shelf_drop.execute(op, self.ctx)

    def test_drag_changed_page(self):
        drag = self.drag()
        other = SimpleNamespace(window_manager=self.ctx.window_manager, area=None)
        self.assertEqual(self.shelf.WM_OT_axismeld_shelf_tab.execute(
            SimpleNamespace(tab='Poly Modeling'), other), {'FINISHED'})
        before = self.file.read_bytes()
        self.assertEqual(self.drop(drag), {'CANCELLED'})
        self.assertEqual(self.shelf.active(self.ctx), 'Poly Modeling')
        self.assertEqual(self.file.read_bytes(), before)
        self.assertFalse(self.backup.exists())
        self.verify(self.pages)

    def test_drag_changed_revision(self):
        drag = self.drag()
        self.assertEqual(self.execute(self.menu(3)[0][1]), {'FINISHED'})
        before = self.file.read_bytes(), self.backup.read_bytes()
        self.assertEqual(self.drop(drag), {'CANCELLED'})
        self.assertEqual((self.file.read_bytes(), self.backup.read_bytes()), before)
        self.assertEqual(self.execute(self.menu(2)[1][1]), {'FINISHED'})
        self.verify(self.pages)

    def test_current_drag_and_explicit_transfer(self):
        drag = self.drag()
        self.assertEqual(self.drop(drag), {'FINISHED'})
        self.verify({**self.pages, self.tab: self.items[:1] + self.items[2:] + ['move']})
        drag = SimpleNamespace(key='move', source=4, index=-1, origin=self.tab, destination='Only', drag_token='')
        self.assertEqual(self.drop(drag), {'FINISHED'})
        self.assertEqual(self.shelf.pages()['Only'], ['|', 'move'])
        drag.source, drag.origin, drag.destination = -1, '', ''
        self.assertEqual(self.drop(drag), {'FINISHED'})
        self.assertEqual(self.shelf.pages()['Only'], ['|', 'move', 'move'])

    def test_adjacent_duplicate_and_restore(self):
        original = self.file.read_bytes()
        (label, remove, enabled), = self.menu(3)
        self.assertEqual((label, enabled, remove.action, remove.tab, remove.expected, remove.index),
                         ('Remove from Shelf', True, 'remove', self.tab, '|', 3))
        self.assertEqual(self.execute(remove), {'FINISHED'})
        self.assertEqual(self.backup.read_bytes(), original)
        self.verify({**self.pages, self.tab: self.items[:3] + self.items[4:]})
        self.assertEqual(self.execute(remove), {'CANCELLED'})
        self.assertEqual(self.backup.read_bytes(), original)
        self.ctx.chinese = True
        (label, _, _), (restore_label, restore, _) = self.menu(3)
        self.assertEqual((label, restore_label, restore.index), ('从工具架移除', '恢复刚移除的分隔线', 3))
        self.assertEqual(self.execute(restore), {'FINISHED'})
        self.verify(self.pages)
        self.assertEqual(self.execute(restore), {'CANCELLED'})

    def adjacent(self, index, action):
        return next(op for _, op, _ in self.menu(index, 'move') if op.action == action)

    def test_adjacent_separator_restore_uses_real_slot(self):
        self.ctx.chinese = True
        for index, action, slot in ((1, 'remove_before', 0), (1, 'remove_after', 2),
                                    (5, 'remove_before', 4), (5, 'remove_after', 6)):
            self.assertEqual(self.execute(self.adjacent(index, action)), {'FINISHED'}, slot)
            self.verify({**self.pages, self.tab: self.items[:slot] + self.items[slot + 1:]})
            self.assertIn(self.tab, self.shelf._removed)
            button = index - 1 if slot < index else index
            label, restore, _ = self.menu(button, 'move')[-1]
            self.assertEqual((label, restore.index, restore.expected), ('恢复刚移除的分隔线', slot, '|'))
            self.assertEqual(self.execute(restore), {'FINISHED'})
            self.verify(self.pages)
            self.assertNotIn(self.tab, self.shelf._removed)

    def test_replayed_adjacent_removal_preserves_next_separator_and_backup(self):
        remove = self.adjacent(1, 'remove_after')
        self.assertEqual(self.execute(remove), {'FINISHED'})
        before = self.file.read_bytes(), self.backup.read_bytes(), self.shelf._removed.copy()
        self.assertEqual(self.execute(remove), {'CANCELLED'})
        self.assertEqual((self.file.read_bytes(), self.backup.read_bytes(), self.shelf._removed), before)

    def test_adjacent_recovery_per_page_and_conflict(self):
        self.assertEqual(self.execute(self.adjacent(1, 'remove_before')), {'FINISHED'})
        builtin = 'Poly Modeling'
        self.ctx.axismeld_shelf_tab = self.ctx.window_manager.axismeld_shelf = builtin
        self.assertEqual(self.execute(self.adjacent(1, 'remove_after')), {'FINISHED'})
        self.assertEqual(set(self.shelf._removed), {self.tab, builtin})
        label, restore, _ = self.menu(1, 'move')[-1]
        self.assertEqual(label, 'Restore Removed Separator')
        self.assertEqual(self.execute(restore), {'FINISHED'})
        self.assertEqual(set(self.shelf._removed), {self.tab})
        self.ctx.axismeld_shelf_tab = self.ctx.window_manager.axismeld_shelf = self.tab
        remove = self.adjacent(0, 'remove_after')
        old = self.file.read_bytes()
        self.file.write_bytes(old + b' ')
        before = self.file.read_bytes(), self.backup.read_bytes(), self.shelf._removed.copy()
        self.assertEqual(self.execute(remove), {'CANCELLED'})
        self.assertEqual((self.file.read_bytes(), self.backup.read_bytes(), self.shelf._removed), before)
        self.file.write_bytes(old)
        self.assertEqual(self.execute(self.menu(0, 'move')[-1][1]), {'FINISHED'})
        self.verify(self.pages)

    def test_first_last_only_and_reload(self):
        for slot in (6, 0):
            self.assertEqual(self.execute(self.menu(slot)[0][1]), {'FINISHED'})
        self.ctx.axismeld_shelf_tab = self.ctx.window_manager.axismeld_shelf = 'Only'
        self.assertEqual(self.execute(self.menu(0)[0][1]), {'FINISHED'})
        self.shelf._reload()
        self.verify({**self.pages, self.tab: self.items[1:-1], 'Only': []})
        self.assertFalse(self.shelf._removed)

    def test_builtin_page_before_first_save(self):
        self.file.unlink()
        self.ctx.axismeld_shelf_tab = self.ctx.window_manager.axismeld_shelf = 'Poly Modeling'
        remove = self.menu(2)[0][1]
        self.assertFalse(self.file.exists())
        self.assertEqual(self.execute(remove), {'FINISHED'})
        self.assertEqual(self.execute(remove), {'CANCELLED'})
        self.verify({'Poly Modeling': ['|', 'move', '|', 'move', '|']})
        _, (title, restore, _) = self.menu(2)
        self.assertEqual(title, 'Restore Removed Separator')
        self.assertEqual(self.execute(restore), {'FINISHED'})
        self.verify(self.shelf._DEFAULTS)

    def test_unknown_stale_and_native_context(self):
        self.assertFalse(self.menu(-1))
        self.assertFalse(self.menu(20))
        self.assertFalse(self.menu(1))
        self.assertEqual([op.action for _, op, _ in self.menu(1, 'move')],
                         ['remove', 'remove_before', 'remove_after'])
        remove = self.menu(0)[0][1]
        self.ctx.window_manager.axismeld_shelf = 'Only'
        self.assertFalse(self.menu(0))
        self.assertEqual(self.execute(remove), {'CANCELLED'})
        self.ctx.axismeld_shelf_tab = 'Only'
        self.ctx.maya = False
        self.assertFalse(self.menu(0))
        self.verify(self.pages)
        self.assertFalse(self.backup.exists())

    def test_readonly_external_and_corrupt_files(self):
        remove = self.menu(3)[0][1]
        original = self.file.read_bytes()
        self.ctx.chinese = True
        self.file.chmod(stat.S_IREAD)
        try:
            self.assertEqual(self.execute(remove), {'CANCELLED'})
            self.assertIn('只读', self.warnings[-1])
            self.assertEqual(self.file.read_bytes(), original)
        finally:
            self.file.chmod(stat.S_IREAD | stat.S_IWRITE)
        self.file.write_bytes(original + b' ')
        self.assertEqual(self.execute(remove), {'CANCELLED'})
        self.assertEqual(self.file.read_bytes(), original + b' ')
        self.file.write_bytes(b'{')
        self.shelf._reload()
        self.assertFalse(self.menu(3)[0][2])
        self.assertEqual(self.execute(remove), {'CANCELLED'})
        self.assertEqual(self.file.read_bytes(), b'{')
        self.assertEqual(self.shelf.pages(), self.pages)
        self.assertFalse(self.shelf._removed or self.backup.exists())


if __name__ == '__main__':
    unittest.main()
