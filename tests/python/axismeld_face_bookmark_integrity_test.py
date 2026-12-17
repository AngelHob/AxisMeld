# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Scene transitions with shared objects and origin checks before face publication."""
import argparse
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
repo = integration = ROOT
if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', type=Path, default=ROOT)
    parser.add_argument('--integration', type=Path, default=ROOT)
    args = parser.parse_args()
    repo, integration = args.repo.resolve(strict=True), args.integration.resolve(strict=True)
sys.path[:0] = [str(integration / 'tests/python'), str(repo / 'scripts/modules')]
import axismeld
axismeld.__path__[:0] = [str(path / 'scripts/modules/axismeld') for path in (ROOT, integration)]
from axismeld import component_sets as groups, face_bookmarks as fb, view_isolation as iso
from axismeld_bookmark_names_test import Item, row


KEY = '1' * 32
OBJECTS = json.dumps(dict(version=1, sets=[['a' * 32, ' Panel ', 1]]))


class Integrity(unittest.TestCase):
    def setUp(self):
        for mod in (groups, fb):
            self.assertEqual(Path(mod.__file__).parent, ROOT / 'scripts/modules/axismeld')
        self.main, self.other = Item('Main'), Item('Other')
        self.a, self.b = Item('A'), Item('B')
        self.main.objects = [self.a, self.b]
        self.other.objects = [self.b]
        self.ctx = NS(scene=self.main, mode='EDIT_MESH', objects_in_mode=self.main.objects,
                      tool_settings=NS(mesh_select_mode=(False, False, True)))
        self.objects = list(self.main.objects)
        bpy = NS(data=NS(objects=self.objects), app=NS(axismeld_face_bookmarks=True))
        self.enterContext(patch.dict(sys.modules, bpy=bpy))
        self.meshes = {}
        for obj in self.objects:
            obj.data = Item(obj.name + 'Mesh')
            obj.users_scene = [self.main]
            self.meshes[obj.data] = NS(verts=[], edges=[], faces=[NS(hide=False, select=obj == self.b)])
        self.b.users_scene.append(self.other)
        self.a.axismeld_face_bookmarks = fb.encode([row('Panel')])
        self.enterContext(patch.object(groups, '_meshes', return_value=self.meshes))
        self.resolve = self.enterContext(patch.object(groups, '_resolve', return_value={'FACE': (0,)}))
        self.commit = self.enterContext(patch.object(groups, '_commit', return_value='7' * 32))

    def state(self):
        return (self.main.axismeld_isolate_bookmarks, self.other.axismeld_isolate_bookmarks,
                tuple((obj.axismeld_face_bookmarks, obj.axismeld_component_sets) for obj in self.objects))

    def reject(self, reason):
        before = self.state()
        for action in ('UPDATE', 'ADD'):
            with self.subTest(action=action), self.assertRaisesRegex(groups.sets.SetError, reason):
                fb.edit(self.ctx, action, token=KEY)
            self.commit.assert_not_called()
            self.assertEqual(self.state(), before)

    def accept(self):
        for action, expected in [('UPDATE', {self.b}), ('ADD', {self.a, self.b})]:
            self.commit.reset_mock()
            self.assertEqual(fb.edit(self.ctx, action, token=KEY), '7' * 32)
            self.commit.assert_called_once()
            self.assertEqual(set(self.commit.call_args.args[2]), expected)

    def test_new_scene_object_collision(self):
        self.other.axismeld_isolate_bookmarks = OBJECTS
        self.reject('DUPLICATE')

    def test_new_scene_linked_faces_and_bad_catalog(self):
        linked = Item('LibraryMesh')
        linked.data = Item('Mesh')
        linked.library = Item('library.blend')
        linked.axismeld_face_bookmarks = fb.encode([row('Panel', '2')])
        self.objects.append(linked)
        self.other.objects.append(linked)
        self.reject('DUPLICATE')
        linked.axismeld_face_bookmarks = 'AMFB1:bad'
        self.reject('DATA')

    def test_quick_name_does_not_block(self):
        self.b.axismeld_component_sets = groups._encode([row('Panel', '2')])
        self.accept()

    def test_existing_scene_still_repairable(self):
        self.a.users_scene.append(self.other)
        self.other.objects.append(self.a)
        self.other.axismeld_isolate_bookmarks = OBJECTS
        self.accept()
        fb.edit(self.ctx, 'RENAME', token=KEY, name='Repair')
        self.assertEqual(fb.read(self.a)[0][1], 'Repair')
        self.assertEqual(self.other.axismeld_isolate_bookmarks, OBJECTS)

    def test_unselected_user_does_not_block(self):
        self.other.axismeld_isolate_bookmarks = OBJECTS
        self.meshes[self.a.data].faces[0].select = True
        self.meshes[self.b.data].faces[0].select = False
        fb.edit(self.ctx, 'UPDATE', token=KEY)
        self.assertEqual(set(self.commit.call_args.args[2]), {self.a})

    def test_mismatched_copy_cannot_be_edited_or_read(self):
        self.a.axismeld_face_bookmarks = fb.encode([row('Panel', origin='3' * 32)])
        for meta in ({}, {'origin': '4' * 32}):
            self.b.axismeld_face_bookmarks = fb.encode([row('Panel', copy='5' * 32, **meta)])
            before = self.state()
            self.assertFalse(iso.menu_entries(self.main)[0].enabled)
            for action in ('DELETE', 'RENAME', 'UPDATE', 'ADD', 'REMOVE'):
                with self.subTest(action=action, meta=meta), self.assertRaisesRegex(groups.sets.SetError, 'BROKEN'):
                    fb.edit(self.ctx, action, token=KEY, name='Wrong')
            with self.assertRaisesRegex(groups.sets.SetError, 'BROKEN'):
                fb.members(self.ctx, KEY)
            self.assertEqual(self.state(), before)
            self.resolve.assert_not_called()
            self.commit.assert_not_called()

    def test_shared_origin_allows_rename(self):
        self.a.axismeld_face_bookmarks = fb.encode([row('Panel', origin='3' * 32)])
        self.b.axismeld_face_bookmarks = fb.encode([row('Panel', copy='5' * 32, origin='3' * 32)])
        fb.edit(self.ctx, 'RENAME', token=KEY, name='Repaired')
        for obj in self.objects:
            item, = fb.read(obj)
            self.assertEqual((item[1], item[4]['origin']), ('Repaired', '3' * 32))
        self.assertEqual(fb.read(self.b)[0][4]['copy'], '5' * 32)


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]], verbosity=2)
