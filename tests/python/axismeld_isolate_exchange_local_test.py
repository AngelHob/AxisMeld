# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Ordinary Python. Use real directories and transactions, no viewport or host."""
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld'


def group(uid, name, *members):
    return dict(id=uid, name=name, members=[dict(id=k, domain='OBJECT', items=[]) for k in members])


class Item:
    is_editable = True
    library = override_library = None
    type = 'EMPTY'
    instance_type = 'NONE'
    is_from_instancer = is_evaluated = False
    axismeld_quick_sets = axismeld_quick_members = axismeld_quick_origins = ''
    axismeld_isolate_tags = axismeld_isolate_bookmarks = ''
    fail = None

    def __init__(self, name):
        self.name = name
        self.session_uid = id(self)

    def __setattr__(self, key, value):
        if key == self.fail:
            raise RuntimeError('write failed')
        super().__setattr__(key, value)

    def property_unset(self, key):
        if key == self.fail:
            raise RuntimeError('write failed')
        vars(self).pop(key, None)


class Objects(list):
    def get(self, name):
        return next((obj for obj in self if obj.name == name), None)


class LocalIsolation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Optionally overlay only the two candidate files on an unchanged checkout.
        import axismeld
        base = Path(axismeld.__file__).parent
        packages = {}
        for suffix, path in (('', ROOT), ('.exchange', ROOT / 'exchange')):
            key = '_isolate_test' + suffix
            package = packages[key] = ModuleType(key)
            package.__path__ = [str(path), str(base / path.name if suffix else base)]
        modules = patch.dict(sys.modules, packages)
        modules.start()
        cls.addClassCleanup(modules.stop)
        from _isolate_test.exchange import set_members
        cls.api = set_members
        cls.iso = set_members.isolation
        assert Path(cls.iso.__file__).resolve() == ROOT / 'view_isolation.py'
        assert Path(cls.api.__file__).resolve() == ROOT / 'exchange/set_members.py'

    def setUp(self):
        self.scene = Item('scene')
        self.mapping = {k: Item(k) for k in 'abc'}
        self.objects = self.scene.objects = Objects(self.mapping.values())
        self.data = SimpleNamespace(objects=self.objects, scenes=[self.scene])
        self.ctx = SimpleNamespace(scene=self.scene)
        self.payload = dict(quickSetsVersion=1, quickSets=[group('q', 'Shared', 'b')],
                            isolateSetsVersion=1, isolateSets=[group('i', 'Shared', 'a', 'b')])
        mocks = patch.dict(sys.modules, bpy=SimpleNamespace(data=self.data), bmesh=SimpleNamespace())
        mocks.start()
        self.addCleanup(mocks.stop)
        self.addCleanup(self.api.objects.clear_session)

    def state(self):
        return (self.scene.axismeld_quick_sets, self.scene.axismeld_isolate_bookmarks,
                self.scene.axismeld_quick_origins, dict(self.api.objects._known),
                [(o.axismeld_quick_members, o.axismeld_isolate_tags) for o in self.objects])

    def seed(self):
        (quick, isolated), warnings = self.api.install(self.ctx, self.payload, self.mapping)
        self.assertFalse(warnings)
        self.assertEqual((quick['kind'], isolated['kind']), ('OBJECT', 'ISOLATE'))
        return quick['token'], isolated['token']

    def test_capture_and_revision(self):
        q, i = self.seed()
        self.mapping['b'].hide_viewport = True
        before = self.state()
        pairs = self.api.capture(self.ctx, {}, self.mapping)
        self.assertEqual([g for _, g in pairs], [group('', 'Shared', 'b'), group('', 'Shared', 'a', 'b')])
        self.assertEqual(self.state(), before)
        new = self.iso.edit(self.data, self.scene, 'UPDATE', token=i, members=[self.mapping['c']])
        self.iso.edit(self.data, self.scene, 'RENAME', token=new, name='Changed')
        q2 = self.api.objects.edit(self.data, self.scene, 'UPDATE', token=q, members=[self.mapping['a']])
        self.assertEqual(self.api.set_origins.object_links(self.scene), {new: i, q2: q})
        self.api.objects.edit(self.data, self.scene, 'DELETE', token=q2)
        (binding, wire), = self.api.capture(self.ctx, {}, self.mapping, tokens=[('ISOLATE', new)])
        self.assertEqual((binding['origin'], binding['token']), (i, new))
        self.assertEqual(wire, group('', 'Changed', 'c'))
        self.iso.edit(self.data, self.scene, 'DELETE', token=new)
        self.assertFalse(self.api.set_origins.object_links(self.scene))

    def test_import_and_revision_rollback(self):
        self.scene.fail = 'axismeld_quick_origins'
        original = self.state()
        with self.assertRaisesRegex(RuntimeError, 'write failed'):
            self.seed()
        self.assertEqual(original, self.state())
        self.scene.fail = None
        _, i = self.seed()
        self.scene.fail = 'axismeld_isolate_bookmarks'
        original = self.state()
        for action in ('UPDATE', 'DELETE'):
            with self.assertRaisesRegex(RuntimeError, 'write failed'):
                self.iso.edit(self.data, self.scene, action, token=i, members=[self.mapping['c']])
            self.assertEqual(original, self.state())

    def test_invalid(self):
        for version in (True, 2, None):
            with self.assertRaisesRegex(ValueError, 'VERSION'):
                self.api.install(self.ctx, dict(self.payload, isolateSetsVersion=version), self.mapping)
        wrong = group('d', 'Component', 'a')
        wrong['members'][0].update(domain='POINT', items=[0])
        bad = [group('u', 'Unknown', 'a', 'x'), wrong, group('r', 'Repeated', 'a', 'a'), group('e', 'Empty')]
        bindings, problems = self.api.install(self.ctx, dict(isolateSetsVersion=1, isolateSets=bad), self.mapping)
        self.assertFalse(bindings)
        self.assertEqual([row['kind'] for row in problems], ['ISOLATE'] * 4)
        self.assertEqual([row['reason'] for row in problems],
                         ['MISSING_OBJECT', 'ISOLATE_DOMAIN', 'DUPLICATE_MEMBER', 'EMPTY'])
        self.assertFalse(self.iso.bookmarks(self.scene))

    def test_copy_and_partial_scope(self):
        _, token = self.seed()
        self.mapping['c'].axismeld_isolate_tags = token
        wanted = [('ISOLATE', token)]
        (_, wire), = self.api.capture(self.ctx, {}, self.mapping, tokens=wanted)
        self.assertEqual(wire, group('', 'Shared', 'a', 'b', 'c'))
        with self.assertRaisesRegex(ValueError, 'PARTIAL'):
            self.api.capture(self.ctx, {}, {'a': self.mapping['a']}, tokens=wanted)
        self.mapping['c'].axismeld_isolate_tags = token + ' ' + token
        with self.assertRaisesRegex(ValueError, 'DATA'):
            self.api.capture(self.ctx, {}, self.mapping, tokens=wanted)
        self.mapping['c'].axismeld_isolate_tags = ''
        self.mapping['b'].axismeld_isolate_tags = ''
        with self.assertRaisesRegex(ValueError, 'INCOMPLETE'):
            self.api.capture(self.ctx, {}, self.mapping, tokens=wanted)

    def test_shared_scene(self):
        _, token = self.seed()
        other = Item('copy')
        other.axismeld_isolate_bookmarks = self.scene.axismeld_isolate_bookmarks
        other.axismeld_quick_origins = self.scene.axismeld_quick_origins
        self.data.scenes.append(other)
        new = self.iso.edit(self.data, self.scene, 'UPDATE', token=token, members=[self.mapping['c']])
        self.assertEqual(self.mapping['a'].axismeld_isolate_tags, token)
        with self.assertRaisesRegex(ValueError, 'AMBIGUOUS_ORIGIN'):
            self.api.capture(self.ctx, {}, self.mapping, tokens=[('ISOLATE', new)])

    def test_empty_and_deleted(self):
        self.iso.edit(self.data, self.scene, 'CREATE', name='Empty')
        self.iso.edit(self.data, self.scene, 'CREATE', name='Deleted', members=[self.mapping['a']])
        self.mapping['a'].axismeld_isolate_tags = ''
        self.assertFalse(self.api.capture(self.ctx, {}, self.mapping))
        warnings = []
        self.assertFalse(self.api.capture(self.ctx, {}, self.mapping, full_scene=True, warnings=warnings))
        self.assertEqual([w['reason'] for w in warnings], ['EMPTY', 'INCOMPLETE'])

    def test_same_name_across_batches(self):
        self.seed()
        (_, isolated), warnings = self.api.install(self.ctx, self.payload, self.mapping)
        self.assertFalse(warnings)
        self.assertEqual(isolated['name'], 'Shared.001')
        self.assertEqual(len(self.api.set_origins.object_links(self.scene)), 4)

    def test_legacy_label_does_not_rename_source(self):
        from axismeld.exchange import direct
        with patch.dict(sys.modules, {'_isolate_test.exchange.direct': direct}):
            from _isolate_test.exchange import set_bindings

        scene = self.scene
        old = self.iso.edit(self.data, scene, 'CREATE', name='Shared', members=[self.mapping['c']])
        scene.axismeld_isolate_bookmarks = scene.axismeld_isolate_bookmarks.replace('"Shared"', '" Shared "')
        anchor = self.mapping['a']
        anchor.axismeld_quick_manifest = ''
        source = dict(batch='batch')
        for entry in self.payload['quickSets'] + self.payload['isolateSets']:
            entry.update(sourceName=entry['name'], sourceHash=direct.fingerprint(entry['members']))
        result = set_bindings.install(self.ctx, self.payload, self.mapping, source)
        self.assertEqual(result, (1, 1, []))
        (original, imported) = self.iso.bookmarks(scene)
        self.assertEqual(original, (old, ' Shared ', 1))
        token, label, count = imported
        self.assertEqual((label, count), ('Shared.001', 2))
        manifest = anchor.axismeld_quick_manifest
        before = self.state()
        fresh = {}
        set_bindings.capture(self.ctx, fresh, self.mapping, full_scene=True)
        self.assertEqual(fresh['isolateSets'], [group('', 'Shared.001', 'a', 'b')])
        self.assertEqual(fresh['quickSets'], [group('', 'Shared', 'b')])
        self.assertIn(' Shared ', fresh['warnings'][0])
        self.assertIn('(NAME)', fresh['warnings'][0])

        def capture():
            changes = {}
            set_bindings.capture(self.ctx, changes, self.mapping, source=source,
                                 selected=set(self.mapping), full_scene=True)
            self.assertIn('(NAME)', changes['warnings'][0])
            self.assertEqual(anchor.axismeld_quick_manifest, manifest)
            return changes

        self.assertNotIn('isolateSets', capture())
        self.assertEqual(self.state(), before)
        new = self.iso.edit(self.data, scene, 'UPDATE', token=token, members=[self.mapping['a']])
        self.assertEqual(self.api.set_origins.object_links(scene)[new], token)
        expected = dict(self.payload['isolateSets'][0], members=group('', 'Shared', 'a')['members'])
        self.assertEqual(capture()['isolateSets'], [expected])
        self.assertEqual(self.iso.bookmarks(scene)[0], original)
        scene.axismeld_isolate_bookmarks = scene.axismeld_isolate_bookmarks.replace('"Shared.001"', '" Shared.001 "')
        before = self.state()
        refused = capture()
        self.assertNotIn('isolateSets', refused)
        self.assertTrue(any(' Shared.001 ' in w and '(NAME)' in w for w in refused['warnings']))
        self.assertTrue(any('(SOURCE_SET_RETAINED)' in w for w in refused['warnings']))
        self.assertEqual(self.state(), before)


if __name__ == '__main__':
    sys.path.insert(0, str(ROOT.parent))
    unittest.main()
