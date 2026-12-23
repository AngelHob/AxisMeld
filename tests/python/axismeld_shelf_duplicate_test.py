# SPDX-License-Identifier: GPL-2.0-or-later
"""Duplicate an edited shelf through its actual menu in a private profile."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_shelf_separator_test import Layout, load_shelf, menu_modules, shelf_config


class DuplicateShelf(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'shelves.json'
        self.backup = self.path.with_suffix('.json.bak')
        self.shelf = load_shelf(self.path)
        self.wm = NS(windows=[], axismeld_shelf='Poly Modeling')
        self.ctx = NS(window_manager=self.wm, area=None, chinese=False, maya=True)
        self.warnings = []

    def entry(self, label='Duplicate Shelf As…', enabled=True):
        layout = Layout()
        self.shelf.AXISMELD_MT_shelf_items.draw(NS(layout=layout), self.ctx)
        entries = [e for e in layout.log if e[0] == 'operator' and getattr(e[3], 'action', None) == 'duplicate']
        self.assertEqual(len(entries), 1)
        _, op, args, props, available = entries[0]
        self.assertEqual((op, args['text'], available), ('wm.axismeld_shelf_edit', label, enabled))
        return props

    def execute(self, op, name=''):
        op.report = lambda level, message: self.warnings.append(message)
        op.name = name
        return self.shelf.WM_OT_axismeld_shelf_edit.execute(op, self.ctx)

    def seed(self, **tabs):
        shelves = {**self.shelf._DEFAULTS, **tabs}
        self.path.write_text(json.dumps(dict(schema_version=1, shelves=shelves)), encoding='utf8')
        self.shelf._reload()

    def test_duplicate_edited_tab_and_keep_original_restore(self):
        items = ['move', '|', '|', '|', 'move']
        self.seed(First=items, Next=[])
        self.wm.axismeld_shelf = 'First'
        remove = NS(action='remove', tab='First', index=2, expected='|', revision=self.shelf._revision_token())
        self.assertEqual(self.execute(remove), {'FINISHED'})
        before = self.path.read_bytes()
        self.ctx.chinese = True
        op = self.entry('复制本页为…')
        self.wm.invoke_props_dialog = lambda operator, **kwargs: {'RUNNING_MODAL'}
        self.assertEqual(self.shelf.WM_OT_axismeld_shelf_edit.invoke(op, self.ctx, None), {'RUNNING_MODAL'})
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.execute(op, '  建模二  '), {'FINISHED'})
        shelf = self.shelf
        tabs = shelf.pages()
        self.assertEqual(list(tabs), ['Poly Modeling', 'First', '建模二', 'Next'])
        self.assertEqual(shelf.active(self.ctx), '建模二')
        self.assertEqual(tabs['建模二'], ['move', '|', '|', 'move'])
        self.assertIsNot(tabs['First'], tabs['建模二'])
        self.assertEqual(self.backup.read_bytes(), before)
        self.assertEqual(list(shelf_config.load(self.path, shelf._DEFAULTS, shelf._ALLOWED).items()),
                         list(tabs.items()))
        self.assertEqual(set(shelf._removed), {'First'})
        self.wm.axismeld_shelf = 'First'
        self.assertEqual(self.execute(NS(action='restore', tab='First', index=2, expected='|')), {'FINISHED'})
        self.assertEqual(shelf.pages()['First'], items)
        self.assertEqual(shelf.pages()['建模二'], tabs['建模二'])

    def test_defaults_and_empty(self):
        self.assertEqual(self.execute(self.entry(), 'Personal'), {'FINISHED'})
        self.assertEqual(self.shelf.pages()['Personal'], self.shelf._DEFAULTS['Poly Modeling'])
        self.seed(Empty=[])
        self.wm.axismeld_shelf = 'Empty'
        self.assertEqual(self.execute(self.entry(), 'Empty Copy'), {'FINISHED'})
        self.assertEqual(self.shelf.pages()['Empty Copy'], [])

    def test_stale_and_external_conflicts(self):
        self.seed(First=['move'])
        op = self.entry()
        self.wm.axismeld_shelf = 'First'
        self.assertEqual(self.execute(op, 'Unexpected'), {'CANCELLED'})
        self.wm.axismeld_shelf = op.tab
        self.assertEqual(self.execute(NS(action='separator', tab=op.tab)), {'FINISHED'})
        original, backup = self.path.read_bytes(), self.backup.read_bytes()
        self.assertEqual(self.execute(op, 'Unexpected'), {'CANCELLED'})
        self.assertEqual(self.path.read_bytes(), original)
        current = self.entry()
        self.path.write_bytes(original + b' ')
        self.assertEqual(self.execute(current, 'Unexpected'), {'CANCELLED'})
        self.assertEqual(self.path.read_bytes(), original + b' ')
        self.assertEqual(self.backup.read_bytes(), backup)
        self.assertNotIn('Unexpected', self.shelf.pages())
        self.assertEqual(self.wm.axismeld_shelf, op.tab)

    def test_limits_and_validation(self):
        self.seed(Café=[])
        for name in ('', 'Café', 'cafe\u0301', 'a\nb', 'X'*65):
            self.assertEqual(self.execute(self.entry(), name), {'CANCELLED'})
        self.seed(**{str(i): [] for i in range(shelf_config.MAX_TABS - 1)})
        self.assertEqual(self.execute(self.entry(enabled=False), 'Another'), {'CANCELLED'})
        self.seed(Invalid=['unregistered'])
        self.assertTrue(self.shelf._problem)
        self.assertEqual(self.execute(self.entry(enabled=False), 'Blocked'), {'CANCELLED'})
        self.assertFalse(self.backup.exists())

    def menu(self, menu, action, index=None):
        layout = Layout()
        stub = NS(_bar_switch=lambda *args: None)
        with menu_modules(), patch.dict(sys.modules, {'bl_ui.space_axismeld_layout': stub}):
            menu.draw(NS(layout=layout), self.ctx)
        operator = 'wm.axismeld_shelf_drop' if action is None else 'wm.axismeld_shelf_edit'
        return next(e[3] for e in layout.log if e[:2] == ('operator', operator)
                    and getattr(e[3], 'action', None) == action
                    and (index is None or e[3].index == index))

    def pending(self, action):
        op = self.menu(self.shelf.AXISMELD_MT_shelf, action)
        self.wm.invoke_confirm = self.wm.invoke_props_dialog = lambda *args, **kw: {'RUNNING_MODAL'}
        self.assertEqual(self.shelf.WM_OT_axismeld_shelf_edit.invoke(op, self.ctx, None), {'RUNNING_MODAL'})
        return op

    def other_window(self, action, tab, name=''):
        ctx = NS(**vars(self.ctx))
        op = NS(action=action, tab=tab, name=name, index=-1, expected='', revision='')
        self.assertEqual(self.shelf.WM_OT_axismeld_shelf_edit.execute(op, ctx), {'FINISHED'})

    def snapshot(self):
        return (self.path.read_bytes(), self.backup.read_bytes() if self.backup.exists() else None,
                self.wm.axismeld_shelf, self.shelf._revision_token(),
                json.dumps(self.shelf.pages()), json.dumps(self.shelf._removed))

    def test_confirmation_cannot_delete_identical_replacement(self):
        self.other_window('new', 'Poly Modeling', 'Mine')
        op = self.pending('delete')
        original = self.path.read_bytes()
        self.other_window('delete', 'Mine')
        self.other_window('new', 'Poly Modeling', 'Mine')
        self.assertEqual(self.path.read_bytes(), original)
        before = self.snapshot()
        self.assertEqual(self.execute(op), {'CANCELLED'})
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.execute(self.pending('delete')), {'FINISHED'})

    def test_pending_dialog_and_reload(self):
        for action, tab in [('reset', 'Poly Modeling'), ('rename', 'Mine'), ('new', 'Mine')]:
            with self.subTest(action=action):
                self.seed(Mine=['move'])
                self.wm.axismeld_shelf = tab
                op = self.pending(action)
                reload = self.menu(self.shelf.AXISMELD_MT_shelf, 'reload')
                self.other_window('separator', tab)
                before = self.snapshot()
                self.assertEqual(self.execute(op, 'Other'), {'CANCELLED'})
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(self.execute(reload), {'FINISHED'})

    def test_old_item_and_neighbor_while_slot_still_matches(self):
        self.ctx.axismeld_shelf_tab = 'Mine'
        self.ctx.axismeld_shelf_index, self.ctx.axismeld_shelf_key = 0, 'move'
        shelf = self.shelf
        for action in ('right', 'page_left', 'new_after', 'separator_before'):
            with self.subTest(action=action):
                self.seed(Mine=['move', '|'])
                self.wm.axismeld_shelf = 'Mine'
                menu = shelf.AXISMELD_MT_shelf_button if action == 'separator_before' else shelf.AXISMELD_MT_shelf_items
                op = self.menu(menu, action, 0 if action == 'right' else None)
                self.other_window('separator', 'Mine')
                before = self.snapshot()
                self.assertEqual(self.execute(op, 'Other'), {'CANCELLED'})
                self.assertEqual(self.snapshot(), before)

    def test_restore_is_still_available_after_rejecting_an_old_menu(self):
        self.seed(Mine=['move', '|'])
        self.wm.axismeld_shelf = 'Mine'
        remove = self.menu(self.shelf.AXISMELD_MT_shelf_items, 'remove', 1)
        self.assertEqual(self.execute(remove), {'FINISHED'})
        old = self.menu(self.shelf.AXISMELD_MT_shelf, 'restore')
        self.other_window('separator', 'Poly Modeling')
        self.wm.axismeld_shelf = 'Mine'
        before = self.snapshot()
        self.assertEqual(self.execute(old), {'CANCELLED'})
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.execute(self.menu(self.shelf.AXISMELD_MT_shelf, 'restore')), {'FINISHED'})
        self.assertEqual(self.shelf.pages()['Mine'], ['move', '|'])

    def test_gear_insert_cannot_follow_switched_page(self):
        for menu in (self.shelf.AXISMELD_MT_shelf_copy, self.shelf._add_menu(0)):
            with self.subTest(menu=menu.__name__):
                self.seed(Mine=['move'])
                self.wm.axismeld_shelf = 'Mine'
                op = self.menu(menu, None)
                self.wm.axismeld_shelf = 'Poly Modeling'
                before = self.snapshot()
                props = NS(source=-1, index=-1, destination='', origin='', drag_token='')
                vars(props).update(vars(op))
                self.assertEqual(self.shelf.WM_OT_axismeld_shelf_drop.execute(props, self.ctx), {'CANCELLED'})
                self.assertEqual(self.snapshot(), before)
                self.wm.axismeld_shelf = 'Mine'
                self.assertEqual(self.shelf.WM_OT_axismeld_shelf_drop.execute(props, self.ctx), {'FINISHED'})
                self.assertEqual(self.shelf.pages()['Mine'], ['move', 'move'])


if __name__ == '__main__':
    unittest.main()
