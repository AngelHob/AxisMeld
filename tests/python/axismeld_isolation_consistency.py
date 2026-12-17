# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pure Python checks of isolation readback, rollback, copied tags and previous IDs."""
import argparse
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest


def load_candidate():
    modules = Path(__file__).resolve().parents[2] / 'scripts/modules'
    if (modules / 'axismeld/set_management.py').is_file():
        sys.path.insert(0, str(modules))
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument('--modules', type=Path, required=True, help='Unchanged scripts/modules dependency')
        args, remaining = parser.parse_known_args()
        sys.argv[1:] = remaining
        sys.path.insert(0, str(args.modules.resolve(strict=True)))
        import axismeld
        axismeld.__path__.insert(0, str(modules / 'axismeld'))
    from axismeld import view_isolation
    assert Path(view_isolation.__file__).resolve() == modules / 'axismeld/view_isolation.py'
    return view_isolation


iso = load_candidate()


class Item:
    axismeld_isolate_bookmarks = axismeld_isolate_tags = ''
    library = override_library = None
    is_editable = True
    selected = False

    def __init__(self, uid):
        self.session_uid = uid

    def as_pointer(self):
        return self.session_uid

    def select_get(self, *, view_layer):
        return self.selected

    def local_view_get(self, view):
        return self in view.evaluated

    def local_view_set(self, view, value):
        # Simulate a Base write that is visible to the reader only after update().
        view.writes.append((self, value))
        index = len(view.writes)
        if index in view.skip:
            return
        if index in view.fail_before:
            raise RuntimeError('before write')
        (view.members.add if value else view.members.discard)(self)
        if index in view.fail_after:
            raise RuntimeError('after write')


