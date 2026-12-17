# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the optional native byte streams without starting Blender."""
from pathlib import Path
from struct import pack
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    np = None

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import component_evidence as evidence, component_tracking as tracking


TOKEN = 'dabcde' + 'a' * 26
SALT = int(TOKEN[:6], 16)
TOTAL = 100_000


class Sequence:
    def __init__(self, size, store, values=None):
        self.size = size
        self.layers = NS(int=store, float_vector=store)
        self.values = values
        self.ready = False

    def __len__(self):
        return self.size

    def __iter__(self):
        raise AssertionError('Unexpected full Python scan')

    def ensure_lookup_table(self):
        self.ready = True

    def __getitem__(self, index):
        if not self.ready:
            raise AssertionError('Dirty lookup table')
        return self.values[index]


def record(domain, *boundaries):
    count = len(boundaries) or 2
    digest = tracking._signature(TOKEN, domain, TOTAL, count)
    for group in boundaries:
        tracking._boundary(digest, [value ^ SALT for value in group])
    return dict(version=1, domain=domain, total=TOTAL, count=count, digest=digest.hexdigest())


class Vertex:
    def __init__(self, value):
        self.vector = tuple(map(float, tracking._encode(value ^ SALT)))

    def __getitem__(self, key):
        return self.vector


