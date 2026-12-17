# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Separate mapping and metadata failure isolation. Standard Python, no host."""
import argparse
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
if __name__ == '__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--root', type=Path, default=ROOT)
    args, extra = parser.parse_known_args()
    sys.argv[1:] = extra
    ROOT = args.root.resolve(strict=True)
sys.path[:0] = [str(ROOT / 'scripts/modules'), str(ROOT / 'tests/python')]
from axismeld import component_partition as part, component_sets as groups, set_management as sets
from axismeld.exchange import direct
import axismeld_component_duplicate_test as duplicate_fixture
import axismeld_duplicate_identity_test as identity_fixture


class Maps(unittest.TestCase):
    # Triangles sharing vertices 1, 2 and edge 1.
    before = dict(POINT=4, EDGE=5, FACE=2)
    sizes = [dict(POINT=3, EDGE=3, FACE=1)] * 2
    flat = [3, 3, 2, 1, 3, 4, 3, 1, 1, 1, 3, 0, 1, 2, 3, 0, 1, 2, 1, 0]

    def test_shared_boundary_and_face_exclusivity(self):
        maps = part._maps(self.before, self.flat, self.sizes)
        domains = dict(POINT=[1], EDGE=[1], FACE=[1])
        record = dict(version=2, parts=dict.fromkeys(domains))
        masks = part._mask(self.before, {'t': domains}, {'t': [None] * 4 + [record]})
        self.assertEqual(part._members(maps[0], masks), {'t': dict(POINT=[2], EDGE=[2], FACE=[0])})
        self.assertEqual(part._members(maps[1], masks), {'t': dict(POINT=[1], EDGE=[1])})

    def test_invalid_indices(self):
        variants = [self.flat[:-1], self.flat + [0], self.flat[:10], []]
        for i, value in ((0, 2), (1, 4), (2, -1), (3, 2), (5, 1), (8, True), (9, False), (19, 1),
                         (11, 3)):  # No repetition within either piece, but original point 0 is lost.
            bad = self.flat.copy()
            bad[i] = value
            variants.append(bad)
        for flat in variants:
            with self.subTest(flat=flat):
                self.assertRaises(ValueError, part._maps, self.before, flat, self.sizes)

    def test_incomplete_members(self):
        rows = {'t': [None] * 4 + [dict(version=1, domain='POINT')]}
        for selected in ({}, {'t': {}}, {'t': {'EDGE': [0]}},
                         *({'t': {'POINT': ids}} for ids in ([], [2, 2], [2, 0], [-1], [True], [4]))):
            with self.subTest(selected=selected):
                self.assertRaises(ValueError, part._mask, self.before, selected, rows)


class Participants(unittest.TestCase):
    def setUp(self):
        f = self.fixture = duplicate_fixture.Rebuild()
        self.addCleanup(f.doCleanups)
        f.setUp()
        f.owner.data.is_editmode = True
        self.assertTrue(part.prepare(f.owner), 'unmodified fixture')

    def test_alias_only_and_unselected(self):
        f = self.fixture
        alias = f.copy()
        alias.selected = False
        self.assertTrue(part.prepare(f.owner))
        setattr(f.owner, groups.DIRECTORY, '')
        self.assertTrue(part.prepare(f.owner))
        alias.is_editable = False
        self.assertEqual(part.prepare(f.owner), '')
        self.assertEqual(f.layers(), f.before)

    def test_read_only_or_missing_slots(self):
        f = self.fixture
        f.owner.data.is_editable = False
        self.assertEqual(part.prepare(f.owner), '')
        f.owner.data.is_editable = True
        f.rows[0][3] = 2
        setattr(f.owner, groups.DIRECTORY, groups._encode(f.rows))
        self.assertEqual(part.prepare(f.owner), '')
        self.assertEqual(f.layers(), f.before)

    def test_collision_and_changed_stamp(self):
        f = self.fixture
        alias = f.copy()
        snapshot = part.prepare(f.owner)
        self.assertTrue(snapshot)
        rows = groups._read(alias)
        for item in rows:
            item[4]['copy'] = 'b' * 32
        setattr(alias, groups.DIRECTORY, groups._encode(rows))
        with patch.object(part, '_maps') as mapping:
            self.assertRaises(ValueError, part._partition, f.owner, [], snapshot, [])
            mapping.assert_not_called()
        setattr(alias, groups.DIRECTORY, f.raw)
        self.assertEqual(part.prepare(f.owner), '')
        self.assertEqual(f.layers(), f.before)


