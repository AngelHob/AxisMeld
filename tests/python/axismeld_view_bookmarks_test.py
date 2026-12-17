# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the scene/view contract without loading a graphics application."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import view_bookmarks as views


class Rows(list):
    def add(self):
        self.append(NS(camera=None))
        return self[-1]

    def remove(self, index):
        del self[index]


class Space:
    type = 'VIEW_3D'
    lock_camera = lock_cursor = use_local_camera = False
    lock_object = None
    region_quadviews = ()
    lens = 64

    def __init__(self, scene):
        self.scene = scene
        self.local = None
        self.region_3d = Region(view_perspective='PERSP', view_distance=12, view_location=[1, 2, 3],
                                view_rotation=[.5] * 4, view_camera_zoom=23, view_camera_offset=[.25, -.25],
                                view_camera_roll=.5, lock_rotation=False)

    @property
    def camera(self):
        return self.local if self.use_local_camera else self.scene.camera

    @camera.setter
    def camera(self, value):
        if self.use_local_camera:
            self.local = value
        else:
            self.scene.camera = value


class Region(NS):
    fail = ''

    def __setattr__(self, key, value):
        if self.fail == key:
            self.fail = ''
            raise RuntimeError(key)
        super().__setattr__(key, value)


def camera(name):
    return NS(type='CAMERA', identity=object(), name=name, data=NS(lens=55, ortho_scale=4),
              location=[7, 2, 3], is_library_indirect=False)


class LayerObjects(dict):
    def __iter__(self):
        return iter(self.values())