@unittest.skipIf(np is None, 'NumPy is optional in standalone Python')
class Bulk(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Reverse every point. The first two IDs now occupy the last two indices.
        cls.raw = b''.join(pack('<3f', *tracking._encode(i ^ SALT)) for i in reversed(range(TOTAL)))

    def setUp(self):
        p, e = tracking.layer_names(TOKEN, 'EDGE')
        f = tracking.layer_names(TOKEN, 'FACE')[1]
        self.calls = []
        self.labels = {e: pack('<4i', 2, 0, 0, 1), f: pack('<4i', 0, 2, 1, 0)}
        a, b, c, d = map(Vertex, range(4))
        self.bm = NS(
            is_wrapped=True, verts=Sequence(TOTAL, {p: NS(name=p)}),
            edges=Sequence(4, {e: e}, {0: NS(verts=(a, b)), 3: NS(verts=(c, d))}),
            faces=Sequence(4, {f: f}, {1: NS(verts=(a, b, c)), 2: NS(verts=(b, c, d))}),
            _axm_read_v1=lambda name: self.calls.append(name) or self.raw,
            _axm_labels_v1=self.labels.get)
        self.edge = record('EDGE', (2, 3), (0, 1))
        self.face = record('FACE', (1, 2, 3), (0, 1, 2))
        self.edge_name = e

    def test_reverse_ids_and_unsorted_parents(self):
        batch = evidence.ReadBatch(self.bm)
        for item, indices in ((record('POINT'), (TOTAL - 2, TOTAL - 1)),
                              (self.edge, (0, 3)), (self.face, (1, 2))):
            result = evidence.resolve(self.bm, TOKEN, item, batch=batch)
            self.assertEqual(result, {item['domain']: indices})
            self.assertTrue(all(type(i) is int for i in result[item['domain']]))
        self.assertEqual(self.calls, [tracking.layer_names(TOKEN, 'POINT')[0], None])

    def _stream(self, extra):
        a, b, c, d = range(TOTAL - 1, TOTAL - 5, -1)
        edges = a, b, b, c, a, c, c, d
        faces = ((a, b, c), (a, b, c), (b, c, d), extra)
        words = [*edges, *(n for ring in faces for n in (len(ring), *ring))]
        raw = bytes([0]) + pack(f'<{len(words)}I', *words)
        self.bm._axm_read_v1 = lambda name: self.calls.append(name) or (self.raw if name else raw)
        self.bm.edges.values = self.bm.faces.values = None

    def test_uniform_and_mixed_streams_never_open_element_wrappers(self):
        for extra in ((0, 1, 2), (0, 1, 2, 3, 4)):
            self.calls.clear()
            self._stream(extra)
            batch = evidence.ReadBatch(self.bm)
            for item in self.face, self.edge:
                self.assertEqual(evidence.resolve(self.bm, TOKEN, item, batch=batch),
                                 {'FACE': (1, 2)} if item is self.face else {'EDGE': (0, 3)})
            self.assertEqual(self.calls, [tracking.layer_names(TOKEN, 'POINT')[0], None])
            self.assertEqual(batch._stream.face_start(4), len(batch._stream.words))
            self.assertFalse(self.bm.edges.ready or self.bm.faces.ready)

    def test_point_masks_follow_ids_in_all_codecs(self):
        from array import array
        import base64
        ids = array('I', reversed(range(TOTAL)))
        for count in (2, TOTAL // 2):
            mask = bytearray((i < count for i in range(TOTAL)))
            part = evidence._encode(ids, mask)
            self.assertEqual(evidence._point_members(ids, TOTAL, part), tuple(range(count)))
        part = dict(codec='bits', count=TOTAL // 2, data=base64.b64encode(bytes([85]) * (TOTAL // 8)).decode())
        self.assertEqual(evidence._point_members(ids, TOTAL, part), tuple(range(1, TOTAL, 2)))

    def test_negative_high_missing_and_corrupt(self):
        # A bad label must take precedence over an ORIGINS fallback.
        item = dict(self.edge, shape=[5, 4, False])
        for labels in ((1, -1, 0, 2), (1, 3, 0, 2), (0, 0, 0, 0), (2, 0, 0, 2)):
            self.labels[self.edge_name] = pack('<4i', *labels)
            with self.assertRaisesRegex(tracking.TrackingError, '^PARENT$'):
                evidence.resolve(self.bm, TOKEN, item)
        self.labels[self.edge_name] = pack('<4i', 2, 0, 0, 1)
        with self.assertRaisesRegex(tracking.TrackingError, '^DIGEST$'):
            evidence.resolve(self.bm, TOKEN, dict(item, digest='0' * 64))
        with self.assertRaisesRegex(tracking.TrackingError, '^ORIGINS$'):
            evidence.resolve(self.bm, TOKEN, item)
        self.raw = self.raw[:12] + self.raw[:-12]
        with self.assertRaisesRegex(tracking.TrackingError, '^IDENTITY$'):
            evidence.resolve(self.bm, TOKEN, self.edge)

    def test_split_edges_keep_each_child(self):
        # The local recovery path also calls _children on subdivided boundaries.
        a, b = Vertex(9), Vertex(10)
        middle = Vertex(0)
        middle.vector = tuple((x + y) / 2 for x, y in zip(a.vector, b.vector))
        self.bm.edges.values = {0: NS(verts=(middle, b)), 3: NS(verts=(a, middle))}
        self.labels[self.edge_name] = pack('<4i', 1, 0, 0, 1)
        item = record('EDGE', (9, 10))
        self.assertEqual(evidence._children(self.bm, TOKEN, 'EDGE', item, TOTAL, None), (0, 3))
        self.bm.edges.values[3] = NS(verts=(a, Vertex(11)))
        with self.assertRaisesRegex(tracking.TrackingError, '^BOUNDARY$'):
            evidence._children(self.bm, TOKEN, 'EDGE', item, TOTAL, None)

    def test_witness_allows_zero_but_needs_every_rank(self):
        name = evidence.extrusion.layer_name(TOKEN)
        self.bm.faces.layers.int[name] = name
        item = dict(record('POINT'), topology='0' * 64, witness=2)
        self.labels[name] = pack('<4i', 0, 1, 1, 2)
        evidence.resolve(self.bm, TOKEN, item)
        for value in (-1, 0, 3):
            self.labels[name] = pack('<4i', 0, 1, 1, value)
            with self.assertRaisesRegex(tracking.TrackingError, '^ORIGINS$'):
                evidence.resolve(self.bm, TOKEN, item)


class DensePoints(unittest.TestCase):
    total = TOTAL + 3  # Exercise the partial final byte.

    @classmethod
    def setUpClass(cls):
        from array import array
        cls.ids = array('I', ((i * 37 + 17) % cls.total for i in range(cls.total)))
        cls.ids_before = cls.ids.tobytes()

    def tearDown(self):
        self.assertEqual(self.ids.tobytes(), self.ids_before)

    def bitmap(self, count):
        import base64
        # Logical members [0, count) are scattered across the current mesh.
        raw = ((1 << count) - 1).to_bytes((self.total + 7) // 8, 'little')
        return dict(count=count, codec='bits', data=base64.b64encode(raw).decode('ascii'))

    @unittest.skipIf(np is None, 'NumPy is optional in standalone Python')
    def test_bulk_straddles_old_limit(self):
        for count in (65535, 65536, 65537, self.total):
            expected = tuple(i for i, value in enumerate(self.ids) if value < count)
            part = self.bitmap(count)
            with self.subTest(count=count), patch.object(np, 'unpackbits', wraps=np.unpackbits) as read:
                result = evidence._point_members(self.ids, self.total, part)
                read.assert_called_once()
                self.assertEqual(result, expected)
                self.assertTrue(all(type(i) is int for i in result))

    def test_inverse_and_compressed_with_and_without_numpy(self):
        for count, codec in ((self.total - 1, 'ids'), (self.total, 'ids'), (70000, 'zip')):
            mask = bytearray(value < count for value in self.ids)
            part = evidence._encode(self.ids, mask)
            self.assertEqual(part['codec'], codec)
            expected = tuple(i for i, flag in enumerate(mask) if flag)
            self.assertEqual(evidence._point_members(self.ids, self.total, part), expected)
            with patch.dict(sys.modules, numpy=None):
                self.assertEqual(evidence._point_members(self.ids, self.total, part), expected)

    @unittest.skipIf(np is None, 'NumPy is optional in standalone Python')
    def test_out_of_range_id_and_interpolant_do_not_index_bitmap(self):
        part = self.bitmap(70000)
        for value in (self.total, tracking._LIMIT, 0xffffffff):
            ids = self.ids[:]
            ids[0] = value
            expected = tuple(i for i, key in enumerate(ids) if key < 70000)
            with patch.object(np, 'unpackbits', side_effect=AssertionError('Unsafe array lookup')):
                self.assertEqual(evidence._point_members(ids, self.total, part), expected)
                ids.append(0)
                self.assertEqual(evidence._point_members(ids, self.total, part), expected + (self.total,))

    def test_corrupt_dense_data_fails_before_lookup(self):
        import base64
        part = self.bitmap(70000)
        invalid = base64.b64encode(self.total.to_bytes(3, 'little')).decode('ascii')
        # Move a valid flag into unused padding without changing population.
        raw = bytearray(base64.b64decode(part['data']))
        raw[0] ^= 1
        raw[-1] |= 128
        for bad in (dict(part, count=69999), dict(part, data=part['data'][:-4]),
                    dict(part, data=base64.b64encode(raw).decode('ascii')),
                    dict(codec='ids', count=self.total - 1, data=invalid)):
            with self.assertRaisesRegex(tracking.TrackingError, '^DATA$'):
                evidence._point_members(self.ids, self.total, bad)


class Fallback(unittest.TestCase):
    def test_non_native_or_unusable_bytes(self):
        bm = NS(verts=range(TOTAL))
        values = [{'layer': 0}, {'layer': 1}]
        expected = [(1, 1, values[1])]
        self.assertEqual(list(tracking._marked(bm, values, 'layer', 'name', 1)), expected)
        for raw in (None, bytes(7), bytes(9)):
            bm._axm_labels_v1 = lambda name: raw
            self.assertEqual(list(tracking._marked(bm, values, 'layer', 'name', 1)), expected)
        bm._axm_labels_v1 = lambda name: self.fail('Unexpected native call')
        with patch.dict(sys.modules, numpy=None):
            self.assertEqual(list(tracking._marked(bm, values, 'layer', 'name', 1)), expected)
        for size in (TOTAL - 1, 1_000_001):
            bm.verts = range(size)
            self.assertEqual(list(tracking._marked(bm, values, 'layer', 'name', 1)), expected)


if __name__ == '__main__':
    unittest.main()
