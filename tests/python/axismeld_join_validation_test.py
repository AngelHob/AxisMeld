# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object Join offsets, logical slots and publication failures. No Blender process."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

parser = argparse.ArgumentParser(add_help=False)
parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
args, rest = parser.parse_known_args()
sys.path.insert(0, str(args.fixtures.resolve(strict=True)))
import axismeld_face_bookmark_members_test as fx
from axismeld import component_join as join

QUICK, FACE = join.groups.DIRECTORY, join.groups.FACE_DIRECTORY
TOKEN, ORIGIN, COPY1, COPY2 = (s * 32 for s in 'abcd')


def row(index, size, *, domain='FACE', copy=None, mixed=False):
    record = dict(domain=domain, origin=ORIGIN)
    if copy:
        record['copy'] = copy
    if mixed:
        record['group'] = 'MIXED'
    return [TOKEN, 'Panel', index, size, record]


class Ranges(unittest.TestCase):
    def test_all_domains(self):
        objects = [fx.Object(s) for s in 'ABC']
        for obj, counts in zip(objects, [(4, 4, 1), (0, 0, 0), (6, 5, 0)]):
            mesh = obj.data
            mesh.is_editmode = False
            mesh.vertices, mesh.edges, mesh.polygons = map(range, counts)
        values = [0, 0, 0, 4, 4, 1, 4, 4, 1, 10, 9, 1]
        expected = [(0, 0, 0), (4, 4, 1), (4, 4, 1), (10, 9, 1)]
        self.assertEqual(join._ranges(objects, values), expected)
        for i, v in ((0, 1), (1, False), (5, True), (6, 5), (7, -1), (9, 9), (10, 2**31), (11, 1.0)):
            bad = values.copy()
            bad[i] = v
            with self.subTest(i=i):
                self.assertRaises(ValueError, join._ranges, objects, bad)
        for bad in [values[:-1], values+[0], []]:
            self.assertRaises(ValueError, join._ranges, objects, bad)
        objects[1].data.is_editmode = True
        self.assertRaises(ValueError, join._ranges, objects, values)
        objects[1].data.is_editmode = False
        objects[2].is_editable = False
        self.assertRaises(ValueError, join._ranges, objects, values)


class Slots(unittest.TestCase):
    def test_original_or_copy_outside(self):
        copies = [row(0, 1, copy=k) for k in (COPY1, COPY2)]
        original = row(0, 1)
        self.assertEqual(join._slot(copies, [original]), [TOKEN, 'Panel', 0, 1, dict(origin=ORIGIN, copy=COPY1)])
        self.assertEqual(join._slot([copies[0], original], copies[1:]), [TOKEN, 'Panel', 0, 1, dict(origin=ORIGIN)])
        self.assertEqual(join._slot(copies, []), [TOKEN, 'Panel', 0, 1, dict(origin=ORIGIN)])
        self.assertEqual(join._slot([original], copies), [TOKEN, 'Panel', 0, 1, dict(origin=ORIGIN)])

    def test_noncontiguous_inputs(self):
        for mixed in (False, True):
            domains = ('POINT', 'FACE', 'EDGE', 'POINT') if mixed else ('EDGE',)*4
            items = [row(i, 4, domain=d, mixed=mixed) for i, d in enumerate(domains)]
            prior = deepcopy(items)
            target = join._slot([items[3], items[0], items[2]], [items[1]])
            self.assertEqual(target[:4], [TOKEN, 'Panel', 1, 2])
            self.assertEqual(target[4], dict(origin=ORIGIN, group='MIXED') if mixed else dict(origin=ORIGIN))
            prior[1][2:4] = [0, 2]
            self.assertEqual(items, prior)

    def test_conflicts_do_not_mutate_external_rows(self):
        for inputs, others in [
                ([row(0, 2)], []),
                ([row(0, 1)], [row(0, 1)]),
                ([row(0, 2, copy=COPY1)], [row(1, 2, copy=COPY1)]),
                ([row(0, 2)], [row(1, 3)]),
                ([row(0, 2)], [row(1, 2, domain='EDGE')]),
                ([row(0, 2)], [row(1, 2, mixed=True)]),
                ([row(0, 2)], [[TOKEN, 'Other', 1, 2, dict(domain='FACE', origin=ORIGIN)]]),
                ([row(0, 2)], [[TOKEN, 'Panel', 1, 2, dict(domain='FACE')]]),
                ([row(0, 2)], [[COPY1, 'Panel', 1, 2, dict(domain='FACE', origin=ORIGIN)]])]:
            original = deepcopy(others)
            with self.subTest(inputs=inputs, others=others):
                self.assertRaises(ValueError, join._slot, inputs, others)
                self.assertEqual(others, original)


