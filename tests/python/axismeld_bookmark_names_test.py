# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read real directories and simulate name-only transactions without a host."""
import argparse
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
repo = core = ROOT
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=repo)
    parser.add_argument('--core', type=Path, default=core)
    args = parser.parse_args()
    repo, core = args.repo.resolve(strict=True), args.core.resolve(strict=True)
sys.path.insert(0, str(repo / 'scripts/modules'))
import axismeld
axismeld.__path__[:0] = [str(root / 'scripts/modules/axismeld') for root in (ROOT, core)]
from axismeld import face_bookmarks as faces, view_isolation as iso


class Item:
    axismeld_isolate_tags = axismeld_isolate_bookmarks = ''
    axismeld_face_bookmarks = axismeld_component_sets = ''
    type = 'MESH'
    library = override_library = None
    is_editable = True
    users = 1
    mode = 'EDIT'

    def property_unset(self, name):
        delattr(self, name)

    def __init__(self, name):
        self.name = name
        self.session_uid = id(self)


def row(name, token='1', slot=0, count=1, **metadata):
    record = dict(domain='FACE', version=1, total=4, count=1, digest='e' * 64, **metadata)
    return [token * 32, name, slot, count, record]


class Names(unittest.TestCase):
    def setUp(self):
        for mod in (iso, faces):
            self.assertEqual(Path(mod.__file__).parent, ROOT / 'scripts/modules/axismeld')
        self.scene = Item('Scene')
        self.scene.objects = []
        self.data = NS(objects=self.scene.objects, scenes=[self.scene])
        self.ctx = NS(scene=self.scene, objects_in_mode=self.scene.objects, mode='EDIT_MESH',
                      tool_settings=NS(mesh_select_mode=(False, False, True)))
        self.enterContext(patch.dict(sys.modules, bpy=NS(data=self.data, app=NS(axismeld_face_bookmarks=True))))

    def add(self, *rows, library=None):
        obj = Item('Mesh')
        obj.library = library
        obj.data = Item('Geometry')
        obj.users_scene = [self.scene]
        obj.axismeld_face_bookmarks = faces.encode(list(rows))
        self.scene.objects.append(obj)
        return obj

    def save(self, name):
        return iso.edit(self.data, self.scene, 'CREATE', name=name)

    def test_two_way_and_unchanged(self):
        obj = self.add(row('Corners'))
        key = self.save('Panel')
        before = obj.axismeld_face_bookmarks, self.scene.axismeld_isolate_bookmarks
        for action, token in (('CREATE', ''), ('RENAME', key)):
            with self.assertRaisesRegex(iso.IsolationError, 'DUPLICATE'):
                iso.edit(self.data, self.scene, action, token=token, name=' Corners ')
        for action, token in (('CREATE', ''), ('RENAME', '1' * 32)):
            with self.assertRaisesRegex(faces.sets.SetError, 'DUPLICATE'):
                faces.edit(self.ctx, action, token=token, name=' Panel ')
        self.assertEqual(before, (obj.axismeld_face_bookmarks, self.scene.axismeld_isolate_bookmarks))
        self.save('corners')
        self.assertEqual(len(iso.bookmarks(self.scene)), 2)

    def test_repair_by_role(self):
        key = self.save('Same')
        self.scene.axismeld_isolate_bookmarks = json.dumps(dict(version=1, sets=[[key, ' Same ', 0]]))
        obj = self.add(row('Same'))
        entries = iso.menu_entries(self.scene, chinese=True)
        self.assertEqual([e.name for e in entries], [' Same ', 'Same'])
        self.assertEqual([e.label for e in entries], ['物体 ·  Same ', '面 · Same'])
        self.assertEqual([e.kind for e in entries], ['ISOLATE', 'FACE_BOOKMARK'])
        self.assertTrue(all(e.enabled and e.editable for e in entries))
        self.assertEqual(iso.menu_entries(self.scene)[1].label, 'Faces · Same')
        faces.edit(self.ctx, 'RENAME', token='1'*32, name='Parts')
        self.assertEqual(faces.read(obj)[0][:2], ['1'*32, 'Parts'])
        self.assertEqual(iso.bookmarks(self.scene), [(key, ' Same ', 0)])
        iso.edit(self.data, self.scene, 'RENAME', token=key, name='Same')
        self.assertEqual([e.label for e in iso.menu_entries(self.scene)], ['Same', 'Parts'])

    def test_generated_labels_and_defaults(self):
        for label in ('书签 1', '为当前对象建立书签', 'Bookmark Current Objects', '面 · 保存', '面 · 保存 (2)'):
            self.save(label)
        self.add(row('书签 2'), row('保存', '2'))
        self.assertEqual(iso.suggested_name(self.scene, '书签'), '书签 3')
        self.assertEqual(len(iso.suggested_name(self.scene, 's' * 80)), 80)
        entries = iso.menu_entries(self.scene, chinese=True, reserved=['保存'])
        self.assertEqual(entries[-1].label, '面 · 保存 (3)')
        self.assertEqual(entries[1].label, '物体 · 为当前对象建立书签')
        self.assertEqual(entries[2].label, '物体 · Bookmark Current Objects')
        self.assertEqual(entries[2].name, 'Bookmark Current Objects')

    def test_copies_and_missing(self):
        self.add(row('Parts'))
        self.add(row('Parts', copy='3'*32))
        entries = iso.menu_entries(self.scene)
        self.assertEqual(len(entries), 1)
        self.assertTrue(entries[0].enabled)
        self.add(row('Parts'))
        self.add(row('Partial', '2', count=2))
        self.assertTrue(all(not entry.enabled and not entry.editable for entry in iso.menu_entries(self.scene)))

    def test_linked_collision(self):
        source = Item('D:/library/lib.blend')
        self.add(row('Shared'), library=source)
        link, = iso.menu_entries(self.scene)
        self.assertTrue(link.enabled)
        self.assertFalse(link.editable)
        self.assertIn('lib.blend', link.label)
        self.assertNotIn('D:/', link.label)
        self.assertRaisesRegex(iso.IsolationError, 'DUPLICATE', self.save, 'Shared')
        self.add(row('Shared'))
        first, second = iso.menu_entries(self.scene)
        self.assertNotEqual(first.label, second.label)
        self.assertFalse(first.enabled or second.enabled)
        self.scene.library = source
        self.assertRaisesRegex(iso.IsolationError, 'READ_ONLY', self.save, 'Other')

    def test_linked_mesh_local_object(self):
        owner = self.add(row('From mesh'))
        owner.data.library = Item('lib.blend')
        item, = iso.menu_entries(self.scene, chinese=True)
        self.assertTrue(item.enabled)
        self.assertFalse(item.editable)
        self.assertIn('链接库 lib.blend', item.label)
        self.assertRaisesRegex(ValueError, 'READ_ONLY', faces.edit, self.ctx, 'RENAME',
                               name='Replacement', token=item.token)
        self.assertEqual(faces.read(owner)[0][1], 'From mesh')

    def test_other_scene(self):
        obj = self.add(row('Local'))
        other = Item('Scene2')
        other.objects = []
        self.data.scenes.append(other)
        iso.edit(self.data, other, 'CREATE', name='Elsewhere')
        faces.edit(self.ctx, 'RENAME', name='Elsewhere', token='1'*32)
        faces.edit(self.ctx, 'RENAME', name='Local', token='1'*32)
        obj.users_scene.append(other)
        with self.assertRaisesRegex(faces.sets.SetError, 'DUPLICATE'):
            faces.edit(self.ctx, 'RENAME', name='Elsewhere', token='1'*32)
        self.assertEqual(faces.read(obj)[0][1], 'Local')

    def test_damaged_faces_keep_objects_visible(self):
        key = self.save('Original')
        obj = self.add()
        obj.axismeld_face_bookmarks = 'AMFB1:broken'
        old, = iso.menu_entries(self.scene)
        self.assertEqual(old.name, 'Original')
        self.assertRaisesRegex(iso.IsolationError, 'DATA', self.save, 'Other')
        iso.edit(self.data, self.scene, 'DELETE', token=key)
        self.assertFalse(iso.bookmarks(self.scene))
        self.assertEqual(obj.axismeld_face_bookmarks, 'AMFB1:broken')


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]], verbosity=2)