class ViewTests(unittest.TestCase):
    def setUp(self):
        self.a, self.b = camera('A'), camera('B')
        self.rows = Rows()
        self.scene = NS(is_editable=True, library=None, override_library=None, camera=self.a)
        setattr(self.scene, views.BOOKMARKS, self.rows)
        self.space = Space(self.scene)
        self.region = self.space.region_3d
        self.objects = LayerObjects(A=self.a, B=self.b)
        self.context = NS(scene=self.scene, space_data=self.space, view_layer=NS(objects=self.objects))

    def save(self, name='测试'):
        views.edit(self.context, 'CREATE', name=name)
        return self.rows[-1].token

    def save_camera(self):
        self.region.view_perspective = 'CAMERA'
        self.space.use_local_camera = True
        self.space.camera = self.b
        token = self.save()
        self.space.use_local_camera = False
        self.region.view_perspective = 'PERSP'
        return token

    def test_free_view_round_trip(self):
        for mode in ('ORTHO', 'PERSP'):
            self.region.view_perspective = mode
            expected = views._state(self.space)
            token = self.save(mode)
            self.region.view_location = [8, 9, 0]
            self.region.view_rotation = [0, 0, 1, 0]
            self.region.view_perspective = 'CAMERA'
            self.region.view_distance = 27
            self.space.lens = 75
            views.recall(self.context, token)
            self.assertEqual(views._state(self.space), expected)
            self.assertFalse(self.space.use_local_camera)
            self.assertIs(self.a, self.scene.camera)

    def test_edit_stale_and_duplicate(self):
        first = self.save('  镜头  ')
        self.assertEqual(self.rows[0].title, '镜头')
        for name in ('', '  ', 'a\nb', 'x' * 81, '镜头'):
            with self.assertRaises(views.BookmarkError):
                self.save(name)
        second = self.save('Side')
        with self.assertRaisesRegex(views.BookmarkError, 'DUPLICATE'):
            views.edit(self.context, 'RENAME', token=first, name='Side')
        views.edit(self.context, 'RENAME', token=second, name='Right')
        views.edit(self.context, 'DELETE', token=first)
        self.save('镜头')
        for action in ('UPDATE', 'DELETE', 'RENAME'):
            with self.assertRaisesRegex(views.BookmarkError, 'MISSING'):
                views.edit(self.context, action, token=first)
        self.assertEqual([r.title for r in self.rows], ['Right', '镜头'])

    def test_update_releases_reference(self):
        token = self.save_camera()
        self.assertIs(self.rows[0].camera, self.b)
        self.space.lens = 90
        views.edit(self.context, 'UPDATE', token=token)
        self.assertIsNone(self.rows[0].camera)
        self.space.lens = 40
        views.recall(self.context, token)
        self.assertEqual(self.space.lens, 90)

    def test_follow_renamed_linked_camera(self):
        self.b.library = object()
        token = self.save_camera()
        self.b.name = 'C'
        self.objects['C'] = self.objects.pop('B')
        self.b.location[0] = 12
        self.b.data.lens = 42
        self.region.view_camera_zoom = 1
        self.region.view_camera_roll = 0
        self.region.view_camera_offset = [0, 0]
        views.recall(self.context, token)
        self.assertIs(self.scene.camera, self.a)
        self.assertTrue(self.space.use_local_camera)
        self.assertIs(self.space.camera, self.b)
        self.assertEqual(self.region.view_perspective, 'CAMERA')
        self.assertEqual(views._state(self.space)[6:], [23, [.25, -.25], .5])
        self.assertEqual((self.b.location, self.b.data.lens), ([12, 2, 3], 42))

    def test_same_camera_preserves_binding(self):
        self.region.view_perspective = 'CAMERA'
        token = self.save()
        for local in (False, True):
            self.space.use_local_camera = local
            self.space.local = self.a
            views.recall(self.context, token)
            self.assertEqual(self.space.use_local_camera, local)
            self.assertIs(self.scene.camera, self.a)

    def test_missing_or_replaced(self):
        token = self.save_camera()
        before = views._state(self.space)
        for replacement in (None, camera('B')):
            self.objects['B'] = replacement
            with self.assertRaisesRegex(views.BookmarkError, 'CAMERA'):
                views.recall(self.context, token)
            self.assertEqual(views._state(self.space), before)
            self.assertFalse(self.space.use_local_camera)
        self.rows[0].camera = None
        with self.assertRaisesRegex(views.BookmarkError, 'CAMERA'):
            views.recall(self.context, token)

    def test_linked_and_local_same_name(self):
        self.b.library = object()
        self.objects['linked'] = self.b
        self.objects['B'] = camera('B')
        token = self.save_camera()
        views.recall(self.context, token)
        self.assertIs(self.space.camera, self.b)
        del self.objects['linked']
        with self.assertRaisesRegex(views.BookmarkError, 'CAMERA'):
            views.recall(self.context, token)

    def test_indirect_link_cannot_be_promoted(self):
        token = self.save()
        original = self.rows[0].payload
        self.a.is_library_indirect = True
        self.region.view_perspective = 'CAMERA'
        with self.assertRaisesRegex(views.BookmarkError, 'INDIRECT'):
            self.save('Indirect')
        with self.assertRaisesRegex(views.BookmarkError, 'INDIRECT'):
            views.edit(self.context, 'UPDATE', token=token)
        self.assertEqual(len(self.rows), 1)
        self.assertEqual(self.rows[0].payload, original)
        self.assertIsNone(self.rows[0].camera)

    def test_lock_and_quad(self):
        token = self.save()
        for owner, key, value in ((self.space, 'lock_camera', True), (self.space, 'lock_cursor', True),
                                  (self.space, 'lock_object', self.a), (self.space, 'region_quadviews', (1,)),
                                  (self.region, 'lock_rotation', True)):
            old = getattr(owner, key)
            setattr(owner, key, value)
            with self.assertRaisesRegex(views.BookmarkError, 'LOCK'):
                views.recall(self.context, token)
            with self.assertRaisesRegex(views.BookmarkError, 'LOCK'):
                views.edit(self.context, 'UPDATE', token=token)
            setattr(owner, key, old)
        self.assertEqual(len(self.rows), 1)

    def test_read_only(self):
        token = self.save()
        for key, value in (('library', object()), ('override_library', object()), ('is_editable', False)):
            old = getattr(self.scene, key)
            setattr(self.scene, key, value)
            for action in ('CREATE', 'UPDATE', 'DELETE', 'RENAME'):
                with self.assertRaisesRegex(views.BookmarkError, 'READ_ONLY'):
                    views.edit(self.context, action, token=token, name='New')
            views.recall(self.context, token)
            setattr(self.scene, key, old)

    def test_corrupt_data(self):
        token = self.save()
        expected = views._state(self.space)
        for i, value in enumerate((True, 'BAD', [1, 2], [0] * 4, -1, 300, -40, [1, float('nan')], 8)):
            state = expected.copy()
            state[i] = value
            self.rows[0].payload = json.dumps(state)
            with self.assertRaisesRegex(views.BookmarkError, 'DATA'):
                views.recall(self.context, token)
            self.assertEqual(views._state(self.space), expected)

    def test_camera_switch_rollback(self):
        token = self.save_camera()
        for local in (False, True):
            self.space.use_local_camera = local
            self.space.local = self.a
            self.region.view_camera_zoom = 77
            self.space.lens = 32
            before = views._state(self.space)
            self.region.fail = 'view_perspective'
            with self.assertRaises(RuntimeError):
                views.recall(self.context, token)
            self.assertEqual(views._state(self.space), before)
            self.assertIs(self.scene.camera, self.a)
            self.assertIs(self.space.camera, self.a)
            self.assertEqual(self.space.use_local_camera, local)


if __name__ == '__main__':
    unittest.main()
