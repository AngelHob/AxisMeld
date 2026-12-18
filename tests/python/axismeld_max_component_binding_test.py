# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline Max sub-object PATCH tests with the triangle evidence fixture."""
import argparse
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(add_help=False)
parser.add_argument('--fixtures', type=Path, default=ROOT / 'tests/python')
parser.add_argument('--exchange', type=Path, default=ROOT / 'scripts/modules/axismeld/exchange')
args, other = parser.parse_known_args()
fixtures = args.fixtures.resolve(strict=True)
sys.path[:0] = [str(fixtures), str(fixtures.parents[1] / 'scripts/modules')]
import axismeld.exchange
axismeld.exchange.__path__[:0] = [str(ROOT / 'scripts/modules/axismeld/exchange'), str(args.exchange)]
from axismeld import component_sets as catalog, quick_sets, set_origins
from axismeld.exchange import direct, set_bindings as api, set_members as members
import axismeld_face_bookmark_members_test as fixture
from axismeld_max_quick_sets_test import native


class Edit(unittest.TestCase):
    def setUp(self):
        scene = fixture.Item('Scene')
        scene.objects = fixture.Objects()
        self.ctx = NS(scene=scene)
        self.data = NS(objects=scene.objects, scenes=[scene])
        self.enterContext(patch.dict(sys.modules, bpy=NS(data=self.data), bmesh=NS(new=fixture.BMesh)))
        self.addCleanup(quick_sets.clear_session)
        self.nodes = [dict(id=i, type='MESH', mesh=dict(vertices=[0]*3, faces=[[0, 1, 2]])) for i in ('2', '3')]
        self.name = '组' * 84
        self.wire = dict(nodes=self.nodes, quickSetsVersion=1, quickSets=[native('Native', ('2',))],
                         maxComponentSetsVersion=1, maxComponentWritable=['2'],
                         maxComponentSets=[dict(handle=i, domain=d, name=self.name, items=m)
                                           for i in ('2', '3') for d, m in
                                           [('POINT', [2, 0]), ('EDGE', [[0, 2]]), ('FACE', [0])]])
        self.mapping, self.source = self.install('A')
        self.obj = self.mapping['2']

    def install(self, batch):
        mapping = {i: fixture.Object(batch + i) for i in ('2', '3')}
        for obj in mapping.values():
            setattr(obj, set_origins.MANIFEST, '')
            obj.visible_get = lambda: True
            obj.data.users = 1
        self.data.objects.extend(mapping.values())
        source = dict(batch=batch)
        self.assertEqual(api.install(self.ctx, self.wire, mapping, source, objects_only=True), (1, 0, []))
        return mapping, source

    def capture(self, selected='2', count=0):
        data = dict(nodes=self.nodes)
        self.assertEqual(api.capture(self.ctx, data, self.mapping, objects_only=True,
                                     source=self.source, selected=set(selected)), count)
        return data

    def revise(self, domain='POINT', indices=(1,)):
        obj = self.obj
        rows = catalog._read(obj)
        row = next(r for r in rows if r[4]['domain'] == domain)
        origin = row[4]['origin']
        bm = fixture.BMesh()
        bm.from_mesh(obj.data)
        token = members.sets.new_token()
        part = {domain: indices}
        record = members.evidence.capture(bm, token, part, ())
        members.component_local.stamp(bm, token, record, part)
        edges = {members._endpoints(e): i for i, e in enumerate(bm.edges)}
        members._copy_layers(obj.data, bm, edges, members.evidence.layers(token, record), [])
        row[0], row[4] = token, dict(record, origin=origin)
        setattr(obj, catalog.DIRECTORY, catalog._encode(rows))

    def test_changes_and_scope(self):
        self.assertEqual(self.capture(), dict(nodes=self.nodes))
        self.revise()
        self.revise('EDGE', (0, 1))
        self.obj.name = 'Renamed object'
        token, _, _ = quick_sets.rows(self.ctx.scene)[0]
        quick_sets.edit(self.data, self.ctx.scene, 'RENAME', token=token, name='Other')
        data = self.capture(count=1)
        self.assertNotIn('warnings', data)
        self.assertEqual(data['maxComponentEditsVersion'], 1)
        self.assertEqual(data['maxComponentEdits'], [
            dict(handle='2', domain=d, name=self.name, items=new, sourceHash=direct.fingerprint(old),
                 topologyHash=direct.fingerprint([3, [[0, 1, 2]], [[0, 1], [0, 2], [1, 2]]]))
            for d, old, new in [('POINT', [0, 2], [1]), ('EDGE', [[0, 2]], [[0, 1], [1, 2]])]])
        other = self.capture('3')
        self.assertNotIn('maxComponentEdits', other)
        self.assertIn('MAX_COMPONENT_UNSUPPORTED', str(other['warnings']))

    def blocked(self):
        data = self.capture()
        self.assertTrue(data.get('warnings'))
        self.assertNotIn('maxComponentEdits', data)
        self.assertNotIn('maxComponentEditsVersion', data)

    def test_second_batch_and_fork(self):
        mapping, source = self.install('B')
        self.revise()
        self.assertEqual(len(self.capture()['maxComponentEdits']), 1)
        copy = fixture.Object('Fork')
        rows = catalog._read(self.obj)
        rows[0][0] = members.sets.new_token()
        setattr(copy, catalog.DIRECTORY, catalog._encode(rows))
        self.data.objects.append(copy)
        self.blocked()
        self.mapping, self.source = mapping, source
        self.assertEqual(self.capture(), dict(nodes=self.nodes))

    def test_rename_delete_wrong_domain(self):
        self.revise()
        rows = catalog._read(self.obj)
        rows[0][1] = 'Renamed'
        setattr(self.obj, catalog.DIRECTORY, catalog._encode(rows))
        self.blocked()
        rows[1][4]['origin'] = rows[0][4]['origin']
        setattr(self.obj, catalog.DIRECTORY, catalog._encode(rows[1:]))
        self.blocked()
        setattr(self.obj, catalog.DIRECTORY, '')
        self.blocked()

    def test_visibility_stack_and_exact_topology(self):
        self.revise()
        with patch.object(self.obj, 'visible_get', return_value=False):
            self.blocked()
        with patch.object(self.obj, 'modifiers', (1,)):
            self.blocked()
        with patch.object(self.obj.data, 'users', 2):
            self.blocked()
        self.nodes[0]['mesh']['faces'] = [[1, 2, 0]]
        self.blocked()

    def test_tamper(self):
        self.revise()
        self.source['quickSetManifest'] = '0' * 64
        self.blocked()

    def test_partial_warning_and_untracked(self):
        self.revise()
        rows = catalog._read(self.obj)
        rows[1][4].pop('origin')
        setattr(self.obj, catalog.DIRECTORY, catalog._encode(rows))
        data = self.capture()
        self.assertEqual([r['domain'] for r in data['maxComponentEdits']], ['POINT'])
        self.assertIn('MAX_COMPONENT_UNSUPPORTED', str(data['warnings']))
        self.source = dict(batch='legacy')
        self.blocked()
        data = dict(nodes=self.nodes)
        api.capture(self.ctx, data, self.mapping, objects_only=True)
        self.assertNotIn('maxComponentEdits', data)
        self.assertIn('MAX_COMPONENT_UNSUPPORTED', str(data['warnings']))

    def test_restricted_change(self):
        self.obj = self.mapping['3']
        rows = catalog._read(self.obj)
        self.assertNotIn('origin', rows[0][4])
        rows[0][4]['origin'] = rows[0][0]
        setattr(self.obj, catalog.DIRECTORY, catalog._encode(rows))
        self.revise()
        data = self.capture('3')
        self.assertIn('MAX_COMPONENT_UNSUPPORTED', str(data['warnings']))
        self.assertNotIn('maxComponentEdits', data)

    def test_same_and_replaced_token(self):
        self.revise('FACE', (0,))
        self.assertEqual(self.capture(), dict(nodes=self.nodes))
        self.revise()
        rows = catalog._read(self.obj)
        rows[0][4].pop('origin')
        setattr(self.obj, catalog.DIRECTORY, catalog._encode(rows))
        self.blocked()


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0], *other])
