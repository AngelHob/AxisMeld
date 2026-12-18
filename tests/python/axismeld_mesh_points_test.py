# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bulk Mesh point data with a BMesh-independent topology and identity oracle."""
from array import array
from hashlib import sha256
from pathlib import Path
from struct import pack
import sys
from types import SimpleNamespace as Record
import unittest
from unittest.mock import patch

try:
    import numpy as np
except ImportError:
    np = None

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import component_mesh_points as bulk, component_sets as groups
from axismeld import component_evidence as evidence, component_tracking as tracking, component_snapshot as compact

N = 100003
KEYS = tuple(x*32 for x in '1234')


class Data:
    def __init__(self, size, **columns):
        self.size, self.columns = size, columns

    def __len__(self):
        return self.size

    def foreach_get(self, key, target):
        target[:] = self.columns[key]

    def foreach_set(self, key, source):
        self.columns[key] = source.copy()


class Attributes(dict):
    def new(self, name, type, domain):
        if name in self:
            name += '.001'
        self[name] = item = Record(name=name, data_type=type, domain=domain, data=Data(N))
        return item

    def remove(self, item):
        del self[item.name]


class Owner:
    vertex_groups = ()


def geometry(total=N, edges=(), faces=(), radial=()):
    starts, corners = [], []
    for face in faces:
        starts.append(len(corners))
        corners.extend(face)
    assert len(corners) == len(radial)
    return Record(is_editmode=False, vertices=range(total), attributes=Attributes(),
                  edges=Data(len(edges), vertices=[v for pair in edges for v in pair]),
                  polygons=Data(len(faces), loop_start=starts), loops=Data(len(corners),
                  vertex_index=corners, edge_index=radial))


def sample():
    mesh, owner = geometry(), Owner()
    owner.data = mesh
    entries = [[t, 'Name'+str(i), 0, 1, {}] for i, t in enumerate(KEYS)]
    rows = {(owner, groups.DIRECTORY): entries}
    members = {key: {'POINT': v} for key, v in zip(KEYS, ([0, N-1], range(N), range(1, N), range(0, N, 3)))}
    return mesh, owner, rows, {row[0]: row for row in entries}, members


class Fallback(unittest.TestCase):
    def test_disabled(self):
        mesh, obj, rows, primary, members = sample()
        installed = set()
        with patch.dict(sys.modules, numpy=None):
            self.assertIsNone(bulk.rebuild(mesh, rows, primary, members, installed))
            self.assertIsNone(bulk.read(mesh, [(KEYS[0], {})]))
        self.assertFalse(installed or mesh.attributes)

    def test_array_mask_validation(self):
        ids = array('I', range(7, N, 3))
        self.assertEqual(compact.pack(ids, N), compact.pack(list(ids), N))
        for bad in (ids[0], N, 2**32 - 1):
            with self.assertRaises(ValueError):
                compact.pack(ids + array('I', [bad]), N)

    def test_exclusions(self):
        mesh, obj, rows, primary, members = sample()
        installed = set()
        for size in (99999, 1000001):
            self.assertIsNone(bulk.rebuild(geometry(size), rows, primary, members, installed))
        mesh.polygons = range(1)
        self.assertIsNone(bulk.rebuild(mesh, rows, primary, members, installed))
        mesh.polygons = range(0)
        mesh.is_editmode = True
        self.assertIsNone(bulk.rebuild(mesh, rows, primary, members, installed))
        mesh.is_editmode = False
        members[KEYS[0]]['EDGE'] = [0]
        self.assertIsNone(bulk.rebuild(mesh, rows, primary, members, installed))
        self.assertFalse(installed or mesh.attributes)


