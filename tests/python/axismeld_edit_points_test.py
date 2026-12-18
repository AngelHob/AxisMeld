# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Point-mode selection uses iterator positions, not BMesh vertex indices."""
from pathlib import Path
import sys
from types import SimpleNamespace as Record
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import component_sets as groups


POINTS = (True, False, False)


def vertex(index, *, selected=True, hidden=False, edges=()):
    return Record(index=index, select=selected, hide=hidden, link_faces=[], link_edges=edges)


class Vertices:
    def __init__(self, size):
        self.size = size

    def __len__(self):
        return self.size

    def __iter__(self):
        raise AssertionError('Unexpected BMVert wrappers')


class SelectionTests(unittest.TestCase):
    def test_endpoints_and_order(self):
        for size in (100_000, 1_000_000):
            raw = b'\x01\x00\x01' + bytes(size-4) + b'\x01'
            bm = Record(faces=[], edges=[], verts=Vertices(size), _axm_point_selection_v1=lambda: raw)
            actual = groups._independent(bm, POINTS)
            self.assertEqual(actual, {'POINT': [0, 2, size - 1]})
            self.assertTrue(all(type(i) is int for i in actual['POINT']))

    def test_without_numpy(self):
        with patch.dict(sys.modules, numpy=None):
            raw = bytes(100_000-3) + b'\x01\x00\x01'
            bm = Record(faces=[], edges=[], verts=Vertices(len(raw)), _axm_point_selection_v1=lambda: raw)
            self.assertEqual(groups._independent(bm, POINTS), {'POINT': [99997, 99999]})

    def test_empty_is_available(self):
        bm = Record(faces=[], edges=[], verts=Vertices(100_000), _axm_point_selection_v1=lambda: bytes(100_000))
        self.assertEqual(groups._independent(bm, POINTS), {})

    def test_unsupported_and_invalid(self):
        for size in (0, 99_999, 1_000_001):
            bm = Record(faces=[], edges=[], verts=Vertices(size), _axm_point_selection_v1=lambda: self.fail('wrong size'))
            self.assertIsNone(groups._point_selection(bm))
        bm = Record(faces=[], edges=[], verts=Vertices(100_000))
        self.assertIsNone(groups._point_selection(bm))
        for raw in (None, True, bytes(99_999), bytes(100_001), b'\x02' + bytes(99_999),
                    bytearray(100_000)):
            bm._axm_point_selection_v1 = lambda: raw
            self.assertIsNone(groups._point_selection(bm))

    def test_generic_hidden_and_mixed(self):
        edge = Record(select=True, hide=False, link_faces=[])
        verts = [vertex(41, edges=[edge]), vertex(-1, hidden=True), vertex(41), vertex(1, selected=False)]
        bm = Record(verts=verts, faces=[], edges=[edge], _axm_point_selection_v1=lambda: self.fail('small'))
        self.assertEqual(groups._independent(bm, POINTS), {'POINT': [0, 2]})
        with patch.object(groups, '_point_selection', side_effect=AssertionError('mixed selection')):
            self.assertEqual(groups._independent(bm, (True, True, False)), {'POINT': [2], 'EDGE': [0]})


if __name__ == '__main__':
    unittest.main()
