# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ordinary Python. Check batch provenance, protocol versions and skip reporting."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import quick_sets, set_origins, view_isolation as iso
from axismeld.exchange import direct, set_bindings
from axismeld_isolate_exchange_local_test import Item, Objects, group


def native(name='Look', key='i', owners='a'):
    row = group(key, name, *owners)
    return dict(row, sourceName=name, sourceHash=direct.fingerprint(row['members']))


class Bindings(unittest.TestCase):
    def setUp(self):
        self.scene = Item('stage')
        self.obj = {k: Item(k) for k in 'abc'}
        self.scene.objects = Objects(self.obj.values())
        self.data = SimpleNamespace(objects=self.scene.objects, scenes=[self.scene])
        self.ctx = SimpleNamespace(scene=self.scene)
        self.source = {'batch': 'one'}
        for obj in self.obj.values():
            setattr(obj, set_origins.MANIFEST, '')
        mods = patch.dict(sys.modules, bpy=SimpleNamespace(data=self.data), bmesh=SimpleNamespace())
        mods.start()
        self.addCleanup(mods.stop)
        self.addCleanup(quick_sets.clear_session)

    def seed(self, bookmarks=(), *, old=False, quick=()):
        payload = dict(quickSetsVersion=1, quickSets=list(quick))
        if not old:
            payload.update(isolateSetsVersion=1, isolateSets=list(bookmarks))
        self.assertEqual(set_bindings.install(self.ctx, payload, self.obj, self.source),
                         (len(quick), len(bookmarks), []))

    def capture(self, ids='abc', *, whole=False):
        data = dict(nodes=[])
        count = set_bindings.capture(self.ctx, data, self.obj, source=self.source,
                                     selected=set(ids), full_scene=whole)
        self.assertEqual(count, len(data.get('quickSets', ())))
        return data

    def test_no_old_manifest_or_capability(self):
        iso.edit(self.data, self.scene, 'CREATE', name='Local', members=[self.obj['a']])
        for mode in ('no manifest', 'quick sets only'):
            if mode == 'quick sets only':
                self.seed(old=True)
            self.assertEqual(self.capture('b'), dict(nodes=[]))
            result = self.capture('a')
            self.assertNotIn('isolateSets', result)
            self.assertIn('SOURCE_UNTRACKED', result['warnings'][0])
            self.assertIn('Local', result['warnings'][0])

    def test_empty_capable_manifest_can_add_first_bookmark(self):
        self.seed(quick=[native(key='q')])
        iso.edit(self.data, self.scene, 'CREATE', name='Look', members=[self.obj['b']])
        data = self.capture('b')
        self.assertEqual(data, dict(nodes=[], isolateSetsVersion=1,
                                    isolateSets=[group('', 'Look', 'b')]))
        data.update(fps=24, version=1, start=1, end=9)
        direct.validate(data, patch=True)
        with self.assertRaises(ValueError):
            direct.validate(data)
        for bad in (True, None, 2, 1.0):
            with self.assertRaises(ValueError):
                direct.validate(dict(data, isolateSetsVersion=bad), patch=True)

    def test_excluded_layer_does_not_expand_the_patch(self):
        self.seed([native()])
        self.assertEqual(self.capture('b', whole=True), dict(nodes=[]))
        token = iso.bookmarks(self.scene)[0][0]
        iso.edit(self.data, self.scene, 'RENAME', token=token, name='Outside')
        self.assertEqual(self.capture('b'), dict(nodes=[]))
        result = self.capture('b', whole=True)
        self.assertNotIn('isolateSets', result)
        self.assertIn('PARTIAL_SELECTION', result['warnings'][0])
        self.assertIn('Outside', result['warnings'][0])

    def test_repeated_import_keeps_uuid_until_explicit_revision(self):
        iso.edit(self.data, self.scene, 'CREATE', name='Look', members=[self.obj['c']])
        self.seed([native()], quick=[native(key='q', owners='b')])
        token, label, _ = iso.bookmarks(self.scene)[1]
        self.assertEqual(label, 'Look.001')
        self.assertEqual(self.capture('ab'), dict(nodes=[]))
        revised = iso.edit(self.data, self.scene, 'UPDATE', token=token, members=[self.obj['b']])
        self.assertNotEqual(revised, token)
        result = self.capture('ab')
        row, = result['isolateSets']
        self.assertEqual(row['name'], 'Look')
        self.assertEqual(row['id'], 'i')
        self.assertEqual(row['sourceHash'], native()['sourceHash'])
        self.assertNotIn('quickSets', result)

    def test_silent_replacement_requires_update(self):
        self.seed([native(owners='ab')])
        token = iso.bookmarks(self.scene)[0][0]
        setattr(self.obj['b'], iso.TAGS, '')
        setattr(self.obj['c'], iso.TAGS, token)
        iso.edit(self.data, self.scene, 'RENAME', token=token, name='Reread')
        result = self.capture(whole=True)
        self.assertNotIn('isolateSets', result)
        self.assertIn('MEMBERS_CHANGED', result['warnings'][0])
        self.assertEqual(self.capture('c')['warnings'], result['warnings'])
        iso.edit(self.data, self.scene, 'UPDATE', token=token, members=[self.obj['a'], self.obj['c']])
        row, = self.capture(whole=True)['isolateSets']
        self.assertEqual([m['id'] for m in row['members']], ['a', 'c'])
        self.assertEqual((row['name'], row['id']), ('Reread', 'i'))

    def test_unowned_groups_warn_only_in_full_patch(self):
        self.seed()
        iso.edit(self.data, self.scene, 'CREATE', name='Blank', members=[])
        iso.edit(self.data, self.scene, 'CREATE', name='Lost', members=[self.obj['a']])
        setattr(self.obj['a'], iso.TAGS, '')
        self.assertEqual(self.capture(), dict(nodes=[]))
        other = Item('elsewhere')
        self.scene.objects.append(other)
        iso.edit(self.data, self.scene, 'CREATE', name='Outside', members=[other])
        result = self.capture(whole=True)
        self.assertEqual(set(result), {'nodes', 'warnings'})
        self.assertEqual(len(result['warnings']), 2)
        self.assertIn('Blank  (EMPTY)', result['warnings'][0])
        self.assertIn('Lost  (INCOMPLETE)', result['warnings'][1])

    def test_deleted_bookmark_stays_at_source(self):
        self.seed([native()])
        token = iso.bookmarks(self.scene)[0][0]
        iso.edit(self.data, self.scene, 'DELETE', token=token)
        data = self.capture()
        self.assertNotIn('isolateSets', data)
        self.assertIn('SOURCE_SET_RETAINED', data['warnings'][0])
        self.assertIn('bookmark', data['warnings'][0])

    def test_tampering_cannot_downgrade_role_to_object(self):
        self.seed([native()])
        anchor = self.obj['a']
        prefix = set_origins.MANIFEST_PREFIX
        raw = getattr(anchor, set_origins.MANIFEST)
        value = json.loads(raw[len(prefix):])
        value['sets'][0]['kind'] = 'OBJECT'
        setattr(anchor, set_origins.MANIFEST, prefix + json.dumps(value))
        first = self.capture()
        self.assertTrue(first.get('warnings'))
        self.assertEqual(set(first), {'nodes', 'warnings'})
        self.source['quickSetManifest'] = direct.fingerprint(value)
        second = self.capture()
        self.assertIn('AMBIGUOUS_ORIGIN', second['warnings'][0])
        self.assertEqual(set(second), {'nodes', 'warnings'})


if __name__ == '__main__':
    unittest.main()
