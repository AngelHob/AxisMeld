# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline simulation of the dual Editable Poly probe, including failure and cleanup paths."""

from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import os
import sys
import tempfile
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/exchange'))
import max_subobject_sets as sets


def owner(h):
    return NS(handle=h, name='Twin', baseObject=h, modifiers=[], isHidden=False, isFrozen=False)


class Runtime:
    XRefObject = object()
    edges = ((1, 2), (2, 5), (4, 5), (1, 4), (2, 3), (3, 6), (5, 6), (3, 7), (6, 7))
    faces = ((1, 2, 5, 4), (2, 3, 6, 5), (3, 7, 6))
    maxVersion = staticmethod(lambda: (28000,))
    name = staticmethod(str)
    Array = staticmethod(lambda *args: list(args))
    superClassOf = staticmethod(lambda n: 'GeometryClass')
    classOf = staticmethod(lambda b: 'Editable_Poly')
    getHandleByAnim = staticmethod(int)
    isSceneXrefNode = staticmethod(lambda n: False)
    isKindOf = staticmethod(lambda n, kind: False)

    def __init__(self, folder):
        self.getMAXIniFile = lambda: str(folder / '3dsmax.ini')
        self.objects = [owner(2), owner(3)]
        self.maxOps = NS(getNodeByHandle=lambda h: next((n for n in self.objects if n.handle == h), None))
        self.deleted = []
        self.activated = []
        self.instanceMgr = NS(getInstances=lambda n, ref: (1, [n]))
        self.objXRefMgr = NS(recordCount=0)
        self.isValidNode = lambda n: n in self.objects
        self.mode, self.subObjectLevel = 'modify', 2
        self.selection, self.active = self.objects[:1], 2
        self.modPanel = NS(getCurrentObject=lambda: self.active, getPinStack=lambda: False,
                           setCurrentObject=lambda b: setattr(self, 'active', b))
        self.polyOp = NS(getVert=lambda b, i: NS(x=i, y=0, z=0),
                         getNumVerts=lambda b: 7, getNumEdges=lambda b: 9, getNumFaces=lambda b: 3,
                         getFaceVerts=lambda b, i: self.faces[i - 1], getEdgeVerts=lambda b, i: self.edges[i - 1])
        self.saved = {(2, 1): [1, 5], (2, 2): [1, 4], (2, 4): [1, 3],
                      (3, 1): [2, 7], (3, 2): [2, 5], (3, 4): [2]}
        self.bits = {(h, d): [4 if d == 1 else 3 if d == 2 else 4 - h] for h, d in self.saved}
        self.calls = []
        self.hidden = {(h, d): [] for h in (2, 3) for d in (1, 4)}
        for d, name in ((1, 'Verts'), (4, 'Faces')):
            setattr(self.polyOp, 'getHidden' + name, lambda b, d=d: self.hidden[b, d])
            setattr(self.polyOp, 'setHidden' + name, lambda b, values, d=d: self.hidden.__setitem__((b, d), list(values)))
            setattr(self.polyOp, 'unHideAll' + name, lambda b, d=d: self.hidden.__setitem__((b, d), []))
        for level, stem, _ in sets._LEVELS:
            setattr(self.polyOp, 'get' + stem + 'Selection', lambda b, d=level: self.bits[b, d])
            setattr(self.polyOp, 'set' + stem + 'Selection', lambda b, v, d=level: self.put(b, d, v))

    def copy(self, n):
        c = owner(4)
        self.objects.append(c)
        for d in (1, 2, 4):
            self.bits[4, d] = list(self.bits[n.handle, d])
            self.saved[4, d] = self.saved[n.handle, d]
            if d != 2:
                self.hidden[4, d] = list(self.hidden[n.handle, d])
        return c

    def delete(self, n):
        self.deleted.append(n.handle)
        self.objects.remove(n)
        for data in (self.bits, self.hidden, self.saved):
            for k in list(data):
                if k[0] == n.handle:
                    del data[k]
        self.clearSelection()

    def put(self, h, d, v):
        self.bits[h, d] = v

    def getCommandPanelTaskMode(self):
        return self.mode

    def setCommandPanelTaskMode(self, mode):
        self.mode = mode

    def select(self, n):
        self.selection = n if isinstance(n, list) else [n]
        self.active = self.selection[0].baseObject

    def clearSelection(self):
        self.selection = []

    def execute(self, expr):
        if expr == sets._ACCESS:
            return self.access
        if 'amSetLevel' in expr:
            return self.level
        if expr == 'max modify mode':
            self.mode = 'modify'
            return
        if 'amSetIDs' in expr or 'amSetBits' in expr:
            return list
        raise AssertionError(expr)

    def level(self, number):
        self.subObjectLevel = number
        return number

    def access(self, handle, op, label):
        key = handle, self.subObjectLevel
        self.calls.append(key)
        if not op:
            return ['ProbeSet']
        self.activated.append(handle)
        if self.bits[key] or label != 'ProbeSet':
            raise AssertionError('Decoy not cleared or label changed')
        if self.saved[key] is not None:
            hidden = self.hidden.get(key, [])
            self.bits[key] = [v for v in self.saved[key] if v not in hidden]


