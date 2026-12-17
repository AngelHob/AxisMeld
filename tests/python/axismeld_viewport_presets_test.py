# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Personal object visibility profiles, independent of bpy."""
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts' / 'modules'))
from axismeld import viewport_presets as presets


class View:
    id_data = SimpleNamespace(session_uid=1)
    show_object_viewport_camera = False
    show_object_viewport_mesh = True
    show_object_viewport_light = True
    show_object_select_camera = False
    show_object_select_mesh = True
    show_gizmo = False
    bl_rna = SimpleNamespace(properties={name: SimpleNamespace(is_runtime=False) for name in
                                       ('show_object_viewport_camera', 'show_object_viewport_mesh',
                                        'show_object_viewport_light', 'show_object_select_camera',
                                        'show_object_select_mesh', 'show_gizmo')})
    bl_rna.properties['show_object_viewport_plugin'] = SimpleNamespace(is_runtime=True)

    def as_pointer(self):
        return id(self)


class TestPresets(unittest.TestCase):
    def setUp(self):
        presets.forget()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'axismeld' / 'viewport_presets.json'
        self.view = View()
        self.flags = presets.snapshot(self.view)
        self.other = dict(self.flags, camera=True, mesh=False)
        self.profiles, self.revision = presets.load(self.path, self.flags)

    def save_first(self):
        presets.edit(self.path, self.flags, ' 造型 ', self.revision)
        return presets.load(self.path, self.flags)[1]

    def test_non_destructive_read_and_persistence(self):
        self.assertEqual(self.profiles, {})
        self.assertFalse(self.path.parent.exists())
        revision = self.save_first()
        old = self.path.read_bytes()
        presets.edit(self.path, self.other, 'Lights', revision)
        profiles, revision = presets.load(self.path, self.flags)
        self.assertEqual(list(profiles.items()), [('造型', self.flags), ('Lights', self.other)])
        self.assertEqual(self.path.with_suffix('.json.bak').read_bytes(), old)
        presets.edit(self.path, self.flags, '造型', revision, delete=True)
        self.assertEqual(presets.load(self.path, self.flags)[0], {'Lights': self.other})

    def test_stale_and_busy_profiles(self):
        revision = self.save_first()
        old = self.path.read_bytes()
        with self.assertRaisesRegex(presets.PresetError, 'CHANGED'):
            presets.edit(self.path, self.other, 'Second', self.revision)
        lock, release = presets.mutex_lock_and_open(self.path.with_suffix('.json.lock'), 'ab')
        try:
            with self.assertRaisesRegex(presets.PresetError, 'BUSY'):
                presets.edit(self.path, self.other, 'Second', revision)
        finally:
            release(lock)
        self.assertEqual(self.path.read_bytes(), old)

    def test_read_only_preserves_primary_and_backup(self):
        revision = self.save_first()
        old = self.path.read_bytes()
        backup = self.path.with_suffix('.json.bak')
        backup.write_bytes(b'backup')
        for path in (self.path, backup):
            mode = path.stat().st_mode
            path.chmod(mode & ~0o222)
            try:
                with self.assertRaisesRegex(presets.PresetError, 'BUSY'):
                    presets.edit(self.path, self.other, 'Second', revision)
            finally:
                path.chmod(mode)
            self.assertEqual(self.path.read_bytes(), old)
            self.assertEqual(backup.read_bytes(), b'backup')

    def test_reject_ambiguous_names_and_masks(self):
        for name in ('All', 'NONE', '全部', '无', ' ', 'x' * 65, 'X\nY'):
            with self.assertRaisesRegex(presets.PresetError, 'NAME'):
                presets.edit(self.path, self.flags, name, self.revision)
        for value in (True, False):
            with self.assertRaisesRegex(presets.PresetError, 'DUPLICATE'):
                presets.edit(self.path, dict.fromkeys(self.flags, value), 'Built in', self.revision)
        self.assertFalse(self.path.parent.exists())
        revision = self.save_first()
        with self.assertRaisesRegex(presets.PresetError, 'EXISTS'):
            presets.edit(self.path, self.other, '造型', revision)
        with self.assertRaisesRegex(presets.PresetError, 'DUPLICATE'):
            presets.edit(self.path, self.flags, 'One', revision)

    def test_corrupt_or_unknown_data_is_preserved(self):
        self.path.parent.mkdir()
        invalid = (b'{', b'{"version":1,"version":1,"presets":{}}', b'{"version":2,"presets":{}}',
                   json.dumps({'version': 1, 'presets': {'Bad': dict(self.flags, light=1)}}).encode(),
                   json.dumps({'version': 1, 'presets': {'Bad': dict(self.flags, extra=True)}}).encode())
        for content in invalid:
            self.path.write_bytes(content)
            with self.assertRaisesRegex(presets.PresetError, 'DATA'):
                presets.edit(self.path, self.flags, 'One', self.revision)
            self.assertEqual(self.path.read_bytes(), content)

    def test_failed_save_and_apply(self):
        revision = self.save_first()
        old = self.path.read_bytes()
        with patch.object(presets, '_atomic_write', side_effect=OSError):
            with self.assertRaises(OSError):
                presets.edit(self.path, self.other, 'Other', revision)
        self.assertEqual(self.path.read_bytes(), old)

        class RejectMesh(View):
            @property
            def show_object_viewport_mesh(self):
                return True

        view = RejectMesh()
        with self.assertRaises(AttributeError):
            presets.apply(view, self.other)
        self.assertEqual(presets.snapshot(view), self.flags)

    def test_per_view_and_lock_scope(self):
        other = View()
        self.assertEqual(self.flags, {'camera': False, 'mesh': True, 'light': True})
        presets.apply(self.view, self.other)
        presets.remember(self.view, 'Two')
        self.assertTrue(self.view.show_object_select_mesh)
        self.assertFalse(self.view.show_object_select_camera)
        self.assertFalse(self.view.show_gizmo)
        self.assertEqual(presets.snapshot(other), self.flags)
        self.assertFalse(presets.current(other))
        self.assertEqual(presets.current(self.view), 'Two')
        presets.forget('Two')
        self.assertFalse(presets.current(self.view))


if __name__ == '__main__':
    unittest.main()
