# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Face bookmark manifest and PATCH filtering on real in-memory component records."""
import argparse
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
EXCHANGE = 'scripts/modules/axismeld/exchange'
parser = argparse.ArgumentParser(add_help=False)
parser.add_argument('--fixtures', type=Path, default=ROOT / 'tests/python')
parser.add_argument('--members', type=Path, default=ROOT)
parser.add_argument('--core', type=Path, default=ROOT)
parser.add_argument('--exchange', type=Path, default=ROOT / EXCHANGE)
args, other = parser.parse_known_args()
fixtures = args.fixtures.resolve(strict=True)
sys.path[:0] = [str(args.members.resolve() / 'tests/python'), str(fixtures),
                str(fixtures.parents[1] / 'scripts/modules')]
import axismeld
axismeld.__path__.insert(0, str(args.core.resolve() / 'scripts/modules/axismeld'))
import axismeld.exchange
axismeld.exchange.__path__[:0] = [str(args.members.resolve() / EXCHANGE), str(args.exchange.resolve())]
from axismeld.exchange import direct, set_bindings as api, set_members
from axismeld import component_sets, face_bookmarks, quick_sets, set_origins, view_isolation
import axismeld_face_bookmark_members_test as fixture


def source(row):
    return dict(row, sourceName=row['name'], sourceHash=direct.fingerprint(row['members']))


def rename(obj, name, module=face_bookmarks):
    records = module.read(obj) if module == face_bookmarks else module._read(obj)
    row, = records
    row[1] = name
    raw = module.encode(records) if module == face_bookmarks else module._encode(records)
    setattr(obj, module.DIRECTORY, raw)