class Attributes(fx.Attributes):
    def __iter__(self):
        return iter(self.values())


class Transport(unittest.TestCase):
    def test_dense_and_sparse(self):
        expected = list(range(11, 100004, 3))
        sparse = [0, 9, 99999]
        data = {TOKEN: {'POINT': expected, 'EDGE': [0, 5]}, ORIGIN: {'POINT': sparse}}
        join._pack(data, 100004)
        self.assertIsInstance(data[TOKEN]['POINT'], dict)
        self.assertEqual(data[ORIGIN]['POINT'], sparse)
        self.assertEqual(data[TOKEN]['EDGE'], [0, 5])
        saved = json.dumps(data)
        self.assertLess(len(saved), 20000)
        for size in (99999, 100005):
            self.assertRaises(ValueError, join._unpack, json.loads(saved), size)
        wrong = json.loads(saved)
        wrong[TOKEN]['POINT']['indexBitsV1']['count'] -= 1
        self.assertRaises(ValueError, join._unpack, wrong, 100004)
        join._unpack(data, 100004)
        self.assertEqual(list(data[TOKEN]['POINT']), expected)
        self.assertEqual(data[ORIGIN]['POINT'], sparse)

    def test_small_and_thresholds(self):
        for size, count in ((99999, 16385), (100000, 16384), (1000001, 16385)):
            data = {TOKEN: {'POINT': list(range(count))}}
            join._pack(data, size)
            self.assertIsInstance(data[TOKEN]['POINT'], list)
            join._unpack(data, size)
            self.assertEqual(data[TOKEN]['POINT'], list(range(count)))


class Directory(unittest.TestCase):
    def setUp(self):
        f = self.fx = fx.Exchange()
        self.addCleanup(f.doCleanups)
        f.setUp()
        self.a, self.b = f.mapping.values()
        for obj in f.mapping.values():
            obj.data.is_editmode = False
            obj.data.attributes = Attributes()
            obj.vertex_groups = ()
            obj.use_fake_user = False
            obj.users_scene = [f.scene]
        self.enterContext(patch.object(sys.modules['bmesh'], 'new', lambda **kwargs: fx.BMesh()))
        bindings, problems = f.install(fx.face('f', 'Panel', 'b'), quick=[fx.face('q', 'Panel', 'a')])
        self.assertEqual((len(bindings), problems), (2, []))

    def prepare(self):
        return join._prepare(self.fx.data, self.fx.scene, (self.a, self.b), [0, 0, 0, 3, 3, 1, 6, 6, 2])

    def test_name_and_role(self):
        self.prepare()  # Same display name across roles is intentional.
        stored = getattr(self.b, FACE)
        setattr(self.b, FACE, '')
        setattr(self.b, QUICK, stored.replace('AMFB1:', 'AMCS1:', 1))
        self.assertRaisesRegex(ValueError, 'LABEL', self.prepare)

    def test_invalid_slots_at_decode(self):
        for slot, size in ((-1, 1), (1, 1), (False, 1), (0, True), (0, 0), (0, 1.0)):
            rows = join.groups._read(self.a)
            rows[0][2:4] = [slot, size]
            with self.subTest(slot=slot, size=size):
                self.assertRaises(ValueError, join.groups._decode, join.groups._encode(rows))

    def test_cross_role_origin(self):
        quick = join.groups._read(self.a)
        bookmark = join.groups._read(self.b, directory=FACE)
        quick[0][4]['origin'] = bookmark[0][0]
        setattr(self.a, QUICK, join.groups._encode(quick))
        self.assertEqual(join.groups._read(self.a), quick)
        self.assertRaises(ValueError, join.groups._validate_pair, quick, bookmark)
        self.assertRaises(ValueError, self.prepare)


