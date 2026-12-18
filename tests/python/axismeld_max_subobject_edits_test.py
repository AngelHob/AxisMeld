# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline tests for the private Max PATCH worker. Uses the sibling read fixture."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch
import unittest

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / 'scripts/modules/axismeld/exchange')]
import axismeld_max_subobject_sets_test as fixture
import max_subobject_edits as edits


def digest(value):
    return hashlib.sha256(json.dumps(value, separators=(',', ':')).encode()).hexdigest()


def payload(*rows):
    return dict(maxComponentEditsVersion=1, maxComponentEdits=list(rows))


class Edit(unittest.TestCase):
    def setUp(self):
        env = fixture.Read()
        self.addCleanup(env.doCleanups)
        env.setUp()
        self.rt = r = env.rt
        self.job = env.job
        self.job.write_text('{"mode":"PATCH"}')
        self.writes = []
        self.scene = ['ProbeSet', r.objects[1]]
        r.getNumNamedSelSets = lambda: 1
        r.getNamedSelSetName = lambda i: self.scene[0]
        r.getNamedSelSetItemCount = lambda i: 1
        r.getNamedSelSetItem = lambda i, j: self.scene[1]
        execute = r.execute
        r.execute = lambda code: self.write if code == edits._WRITE else execute(code)
        topology = digest([7, [[v - 1 for v in f] for f in r.faces],
                           sorted(sorted(v - 1 for v in edge) for edge in r.edges)])
        self.row = dict(handle='2', domain='FACE', name='ProbeSet', items=[1, 2],
                        sourceHash=digest([0, 2]), topologyHash=topology)
        self.edge = dict(self.row, domain='EDGE', items=[[2, 6], [3, 4]], sourceHash=digest([[0, 1], [0, 3]]))
        self.point = dict(self.row, domain='POINT', items=[1, 5], sourceHash=digest([0, 4]))
        self.after = lambda: None

    def write(self, handle, label):
        r = self.rt
        self.assertEqual((label, r.active, r.selection[0].handle), ('ProbeSet', handle, handle))
        k = handle, r.subObjectLevel
        self.writes.append(k)
        r.saved[k] = list(r.bits[k])
        self.after()
        return True

    def snapshot(self, *rows):
        return edits.snapshot(self.rt, payload(*rows), patch=True)

    def test_empty_and_unchanged_do_not_require_a_scene(self):
        for request in ({}, payload(), payload(dict(self.row, items=[0, 2]))):
            self.assertIsNone(edits.snapshot(None, request, patch=True))
        self.assertIsNone(edits.apply(None, None))
        self.assertIsNone(edits.verify(None, None))

    def test_reject_shape_identity_duplicates_and_empty(self):
        r = self.rt
        for change in (dict(handle='02'), dict(domain='OBJECT'), dict(items=[]), dict(items=[True]),
                       dict(items=[0, 0]), dict(items=[2, 1]), dict(domain='EDGE', items=[[3, 1]]),
                       dict(domain='EDGE', items=[[1, 2], [0, 1]]), dict(unexpected=1), dict(name=' '),
                       dict(sourceHash='bad'), dict(topologyHash='-')):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.snapshot(dict(self.row, **change))
        for data in (payload(self.row, self.row), {'maxComponentEdits': []},
                     dict(maxComponentEditsVersion=1), dict(payload(self.row), maxComponentEditsVersion=True)):
            with self.assertRaises(ValueError):
                edits.snapshot(r, data, patch=True)
        self.assertFalse(self.writes)

    def test_process_modes_cannot_cross(self):
        with self.assertRaises(ValueError):
            edits.snapshot(self.rt, payload(self.row), patch=False)
        with patch.dict(os.environ, AXISMELD_MAX_STANDALONE='0'), self.assertRaises(ValueError):
            self.snapshot(self.row)
        plan = self.snapshot(self.row)
        with self.assertRaises(ValueError):
            fixture.sets._private(self.rt)
        self.job.write_text('{"mode":"READ"}')
        with self.assertRaises(ValueError):
            self.snapshot(self.row)
        with self.assertRaises(ValueError):
            edits.apply(self.rt, plan)
        self.assertFalse(self.writes)

    def test_native_topology_and_original_evidence(self):
        for change in (dict(sourceHash='7' * 64), dict(topologyHash='8' * 64), dict(handle='4'),
                       dict(name='Missing'), dict(items=[3]), dict(domain='POINT', items=[7], sourceHash=digest([0, 4])),
                       dict(domain='EDGE', items=[[1, 5]], sourceHash=self.edge['sourceHash'])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.snapshot(dict(self.row, **change))
        self.rt.faces = (self.rt.faces[0][::-1], *self.rt.faces[1:])
        with self.assertRaises(ValueError):
            self.snapshot(self.row)
        self.assertFalse(self.writes)

    def test_target_must_be_local_visible_single_user(self):
        r = self.rt
        for change in (patch.object(r.objects[0], 'isFrozen', True), patch.object(r.objects[0], 'modifiers', [1]),
                       patch.object(r, 'isSceneXrefNode', lambda n: True), patch.object(r.objects[1], 'baseObject', 2),
                       patch.dict(r.hidden, {(2, 1): [5]})):
            with change, self.assertRaises(ValueError):
                self.snapshot(self.row)
        self.assertFalse(self.writes)

    def test_unrelated_hidden_owner_is_not_read_or_written(self):
        r = self.rt
        r.hidden[3, 4] = [2]
        untouched = deepcopy(r.hidden)
        with patch.object(r, 'copy', side_effect=AssertionError('hidden owner')):
            receipt = edits.apply(r, self.snapshot(self.row))
            edits.verify(r, receipt)
        self.assertEqual(untouched, r.hidden)
        self.assertEqual(self.writes, [(2, 4)])
        self.assertNotIn(3, r.activated)

    def test_all_domains_and_reopen(self):
        r = self.rt
        before = deepcopy(r.bits)
        plan = self.snapshot(self.point, self.edge, self.row)
        self.scene[0] = 'UpdatedByObjectAdapter'
        receipt = edits.apply(r, plan)
        self.assertCountEqual(self.writes, [(2, 1), (2, 2), (2, 4)])
        self.assertEqual([r.saved[2, i] for i in (1, 2, 4)], [[2, 6], [3, 8], [2, 3]])
        edits.verify(r, receipt)
        self.assertEqual((before, [2], 'modify', 2, 2),
                         (r.bits, [n.handle for n in r.selection], r.mode, r.active, r.subObjectLevel))
        r.saved[3, 2] = [3]
        with self.assertRaises(ValueError):
            edits.verify(r, receipt)

    def test_stale_or_collateral_edits_discard_entire_job(self):
        r = self.rt
        before = deepcopy(r.bits)
        plan = self.snapshot(self.row)
        with patch.dict(r.saved, {(2, 4): [1]}), self.assertRaises(ValueError):
            edits.apply(r, plan)
        self.assertFalse(self.writes)
        self.after = lambda: r.saved.update({(3, 1): [2]})
        with self.assertRaises(ValueError):
            edits.apply(r, plan)
        self.assertEqual(r.bits, before)

    def test_conflicting_names_in_one_domain_are_ambiguous(self):
        r = self.rt
        access = r.access

        def conflict(h, op, label):
            if not op and h == 2 and r.subObjectLevel == 4:
                return ['ProbeSet', 'probeset']
            return access(h, op, label)

        with patch.object(r, 'access', conflict), self.assertRaises(ValueError):
            self.snapshot(self.row)
        self.assertFalse(self.writes)

    def test_same_domain_sibling_and_object_group_preserved(self):
        r = self.rt
        access = r.access
        witness = [1]

        def siblings(h, op, label):
            if h == 2 and r.subObjectLevel == 4:
                if not op:
                    return ['ProbeSet', 'Witness']
                if label == 'Witness':
                    r.bits[2, 4] = witness[:]
                    return
            return access(h, op, label)

        with patch.object(r, 'access', siblings):
            plan = self.snapshot(self.row)
            receipt = edits.apply(r, plan)
            edits.verify(r, receipt)
            self.scene[0] = 'Unexpected'
            with self.assertRaises(ValueError):
                edits.verify(r, receipt)
            self.scene[0] = 'ProbeSet'
            witness[:] = [2]
            with self.assertRaises(ValueError):
                edits.verify(r, receipt)

    def test_reopen_rechecks_private_scope_and_topology(self):
        r = self.rt
        receipt = edits.apply(r, self.snapshot(self.edge))
        with patch.dict(os.environ, AXISMELD_MAX_STANDALONE='0'), self.assertRaises(ValueError):
            edits.verify(r, receipt)
        r.faces = (r.faces[1], r.faces[0], r.faces[2])
        with self.assertRaises(ValueError):
            edits.verify(r, receipt)

    def test_error_after_write_still_restores_context(self):
        r = self.rt
        before = deepcopy(r.bits)
        plan = self.snapshot(self.row)
        self.after = lambda: (_ for _ in ()).throw(RuntimeError('write failed'))
        with self.assertRaises((ValueError, RuntimeError)):
            edits.apply(r, plan)
        self.assertEqual(self.writes, [(2, 4)])
        self.assertEqual((r.bits, r.selection, r.active, r.subObjectLevel), (before, [r.objects[0]], 2, 2))


if __name__ == '__main__':
    unittest.main()
