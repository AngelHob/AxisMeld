# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ordinary Python coverage for Max object-set scope, receipts and Maya coexistence."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import quick_sets, set_origins, view_isolation
from axismeld.exchange import direct, set_bindings, set_members
from axismeld_isolate_exchange_local_test import Item, Objects, group


def native(label='Named 组', handles=('2', '10')):
    # Hash native order separately from canonical wire ordering.
    uid = 'max-set:' + direct.fingerprint([label, handles])
    row = group(uid, label, *sorted(handles))
    return dict(row, sourceName=label, sourceHash=direct.fingerprint(row['members']))


class MaxObjectSets(unittest.TestCase):
    def setUp(self):
        self.scene = Item('Scene')
        self.scene.objects = Objects()
        self.data = SimpleNamespace(objects=self.scene.objects, scenes=[self.scene])
        self.context = SimpleNamespace(scene=self.scene)
        self.mapping = self.make_objects('BatchA')
        self.source = dict(batch='one')
        modules = patch.dict(sys.modules, bpy=SimpleNamespace(data=self.data), bmesh=SimpleNamespace())
        modules.start()
        self.addCleanup(modules.stop)
        self.addCleanup(quick_sets.clear_session)

    def make_objects(self, prefix):
        mapping = {uid: Item(prefix + uid) for uid in ('2', '10', '3')}
        for obj in mapping.values():
            setattr(obj, set_origins.MANIFEST, '')
            obj.type, obj.data = 'MESH', object()
            obj.axismeld_component_sets = ''
        self.scene.objects.extend(mapping.values())
        return mapping

    def install(self, *rows, mapping=None, source=None):
        result = set_bindings.install(self.context, dict(quickSetsVersion=1, quickSets=list(rows)),
                                      self.mapping if mapping is None else mapping,
                                      self.source if source is None else source, objects_only=True)
        self.assertEqual(result, (len(rows), 0, []))

    def test_reference_bound_without_quick_sets(self):
        stamp = dict(version=1, host='MAX', count=2, loaded=2, verified=True, digest='a' * 64)
        result = set_bindings.install(self.context, dict(referenceStamp=stamp),
                                      self.mapping, self.source, objects_only=True)
        self.assertEqual(result, (0, 0, []))
        self.assertEqual(set_bindings.reference_stamp(self.mapping, self.source), stamp)
        self.assertEqual(self.capture(), dict(nodes=[]))
        self.assertIsNone(set_bindings.reference_stamp(self.mapping, dict(batch='old')))
        anchor = self.mapping[min(self.mapping)]
        raw = getattr(anchor, set_origins.MANIFEST)
        setattr(anchor, set_origins.MANIFEST, raw.replace('a' * 64, 'b' * 64))
        with self.assertRaises(ValueError):
            set_bindings.reference_stamp(self.mapping, self.source)
        setattr(anchor, set_origins.MANIFEST, '')
        with self.assertRaises(ValueError):
            set_bindings.reference_stamp(self.mapping, self.source)

    def capture(self, selected=None, *, whole=False, source=None, mapping=None):
        mapping = self.mapping if mapping is None else mapping
        data = dict(nodes=[])
        count = set_bindings.capture(self.context, data, mapping, source=self.source if source is None else source,
                                     selected=set(mapping if selected is None else selected),
                                     full_scene=whole, objects_only=True)
        self.assertEqual(count, len(data.get('quickSets', ())))
        self.assertFalse({'quickSetMeshes', 'isolateSets', 'isolateSetsVersion'}.intersection(data))
        direct.validate_max_sets(data, patch=True)
        return data

    def edit(self, action, token='', name='', owners=()):
        return quick_sets.edit(self.data, self.scene, action, token=token, name=name,
                               members=[self.mapping[uid] for uid in owners])

    def skipped(self, result, code):
        self.assertNotIn('quickSets', result)
        self.assertTrue(any(code in w for w in result['warnings']), result)

    def test_legacy_and_explicitly_empty_catalog_are_distinct(self):
        legacy = self.source.copy()
        self.assertEqual(self.capture(), dict(nodes=[]))
        self.edit('CREATE', name='Local', owners=['2'])
        self.assertEqual(self.capture(['3']), dict(nodes=[]))
        self.skipped(self.capture(['2']), 'SOURCE_UNTRACKED')
        self.install()
        self.assertEqual(self.capture(['2'])['quickSets'], [group('', 'Local', '2')])
        self.skipped(self.capture(['2'], source=legacy), 'SOURCE_UNTRACKED')

    def test_second_import_does_not_target_first_batch(self):
        row = native()
        self.install(row)
        second, receipt = self.make_objects('BatchB'), dict(batch='two')
        self.install(row, mapping=second, source=receipt)
        first, later = quick_sets.rows(self.scene)
        self.assertNotEqual(first[0], later[0])
        self.assertEqual(later[1], row['name'] + '.001')
        self.assertEqual(self.capture(mapping=second, source=receipt), dict(nodes=[]))
        revised = quick_sets.edit(self.data, self.scene, 'UPDATE', token=later[0], members=[second['3']])
        self.assertEqual(set_origins.object_links(self.scene)[revised], later[0])
        self.assertEqual(self.capture(), dict(nodes=[]))
        new = self.capture(mapping=second, source=receipt)
        self.assertEqual(new['quickSets'], [dict(row, members=group('', '', '3')['members'])])
        self.assertNotIn('quickSets', self.capture(mapping=second, source=self.source))

    def test_old_and_new_owners_must_be_selected_including_hidden(self):
        row = native()
        self.install(row)
        self.mapping['10'].hide_viewport = True
        self.edit('UPDATE', token=quick_sets.rows(self.scene)[0][0], owners=['2', '3'])
        for scope in (['2', '3'], ['10', '2'], ['3'], ['10']):
            self.skipped(self.capture(scope), 'PARTIAL_SELECTION')
        self.assertEqual(self.capture()['quickSets'], [dict(row, members=group('', '', '2', '3')['members'])])

    def test_shared_mesh_object_identity_and_maya_instance_policy(self):
        self.mapping['3'].data = self.mapping['2'].data
        self.edit('CREATE', name='One transform', owners=['2'])
        data = {}
        self.assertEqual(set_bindings.capture(self.context, data, self.mapping, objects_only=True), 1, data)
        self.assertEqual(data['quickSets'], [group('', 'One transform', '2')])
        maya = {}
        self.assertEqual(set_bindings.capture(self.context, maya, self.mapping), 1, maya)
        self.assertEqual(maya['quickSets'], [group('', 'One transform', '2')])

    def test_distinct_handles_cannot_share_one_object(self):
        self.install()
        self.edit('CREATE', name='First', owners=['2'])
        duplicate = dict(self.mapping, extra=self.mapping['2'])
        self.skipped(self.capture(mapping=duplicate), 'INSTANCE')

    def test_unsupported_directories_do_not_shadow_object_set_or_solve_mesh(self):
        self.install()
        owner = self.mapping['2']
        owner.axismeld_component_sets = 'AMCS1:corrupt'
        view_isolation.edit(self.data, self.scene, 'CREATE', name='Same', members=[owner])
        self.edit('CREATE', name='Same', owners=['2'])
        with patch.object(set_members.components, '_read', side_effect=AssertionError('component decode')), \
                patch.object(set_members, '_snapshots', side_effect=AssertionError('mesh scan')):
            self.assertEqual(self.capture(['3']), dict(nodes=[]))
            out = self.capture(['2'])
        self.assertEqual(out['quickSets'], [group('', 'Same', '2')])
        for reason in ('MAX_COMPONENT_UNSUPPORTED', 'MAX_ISOLATE_UNSUPPORTED'):
            self.assertTrue(any(reason in w for w in out['warnings']))

    def test_lost_link_does_not_turn_renamed_import_into_new_group(self):
        self.install(native())
        token = quick_sets.rows(self.scene)[0][0]
        self.edit('RENAME', token, 'Local rename')
        setattr(self.scene, set_origins.OBJECT_LINKS, '')
        self.skipped(self.capture(), 'AMBIGUOUS_ORIGIN')

    def test_forked_scene_and_unchanged_token_cannot_redirect_members(self):
        self.install(native())
        token = quick_sets.rows(self.scene)[0][0]
        other = Item('Copied scene')
        other.axismeld_quick_origins = 'AMQO1:' + json.dumps([['a'*32, token]])
        self.data.scenes.append(other)
        self.edit('RENAME', token, 'Fork')
        self.skipped(self.capture(), 'AMBIGUOUS_ORIGIN')
        self.data.scenes.remove(other)
        # Reopening a damaged scene can repin a plausible but swapped owner.
        a, b = self.mapping['2'], self.mapping['3']
        b.axismeld_quick_members, a.axismeld_quick_members = a.axismeld_quick_members, ''
        quick_sets.clear_session()
        self.skipped(self.capture(), 'MEMBERS_CHANGED')

    def test_deleted_import_and_new_namesake_do_not_replace_source(self):
        row = native()
        self.install(row)
        self.edit('DELETE', quick_sets.rows(self.scene)[0][0])
        self.edit('CREATE', name=row['name'], owners=['3'])
        out = self.capture()
        self.skipped(out, 'SOURCE_NAME_CONFLICT')
        self.skipped(out, 'SOURCE_SET_RETAINED')

    def test_transaction_rolls_back_overlapping_groups(self):
        self.scene.fail = set_origins.OBJECT_LINKS
        with self.assertRaises(RuntimeError):
            self.install(native('Upper'), native('upper', ('3', '2')))
        self.assertFalse(quick_sets.rows(self.scene))
        self.assertFalse(set_origins.object_links(self.scene))
        self.assertTrue(all(not obj.axismeld_quick_members for obj in self.mapping.values()))
        self.assertNotIn('quickSetManifest', self.source)

    def test_wire_type_and_fingerprints_before_import(self):
        row = native()
        members = row['members']
        for bad in (dict(row, id='maya-id'), dict(row, sourceHash='0'*64),
                    dict(row, members=members[::-1]), dict(row, members=members[:1]*2),
                    dict(row, members=[dict(members[0], domain='FACE', items=[0])])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.install(bad)
        self.assertFalse(quick_sets.rows(self.scene))
        for extra in (dict(isolateSetsVersion=1, isolateSets=[]), dict(quickSetMeshes={})):
            with self.assertRaises(ValueError):
                direct.validate_max_sets(extra, patch=True)
        self.install(native('Upper'), native('upper'))
        self.assertEqual(self.capture(), dict(nodes=[]))

    def test_maya_default_roles_and_foreign_manifest(self):
        a, b = dict(native('Look'), id='maya-q'), dict(native('Look', ('3',)), id='maya-i')
        payload = dict(quickSetsVersion=1, quickSets=[a], isolateSetsVersion=1, isolateSets=[b])
        self.assertEqual(set_bindings.install(self.context, payload, self.mapping, self.source), (1, 1, []))
        data = {}
        self.assertEqual(set_bindings.capture(self.context, data, self.mapping), 1)
        self.assertEqual(data['quickSets'], [group('', 'Look', '10', '2')])
        self.assertEqual(data['isolateSets'], [group('', 'Look', '3')])
        self.assertNotIn('quickSets', self.capture())


if __name__ == '__main__':
    unittest.main()