class Bindings(unittest.TestCase):
    def setUp(self):
        self.assertEqual(Path(api.__file__).resolve(), args.exchange.resolve() / 'set_bindings.py')
        self.assertEqual(Path(set_members.__file__).resolve(), args.members.resolve() / EXCHANGE / 'set_members.py')
        self.assertEqual(Path(face_bookmarks.__file__).resolve(),
                         args.core.resolve() / 'scripts/modules/axismeld/face_bookmarks.py')
        self.mapping = {uid: fixture.Object(uid.upper()) for uid in 'ab'}
        self.a, self.b = self.mapping.values()
        for obj in self.mapping.values():
            setattr(obj, set_origins.MANIFEST, '')
        scene = fixture.Item('Scene')
        scene.objects = fixture.Objects(self.mapping.values())
        self.ctx = NS(scene=scene)
        bpy = NS(data=NS(objects=scene.objects, scenes=[scene]), app=NS(axismeld_face_bookmarks=True))
        self.data = bpy.data
        self.enterContext(patch.dict(sys.modules, bpy=bpy, bmesh=NS(new=fixture.BMesh)))
        self.addCleanup(quick_sets.clear_session)
        self.common = {'batch': 'import'}
        self.face = source(fixture.face('f', 'Panel', 'a'))
        self.fast = source(fixture.face('q', 'Panel', 'b'))
        self.whole = source(fixture.group('i', 'Object', 'a'))

    def seed(self, *faces, quick=(), objects=(), legacy=False):
        payload = fixture.payload(*faces, quick=quick, isolate=objects)
        if legacy:
            del payload['faceBookmarksVersion'], payload['faceBookmarks']
        stats = {'previous': 12}
        result = api.install(self.ctx, payload, self.mapping, self.common, stats=stats)
        self.assertEqual(result, (len(quick), len(objects), []))
        self.assertEqual(stats.pop('face_bookmarks', 0), len(faces))
        self.assertEqual(stats, {'previous': 12})
        self.assertFalse(getattr(self.b, set_origins.MANIFEST))
        raw = getattr(self.a, set_origins.MANIFEST)
        self.assertTrue(raw.startswith(set_origins.MANIFEST_PREFIX))
        value = json.loads(raw[len(set_origins.MANIFEST_PREFIX):])
        self.assertEqual(direct.fingerprint(value), self.common['quickSetManifest'])
        return value

    def capture(self, selected='ab', *, whole=False, new=False):
        data = dict(nodes=fixture.payload()['nodes'])
        count = api.capture(self.ctx, data, self.mapping, source=None if new else self.common,
                            selected=None if new else set(selected), full_scene=whole)
        self.assertEqual(count, len(data.get('quickSets', [])))
        return {key: val for key, val in data.items() if key != 'nodes'}

    def skipped(self, result, reason, label='Panel'):
        self.assertEqual(set(result), {'warnings'}, result)
        self.assertTrue(any(reason in line and label in line for line in result['warnings']), result)

    def local_face(self):
        bindings, problems = set_members.install(self.ctx, fixture.payload(self.face), self.mapping)
        self.assertEqual((len(bindings), problems), (1, []))
        row, = face_bookmarks.read(self.a)
        row[4].pop('origin', None)
        setattr(self.a, face_bookmarks.DIRECTORY, face_bookmarks.encode([row]))

    def test_manifest(self):
        manifest = self.seed(self.face, quick=[self.fast], objects=[self.whole])
        self.assertEqual({row['id']: row['kind'] for row in manifest['sets']}, {'i': 'ISOLATE', 'q': 'COMPONENT'})
        self.assertIs(type(manifest['faceBookmarksVersion']), int)
        self.assertEqual(manifest['faceBookmarksVersion'], 1)
        row, = manifest['faceBookmarks']
        original, = face_bookmarks.read(self.a)
        self.assertEqual(row, dict(id='f', kind='FACE_BOOKMARK', sourceName='Panel', localName='Panel',
                                   owners=['a'], origin=original[4]['origin'], sourceHash=self.face['sourceHash']))
        self.assertEqual(self.capture(), {})
        fresh = self.capture(new=True, whole=True)
        self.assertEqual(fresh['faceBookmarks'], [fixture.face('', 'Panel', 'a')])
        self.assertEqual(fresh['quickSets'], [fixture.face('', 'Panel', 'b')])
        self.assertEqual(fresh['isolateSets'], [fixture.group('', 'Object', 'a')])
        self.assertNotIn('quickSetMeshes', fresh)

    def test_topology_union_and_selection(self):
        self.seed(self.face, quick=[self.fast])
        rename(self.a, 'Focus')
        rename(self.b, 'Fast', component_sets)
        both = self.capture()
        self.assertEqual(both['faceBookmarksVersion'], 1)
        self.assertEqual(both['faceBookmarks'], [dict(self.face, name='Focus')])
        self.assertEqual(both['quickSets'], [dict(self.fast, name='Fast')])
        self.assertEqual(both['quickSetMeshes'], {k: dict(total=3, faces=[[0, 1, 2]]) for k in 'ab'})
        self.assertNotIn('warnings', both)
        for key, own, other_key in (('a', 'faceBookmarks', 'quickSets'), ('b', 'quickSets', 'faceBookmarks')):
            result = self.capture(key)
            self.assertEqual(result[own], both[own])
            self.assertNotIn(other_key, result)
            self.assertEqual(result['quickSetMeshes'], {key: both['quickSetMeshes'][key]})
            self.assertNotIn('warnings', result)

    def test_deleted(self):
        self.seed(self.face)
        setattr(self.a, face_bookmarks.DIRECTORY, '')
        self.assertEqual(self.capture('b'), {})
        self.skipped(self.capture(), 'SOURCE_SET_RETAINED')

    def test_partial(self):
        original = source(fixture.face('f', 'Panel', 'a', 'b'))
        self.seed(original)
        for obj in self.mapping.values():
            rename(obj, 'NewPanel')
        for key in 'ab':
            self.skipped(self.capture(key), 'PARTIAL_SELECTION')
        self.assertEqual(self.capture()['faceBookmarks'], [dict(original, name='NewPanel')])
        # A member removed locally is still affected in the native file.
        row, = face_bookmarks.read(self.a)
        row[3] = 1
        setattr(self.a, face_bookmarks.DIRECTORY, face_bookmarks.encode([row]))
        setattr(self.b, face_bookmarks.DIRECTORY, '')
        self.skipped(self.capture('a'), 'PARTIAL_SELECTION')
        self.assertEqual(self.capture()['faceBookmarks'], [dict(original, name='NewPanel', members=self.face['members'])])

    def test_no_inventory(self):
        self.local_face()
        original = getattr(self.a, face_bookmarks.DIRECTORY)
        self.a.name = 'OldPanelOwner'
        with patch.object(set_members, 'capture', side_effect=AssertionError('Must not resolve untracked data')):
            self.assertEqual(self.capture('b'), {})
            result = self.capture('a')
            self.skipped(result, 'SOURCE_UNTRACKED', self.a.name)
            self.assertIn('face bookmark', result['warnings'][0].lower())
        self.assertEqual(original, getattr(self.a, face_bookmarks.DIRECTORY))
        self.assertEqual(self.common, {'batch': 'import'})

    def test_legacy_inventory(self):
        manifest = self.seed(quick=[self.fast], legacy=True)
        self.assertNotIn('faceBookmarksVersion', manifest)
        self.assertNotIn('faceBookmarks', manifest)
        self.local_face()
        self.skipped(self.capture(), 'SOURCE_UNTRACKED')
        rename(self.b, 'Fast', component_sets)
        result = self.capture()
        self.assertEqual(result['quickSets'], [dict(self.fast, name='Fast')])
        self.assertEqual(set(result['quickSetMeshes']), {'b'})
        self.assertNotIn('faceBookmarks', result)

    def test_capable_empty_inventory(self):
        manifest = self.seed()
        self.assertEqual(manifest['faceBookmarks'], [])
        self.local_face()
        result = self.capture()
        self.assertEqual(result['faceBookmarks'], [fixture.face('', 'Panel')])
        self.assertEqual(set(result['quickSetMeshes']), {'a'})

    def test_reserved_face_name_after_delete(self):
        self.seed(self.face)
        setattr(self.a, face_bookmarks.DIRECTORY, '')
        view_isolation.edit(self.data, self.ctx.scene, 'CREATE', name='Panel', members=[self.b])
        result = self.capture()
        self.skipped(result, 'SOURCE_NAME_CONFLICT')
        self.skipped(result, 'SOURCE_SET_RETAINED')

    def test_reserved_object_name_after_delete(self):
        self.seed(objects=[source(fixture.group('i', 'Panel', 'b'))])
        token, _, _ = view_isolation.bookmarks(self.ctx.scene)[0]
        view_isolation.edit(self.data, self.ctx.scene, 'DELETE', token=token)
        self.local_face()
        result = self.capture()
        self.skipped(result, 'SOURCE_NAME_CONFLICT')
        self.skipped(result, 'SOURCE_SET_RETAINED')

    def test_multigroup(self):
        pair = source(fixture.face('pair', 'Shared', 'a', 'b'))
        side = source(fixture.face('side', 'Side', 'b'))
        manifest = self.seed(self.face, pair, side, quick=[self.fast], objects=[self.whole])
        self.assertEqual({row['id'] for row in manifest['faceBookmarks']}, {'f', 'pair', 'side'})
        self.assertEqual(self.capture(), {})
        for obj in (self.a, self.b):
            rows = face_bookmarks.read(obj)
            for row in rows:
                row[1] += 'Review'
            setattr(obj, face_bookmarks.DIRECTORY, face_bookmarks.encode(rows))
        partial = self.capture('a')
        self.assertEqual(partial['faceBookmarks'], [dict(self.face, name='PanelReview')])
        self.assertEqual(set(partial['quickSetMeshes']), {'a'})
        self.assertEqual(len(partial['warnings']), 1)
        self.assertIn('PARTIAL_SELECTION', partial['warnings'][0])
        full = self.capture()
        self.assertEqual({r['id']: r for r in full['faceBookmarks']},
                         {g['id']: dict(g, name=g['name'] + 'Review') for g in (self.face, pair, side)})
        self.assertEqual(set(full['quickSetMeshes']), {'a', 'b'})
        self.assertNotIn('warnings', full)

    def test_second_batch(self):
        initial = self.seed(self.face)
        previous = self.a
        old = getattr(previous, face_bookmarks.DIRECTORY)
        self.mapping = {uid: fixture.Object('Next' + uid) for uid in 'ab'}
        self.a, self.b = self.mapping.values()
        for obj in self.mapping.values():
            setattr(obj, set_origins.MANIFEST, '')
            self.ctx.scene.objects.append(obj)
        self.common = {'batch': 'another'}
        again = self.seed(self.face)
        self.assertNotEqual(again['faceBookmarks'][0]['origin'], initial['faceBookmarks'][0]['origin'])
        self.assertEqual(again['faceBookmarks'][0]['localName'], 'Panel.001')
        self.assertEqual(self.capture(), {})
        rename(self.a, 'Revised')
        self.assertEqual(self.capture()['faceBookmarks'], [dict(self.face, name='Revised')])
        self.assertEqual(getattr(previous, face_bookmarks.DIRECTORY), old)

    def test_changed_anchor(self):
        manifest = self.seed(self.face, quick=[self.fast])
        rename(self.a, 'Changed')
        for field, value in (('batch', 'other'), ('origin', manifest['sets'][0]['origin']), ('id', 'q'),
                             ('kind', 'ISOLATE'), ('kind', 'COMPONENT')):
            with self.subTest(field=field):
                damaged = dict(manifest, faceBookmarks=[dict(manifest['faceBookmarks'][0])])
                if field == 'batch':
                    damaged[field] = value
                else:
                    damaged['faceBookmarks'][0][field] = value
                raw = set_origins.MANIFEST_PREFIX + json.dumps(damaged)
                setattr(self.a, set_origins.MANIFEST, raw)
                for fingerprint in (direct.fingerprint(manifest), direct.fingerprint(damaged)):
                    self.common['quickSetManifest'] = fingerprint
                    self.assertEqual(set(self.capture()), {'warnings'})


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0], *other])
