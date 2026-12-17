# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Validate sparse duplicate maps and transactional evidence changes without Blender."""

import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch


MODULES = Path(__file__).resolve().parents[2] / 'scripts/modules'
sys.path.insert(0, str(MODULES))
from axismeld import component_sets as groups, component_evidence as evidence

spec = importlib.util.spec_from_file_location('axismeld.component_duplicate',
                                              MODULES / 'axismeld/component_duplicate.py')
duplicate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(duplicate)


class SparseMap(unittest.TestCase):
    def test_reorder_and_implicit_identity(self):
        data = duplicate._mapping(5, 7, [4, 5, 0, 0, 4, -1, 1, 1, 6])
        self.assertEqual(duplicate._remap([1, 2, 4], 5, data), [0, 1, 2, 5, 6])
        self.assertEqual(duplicate._remap([0, 3], 5, data), [3, 4])
        self.assertIsNone(duplicate._mapping(0, 0, []))

    def test_sparse_append_in_arbitrary_order_and_shifted_fallback(self):
        mapping = duplicate._mapping(100_000, 100_002, [8, 8, 100001, 3, 3, 100000])
        self.assertIsInstance(mapping, dict)
        self.assertEqual(duplicate._remap([2, 3, 7, 8], 100_000, mapping), [2, 3, 7, 8, 100000, 100001])
        moved = duplicate._mapping(100_000, 100_001, [3, 100000, 3])
        self.assertNotIsInstance(moved, dict)
        self.assertEqual(duplicate._remap([2, 3], 100_000, moved), [2, 3, 100000])
        for flat in ([7, 7, 100000, 4, 4, 100000], [7, 7, 100000, 7, 7, 100001],
                     [0, False, 100000, 4, 4, 100001], [1, 1, 100001, 2, 2, 3]):
            with self.subTest(flat=flat):
                self.assertRaises(ValueError, duplicate._mapping, 100_000, 100_002, flat)

    def test_invalid_maps(self):
        for flat in ([], [0, 0], [1, 1, 3, 1, 1, -1], [0, 0, 1], [0, 0, 0],
                     [0, 0, 4], [3, 0, 3], [1, 3, -2], [True, 1, 3], [0, 0, 3, 1, 3, -1]):
            with self.subTest(flat=flat):
                self.assertRaises(ValueError, duplicate._mapping, 3, 4, flat)
        for bad in ([-1], [0, 0], [0, 2], [True], []):
            self.assertRaises(ValueError, duplicate._remap, bad, 2, None)


class Store(dict):
    def new(self, name):
        assert name not in self
        self[name] = NS(name=name)
        return self[name]

    def remove(self, layer):
        del self[layer.name]


class Elements(list):
    def __init__(self):
        super().__init__()
        self.layers = NS(float_vector=Store(), int=Store())

    def index_update(self):
        for i, item in enumerate(self):
            item.index = i

    def ensure_lookup_table(self):
        pass


class Element:
    def __init__(self, *verts):
        self.data = {}
        self.verts = verts
        self.link_edges = []
        self.is_manifold = False

    def other_vert(self, v):
        a, b = self.verts
        return b if v == a else a

    def __getitem__(self, layer):
        return self.data.get(layer.name, 0)

    def __setitem__(self, layer, value):
        self.data[layer.name] = value


class Owner:
    type = 'MESH'
    mode = 'EDIT'
    is_editable = True
    selected = True
    library = override_library = None
    fail = False

    def __setattr__(self, name, value):
        if self.fail and name == groups.DIRECTORY:
            raise RuntimeError('RNA write rejected')
        super().__setattr__(name, value)

    def select_get(self, **kwargs):
        return self.selected

    def visible_get(self, **kwargs):
        return True


