# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check compact duplicate snapshots without Blender. Pass --no-numpy to force Python."""

from array import array
import base64
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch


if __name__ == '__main__' and '--no-numpy' in sys.argv:
    sys.argv.remove('--no-numpy')
    sys.modules['numpy'] = None

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import component_duplicate as duplicate, component_evidence as evidence
from axismeld import component_snapshot as snapshot, component_sparse as sparse


TOTAL = 100_003
A, B = '1' * 32, '2' * 32


def bits(indices, total):
    """Independent oracle in iteration order, never logical point identity order."""
    data = bytearray((total + 7) // 8)
    for i in indices:
        data[i // 8] |= 1 << (i % 8)
    return bytes(data)


def wire(indices, total):
    data = base64.b64encode(bits(indices, total)).decode('ascii')
    return dict(total=total, indexBitsV1=dict(codec='bits', count=len(indices), data=data))


class Codec(unittest.TestCase):
    def check_points(self, value, total, expected):
        self.assertIsInstance(value, snapshot.Points)
        self.assertEqual((value.total, len(value)), (total, len(expected)))
        self.assertIs(type(value.data), bytes)
        self.assertEqual(value.data, bits(expected, total))
        for _ in range(2):
            self.assertTrue(all(type(i) is int and i == j for i, j in zip(value, expected, strict=True)))

    def test_reordered_copies_and_loose_points(self):
        indices = list(range(0, TOTAL, 3))
        packet = snapshot.pack(indices, TOTAL)
        self.assertEqual(packet, wire(indices, TOTAL))
        for extra, flat in (
                (0, []),
                (2, [0, 0, TOTAL + 1, 1, 1, TOTAL]),
                (2, [0, 4, TOTAL, 4, TOTAL + 1, 0, 3, 7, -1, 7, 3, -1]),
                (0, [0, 4, -1, 4, 0, -1]),
        ):
            with self.subTest(flat=flat):
                mapping = duplicate._mapping(TOTAL, TOTAL + extra, flat)
                actual = snapshot.remap(packet, TOTAL, TOTAL + extra, mapping)
                expected = duplicate._remap(indices, TOTAL, mapping)
                self.check_points(actual, TOTAL + extra, expected)
                self.assertEqual(packet, wire(indices, TOTAL))
                if extra and flat[1] == 4:
                    self.assertEqual(list(actual)[:3], [4, 6, 7])
                    self.assertEqual(list(actual)[-1], TOTAL)

    def test_million_full_and_nonmember_suffix(self):
        for n, extra in ((999_994, 6), (1_000_000, 1)):
            with self.subTest(n=n):
                original = range(n)
                flat = [x for i in range(extra) for x in (i, i, n + extra - i - 1)]
                mapping = duplicate._mapping(n, n + extra, flat)
                packet = snapshot.pack(original, n)
                self.check_points(snapshot.remap(packet, n, n + extra, mapping), n + extra, range(n + extra))
                untouched = range(extra, n, 17)
                packet = snapshot.pack(untouched, n)
                self.check_points(snapshot.remap(packet, n, n + extra, mapping), n + extra, untouched)

    def test_full_copy_uses_dense_mapping(self):
        n = 100_000
        flat = [x for i in range(n) for x in (i, i, i + n)]
        mapping = duplicate._mapping(n, 2 * n, flat)
        self.assertIsInstance(mapping, tuple)
        actual = snapshot.remap(snapshot.pack(range(1, n, 2), n), n, 2 * n, mapping)
        self.check_points(actual, 2 * n, range(1, 2 * n, 2))

    def test_bad_indices(self):
        for bad in (True, 3.0, -1, TOTAL, 5):
            with self.subTest(bad=bad):
                self.assertRaises(ValueError, snapshot.pack, [*range(5, 16_390), bad], TOTAL)

    def test_selected_first_base_and_inverse_padding(self):
        # The first V1 set selected the odd vertices. Subsequent V2 sets share its IDs.
        ids = array('I', (i // 2 + (0 if i % 2 else TOTAL // 2) for i in range(TOTAL)))
        for expected in (range(0, TOTAL, 3), range(1, TOTAL)):
            mask = evidence._mask(ids, expected)
            part = evidence._encode(ids, mask)
            checked = evidence._point_members(ids, TOTAL, part)
            packet = snapshot.pack(checked[::-1], TOTAL)
            self.assertEqual(packet, wire(expected, TOTAL))
            value = snapshot.remap(packet, TOTAL, TOTAL, None)
            self.assertEqual(evidence._encode(ids, evidence._mask(ids, value)), part)
            self.assertTrue(value.matches(TOTAL, checked[::-1]))
            self.assertFalse(value.matches(TOTAL + 1, checked))
        self.assertEqual(part['codec'], 'ids')
        self.assertEqual(value.data[-1], 7)

    def test_corrupt_envelopes(self):
        packet = wire(range(16_385), TOTAL)
        part = packet['indexBitsV1']
        tail = bytearray(base64.b64decode(part['data']))
        tail[-1] |= 128
        for label, changes in (
                ('unknown', dict(extra=1)), ('count', dict(count=16_386)), ('bool', dict(count=True)),
                ('padding', dict(count=16_386, data=base64.b64encode(tail).decode('ascii'))),
                ('truncated', dict(data=part['data'][:-4])), ('alphabet', dict(data='!' + part['data'][1:])),
                ('codec', dict(codec='ids')), ('size', dict(data=part['data'] + 'AAAA')),
        ):
            with self.subTest(label=label):
                bad = dict(packet, indexBitsV1=dict(part, **changes))
                self.assertRaises(ValueError, snapshot.remap, bad, TOTAL, TOTAL, None)
        for bad in (dict(packet, total=TOTAL + 1), dict(packet, extra=0),
                    dict(packet, total=float(TOTAL)), wire(range(16_384), TOTAL)):
            self.assertRaises(ValueError, snapshot.remap, bad, TOTAL, TOTAL, None)


class Bridge(unittest.TestCase):
    """Only substitute the host and its member lookup. Keep the actual transaction protocol."""

    def setUp(self):
        self.obj = NS(data=NS(users=1))
        self.bm = NS(verts=range(TOTAL), edges=range(9), faces=range(4))
        self.source = {A: dict(POINT=list(range(0, 50_000, 2)), EDGE=[1, 8], FACE=[2]),
                       B: dict(POINT=list(range(1, 50_000, 2)))}
        self.primary = {A: None, B: None}
        self.stamp = [3, 5, {'3': 'fixture'}]
        self.maps = ([0, 0, TOTAL + 1, 1, 1, TOTAL], [1, 1, 9], [2, 2, 4])
        # Restore only bmesh. Restoring all of sys.modules would unload lazy NumPy imports.
        if 'bmesh' in sys.modules:
            self.addCleanup(sys.modules.__setitem__, 'bmesh', sys.modules['bmesh'])
        else:
            self.addCleanup(sys.modules.pop, 'bmesh')
        sys.modules['bmesh'] = NS(from_edit_mesh=lambda mesh: self.bm)
        self.enterContext(patch.object(duplicate, '_participants', return_value=({}, self.primary, self.stamp)))
        self.lookup = self.enterContext(patch.object(duplicate.groups, '_resolve'))
        self.lookup.side_effect = lambda bm, token, *args, **kwargs: self.source[token]
        self.primary[A] = [A, A, 0, 1, dict(version=2, domain='MIXED', parts=dict.fromkeys(self.source[A]))]
        self.primary[B] = [B, B, 0, 1, dict(version=1, domain='POINT')]

    def prepare(self):
        raw = duplicate.prepare(self.obj)
        self.assertTrue(raw)
        return raw

    def advance(self):
        self.bm.verts, self.bm.edges, self.bm.faces = range(TOTAL + 2), range(10), range(5)

    def test_cutoffs_and_old_json(self):
        self.source[A]['POINT'] = list(range(16_384))
        self.source[B]['POINT'] = [1, 3]
        self.assertEqual(self.prepare(), json.dumps([self.stamp, duplicate._sizes(self.bm), self.source],
                                                    separators=(',', ':')))
        self.source[B]['POINT'] = list(range(16_385))
        for n in (99_999, 100_000, 1_000_000, 1_000_001):
            with self.subTest(n=n):
                self.bm.verts = range(n)
                raw = self.prepare()
                expected = deepcopy(self.source)
                if 100_000 <= n <= 1_000_000:
                    expected[B]['POINT'] = wire(self.source[B]['POINT'], n)
                self.assertEqual(raw, json.dumps([self.stamp, duplicate._sizes(self.bm), expected],
                                                 separators=(',', ':')))

    def test_mixed_legacy_and_false_readback(self):
        raw = self.prepare()
        old = json.dumps([self.stamp, duplicate._sizes(self.bm), self.source])
        self.advance()
        current = duplicate._mapped(self.obj, raw, *self.maps)[-1]
        legacy = duplicate._mapped(self.obj, old, *self.maps)[-1]
        self.assertEqual(legacy[A], dict(POINT=self.source[A]['POINT'] + [TOTAL + 1], EDGE=[1, 8, 9], FACE=[2, 4]))
        self.assertEqual(legacy[B], dict(POINT=self.source[B]['POINT'] + [TOTAL]))
        for key in (A, B):
            self.assertIsInstance(current[key]['POINT'], snapshot.Points)
            self.assertEqual({d: list(v) for d, v in current[key].items()}, legacy[key])
        self.source = legacy
        args = (self.obj.data, self.bm, {}, current, {A: {}, B: {}})
        self.assertEqual(duplicate._changes(*args), [])
        # Both groups have exactly 25,001 vertices. Comparing popcount would pass.
        self.source[A]['POINT'], self.source[B]['POINT'] = self.source[B]['POINT'], self.source[A]['POINT']
        self.assertRaises(ValueError, duplicate._changes, *args)

    def test_no_sparse_publication(self):
        raw = self.prepare()
        self.advance()
        with patch.object(duplicate, '_commit') as commit, patch.object(sparse, 'propose') as propose:
            self.assertIs(duplicate.finish(self.obj, raw, *self.maps, native=True), True)
            commit.assert_called_once()
            propose.assert_not_called()
        with patch.object(duplicate, '_known') as known:
            status = duplicate.confirm(self.obj, raw, json.dumps({A: {}, B: {}}), *self.maps)
            self.assertEqual(status, 0)
            known.assert_not_called()

    def test_corrupt_before_commit(self):
        raw = self.prepare()
        packet = json.loads(raw)
        self.advance()
        cases = [raw.replace('"total":', '"total":0,"total":', 1)]
        for domain in ('EDGE', 'FACE'):
            bad = deepcopy(packet)
            bad[2][A][domain] = bad[2][A]['POINT']
            cases.append(json.dumps(bad))
        bad = deepcopy(packet)
        bad[2][A]['POINT']['indexBitsV1']['count'] -= 1
        cases.append(json.dumps(bad))
        bad = deepcopy(packet)
        del bad[2][A]['EDGE']
        cases.append(json.dumps(bad))
        with patch.object(duplicate, '_commit') as commit:
            for i, text in enumerate(cases):
                with self.subTest(i=i):
                    self.assertIs(duplicate.finish(self.obj, text, *self.maps), False)
            self.assertIs(duplicate.finish(self.obj, raw, [0, 0, TOTAL, 1, 1, TOTAL], *self.maps[1:]), False)
            commit.assert_not_called()


if __name__ == '__main__':
    unittest.main()
