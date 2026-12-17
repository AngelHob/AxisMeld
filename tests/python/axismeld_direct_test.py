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

    def test_reference_dependencies(self):
        from axismeld.exchange import native_references as refs
        rows = [(str(self.source), True, {'name': 'Left', 'edited': 'x'}),
                (str(self.source), False, {'name': 'Right', 'edited': 'z'})]
        with patch.object(refs, '_digest_file', wraps=refs._digest_file) as digest:
            stamp = refs.collect('MAYA', rows)
            digest.assert_called_once_with(self.source)
        self.assertTrue(stamp['verified'])
        self.assertEqual((stamp['count'], stamp['loaded']), (2, 1))
        self.assertNotIn('Left', json.dumps(stamp))
        self.assertNotIn(self.source.name, json.dumps(stamp, ensure_ascii=False))
        self.assertEqual(refs.collect('MAYA', rows[::-1]), stamp)
        for other in (rows[:1], rows + [rows[0]], [rows[0], rows[0]],
                      [rows[0], (str(self.source), False, {'name': 'Right', 'edited': 'x'})],
                      [rows[0], (str(self.source), True, rows[1][2])]):
            with self.assertRaises(ValueError):
                refs.verify(stamp, refs.collect('MAYA', other))
        data = self.source.read_bytes()
        self.source.write_bytes(data[:-1] + b'1')
        with self.assertRaises(ValueError):
            refs.verify(stamp, refs.collect('MAYA', rows))
        self.assertIsNone(refs.collect('MAX', []))
        with self.assertRaises(ValueError):
            refs.verify(None, stamp)
        with self.assertRaises(ValueError):
            refs.verify(stamp, None)

    def test_reference_unresolved(self):
        from axismeld.exchange import native_references as refs
        for name in ('../not-local.ma', 'name.ma', str(self.root / 'missing.mb'), str(self.root / 'file.txt')):
            with self.subTest(name=name):
                stamp = refs.collect('MAYA', [(name, False, {'ns': 'A'})])
                self.assertFalse(stamp['verified'])
                with self.assertRaises(ValueError):
                    refs.verify(stamp, stamp)
        with patch.object(refs, '_digest_file', side_effect=AssertionError):
            names = ('asset.ma', str(self.root / '$HOME.ma'), str(self.root / 'X.max'))
            for name in names:
                self.assertFalse(refs.collect('MAYA', [(name, True, {})])['verified'])

    def test_scene_xrefs_are_read_only(self):
        source = self.source.with_suffix('.max')
        # No external file or Max session should be needed for this refusal.
        node = dict(self.node, id='max-xref:1:2', changes=['name'])
        data = dict(self.scene, nodes=[node])
        with self.assertRaisesRegex(ValueError, 'XRef Scene'):
            direct.validate_max_sets(data, patch=True)
        with patch.object(direct, '_job', side_effect=AssertionError) as job:
            with self.assertRaisesRegex(ValueError, 'XRef Scene'):
                direct.write(self.output.with_suffix('.max'), data, source=source, sha=self.sha)
            membership = dict(name='Wrong', id='', members=[dict(domain='OBJECT', id=node['id'], items=[])])
            with self.assertRaisesRegex(ValueError, 'XRef Scene'):
                direct.validate_max_sets(dict(nodes=[], quickSetsVersion=1, quickSets=[membership]), patch=True)
            job.assert_not_called()
        with self.assertRaises(ValueError):
            direct.validate_max_sets(data, reading=True)
        stamp = dict(version=1, host='MAX', count=2, loaded=1, verified=True, digest='7' * 64)
        direct.validate_max_sets(dict(data, referenceStamp=stamp), reading=True)
        with self.assertRaises(ValueError):
            direct.validate_max_sets(dict(data, referenceStamp=stamp, nodes=[dict(node, id='max-xref:1')]),
                                     reading=True)

    def test_reference_transfer(self):
        stamp = dict(version=1, host='MAYA', count=2, loaded=1, verified=True, digest='a' * 64)
        data = dict(self.scene, referenceStamp=stamp)
        direct.validate(data)
        for value in (None, [], {}, dict(stamp, count=0), dict(stamp, digest='?'), dict(stamp, host='x'),
                      dict(stamp, verified=1), dict(stamp, loaded=3), dict(stamp, path='private')):
            with self.subTest(record=value), self.assertRaises(ValueError):
                direct.validate(dict(data, referenceStamp=value))
        self.assertNotEqual(direct.mesh_members(['1'], []), direct.mesh_members(['1'], [], stamp))
        with patch.object(direct, '_job', side_effect=AssertionError) as job:
            with self.assertRaises(ValueError):
                direct.write(self.output, data)  # Never make a flattened CREATE look referenced.
            with self.assertRaises(ValueError):
                direct.write(self.output, dict(data, referenceStamp=dict(stamp, host='MAX')),
                             source=self.source, sha=self.sha)
            with self.assertRaises(ValueError):
                direct.write(self.output, dict(data, referenceStamp=dict(stamp, verified=False)),
                             source=self.source, sha=self.sha)
            self.assertFalse(self.output.exists())
            report = direct.write(self.output, dict(data, nodes=[]), source=self.source, sha=self.sha)
            self.assertTrue(report['copied'] and 'dependencies' in report['warnings'][0])
            self.assertEqual(self.output.read_bytes(), self.source.read_bytes())
            job.assert_not_called()

    def test_reference_reopen_proof(self):
        stamp = dict(version=1, host='MAYA', count=1, loaded=1, verified=True, digest='b' * 64)
        data = dict(self.scene, referenceStamp=stamp)
        self.node['changes'] = ['name']

        def save(mode, source, target, work, payload):
            self.assertEqual(mode, 'PATCH')
            target.write_bytes(self.source.read_bytes())
            return dict(objects=1, meshes=1, referenceStamp=dict(stamp, loaded=0))

        with patch.object(direct, '_job', side_effect=save), self.assertRaises(ValueError):
            direct.write(self.output, data, source=self.source, sha=self.sha)
        self.assertFalse(self.output.exists())

    def test_mesh_patch_scope(self):
        data = dict(self.scene, meshEdits=[['2', '1']])
        self.node['changes'] = ['vertices', 'uvs']
        other = dict(deepcopy(self.node), id='2', changes=['name', 'uvs', 'vertices'])
        data['nodes'].append(other)
        with self.assertRaises(ValueError):
            direct.validate(data)
        direct.validate(data, patch=True)
        for malformed in (None, {}, [], '12', ['12'], [['1']], [['1', '1']], [['1', '2'], ['2', '1']],
                          [['1', '5']], [['1', 2]], [['2', []]]):
            with self.subTest(groups=malformed), self.assertRaises(ValueError):
                direct.validate(dict(data, meshEdits=malformed), patch=True)
        with self.assertRaises(ValueError):
            direct.write(self.output, dict(data, nodes=[]), source=self.source, sha=self.sha)
        self.assertFalse(self.output.exists())
        for changes in (None, [], ['vertices'], ['vertices', 'uvs', 'materials'], ['name'],
                        ['vertices', 'uvs', 'samples'], ['vertices', 'uvs', 'uvs']):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                direct.validate(dict(data, nodes=[self.node, dict(other, changes=changes)]), patch=True)
        with self.assertRaises(ValueError):
            direct.validate(dict(data, nodes=[self.node, dict(other, type='EMPTY')]), patch=True)
        other['mesh']['vertices'][0][2] = 0.125
        with self.assertRaises(ValueError):
            direct.validate(data, patch=True)

    def test_select_whole_edited_group(self):
        from axismeld.exchange import mesh_patches
        groups = [['1', '2'], ['3', '4']]
        single = dict(self.node, changes=['name'])
        self.assertEqual(mesh_patches.plan(groups, [single]), [])
        extra = dict(self.node, id='5', changes=['vertices'])
        self.assertEqual(mesh_patches.plan(groups, [extra]), [])
        for geometry in ('vertices', 'uvs'):
            first = dict(self.node, changes=[geometry, 'matrix'])
            second = dict(self.node, id='2', changes=[geometry])
            with self.assertRaisesRegex(ValueError, 'Select all mesh instances'):
                mesh_patches.plan(groups, [first, extra])
            self.assertEqual(mesh_patches.plan(groups, [second, extra, first]), [['1', '2']])
        with self.assertRaises(ValueError):
            mesh_patches.plan(groups, [dict(self.node, changes=['materials'])])

    def test_instance_partition(self):
        self.scene['nodes'] += [dict(deepcopy(self.node), id=k) for k in ('2', '3', '4')]
        self.scene['meshInstances'] = [['2', '1'], ['4', '3']]
        direct.validate(self.scene)
        for malformed in (None, {}, [], '12', ['12'], [['1']], [['1', '1']], [['1', '2'], ['2', '3']],
                          [['1', '5']], [['1', 2]], [['2', []]]):
            with self.subTest(groups=malformed), self.assertRaises(ValueError):
                direct.validate(dict(self.scene, meshInstances=malformed))
        with self.assertRaises(ValueError):
            direct.validate(self.scene, patch=True)
        with self.assertRaises(ValueError):
            direct.write(self.output, dict(self.scene, nodes=[]), source=self.source, sha=self.sha)
        self.assertFalse(self.output.exists())
        self.scene['nodes'][1]['type'] = 'EMPTY'
        with self.assertRaises(ValueError):
            direct.validate(self.scene)

    def test_instance_contents_and_fallback(self):
        second = dict(deepcopy(self.node), id='2')
        self.scene['nodes'].extend((second, dict(deepcopy(self.node), id='3')))
        pair = [['2', '1']]
        for key, change in (
                ('vertices', [[0, 0, 0], [1, 0, 0], [1, 1, 0]]), ('faces', [[2, 1, 0]]),
                ('normals', [[0, 0, 1]] * 3), ('material_indices', [1]), ('materials', ['m2']),
                ('uvs', [dict(name='B', data=[[0, 0], [1, 0], [0, 1]])])):
            second['mesh'] = dict(self.node['mesh'], **{key: change})
            with self.subTest(field=key), self.assertRaises(ValueError):
                direct.validate(dict(self.scene, meshInstances=pair))
            data = dict(self.scene)
            direct.retain_instances(data, pair)
            self.assertNotIn('meshInstances', data)
            self.assertIn('Instances expanded', data['warnings'][0])
        second['mesh'] = deepcopy(self.node['mesh'])
        for component, blocked in ((True, ()), (False, ('2',)), (False, ())):
            member = dict(id='2', domain='FACE' if component else 'OBJECT')
            data = dict(self.scene, quickSetsVersion=1, quickSets=[dict(members=[member])])
            direct.retain_instances(data, pair, blocked)
            if component or blocked:
                self.assertNotIn('meshInstances', data)
            else:
                self.assertEqual(data['meshInstances'], pair)
                direct.validate(data)
            self.assertEqual(data['quickSets'][0]['members'], [member])

    def test_source_instance_receipt(self):
        row = dict(batch='b' * 32, source='object.ma', sha=self.sha, version=1, id='1',
                   members='c' * 64, fps=25, frames=[0, 5], fields=direct.fields(self.node, self.materials))
        self.assertTrue(direct.is_source_tag(json.dumps(row)))
        raw = json.dumps(row)
        self.assertEqual(direct.source_tag(raw), row)
        for damaged in ('{"version":1}', '{"version":1,' + raw[1:],
                        raw.replace('"fields": {', '"fields": {"name": "unknown", '), raw[:-1]):
            self.assertIsNone(direct.source_tag(damaged))
            self.assertFalse(direct.is_source_tag(damaged))
        ids = ['3', '1', '2']
        legacy = direct.mesh_members(ids, [])
        self.assertEqual(legacy, direct.fingerprint(sorted(ids)))
        row['members'] = digest = direct.mesh_members(ids, [['1', '2']])
        self.assertNotEqual(legacy, digest)
        self.assertNotEqual(digest, direct.mesh_members(ids, [['1', '3']]))
        self.assertEqual(digest, direct.mesh_members(ids[::-1], [['2', '1']]))
        self.assertTrue(direct.is_source_tag(json.dumps(row)))
        row['instanceManifest'] = digest  # Extra keys prevent old exporters recognizing the tag.
        self.assertFalse(direct.is_source_tag(json.dumps(row)))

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