class Read(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        self.job = folder / 'job.json'
        self.job.write_text('{"mode":"READ"}', encoding='utf-8')
        self.enterContext(patch.dict(os.environ, AXISMELD_EXCHANGE_JOB=str(self.job),
                                     AXISMELD_MAX_STANDALONE='1'))
        self.enterContext(patch.dict(sys.modules, pymxs=NS(byref=lambda x: x)))
        self.rt = Runtime(folder)
        self.warnings = set()

    def read(self, nodes=None):
        r = self.rt
        before = (dict(r.bits), list(r.selection), r.mode, r.subObjectLevel)
        rows = sets.read(r, r.objects if nodes is None else nodes, self.warnings)
        self.assertEqual(before, (r.bits, r.selection, r.mode, r.subObjectLevel))
        return rows

    def test_probe_members_and_restore(self):
        records = self.read()
        self.assertFalse(self.warnings)
        self.assertEqual([(g['handle'], g['domain'], g['items']) for g in records], [
            ('2', 'POINT', [0, 4]), ('2', 'EDGE', [[0, 1], [0, 3]]), ('2', 'FACE', [0, 2]),
            ('3', 'POINT', [1, 6]), ('3', 'EDGE', [[1, 2], [1, 4]]), ('3', 'FACE', [1])])
        self.assertEqual({g['name'] for g in records}, {'ProbeSet'})
        self.assertEqual(self.rt.active, 2)

    def test_write_capability_requires_original_unhidden_groups(self):
        writable = []
        self.rt.hidden[2, 4] = [1]
        self.rt.hidden[2, 1] = [1, 4]
        observed = sets.read(self.rt, self.rt.objects, self.warnings, writable=writable)
        self.assertEqual(len(observed), 6)
        self.assertEqual(writable, ['3'])
        self.assertFalse(self.warnings)

    def test_hidden_parts_are_read_completely_and_restored(self):
        r = self.rt
        r.hidden[2, 1] = [1, 4]
        r.hidden[2, 4] = [1]
        r.hidden[3, 1] = [7]
        r.hidden[3, 4] = [2]
        before = dict(r.hidden)
        records = self.read()
        self.assertEqual(r.hidden, before)
        self.assertFalse(self.warnings)
        self.assertEqual(len(records), 6)
        self.assertEqual(records[0]['items'], [0, 4])
        self.assertEqual(records[2]['items'], [0, 2])
        self.assertEqual(records[-1]['items'], [1])

    def test_hidden_guard_requires_a_verified_clear(self):
        r = self.rt
        r.hidden[2, 1] = [5]
        with patch.object(r.polyOp, 'unHideAllVerts', lambda b: None):
            self.assertEqual(self.read(r.objects[:1]), [])
        self.assertEqual(r.hidden[2, 1], [5])
        self.assertTrue(any('VISIBILITY' in w for w in self.warnings))
        self.assertFalse(r.activated)
        with patch.object(r.polyOp, 'getHiddenFaces', None):
            self.assertEqual(self.read(), [])

    def test_hidden_face_with_unrestorable_preselected_edge(self):
        r = self.rt
        r.hidden[2, 4], r.hidden[2, 1] = [1], [1, 4]
        r.bits[2, 1], r.bits[2, 4] = [], []
        r.subObjectLevel = 4
        old = r.put
        writes = []

        def put(h, d, v):
            if h == 2:
                writes.append((h, d))
                if d == 2 and r.hidden[2, 4]:
                    v = []
            old(h, d, v)

        r.put = put
        with patch.object(r.polyOp, 'setHiddenVerts', wraps=r.polyOp.setHiddenVerts) as reset:
            rows = self.read()
        reset.assert_not_called()
        self.assertEqual(writes, [])
        self.assertEqual(r.deleted, [4])
        self.assertEqual(r.activated, [4, 4, 4, 3, 3, 3])
        self.assertEqual([row['handle'] for row in rows], ['2'] * 3 + ['3'] * 3)
        self.assertEqual(r.bits[2, 2], [3])
        self.assertFalse(self.warnings)

    def test_hidden_copy_must_preserve_topology_and_labels(self):
        r = self.rt
        r.hidden[2, 1] = [5]
        for damage in (patch.object(r.polyOp, 'getFaceVerts',
                                    lambda b, i: r.faces[i - 1][::-1] if b == 4 else r.faces[i - 1]),
                       patch.object(r.polyOp, 'getEdgeVerts',
                                    lambda b, i: r.edges[i % 9] if b == 4 else r.edges[i - 1]),
                       patch.object(r.polyOp, 'getVert', lambda b, i: NS(x=i, y=b, z=0)),
                       patch.object(r, 'access', lambda h, op, label: [] if h == 4 else ['ProbeSet'])):
            self.warnings.clear()
            r.deleted.clear()
            with damage:
                self.assertFalse(self.read(r.objects[:1]))
            self.assertTrue(self.warnings)
            self.assertEqual(r.deleted, [4])

    def test_existing_node_or_indirect_alias_is_never_deleted(self):
        r = self.rt
        r.hidden[2, 1] = [5]
        copy = r.copy

        def alias(n):
            c = copy(n)
            c.baseObject = n.baseObject
            return c

        for bad in (lambda n: n, lambda n: r.objects[1], alias):
            with patch.object(r, 'copy', bad):
                self.warnings.clear()
                self.assertEqual(sets.read(r, r.objects[:1], self.warnings), [])
                self.assertTrue(self.warnings)
                self.assertFalse(r.deleted)
                self.assertFalse(r.activated)

    def test_hidden_identity_changed_before_cleanup(self):
        r = self.rt
        r.hidden[2, 1] = [5]
        access = r.access

        def replace(h, op, label):
            result = access(h, op, label)
            if h == 4 and op and r.subObjectLevel == 4:
                r.objects[-1] = owner(4)
                r.objects[-1].baseObject = 2
            return result

        with patch.object(r, 'access', replace):
            self.assertFalse(sets.read(r, r.objects[:1], self.warnings))
        self.assertFalse(r.deleted)
        self.assertTrue(self.warnings)

    def test_source_change_does_not_trigger_repairs(self):
        r = self.rt
        r.hidden[2, 1] = [5]
        copy = r.copy

        def noisy(n):
            result = copy(n)
            r.bits[2, 2] = []
            return result

        with patch.object(r, 'copy', noisy):
            self.assertFalse(sets.read(r, r.objects, self.warnings))
        self.assertEqual(r.bits[2, 2], [])
        self.assertEqual(r.deleted, [4])
        self.assertTrue(any('RESTORE_FAILED' in w for w in self.warnings))

    def test_empty_directory_needs_no_copy(self):
        r = self.rt
        r.hidden[2, 1] = [5]
        with patch.object(r, 'access', return_value=[]), patch.object(r, 'copy') as copy:
            self.assertFalse(self.read(r.objects[:1]))
            copy.assert_not_called()
        self.assertFalse(self.warnings)

    def test_hidden_cleanup_failure_discards_prior_owners(self):
        r = self.rt
        r.hidden[3, 1] = [7]
        with patch.object(r, 'delete', side_effect=RuntimeError):
            self.assertEqual(sets.read(r, r.objects, self.warnings), [])
        self.assertTrue(any('RESTORE_FAILED' in w for w in self.warnings))

    def test_scope_and_shared_base_outside_scope(self):
        r = self.rt
        r.selection, r.mode, r.subObjectLevel = [], 'create', 0
        self.assertEqual(len(self.read(r.objects[:1])), 3)
        self.assertEqual({h for h, _ in r.calls}, {2})
        r.calls.clear()
        r.objects[1].baseObject = 2
        self.assertEqual(self.read(r.objects[:1]), [])
        self.assertTrue(self.warnings)
        self.assertFalse(r.calls)

    def test_skips_before_any_selection(self):
        r = self.rt
        r.subObjectLevel = 0
        for changed in (patch.object(r.objects[0], 'modifiers', [1]),
                        patch.object(r, 'isSceneXrefNode', lambda n: True),
                        patch.object(r.instanceMgr, 'getInstances', lambda n, ref: (2, [])),
                        patch.object(r.modPanel, 'getPinStack', lambda: True),
                        patch.object(r, 'getCommandPanelTaskMode', None),
                        patch.dict(os.environ, AXISMELD_MAX_STANDALONE='0')):
            with changed:
                self.warnings.clear()
                self.assertEqual(self.read(r.objects[:1]), [])
                self.assertTrue(self.warnings)
        self.job.write_text('{"mode":"PATCH"}', encoding='utf-8')
        self.assertEqual(self.read(), [])
        self.assertFalse(r.calls)

    def test_failed_or_invalid_recall_cannot_return_previous_selection(self):
        self.rt.saved.update({(2, 1): None, (2, 2): [1, 10], (2, 4): [0]})
        self.assertEqual(self.read(self.rt.objects[:1]), [])
        self.assertEqual(len(self.warnings), 3)

    def test_abort_discards_earlier_rows_on_restore_failure(self):
        r = self.rt
        original = r.put
        r.put = lambda h, d, v: None if h == 3 and v else original(h, d, v)
        self.assertEqual(sets.read(r, r.objects, self.warnings), [])
        self.assertTrue(any('RESTORE_FAILED' in w for w in self.warnings))
        self.assertEqual((r.selection, r.active, r.subObjectLevel), (r.objects[:1], 2, 2))


if __name__ == '__main__':
    unittest.main()