class Receipts(unittest.TestCase):
    def setUp(self):
        self.source = identity_fixture.Item('Original')
        identity_fixture.receipt(self.source)
        self.raw = self.source.get(direct.TAG)
        self.assertIsNotNone(direct.source_tag(self.raw))
        self.first, self.next, self.user = [self.source.duplicate() for _ in range(3)]
        self.pieces = (self.first, self.next, self.user)
        for obj in self.pieces:
            obj.type = 'MESH'
        self.user.properties[direct.TAG] = 'custom'
        self.enterContext(patch.dict(sys.modules, bpy=NS(context=NS(scene=NS()), data=NS())))

    def test_unmapped_native_fallback(self):
        with patch.object(part, '_partition') as rebuild:
            self.assertTrue(part.finish(self.source, self.pieces))
            rebuild.assert_not_called()
        self.assertEqual(self.source.get(direct.TAG), self.raw)
        self.assertIsNone(self.first.get(direct.TAG))
        self.assertIsNone(self.next.get(direct.TAG))
        self.assertEqual(self.user.get(direct.TAG), 'custom')

    def check_later_receipts(self):
        with patch.object(part, '_partition') as rebuild:
            self.assertFalse(part.finish(self.source, self.pieces, 'unavailable', []))
            rebuild.assert_not_called()
        self.assertEqual(self.source.get(direct.TAG), self.raw)
        self.assertEqual(self.first.get(direct.TAG), self.raw)
        self.assertEqual(self.user.get(direct.TAG), 'custom')
        self.assertTrue(self.next.get(direct.TAG) is None, 'later writable piece kept original receipt')

    def test_unwritable_first_piece(self):
        self.first.is_editable = False
        self.check_later_receipts()

    def test_ordinary_duplicate_keeps_processing_after_error(self):
        second = self.source.duplicate()
        pairs = [(self.source, self.first), (second, self.next)]
        previous = identity_fixture.Item.__delitem__

        def remove(obj, key):
            if obj is self.first:
                raise RuntimeError('failed ID property removal')
            previous(obj, key)

        with patch.object(identity_fixture.Item, '__delitem__', remove):
            with self.assertRaises(RuntimeError):
                part.duplicate_identity.apply(NS(), NS(), pairs, linked=False, maya=True)
        self.assertEqual(self.first.get(direct.TAG), self.raw)
        self.assertIsNone(self.next.get(direct.TAG))

    def test_first_property_delete_fails(self):
        previous = identity_fixture.Item.__delitem__

        def remove(obj, key):
            if obj is self.first:
                raise RuntimeError('failed ID property removal')
            previous(obj, key)

        with patch.object(identity_fixture.Item, '__delitem__', remove):
            self.check_later_receipts()


class Mesh:
    is_editable = True
    is_editmode = False
    library = override_library = None
    vertices, edges, polygons = (0, 1, 2), (0, 1, 2), (0,)

    def __init__(self):
        self.artist = NS(name='Artist')
        self.attributes = NS(active=self.artist, get=lambda name: self.artist if name == 'Artist' else None)
        self.layers = {'old'}


class Publication(unittest.TestCase):
    def setUp(self):
        self.source, self.new = identity_fixture.Item('Source'), identity_fixture.Item('New')
        self.meshes = (Mesh(), Mesh())
        self.source.data, self.new.data = self.meshes
        item = ['t', 'All', 0, 1, dict(version=1, domain='FACE')]
        rows = {(self.source, groups.DIRECTORY): [item]}
        self.enterContext(patch.object(part.duplicate, '_participants', return_value=(rows, {'t': item}, 'stamp')))
        self.enterContext(patch.object(groups, '_references', return_value={'old'}))
        self.enterContext(patch.object(groups, '_proof', return_value=None))

        def build(mesh, rows, primary, members, installed):
            mesh.layers.add('fresh')
            mesh.attributes.active = NS(name='fresh')
            installed.add('fresh')
            return [(owner, directory, 'published') for owner, directory in rows]

        self.enterContext(patch.object(part, '_rebuild', side_effect=build))
        self.snapshot = json.dumps(['stamp', Maps.before, {'t': {'FACE': [0, 1]}}, ['old'], 'Artist'])

    def publish(self):
        part._partition(self.source, [self.new], self.snapshot, Maps.flat)

    def test_late_failure_preserves_both_generations(self):
        real = sets.replace

        def failed(changes):
            real(changes)
            raise RuntimeError('after publication')

        with patch.object(sets, 'replace', failed), patch.object(part, '_discard') as discard:
            self.assertRaises(RuntimeError, self.publish)
            discard.assert_not_called()
        for mesh in self.meshes:
            self.assertEqual(mesh.layers, {'old', 'fresh'})
            self.assertIs(mesh.attributes.active, mesh.artist)

    def test_first_cleanup_failure(self):
        def discard(mesh, names):
            if mesh == self.source.data:
                raise RuntimeError('could not remove obsolete layer')
            mesh.layers.difference_update(names)

        with patch.object(part, '_discard', discard):
            self.assertRaises(RuntimeError, self.publish)
        for owner in (self.source, self.new):
            self.assertEqual(getattr(owner, groups.DIRECTORY), 'published')
            self.assertIn('fresh', owner.data.layers)
        self.assertEqual((self.new.data.layers, [m.attributes.active.name for m in self.meshes]),
                         ({'fresh'}, ['Artist', 'Artist']))


if __name__ == '__main__':
    unittest.main()