@unittest.skipIf(np is None, 'Run with bundled Python for vectorized checks')
class Vector(unittest.TestCase):
    def test_winding_and_shape(self):
        edges = [(1, 0), (1, 2), (2, 0), (0, 3), (3, 1)]
        faces = [(2, 1, 0), (0, 1, 3)]
        radial = [1, 0, 2, 0, 4, 3]
        ids = array('I', [1, 2, 0, 3])
        for closed in (False, True):
            if closed:
                faces = [(2, 0, 1), (2, 1, 0)]
                edges = edges[:3]
                radial = [2, 0, 1, 1, 0, 2]
            mesh = geometry(4, edges, faces, radial)
            data = [4, len(edges), len(faces), *ids]
            for pair in edges:
                data.extend(pair)
            for face in faces:
                data.extend([len(face), *face])
            expected = sha256(pack(f'<{len(data)}I', *data)).hexdigest()
            self.assertEqual(bulk._topology(mesh, ids, np), (expected, [len(edges), len(faces), closed]))
        mesh.loops.columns['edge_index'][-1] = len(edges)
        self.assertRaises(ValueError, bulk._topology, mesh, ids, np)

    def test_roundtrip(self):
        mesh, obj, rows, primary, members = sample()
        expected = {key: list(row['POINT']) for key, row in members.items()}
        for row in list(members.values())[1:]:
            row['POINT'] = compact.remap(compact.pack(row['POINT'], N), N, N, None)
        installed = set()
        change, = bulk.rebuild(mesh, rows, primary, members, installed)
        self.assertEqual(change[:2], (obj, groups.DIRECTORY))
        self.assertEqual(installed, mesh.attributes.keys())
        self.assertEqual(len(installed), 1)
        records = [(t, record) for t, _, _, _, record in groups._decode(change[2])]
        targets = bulk.read(mesh, records)
        self.assertEqual({t: list(values) for t, values in targets.items()}, expected)
        layer = mesh.attributes[next(iter(installed))]
        owner = records[0][1]['owner']
        raw = layer.data.columns['vector'].reshape(-1, 3)
        for i in (0, 1, 12345, N-1):
            self.assertEqual(tuple(raw[i]), tracking._encode(i ^ int(owner[:6], 16)))
        raw[0] = raw[1]
        self.assertIsNone(bulk.read(mesh, records))
        raw[0] = tracking._encode(int(owner[:6], 16))
        layer.domain = 'EDGE'
        self.assertIsNone(bulk.read(mesh, records))

    def test_v1_permuted(self):
        mesh = geometry()
        key = KEYS[0]
        attr = mesh.attributes.new(tracking.layer_names(key, 'POINT')[0], 'FLOAT_VECTOR', 'POINT')
        ids = np.arange(N, dtype=np.uint32)[::-1]
        attr.data.foreach_set('vector', bulk._vectors(key, ids, np))
        rec = dict(version=1, domain='POINT', shape=[0, 0, False], count=2, total=N,
                   digest=tracking._signature(key, 'POINT', N, 2).hexdigest())
        self.assertEqual(list(bulk.read(mesh, [(key, rec)])[key]), [N-2, N-1])
        self.assertEqual(list(bulk.read(mesh, [(key, rec)], 13)[key]), [N+11, N+12])
        for extra in (dict(witness=1), dict(islands='0'*64), dict(total=N-1), dict(shape=[1, 0, False]),
                      dict(digest='f'*64), dict(unknown=True)):
            self.assertIsNone(bulk.read(mesh, [(key, dict(rec, **extra))]))

    def test_no_replacement(self):
        mesh, obj, rows, primary, members = sample()
        key = 'f'*32
        name = tracking.layer_names(key, 'POINT')[0]
        user = mesh.attributes.new(name, 'FLOAT_VECTOR', 'POINT')
        installed = set()
        with patch.object(bulk.sets, 'new_token', return_value=key):
            self.assertRaises(ValueError, bulk.rebuild, mesh, rows, primary, members, installed)
        self.assertEqual(mesh.attributes, {name: user})
        self.assertFalse(installed)


if __name__ == '__main__':
    unittest.main()
