# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Non-GUI regression tests for native local view membership and bookmark metadata."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'modules'))
from axismeld import view_isolation as iso


class Owner:
    library = override_library = None
    is_editable = True
    axismeld_isolate_bookmarks = axismeld_isolate_tags = ''
    selected = False
    fail_write = False

    def __init__(self, uid):
        self.session_uid = uid
        self.local = set()

    def as_pointer(self):
        return self.session_uid

    def __setattr__(self, key, value):
        if key == iso.BOOKMARKS and self.fail_write:
            raise RuntimeError('Cannot write the scene properties')
        super().__setattr__(key, value)

    def property_unset(self, key):
        delattr(self, key)

    def select_get(self, *, view_layer):
        return self.selected

    def local_view_get(self, view):
        return view in self.local

    def local_view_set(self, view, state):
        if view.fail_at == view.writes:
            view.fail_at = None
            raise RuntimeError('Cannot change local view')
        view.writes += 1
        (self.local.add if state else self.local.discard)(view)


class TestIsolation(unittest.TestCase):
    def setUp(self):
        iso.clear_previous()
        self.scene = Owner(100)
        self.layer = Owner(200)
        self.layer.update = lambda: None
        self.layer.objects = [Owner(i) for i in range(3)]
        self.a, self.b, self.c = self.layer.objects
        self.a.selected = True
        self.data = SimpleNamespace(objects=self.layer.objects, scenes=[self.scene])
        self.view = Owner(300)
        self.view.id_data = Owner(400)
        self.view.writes = 0
        self.view.fail_at = None
        self.ctx = SimpleNamespace(space_data=self.view, scene=self.scene, view_layer=self.layer,
                                   area=SimpleNamespace(tag_redraw=lambda: None))
        self.a.local.add(self.view)

    def saved(self, name, *objects):
        iso.edit(self.data, self.scene, 'CREATE', name=name, members=objects)
        return iso.bookmarks(self.scene)[-1][0]

    def test_panel_history_and_selection(self):
        self.a.selected = False
        self.b.selected = True
        iso.change(self.ctx, 'ADD')
        self.assertEqual(iso.current(self.ctx), (self.a, self.b))
        iso.change(self.ctx, 'LOAD')
        iso.change(self.ctx, 'LOAD')
        self.assertEqual(iso.current(self.ctx), (self.b,))
        self.ctx.space_data = Owner(301)
        self.ctx.space_data.id_data = self.view.id_data
        self.assertFalse(iso.has_previous(self.ctx))
        self.ctx.space_data = self.view
        iso.change(self.ctx, 'PREVIOUS')
        self.assertEqual(iso.current(self.ctx), (self.a, self.b))
        iso.change(self.ctx, 'PREVIOUS')
        iso.change(self.ctx, 'REMOVE')
        self.assertFalse(iso.current(self.ctx))
        self.assertTrue(self.b.selected)
        self.b.selected = False
        with self.assertRaisesRegex(iso.IsolationError, 'SELECTION'):
            iso.change(self.ctx, 'LOAD')
        iso.change(self.ctx, 'PREVIOUS')
        self.assertEqual(iso.current(self.ctx), (self.b,))
        self.assertNotIn(iso.BOOKMARKS, vars(self.scene))
        self.assertFalse(any(iso.TAGS in vars(obj) for obj in self.layer.objects))

    def test_bookmarks_follow_name_and_explicit_empty(self):
        token = self.saved(' 外壳 ', self.b)
        empty = self.saved('空组')
        self.b.name = 'renamed'
        iso.edit(self.data, self.scene, 'RENAME', name='新版', token=token)
        self.assertEqual(iso.bookmarks(self.scene), [(token, '新版', 1), (empty, '空组', 0)])
        iso.change(self.ctx, 'BOOKMARK', token)
        self.assertEqual(iso.current(self.ctx), (self.b,))
        iso.change(self.ctx, 'BOOKMARK', empty)
        self.assertEqual(iso.current(self.ctx), ())
        iso.change(self.ctx, 'PREVIOUS')
        self.assertEqual(iso.current(self.ctx), (self.b,))
        self.assertTrue(self.a.selected)
        iso.edit(self.data, self.scene, 'DELETE', token=token)
        iso.edit(self.data, self.scene, 'DELETE', token=empty)
        self.assertNotIn(iso.BOOKMARKS, vars(self.scene))
        self.assertNotIn(iso.TAGS, vars(self.b))

    def test_missing_members(self):
        token = self.saved('Cabin', self.b, self.c)
        self.layer.objects.remove(self.c)
        self.assertEqual(iso.change(self.ctx, 'BOOKMARK', token), 1)
        self.assertEqual(iso.current(self.ctx), (self.b,))
        iso.change(self.ctx, 'PREVIOUS')
        self.layer.objects.remove(self.b)
        with self.assertRaisesRegex(iso.IsolationError, 'EMPTY'):
            iso.change(self.ctx, 'BOOKMARK', token)
        with self.assertRaisesRegex(iso.IsolationError, 'EMPTY'):
            iso.change(self.ctx, 'PREVIOUS')
        self.assertEqual(iso.current(self.ctx), (self.a,))

    def test_copied_scene_independence(self):
        token = self.saved('Body', self.a, self.b)
        other = Owner(101)
        setattr(other, iso.BOOKMARKS, getattr(self.scene, iso.BOOKMARKS))
        self.data.scenes.append(other)
        iso.edit(self.data, self.scene, 'UPDATE', token=token, members=(self.c,))
        updated = iso.bookmarks(self.scene)[0][0]
        self.assertNotEqual(token, updated)
        self.assertEqual(iso.bookmarks(other), [(token, 'Body', 2)])
        self.assertIn(token, getattr(self.a, iso.TAGS))
        self.assertIn(updated, getattr(self.c, iso.TAGS))
        iso.edit(self.data, other, 'DELETE', token=token)
        self.assertNotIn(iso.TAGS, vars(self.a))
        self.assertIn(updated, getattr(self.c, iso.TAGS))

    def test_invalid_input_and_corruption(self):
        self.saved('Studio', self.a)
        for name in ('', '  ', 'Studio', ' Studio ', 'a\nb', 'x' * 81):
            with self.assertRaises(iso.IsolationError):
                self.saved(name, self.b)
        self.assertNotIn(iso.TAGS, vars(self.b))
        for broken in ('{', 'null', '{"version":2,"sets":[]}', '{"version":1,"sets":[{}]}'):
            setattr(self.scene, iso.BOOKMARKS, broken)
            with self.assertRaisesRegex(iso.IsolationError, 'DATA'):
                self.saved('Test', self.b)
            self.assertEqual(getattr(self.scene, iso.BOOKMARKS), broken)
        self.assertNotIn(iso.TAGS, vars(self.b))

    def test_read_only_and_failed_commit(self):
        token = self.saved('Cabin', self.a)
        for key, value in (('library', 'link'), ('is_editable', False), ('override_library', 'override')):
            setattr(self.c, key, value)
            with self.assertRaisesRegex(iso.IsolationError, 'READ_ONLY'):
                iso.edit(self.data, self.scene, 'UPDATE', token=token, members=(self.b, self.c))
            delattr(self.c, key)
        self.scene.fail_write = True
        with self.assertRaises(RuntimeError):
            iso.edit(self.data, self.scene, 'UPDATE', token=token, members=(self.b, self.c))
        self.assertEqual(iso.bookmarks(self.scene), [(token, 'Cabin', 1)])
        self.assertEqual(getattr(self.a, iso.TAGS), token)
        self.assertNotIn(iso.TAGS, vars(self.b))
        self.assertNotIn(iso.TAGS, vars(self.c))

    def test_view_error_rolls_back(self):
        token = self.saved('Cabin', self.b, self.c)
        self.view.fail_at = 1
        with self.assertRaises(RuntimeError):
            iso.change(self.ctx, 'BOOKMARK', token)
        self.assertEqual(iso.current(self.ctx), (self.a,))
        self.assertFalse(iso.has_previous(self.ctx))

    def test_many_members_and_repeated_switches(self):
        objects = [Owner(i) for i in range(1000, 6000)]
        self.layer.objects.extend(objects)
        a = self.saved('One', *objects[::2])
        b = self.saved('Two', *objects[::3])
        iso.change(self.ctx, 'BOOKMARK', a)
        for _ in range(10):
            iso.change(self.ctx, 'BOOKMARK', b)
            self.assertEqual(iso.current(self.ctx), tuple(objects[::3]))
            iso.change(self.ctx, 'PREVIOUS')
            self.assertEqual(iso.current(self.ctx), tuple(objects[::2]))
        self.assertEqual(self.view.writes, 2501 + 20 * len(set(objects[::2]) ^ set(objects[::3])))
        iso.clear_previous()
        self.assertFalse(iso.has_previous(self.ctx))

    def test_copied_tags_and_orphan_cleanup(self):
        a = self.saved('One', self.b)
        b = self.saved('Two', self.b)
        setattr(self.c, iso.TAGS, getattr(self.b, iso.TAGS))
        iso.change(self.ctx, 'BOOKMARK', a)
        self.assertEqual(iso.current(self.ctx), (self.b, self.c))
        iso.edit(self.data, self.scene, 'DELETE', token=a)
        self.assertEqual(getattr(self.c, iso.TAGS), b)
        self.assertEqual(getattr(self.b, iso.TAGS), b)


if __name__ == '__main__':
    unittest.main()