class Consistency(unittest.TestCase):
    def setUp(self):
        iso.clear_previous()
        self.a, self.b, self.c = Item(1), Item(2), Item(3)
        self.view = v = Item(10)
        v.members = {self.a}
        v.evaluated = v.members.copy()
        v.writes, v.skip, v.fail_before, v.fail_after = [], set(), set(), set()
        v.id_data = Item(20)
        v.local_view = object()
        self.layer = layer = Item(30)
        layer.objects = [self.a, self.b, self.c]
        layer.update = lambda: setattr(v, 'evaluated', v.members.copy())
        self.scene = scene = Item(40)
        scene.objects = layer.objects.copy()
        self.data = SimpleNamespace(objects=scene.objects, scenes=[scene])
        self.win = window = Item(50)
        window.scene, window.view_layer, window.screen = scene, layer, v.id_data
        self.ctx = SimpleNamespace(window=window, scene=scene, view_layer=layer, space_data=v,
                                   area=SimpleNamespace(tag_redraw=lambda: None))

    def save(self, *members):
        iso.edit(self.data, self.scene, 'CREATE', name='Test', members=members)
        return iso.bookmarks(self.scene)[0][0]

    def test_window_mismatch(self):
        self.b.selected = True
        for key in ('scene', 'view_layer', 'screen'):
            old = getattr(self.win, key)
            setattr(self.win, key, Item(99))
            with self.assertRaisesRegex(iso.IsolationError, 'MISSING'):
                iso.change(self.ctx, 'LOAD')
            setattr(self.win, key, old)
        self.assertEqual(self.view.writes, [])

    def test_change_during_sync(self):
        self.layer.update = lambda: setattr(self.win, 'view_layer', Item(99))
        with self.assertRaisesRegex(iso.IsolationError, 'MISSING'):
            iso.current(self.ctx)
        self.assertEqual(self.view.writes, [])

    def test_silent_failure_preserves_prior_history(self):
        self.b.selected = True
        iso.change(self.ctx, 'LOAD')
        self.view.writes.clear()
        self.view.skip = {2}
        self.b.selected, self.c.selected = False, True
        with self.assertRaisesRegex(RuntimeError, 'verify'):
            iso.change(self.ctx, 'LOAD')
        self.assertEqual(self.view.members, {self.b})
        self.assertEqual(self.view.evaluated, {self.b})
        iso.change(self.ctx, 'PREVIOUS')
        self.assertEqual(self.view.members, {self.a})

    def test_failure_after_mutation(self):
        self.b.selected = True
        self.view.fail_after = {2}
        with self.assertRaisesRegex(RuntimeError, 'after write'):
            iso.change(self.ctx, 'LOAD')
        self.assertEqual(self.view.members, {self.a})
        self.assertFalse(iso.has_previous(self.ctx))

    def test_rollback_continues_after_error(self):
        self.b.selected = True
        self.view.fail_after = {2}
        self.view.fail_before = {3}
        with self.assertRaisesRegex(RuntimeError, 'restore'):
            iso.change(self.ctx, 'LOAD')
        writes = self.view.writes
        self.assertEqual(len(writes), 4)
        self.assertEqual(writes[3], (writes[0][0], not writes[0][1]))
        self.assertFalse(iso.has_previous(self.ctx))

    def test_copy_does_not_mask_exclusion(self):
        token = self.save(self.a, self.b)
        setattr(self.c, iso.TAGS, getattr(self.a, iso.TAGS))
        self.layer.objects.remove(self.b)
        self.assertEqual(iso.change(self.ctx, 'BOOKMARK', token), 1)
        self.assertEqual(self.view.members, {self.a, self.c})
        self.layer.objects.append(self.b)
        self.assertEqual(iso.change(self.ctx, 'BOOKMARK', token), 0)
        self.assertEqual(self.view.members, {self.a, self.b, self.c})

    def test_history_and_reinclusion(self):
        self.view.members.add(self.b)
        self.a.selected = True
        iso.change(self.ctx, 'LOAD')
        self.assertTrue(iso.has_previous(self.ctx))
        self.layer.objects.remove(self.b)
        self.assertFalse(iso.has_previous(self.ctx))  # Only the identical subset remains.
        self.layer.objects.remove(self.a)
        self.assertFalse(iso.has_previous(self.ctx))
        with self.assertRaisesRegex(iso.IsolationError, 'EMPTY'):
            iso.change(self.ctx, 'PREVIOUS')
        self.layer.objects.append(self.b)
        self.assertTrue(iso.has_previous(self.ctx))
        self.layer.objects.append(self.a)
        self.assertEqual(iso.change(self.ctx, 'PREVIOUS'), 0)
        self.assertEqual(self.view.members, {self.a, self.b})

    def test_empty_previous_and_closed_view(self):
        self.view.members.clear()
        self.a.selected = True
        iso.change(self.ctx, 'LOAD')
        self.view.local_view = None
        self.assertFalse(iso.has_previous(self.ctx))
        self.view.local_view = object()
        self.assertTrue(iso.has_previous(self.ctx))
        iso.change(self.ctx, 'PREVIOUS')
        self.assertEqual(self.view.members, set())

    def test_old_context_without_window_or_scene_objects(self):
        del self.ctx.window, self.scene.objects
        token = self.save(self.b)
        self.assertEqual(iso.change(self.ctx, 'BOOKMARK', token), 0)
        self.assertEqual(self.view.members, {self.b})

    def test_corrupt_duplicate_tag_and_untrimmed_name(self):
        token = self.save(self.b)
        raw = getattr(self.scene, iso.BOOKMARKS)
        setattr(self.b, iso.TAGS, token + ' ' + token)
        with self.assertRaisesRegex(iso.IsolationError, 'DATA'):
            iso.edit(self.data, self.scene, 'DELETE', token=token)
        self.assertEqual(getattr(self.scene, iso.BOOKMARKS), raw)
        setattr(self.scene, iso.BOOKMARKS, raw.replace('"Test"', '" Test "'))
        with self.assertRaisesRegex(iso.IsolationError, 'DATA'):
            iso.bookmarks(self.scene)


if __name__ == '__main__':
    unittest.main()