class Rebuild(unittest.TestCase):
    def triangle(self):
        bm = self.bm
        a, b, c = vertices = [Element() for _ in range(3)]
        edges = [Element(a, b), Element(b, c), Element(c, a)]
        for edge in edges:
            for vert in edge.verts:
                vert.link_edges.append(edge)
        face = Element(*vertices)
        face.edges = edges
        for seq, additions in ((bm.verts, vertices), (bm.edges, edges), (bm.faces, [face])):
            for old, new in zip(seq, additions):
                new.data = old.data.copy()
            seq.extend(additions)
            seq.index_update()

    def setUp(self):
        self.bm = NS(verts=Elements(), edges=Elements(), faces=Elements(), loops=Elements())
        self.triangle()
        mesh = Owner()
        mesh.session_uid, mesh.users, mesh.attributes = 10, 1, NS(active=None)
        self.owner = Owner()
        self.owner.data, self.owner.session_uid = mesh, 1
        self.objects = [self.owner]
        self.rows = []
        for i, selection in enumerate((dict(POINT=[1]), dict(EDGE=[2], FACE=[0], POINT=[0])), 1):
            key = str(i) * 32
            record = evidence.capture(self.bm, key, selection, [(row[0], row[4]) for row in self.rows])
            record.update(origin=key, group='MIXED')
            self.rows.append([key, 'Set' + str(i), 0, 1, record])
        self.raw = groups._encode(self.rows)
        setattr(self.owner, groups.DIRECTORY, self.raw)
        fake = NS(context=NS(view_layer=object()), data=NS(objects=self.objects))
        modules = patch.dict(sys.modules, bpy=fake, bmesh=NS(from_edit_mesh=lambda mesh: self.bm))
        modules.start()
        self.addCleanup(modules.stop)
        self.before = self.layers()

    def layers(self):
        return set(self.bm.verts.layers.float_vector) | set(self.bm.edges.layers.int) | set(self.bm.faces.layers.int)

    def copy(self):
        alias = Owner()
        alias.mode, alias.session_uid = 'OBJECT', 2
        alias.data = self.owner.data
        alias.data.users = 2
        self.objects.append(alias)
        rows = groups._decode(self.raw)
        for item in rows:
            item[4]['copy'] = 'a' * 32
        setattr(alias, groups.DIRECTORY, groups._encode(rows))
        return alias

    def apply(self, snapshot):
        self.assertTrue(snapshot)
        self.triangle()
        flat = [0, 0, 3, 1, 1, 4, 2, 2, 5]
        return duplicate.finish(self.owner, snapshot, flat, flat, [0, 0, 1])

    def test_raw_copy_ambiguous_or_unselected(self):
        alias = self.copy()
        alias.selected = False
        self.assertEqual(duplicate.prepare(self.owner), '')
        alias.selected = True
        setattr(alias, groups.DIRECTORY, self.raw)
        self.assertEqual(duplicate.prepare(self.owner), '')

    def test_only_one_owner_has_a_second_set(self):
        alias = self.copy()
        setattr(alias, groups.DIRECTORY, groups._encode(groups._read(alias)[:1]))
        self.assertTrue(self.apply(duplicate.prepare(self.owner)))
        first, second = groups._read(self.owner)
        copy, = groups._read(alias)
        self.assertEqual(first[4]['storage'], copy[4]['storage'])
        self.assertEqual(groups._resolve(self.bm, second[0], second[4])['FACE'], (0, 1))
        self.assertEqual(groups._resolve(self.bm, first[0], first[4])['POINT'], (1, 4))

    def test_empty_edit_representative_stays_empty(self):
        alias = self.copy()
        setattr(self.owner, groups.DIRECTORY, '')
        self.assertTrue(self.apply(duplicate.prepare(self.owner)))
        self.assertEqual(getattr(self.owner, groups.DIRECTORY), '')
        first, second = groups._read(alias)
        self.assertEqual(groups._resolve(self.bm, first[0], first[4]), {'POINT': (1, 4)})
        self.assertEqual(groups._resolve(self.bm, second[0], second[4])['FACE'], (0, 1))

    def test_foreign_key_and_alias_conflict(self):
        alias = self.copy()
        one, two = groups._read(alias)
        two[1] = 'Different'
        setattr(alias, groups.DIRECTORY, groups._encode([two]))
        self.assertEqual(duplicate.prepare(self.owner), '')
        source = one[0]
        one[0] = '9' * 32
        one[4]['storage'] = source
        one[4]['binding'] = evidence.binding(one[0], one[4])
        setattr(alias, groups.DIRECTORY, groups._encode([one]))
        self.assertEqual(duplicate.prepare(self.owner), '')

    def test_common_base_cannot_mask_a_bad_record(self):
        batch = evidence.ReadBatch(self.bm)
        first, second = self.rows
        self.assertEqual(evidence.resolve(self.bm, first[0], first[4], batch=batch), {'POINT': (1,)})
        broken = dict(second[4], islands='0' * 64)
        self.assertRaises(evidence.TrackingError, evidence.resolve, self.bm, second[0], broken, batch=batch)
        self.assertEqual(evidence.resolve(self.bm, second[0], second[4], batch=batch)['EDGE'], (2,))

    def test_absent_and_unrecognized(self):
        setattr(self.owner, groups.DIRECTORY, '')
        self.assertIsNone(duplicate.prepare(self.owner))
        self.rows[1][4]['future'] = 'do not drop'
        setattr(self.owner, groups.DIRECTORY, groups._encode(self.rows))
        self.assertEqual(duplicate.prepare(self.owner), '')

    def test_capture_failure_rolls_back_new_layers(self):
        snapshot = duplicate.prepare(self.owner)
        with patch.object(duplicate.component_local, 'stamp', side_effect=[None, RuntimeError('stamp failed')]):
            self.assertFalse(self.apply(snapshot))
        self.assertEqual(self.layers(), self.before)
        self.assertEqual(getattr(self.owner, groups.DIRECTORY), self.raw)

    def test_second_owner_write_failure_rolls_back_first(self):
        alias = self.copy()
        snapshot = duplicate.prepare(self.owner)
        alias.fail = True
        with patch.object(duplicate.sets, 'replace', wraps=duplicate.sets.replace) as replace:
            self.assertFalse(self.apply(snapshot))
            replace.assert_called_once()
        self.assertEqual(self.layers(), self.before)
        self.assertEqual(getattr(self.owner, groups.DIRECTORY), self.raw)

    def test_stale_alias(self):
        alias = self.copy()
        snapshot = duplicate.prepare(self.owner)
        alias.selected = False
        self.assertFalse(self.apply(snapshot))
        self.assertEqual(self.layers(), self.before)

    def test_binding_and_duplicated_fields(self):
        self.assertTrue(self.apply(duplicate.prepare(self.owner)))
        first, second = groups._read(self.owner)
        token, record = first[0], first[4]
        self.assertEqual(record['version'], 1)
        self.assertRegex(record['binding'], r'^[0-9a-f]{64}$')
        for changes in (dict(storage='e' * 32), dict(binding='A' * 64), dict(witness=1),
                        dict(digest='0' * 64), dict(domain='EDGE'), dict(count=1),
                        dict(total=20), dict(topology='1' * 64)):
            with self.subTest(changes=changes):
                self.assertRaises(ValueError, evidence.layers, token, dict(record, **changes))
        self.assertRaises(ValueError, evidence.validate, record['storage'], record)
        self.assertRaises(ValueError, evidence.validate, second[0], dict(second[4], owner='e' * 32))
        self.assertRaises(ValueError, evidence.validate, '7' * 32, record)
        for field in ('storage', 'binding'):
            bad = record.copy()
            del bad[field]
            self.assertRaises(ValueError, evidence.validate, token, bad)
        changed = dict(record, origin='b' * 32, copy='c' * 32, mergeCenter=['AMMC1', 3, 4, 'd' * 32])
        self.assertEqual(evidence.binding(token, changed), record['binding'])
        raw = groups._encode([first, second])
        for field in ('storage', 'binding', 'codec'):
            key = json.dumps(field) + ':'
            bad = raw.replace(key, key + 'null,' + key, 1)
            self.assertNotEqual(bad, raw)
            self.assertRaises(ValueError, groups._decode, bad)
        self.assertRaises(ValueError, groups._decode, groups._encode([first, first]))

    def test_v1_redirect_and_zero_replacement(self):
        self.assertTrue(self.apply(duplicate.prepare(self.owner)))
        first, second = groups._read(self.owner)
        owner, mesh = self.owner, self.owner.data
        store = self.bm.verts.layers.float_vector
        redirected = 'f' * 32
        user = store.new('.axm_' + redirected + '_p')
        for v in self.bm.verts:
            v[user] = (0.0, 0.0, 0.0)
        forged = [*first[:4], dict(first[4], storage=redirected)]
        self.assertRaises(ValueError, groups._decode, groups._encode([forged]))
        self.assertRaises(ValueError, groups._discarded, {owner: forged}, {owner: []}, {mesh: self.bm})
        self.assertIs(store.get(user.name), user)
        # Even an intact binding is not proof of a replacement layer.
        name, = evidence.layers(first[0], first[4])
        assigned = store[name]
        for v in self.bm.verts:
            v[assigned] = (0.0, 0.0, 0.0)
        self.assertEqual(groups._discarded({owner: first}, {owner: []}, {mesh: self.bm}), {})
        self.assertEqual(groups._discarded({owner: second}, {owner: []}, {mesh: self.bm}), {})
        for v in self.bm.verts:
            self.assertEqual(v[assigned], v[user])

    def test_last_reference_releases_layers(self):
        self.assertTrue(self.apply(duplicate.prepare(self.owner)))
        first, second = groups._read(self.owner)
        owner, mesh = self.owner, self.owner.data
        self.assertEqual(groups._discarded({owner: first}, {owner: [second]}, {mesh: self.bm}), {})
        old = self.layers()
        self.assertEqual(groups._discarded({owner: second}, {owner: []}, {mesh: self.bm}), {mesh: old})
        # A second actual duplicate must discard the previously bound generation.
        self.assertTrue(duplicate.prepare(owner))
        snapshot = duplicate.prepare(owner)
        self.triangle()
        flat = [0, 0, 6, 1, 1, 7, 2, 2, 8]
        self.assertTrue(duplicate.finish(owner, snapshot, flat, flat, [0, 0, 2]))
        self.assertTrue(old.isdisjoint(self.layers()))
        self.assertEqual(len(self.layers()), 3)

    def test_fallback_has_only_verified_physical_key(self):
        self.assertTrue(self.apply(duplicate.prepare(self.owner)))
        first, _ = groups._read(self.owner)
        record = first[4]

        def fallback(bm, key, ordinary):
            self.assertNotIn('storage', ordinary)
            self.assertNotIn('binding', ordinary)
            self.assertEqual(key, record['storage'])
            evidence.validate(key, ordinary)
            return {'POINT': (1, 4)}

        with patch.object(evidence, 'resolve', side_effect=evidence.TrackingError('LAYER')), \
                patch.object(groups.component_local, 'resolve', side_effect=fallback) as fallback_call:
            self.assertEqual(groups._resolve(self.bm, first[0], record), {'POINT': (1, 4)})
            self.assertRaises(ValueError, groups._resolve, self.bm, 'f' * 32, record)
            fallback_call.assert_called_once()
        self.assertIn('storage', record)

    def test_single_capture_per_token_and_reuse(self):
        alias = self.copy()
        with patch.object(evidence, 'capture', wraps=evidence.capture) as capture:
            self.assertTrue(self.apply(duplicate.prepare(self.owner)))
            self.assertEqual(capture.call_count, 2)
        self.assertTrue(self.before.isdisjoint(self.layers()))
        self.assertEqual(len(self.layers()), 3)
        for obj in (self.owner, alias):
            first, second = groups._read(obj)
            self.assertEqual(first[4]['storage'], second[4]['owner'])
            for row, old in zip((first, second), self.rows):
                self.assertEqual(row[:4], old[:4])
                self.assertEqual(row[4]['origin'], old[0])
                self.assertEqual(row[4]['group'], 'MIXED')
                self.assertEqual(row[4].get('copy'), 'a' * 32 if obj is alias else None)
            self.assertEqual(groups._resolve(self.bm, first[0], first[4]), dict(POINT=(1, 4)))
            self.assertEqual(groups._resolve(self.bm, second[0], second[4]),
                             dict(EDGE=(2, 5), FACE=(0, 1), POINT=(0, 3)))
        self.assertTrue(duplicate.prepare(self.owner))


if __name__ == '__main__':
    unittest.main()
