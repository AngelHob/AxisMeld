# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test visible-mask routing through the actual catalogs, stopping at _commit."""
import argparse
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
repo = names = ROOT
if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--repo', type=Path, default=repo)
    parser.add_argument('--names', type=Path, default=names)
    args = parser.parse_args()
    repo, names = args.repo.resolve(strict=True), args.names.resolve(strict=True)
sys.path.insert(0, str(repo / 'scripts/modules'))
import axismeld
axismeld.__path__[:0] = [str(path / 'scripts/modules/axismeld') for path in (ROOT, names)]
from axismeld import component_sets as groups, face_bookmarks as fb, set_management as sets, view_isolation as iso


class ID:
    type = 'MESH'
    axismeld_face_bookmarks = axismeld_component_sets = axismeld_isolate_bookmarks = ''
    mode = 'EDIT'
    library = override_library = None
    users = 1
    is_editable = is_editmode = True
    is_evaluated = False
    total_face_sel = 0


class Faces(list):
    def ensure_lookup_table(self):
        pass


class Mask(unittest.TestCase):
    def setUp(self):
        for mod in (groups, fb):
            self.assertEqual(Path(mod.__file__).parent, ROOT / 'scripts/modules/axismeld')
        self.obj = obj = ID()
        obj.data = ID()
        scene = ID()
        scene.objects = [obj]
        obj.users_scene = [scene]
        self.ctx = NS(scene=scene, mode='EDIT_MESH', objects_in_mode=[obj], active_object=obj, edit_object=obj)
        bm = NS(faces=Faces(NS(hide=i == 2) for i in range(4)))
        bpy = NS(data=NS(objects=[obj]), app=NS(axismeld_face_bookmarks=True))
        self.enterContext(patch.dict(sys.modules, bpy=bpy))
        self.enterContext(patch.object(groups, '_meshes', return_value={obj.data: bm}))
        self.commit = self.enterContext(patch.object(groups, '_commit', return_value='a' * 32))
        self.selection = self.enterContext(patch.object(groups, '_selection', side_effect=AssertionError))

    def test_create_and_update_without_tool_settings(self):
        key = fb.edit(self.ctx, 'CREATE', name='Mask', visible_faces=(3, 0))
        self.assertEqual(self.commit.call_args.args[2:4], ({self.obj: {'FACE': (0, 3)}}, 'Mask'))
        self.assertEqual(self.commit.call_args.kwargs['directory'], fb.DIRECTORY)
        item = [key, 'Mask', 0, 1, dict(domain='FACE', version=1, total=4, count=2,
                                        digest='c' * 64, origin='e' * 32)]
        self.obj.axismeld_face_bookmarks = fb.encode([item])
        fb.edit(self.ctx, 'UPDATE', token=key, visible_faces=(1,))
        self.assertEqual(self.commit.call_args.args[1:4], ({self.obj: item}, {self.obj: {'FACE': (1,)}}, 'Mask'))
        self.selection.assert_not_called()

    def test_invalid_mask(self):
        for mask, reason in [((), 'COMPONENT_EMPTY'), ((0, 2), 'UNAVAILABLE'),
                             *[(v, 'DATA') for v in ([], [1], (1, 1), (-1,), (4,), (True,), (0.0,), ({},))]]:
            with self.subTest(mask=mask), self.assertRaisesRegex(sets.SetError, reason):
                fb.edit(self.ctx, 'CREATE', name='Mask', visible_faces=mask)
        self.commit.assert_not_called()

    def test_scope(self):
        for action in ('ADD', 'REMOVE', 'RENAME', 'DELETE'):
            with self.assertRaisesRegex(sets.SetError, 'DATA'):
                fb.edit(self.ctx, action, token='b' * 32, visible_faces=(1,))
        with self.assertRaisesRegex(sets.SetError, 'DATA'):
            groups._edit(self.ctx, 'CREATE', directory=groups.DIRECTORY, name='Quick', token='', visible_faces=(1,))
        self.ctx.tool_settings = NS(mesh_select_mode=(True, False, False))
        with self.assertRaisesRegex(sets.SetError, 'FACE_ONLY'):
            fb.edit(self.ctx, 'CREATE', name='Mask')
        self.ctx.tool_settings.mesh_select_mode = (False, False, True)
        self.selection.side_effect = None
        self.selection.return_value = {self.obj: {'FACE': (3,)}}
        fb.edit(self.ctx, 'CREATE', name='Mask')
        self.selection.assert_called_once()
        self.assertEqual(self.commit.call_args.args[2], self.selection.return_value)

    def test_identity(self):
        obj, ctx = self.obj, self.ctx
        second = ID()
        second.data = ID()
        for owner, attr, value in ((ctx, 'active_object', second), (ctx, 'edit_object', None),
                                   (ctx, 'objects_in_mode', [obj, second]), (obj, 'mode', 'OBJECT'),
                                   (obj.data, 'users', 2), (obj.data, 'is_editmode', False),
                                   (obj, 'is_evaluated', True), (obj.data, 'is_evaluated', True),
                                   (obj, 'library', ID()), (obj.data, 'is_editable', False)):
            with self.subTest(attr=attr), patch.object(owner, attr, value), self.assertRaises(sets.SetError):
                fb.edit(ctx, 'CREATE', name='Mask', visible_faces=(1,))
        self.commit.assert_not_called()

    def test_unselected_cross_scene_object_bookmark(self):
        scene = ID()
        scene.objects = [self.obj]
        self.obj.users_scene.append(scene)
        setattr(scene, iso.BOOKMARKS, json.dumps(dict(version=1, sets=[['b' * 32, 'Mask', 1]])))
        with self.assertRaisesRegex(sets.SetError, 'DUPLICATE'):
            fb.edit(self.ctx, 'CREATE', name='Mask', visible_faces=(1,))
        self.commit.assert_not_called()


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0]], verbosity=2)