class Publication(unittest.TestCase):
    def setUp(self):
        self.a, self.c = fx.Object('Active'), fx.Object('External')
        self.scene = fx.Item('Scene')
        self.data = NS(objects=[self.a, self.c])
        self.mesh = self.a.data
        self.mesh.is_editmode = False
        self.old, self.new = ('.axm_' + value + '_f' for value in (TOKEN, COPY1))
        self.mesh.attributes.new(self.old, 'INT', 'FACE').data_type = 'INT'
        self.mesh.attributes.active = self.mesh.attributes['user']
        setattr(self.a, QUICK, 'old')
        setattr(self.c, QUICK, 'external')
        self.pins = {(self.scene.session_uid, TOKEN): {0: self.a.session_uid}}
        self.enterContext(patch.dict(join.quick_sets._known, clear=True))
        self.enterContext(patch.object(join.join_objects, 'finish', return_value=([], self.pins)))
        self.rebuild = self.enterContext(patch.object(join.partition, '_rebuild', side_effect=self.stage))
        # Values consumed by _finish, not a serialized snapshot or _prepare return envelope.
        self.snap = dict(active=self.a.session_uid, mesh=self.mesh.session_uid, stamp=join._stamp(self.a),
                         sizes=(3, 3, 1), removed=[-1], objects={}, members={TOKEN: {'FACE': [0]}},
                         rows={QUICK: [row(0, 1)], FACE: []}, layer='user',
                         updates=[[self.c.session_uid, QUICK, join._digest('external'), 'compacted']])

    def stage(self, mesh, rows, primary, members, installed):
        mesh.attributes.new(self.new, 'INT', 'FACE').data_type = 'INT'
        installed.add(self.new)
        return [(self.a, QUICK, 'new')]

    def finish(self):
        join._finish(self.data, self.scene, self.a, self.snap)

    def assert_state(self, active, external, layers, pins):
        self.assertEqual(getattr(self.a, QUICK), active)
        self.assertEqual(getattr(self.c, QUICK), external)
        self.assertEqual(set(self.mesh.attributes), {'user', *layers})
        self.assertEqual(self.mesh.attributes.active.name, 'user')
        self.assertEqual(join.quick_sets._known, pins)

    def test_success(self):
        self.finish()
        self.assert_state('new', 'compacted', [self.old, self.new], self.pins)

    def test_changed_external_or_live_source(self):
        self.snap['removed'] = [self.c.session_uid]
        self.assertRaises(ValueError, self.finish)
        self.snap['removed'] = []
        setattr(self.c, QUICK, 'other')
        self.assertRaises(ValueError, self.finish)
        self.rebuild.assert_not_called()
        self.assert_state('old', 'other', [self.old], {})

    def reject_after_write(self, rollback):
        def write(owner, key, value):
            if owner == self.a and value == 'old' and not rollback:
                raise RuntimeError('rollback rejected')
            setattr(owner, key, value)
            if owner == self.a and value == 'new':
                raise RuntimeError('written then failed')
        with patch.object(join.sets, '_write', side_effect=write):
            with self.assertRaisesRegex(RuntimeError, 'written then failed') as caught:
                self.finish()
        self.assertEqual(bool(getattr(caught.exception, 'rollback_incomplete', False)), not rollback)

    def test_restored(self):
        self.reject_after_write(True)
        self.assert_state('old', 'external', [self.old], {})

    def test_not_restored(self):
        self.reject_after_write(False)
        self.assert_state('new', 'external', [self.old, self.new], {})

    def test_late_exception(self):
        original = join.sets.replace

        def late(changes):
            original(changes)
            raise RuntimeError('after replace')

        with patch.object(join.sets, 'replace', side_effect=late):
            self.assertRaisesRegex(RuntimeError, 'after replace', self.finish)
        self.assert_state('new', 'compacted', [self.old, self.new], {})


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0], *rest])
