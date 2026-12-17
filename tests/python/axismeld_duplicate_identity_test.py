# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""No Blender or external scene required. Model only explicit native pairs."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import duplicate_identity as identity, quick_sets as quick, set_origins, view_isolation as iso
from axismeld.exchange import direct


class Item:
    library = override_library = None
    is_editable = True
    axismeld_quick_members = axismeld_quick_sets = axismeld_quick_manifest = ''
    axismeld_isolate_tags = axismeld_isolate_bookmarks = ''

    def __init__(self, name):
        self.name = name
        self.session_uid = id(self)
        self.properties = {}
        self.data = object()
        self.local = object()
        self.axismeld_component_sets = 'AMCS1:unchanged'

    def get(self, key):
        return self.properties.get(key)

    def __delitem__(self, key):
        del self.properties[key]

    def property_unset(self, key):
        delattr(self, key)

    def duplicate(self):
        copy = Item(self.name + '.001')
        vars(copy).update(vars(self), name=copy.name, session_uid=copy.session_uid,
                          properties=self.properties.copy())
        return copy


def receipt(original, *, anchor=True):
    node = dict(name='A', type='EMPTY', parent=None, matrix=[1] * 16)
    tag = dict(version=1, source='unreadable.max', batch='1' * 32, sha='2' * 64,
               members='3' * 64, id='1', fields=direct.fields(node, {}), fps=24, frames=[0, 20])
    if anchor:
        manifest = dict(version=1, batch=tag['batch'], sets=[], maxSetsVersion=1)
        tag['quickSetManifest'] = direct.fingerprint(manifest)
        setattr(original, set_origins.MANIFEST, set_origins.MANIFEST_PREFIX + json.dumps(manifest))
    original.properties[direct.TAG] = json.dumps(tag)


class Tests(unittest.TestCase):
    def setUp(self):
        quick.clear_session()
        self.addCleanup(quick.clear_session)
        self.scene = Item('Scene')
        self.a, self.b = Item('A'), Item('B')
        self.scene.objects = [self.a, self.b]
        self.data = SimpleNamespace(scenes=[self.scene], objects=self.scene.objects)

    def groups(self):
        members = [self.b, self.a]
        self.token = quick.edit(self.data, self.scene, 'CREATE', name='same', members=members)
        self.book = iso.edit(self.data, self.scene, 'CREATE', name='same', members=members)

    def dup(self, obj):
        copy = obj.duplicate()
        self.scene.objects.append(copy)
        return copy

    def apply(self, *pairs, linked=False, maya=True):
        return identity.apply(self.data, self.scene, pairs, linked=linked, maya=maya)

    def test_source_anchor_and_legacy(self):
        receipt(self.a)
        receipt(self.b, anchor=False)
        raw = self.a.get(direct.TAG)
        manifest = getattr(self.a, set_origins.MANIFEST)
        a, b = self.dup(self.a), self.dup(self.b)
        self.assertEqual(self.apply((self.a, a), (self.b, b), maya=False), (2, 0, 0))
        self.assertEqual(self.a.get(direct.TAG), raw)
        self.assertEqual(getattr(self.a, set_origins.MANIFEST), manifest)
        self.assertFalse(getattr(a, set_origins.MANIFEST))
        self.scene.objects.remove(self.a)
        for obj in (a, b):
            self.assertNotIn(direct.TAG, obj.properties)

    def test_unrecognized_user_properties(self):
        receipt(self.a)
        raw = self.a.get(direct.TAG)
        for value in (123, 'text', '{"version":1}', raw[:-1] + ',"version":1}',
                      raw[:-1] + ',"custom":0}', raw.replace('"fps": 24', '"fps": false')):
            self.a.properties[direct.TAG] = value
            copy = self.dup(self.a)
            self.assertEqual(self.apply((self.a, copy)), (0, 0, 0))
            self.assertEqual(copy.get(direct.TAG), value)
            self.assertEqual(copy.axismeld_quick_manifest, self.a.axismeld_quick_manifest)
        self.a.properties[direct.TAG] = raw
        for value in ('user', 'AMQM1:{}', self.a.axismeld_quick_manifest.replace('[]', '[1]')):
            self.a.axismeld_quick_manifest = value
            copy = self.dup(self.a)
            self.assertEqual(self.apply((self.a, copy)), (1, 0, 0))
            self.assertEqual(copy.axismeld_quick_manifest, value)

    def test_explicit_instance(self):
        self.groups()
        receipt(self.a)
        copy = self.dup(self.a)
        self.assertEqual(self.apply((self.a, copy), linked=True), (1, 0, 2))
        self.assertEqual(quick.members(self.scene, self.token), (self.b, self.a))
        self.assertFalse(copy.axismeld_isolate_tags or copy.axismeld_quick_members)
        self.assertEqual(self.a.axismeld_isolate_tags, self.book)
        self.assertIs(copy.data, self.a.data)
        self.assertIs(copy.local, self.a.local)
        self.assertEqual(copy.axismeld_component_sets, self.a.axismeld_component_sets)
        fresh = quick.edit(self.data, self.scene, 'ADD', token=self.token, members=[copy])
        self.assertEqual(quick.members(self.scene, fresh), (self.b, self.a, copy))

    def test_append_in_saved_order_and_reopen(self):
        self.groups()
        a, b = self.dup(self.a), self.dup(self.b)
        self.assertEqual(self.apply((self.a, a), (self.b, b)), (0, 2, 0))
        expected = (self.b, self.a, b, a)
        self.assertEqual(quick.members(self.scene, self.token), expected)
        self.assertTrue(all(obj.axismeld_isolate_tags == self.book for obj in expected))
        quick.checkpoint([self.scene], saving=True)
        quick.clear_session()
        self.assertEqual(quick.members(self.scene, self.token), expected)

    def test_native_layout_linked(self):
        self.groups()
        self.a.name = 'Renamed'
        copy = self.dup(self.a)
        copy.name = 'A'
        self.assertEqual(self.apply((self.a, copy), linked=True, maya=False), (0, 1, 0))
        self.assertEqual(quick.members(self.scene, self.token), (self.b, self.a, copy))
        self.assertEqual(copy.axismeld_isolate_tags, self.book)

    def test_shared_collection_and_scene_copy(self):
        self.groups()
        other = Item('Other')
        other.objects = self.scene.objects
        other.axismeld_quick_sets = self.scene.axismeld_quick_sets
        self.data.scenes.append(other)
        copy = self.dup(self.a)
        self.assertEqual(self.apply((self.a, copy)), (0, 0, 1))
        for scene in self.data.scenes:
            self.assertEqual(quick.members(scene, self.token), (self.b, self.a))

    def test_stale_or_ambiguous(self):
        self.groups()
        receipt(self.a)
        self.dup(self.a)
        copy = self.dup(self.a)
        old = self.scene.axismeld_quick_sets
        self.assertEqual(self.apply((self.a, copy)), (1, 0, 0))
        self.assertEqual(self.scene.axismeld_quick_sets, old)
        with self.assertRaisesRegex(quick.SetError, 'AMBIGUOUS'):
            quick.members(self.scene, self.token)

    def test_no_self_or_chain(self):
        receipt(self.a)
        for pairs in (((self.a, self.a),), ((self.a, self.b), (self.b, self.a))):
            with self.assertRaises(ValueError):
                self.apply(*pairs)
            self.assertTrue(self.a.get(direct.TAG))


if __name__ == '__main__':
    unittest.main()
