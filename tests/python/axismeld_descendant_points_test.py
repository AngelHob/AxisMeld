# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline differential against the scalar identity scan. No bpy or BMesh."""
from array import array
from pathlib import Path
from struct import iter_unpack, pack
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld.component_evidence import _descendant_ids, tracking

try:
    import numpy
except ImportError:
    numpy = None

N, SALT = 100_000, 0xc71c65


def scalar(raw):
    seen = bytearray(N)
    out = array('I')
    for point in iter_unpack('<fff', raw):
        code = tracking._decode(point)
        if code is None:
            out.append(tracking._LIMIT)
            continue
        value = code ^ SALT
        if value >= N or seen[value]:
            raise tracking.TrackingError('IDENTITY')
        seen[value] = 1
        out.append(value)
    if 0 in seen:
        raise tracking.TrackingError('IDENTITY')
    return out


def encoded(i):
    return pack('<fff', *tracking._encode(i ^ SALT))


class Descendants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = b''.join(encoded(i) for i in reversed(range(N)))
        cls.insert = pack('<fff', 0.5, 0, 1.25)

    @unittest.skipIf(numpy is None, 'Optional vector path needs NumPy')
    def test_middle_and_extremes(self):
        raw = self.insert + self.base[:120] + pack('<fff', 0, 0, 2) + self.base[120:] + self.insert
        self.assertEqual(_descendant_ids(raw, SALT, N, N + 3), scalar(raw))
        raw = self.base + self.insert * 4096
        self.assertEqual(_descendant_ids(raw, SALT, N, N + 4096), scalar(raw))

    @unittest.skipIf(numpy is None, 'Optional vector path needs NumPy')
    def test_corruption(self):
        for extra in (encoded(1), encoded(N), pack('<fff', 0, 0, 0), pack('<fff', 0, 0, -1),
                      pack('<fff', -2048.5, 0, 1), pack('<fff', 0, 2047.5, 1),
                      pack('<fff', float('nan'), 0, 1), pack('<fff', 0, 0, float('inf')),
                      self.insert + self.insert, encoded(3) + self.insert):
            raw = self.base[:12*N+12-len(extra)] + extra
            with self.subTest(extra=extra):
                with self.assertRaisesRegex(tracking.TrackingError, '^IDENTITY$'):
                    scalar(raw)
                with self.assertRaisesRegex(tracking.TrackingError, '^IDENTITY$'):
                    _descendant_ids(raw, SALT, N, N+1)

    @unittest.skipIf(numpy is None, 'Optional vector path needs NumPy')
    def test_tiny_interpolant_with_strict_floats(self):
        raw = self.base + pack('<fff', 1e-30, -2e-30, 1)
        with numpy.errstate(all='raise'):
            self.assertEqual(_descendant_ids(raw, SALT, N, N + 1), scalar(raw))

    def test_unavailable(self):
        valid = self.base + self.insert
        for raw, total, current in ((None, N, N+1), (self.base, N, N), (valid[:-1], N, N+1),
                                    (valid, N-1, N+1), (self.base + self.insert*4097, N, N+4097)):
            self.assertIsNone(_descendant_ids(raw, SALT, total, current))
        with patch.dict(sys.modules, numpy=None):
            self.assertIsNone(_descendant_ids(valid, SALT, N, N+1))


if __name__ == '__main__':
    unittest.main()
