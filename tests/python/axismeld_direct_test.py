# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native transfer validation, source binding and no-overwrite checks without DCCs."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld.exchange import direct


class NativeTransfer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.source = self.root / '输入.ma'
        self.output = self.root / '新建.ma'
        self.source.write_bytes(b'//Maya ASCII' + bytes(100))
        self.sha = direct.digest(self.source)
        mesh = dict(vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0]], faces=[[0, 1, 2]],
                    uvs=[dict(name='A', data=[[0, 0], [1, 0], [0, 1]])], normals=[],
                    materials=['m'], material_indices=[0])
        self.node = dict(id='1', name='box', type='MESH', parent=None, mesh=mesh,
                         matrix=[1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1])
        self.materials = {'m': {'color': [1, 0, 0, 1]}}
        self.scene = dict(version=1, fps=25, start=0, end=25, nodes=[self.node], materials=self.materials)

    def test_invalid_geometry_never_reaches_mesh_api(self):
        direct.validate(self.scene)
        for bad in [[0, 1, -1], [0, 1, 3], [0, 1, False], [1, 2]]:
            self.node['mesh']['faces'][0] = bad
            with self.assertRaises(ValueError):
                direct.validate(self.scene)
        self.node['mesh']['faces'][0] = [0, 1, 2]
        self.node['mesh']['uvs'][0]['data'].pop()
        with self.assertRaises(ValueError):
            direct.validate(self.scene)

    def test_cycle_duplicate_and_orphan(self):
        child = dict(self.node, id='2', parent='1')
        self.scene['nodes'].append(child)
        direct.validate(self.scene)
        for parent in ('1', '2', 'other'):
            self.node['parent'] = parent
            with self.assertRaises(ValueError):
                direct.validate(self.scene)
        self.node['parent'] = None
        child['id'] = '1'
        with self.assertRaises(ValueError):
            direct.validate(self.scene)

    def test_change_mask(self):
        self.node['mesh']['normal_signature'] = 'same authored normals'
        ref = direct.fields(self.node, self.materials)
        self.assertFalse(direct.changes(self.node, self.materials, ref))
        changed = deepcopy(self.node)
        changed['mesh']['vertices'][0][0] += .001
        changed['mesh']['normals'] = [[0, 0, 1]] * 3
        self.assertEqual(direct.changes(changed, self.materials, ref), ['vertices'])
        changed['mesh']['normal_signature'] = 'manual change'
        with self.assertRaisesRegex(ValueError, 'normals'):
            direct.changes(changed, self.materials, ref)
        self.materials['m']['color'][0] = .8
        self.assertEqual(direct.changes(self.node, self.materials, ref), ['materials'])
        changed['mesh']['faces'][0].reverse()
        with self.assertRaises(ValueError):
            direct.changes(changed, self.materials, ref)

    def test_unmodified_is_exact_copy(self):
        with patch.object(direct, '_run_job') as job:
            report = direct.write(self.output, {'nodes': []}, source=self.source, sha=self.sha)
            self.assertTrue(report['copied'])
            self.assertEqual(direct.digest(self.output), self.sha)
            job.assert_not_called()

    def test_stale_source_and_existing_destination(self):
        self.source.write_bytes(self.source.read_bytes() + b'x')
        with patch.object(direct, '_run_job') as job:
            with self.assertRaises(ValueError):
                direct.write(self.output, {'nodes': []}, source=self.source, sha=self.sha)
            with self.assertRaises(ValueError):
                direct.write(self.output.with_suffix('.mb'), self.scene, source=self.source, sha=self.sha)
            self.output.write_bytes(b'protected')
            with self.assertRaises(FileExistsError):
                direct.write(self.output, self.scene)
            self.assertEqual(self.output.read_bytes(), b'protected')
            job.assert_not_called()

    def test_changed_during_host_read_never_publishes(self):
        def mutate(mode, source, target, work, payload):
            self.assertEqual(mode, 'PATCH')
            source.write_bytes(source.read_bytes() + b'new')
            target.write_bytes(source.read_bytes())
            return dict(objects=1, meshes=1)

        with patch.object(direct, '_job', side_effect=mutate):
            with self.assertRaises(ValueError):
                direct.write(self.output, self.scene, source=self.source, sha=self.sha)
        self.assertFalse(self.output.exists())

    def test_source_replaced_just_before_verbatim_copy(self):
        copy = direct.shutil.copyfile

        def replace_source(source, target):
            source.write_bytes(source.read_bytes() + b'changed')
            return copy(source, target)

        with patch.object(direct.shutil, 'copyfile', side_effect=replace_source):
            with self.assertRaises(ValueError):
                direct.write(self.output, {'nodes': []}, source=self.source, sha=self.sha)
        self.assertFalse(self.output.exists())

    def test_worker_dispatch_and_no_fallback(self):
        def worker(ext, folder, job, **options):
            self.assertTrue(options['direct'])
            self.assertEqual(ext, '.ma')
            self.assertEqual(job['mode'], 'READ')
            self.assertIsNone(job['target'])
            Path(job['payload']).write_text(json.dumps(self.scene), encoding='utf8')
            return dict(objects=1, meshes=1)
        with patch.object(direct, '_run_job', side_effect=worker):
            path, sha, scene = direct.read(self.source)
            self.assertEqual((path, sha), (self.source, self.sha))
            self.assertEqual(scene['nodes'], [self.node])
        with patch.object(direct, '_run_job', side_effect=RuntimeError('unavailable')) as call:
            with self.assertRaisesRegex(RuntimeError, 'unavailable'):
                direct.write(self.output, self.scene)
            call.assert_called_once()
        self.assertFalse(self.output.exists())


if __name__ == '__main__':
    unittest.main()
