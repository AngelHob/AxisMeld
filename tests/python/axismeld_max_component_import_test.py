# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline Max sub-object sets using real evidence, local catalogs and object receipts."""
import argparse
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(add_help=False)
parser.add_argument('--fixtures', type=Path, default=ROOT / 'tests/python')
args, other = parser.parse_known_args()
fixtures = args.fixtures.resolve(strict=True)
sys.path[:0] = [str(fixtures), str(fixtures.parents[1] / 'scripts/modules')]
import axismeld.exchange
candidate = ROOT / 'scripts/modules/axismeld/exchange'
axismeld.exchange.__path__.insert(0, str(candidate))
from axismeld import component_sets, quick_sets, set_origins
from axismeld.exchange import direct, set_bindings, set_members
import axismeld_face_bookmark_members_test as fixture
from axismeld_max_quick_sets_test import native


def row(uid='2', domain='POINT', name='ProbeSet', items=None):
    return dict(handle=uid, domain=domain, name=name, items=[1] if items is None else items)


class Local(unittest.TestCase):
    def setUp(self):
        for module in direct, set_members, set_bindings:
            self.assertEqual(Path(module.__file__).resolve().parent, candidate)
        scene = fixture.Item('Scene')
        scene.objects = fixture.Objects()
        self.ctx = NS(scene=scene)
        self.data = NS(objects=scene.objects, scenes=[scene])
        self.enterContext(patch.dict(sys.modules, bpy=NS(data=self.data), bmesh=NS(new=fixture.BMesh)))
        self.addCleanup(quick_sets.clear_session)
        self.mapping = self.owners('')
        self.source = dict(batch='first')
        self.wire = dict(nodes=[dict(id=uid, type='MESH', mesh=dict(vertices=[0]*3, faces=[[0, 1, 2]]))
                                for uid in self.mapping],
                         quickSetsVersion=1, quickSets=[native('ProbeSet', ('3',))],
                         maxComponentSetsVersion=1, maxComponentSets=[])
        for uid in self.mapping:
            self.wire['maxComponentSets'].extend([
                row(uid, items=[2, 0] if uid == '2' else [1]),
                row(uid, 'EDGE', items=[[0, 2]] if uid == '2' else [[0, 1]]),
                row(uid, 'FACE', items=[0])])

    def owners(self, suffix):
        mapping = {uid: fixture.Object('Panel' + uid + suffix) for uid in ('2', '3')}
        for obj in mapping.values():
            setattr(obj, set_origins.MANIFEST, '')
        self.data.objects.extend(mapping.values())
        return mapping

    def install(self, n=6, mapping=None, source=None):
        stats = {}
        result = set_bindings.install(self.ctx, self.wire, mapping or self.mapping, source or self.source,
                                      objects_only=True, stats=stats)
        self.assertEqual(result[:2], (len(self.wire['quickSets']), 0))
        self.assertEqual(stats, {'max_component_sets': n}, result)
        return result[2]

    def test_seven_independent(self):
        self.assertFalse(self.install())
        tokens = set()
        names = set()
        for uid, obj in self.mapping.items():
            bm = fixture.BMesh()
            bm.from_mesh(obj.data)
            rows = component_sets._read(obj)
            self.assertEqual(len(rows), 3)
            for token, label, slot, count, rec in rows:
                self.assertNotIn('origin', rec)
                self.assertEqual((slot, count), (0, 1))
                domain = rec['domain']
                self.assertIn(domain, label)
                self.assertIn(obj.name, label)
                self.assertIn('ProbeSet', label)
                tokens.add(token)
                names.add(label)
                indices = component_sets._resolve(bm, token, rec, mesh=obj.data)
                self.assertEqual(set(indices), {domain})
                expected = {'POINT': [0, 2] if uid == '2' else [1], 'EDGE': [2 if uid == '2' else 0], 'FACE': [0]}
                self.assertEqual(sorted(indices[domain]), expected[domain])
            self.assertEqual(obj.data.attributes.active.name, 'user')
        self.assertEqual((len(tokens), len(names)), (6, 6))
        original, = set_bindings._manifest(self.mapping, self.source, objects_only=True)[0].values()
        self.assertEqual((original['kind'], original['owners']), ('OBJECT', ['3']))
        item, = quick_sets.rows(self.ctx.scene)
        self.assertEqual(item[1], 'ProbeSet')
        self.assertNotIn(item[0], tokens)
        obj = self.mapping['3']
        records = component_sets._read(obj)
        records[0][1] = 'Local change'
        setattr(obj, component_sets.DIRECTORY, component_sets._encode(records))
        local = dict(nodes=[])
        self.assertEqual(set_bindings.capture(self.ctx, local, self.mapping, selected={'3'},
                                             source=self.source, objects_only=True), 0)
        self.assertEqual(set(local), {'nodes', 'warnings'})
        self.assertTrue(any('MAX_COMPONENT_UNSUPPORTED' in w for w in local['warnings']))
        quick_sets.edit(self.data, self.ctx.scene, 'RENAME', token=item[0], name='ObjectOnly')
        data = dict(nodes=[])
        self.assertEqual(set_bindings.capture(self.ctx, data, self.mapping, selected={'3'},
                                             source=self.source, objects_only=True), 1)
        self.assertEqual(data['quickSets'], [dict(self.wire['quickSets'][0], name='ObjectOnly')])
        self.assertFalse(direct._MAX_LOCAL.intersection(data))
        direct.validate_max_sets(data, patch=True)

    def test_duplicate_scope_and_bad_members(self):
        self.wire['maxComponentSets'] += [
            row(), row('02'), row('9'), row('max-xref:1:1'), row(name='Bool', items=[False]),
            row(name='Range', items=[3]), row(name='Empty', items=[]), row(name='Repeat', items=[0, 0]),
            row('2', 'EDGE', 'Reverse', [[1, 0]]), row('2', 'FACE', 'BadFace', [1]),
            row('2', 'OBJECT', 'Wrong', []), None]
        warnings = self.install(5)
        self.assertEqual(len(warnings), 13)
        self.assertEqual(sum('DUPLICATE' in line for line in warnings), 2)
        self.assertEqual([len(component_sets._read(obj)) for obj in self.mapping.values()], [2, 3])

    def test_components_only_and_topology(self):
        self.wire['quickSets'] = []
        self.wire['nodes'][0]['mesh']['faces'] = [[0, 2, 1]]
        warnings = self.install(3)
        self.assertEqual(len(warnings), 3)
        self.assertTrue(all('TOPOLOGY' in line for line in warnings))
        self.assertFalse(component_sets._read(self.mapping['2']))
        self.assertEqual(len(component_sets._read(self.mapping['3'])), 3)
        self.assertEqual(set_bindings._manifest(self.mapping, self.source, objects_only=True), ({}, False))

    def test_shared_mesh(self):
        self.mapping['3'].data = self.mapping['2'].data
        warnings = self.install(0)
        self.assertEqual(len(warnings), 6)
        self.assertTrue(all('INSTANCE' in line for line in warnings))
        self.assertFalse(component_sets._read(self.mapping['2']))

    def test_name_collision_and_second_batch(self):
        long = '组合' * 40
        self.wire['maxComponentSets'] = [row(name=long), row(name=long + '细')]
        self.wire['quickSets'] = [native('[POINT] Panel2 · ' + long[:63], ('2',))]
        self.assertFalse(self.install(2))
        second = self.owners('.001')
        self.assertFalse(self.install(2, second, dict(batch='second')))
        names = [r[1] for r in quick_sets.rows(self.ctx.scene)]
        names.extend(r[1] for obj in self.data.objects for r in component_sets._read(obj))
        self.assertEqual(len(set(names)), 6)
        self.assertTrue(all(len(name) <= 80 for name in names))

    def test_read_only(self):
        direct.validate_max_sets(self.wire, reading=True)
        for bad in (dict(self.wire, maxComponentSetsVersion=True), dict(self.wire, maxComponentSets=None),
                    {k: v for k, v in self.wire.items() if k != 'maxComponentSetsVersion'}):
            with self.assertRaises(ValueError):
                direct.validate_max_sets(bad, reading=True)
        with self.assertRaises(ValueError):
            set_members.install(self.ctx, self.wire, self.mapping)
        for patching in (False, True):
            with self.assertRaises(ValueError):
                direct.validate_max_sets(self.wire, patch=patching)
            with self.assertRaisesRegex(ValueError, 'import-only'):
                direct.write(Path('unused.max'), self.wire, source=Path('original.max') if patching else None)
        self.assertFalse(quick_sets.rows(self.ctx.scene))


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0], *other])
