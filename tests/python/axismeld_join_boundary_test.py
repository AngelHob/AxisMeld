# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline Join followed by another membership edit, or by unlinking into a second scene."""
import argparse
from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

parser = argparse.ArgumentParser(add_help=False)
parser.add_argument('--fixtures', type=Path, default=Path(__file__).resolve().parent)
args, rest = parser.parse_known_args()
fixtures = args.fixtures.resolve(strict=True)
sys.path[:0] = [str(fixtures), str(fixtures.parents[1] / 'scripts/modules')]
from axismeld_isolate_exchange_local_test import Item, Objects
from axismeld import component_join, component_partition, duplicate_identity, join_objects
from axismeld import quick_sets as quick, set_management as sets, set_origins, view_isolation as iso


class Attributes(list):
    active = None


class Object(Item):
    type = 'MESH'
    vertex_groups = ()
    use_fake_user = False

    def __init__(self, name, scene):
        super().__init__(name)
        self.users_scene = [scene]
        self.data = Item(name)
        self.data.vertices = self.data.edges = range(3)
        self.data.polygons = range(1)
        self.data.is_editmode = False
        self.data.attributes = Attributes()

    def get(self, key):
        return None


class Boundary(unittest.TestCase):
    def setUp(self):
        quick.clear_session()
        self.addCleanup(quick.clear_session)
        self.scene = Item('S')
        self.a, self.b = (Object(k, self.scene) for k in 'AB')
        self.scene.objects = Objects([self.a, self.b])
        self.data = NS(objects=Objects(self.scene.objects), scenes=[self.scene])
        self.enterContext(patch.dict(sys.modules, bpy=NS(context=NS(scene=self.scene), data=self.data)))

    def add(self, name):
        obj = Object(name, self.scene)
        self.scene.objects.append(obj)
        self.data.objects.append(obj)
        return obj

    def save_fields(self):
        # Blender history restores fields and the same IDs. Python pins are not RNA.
        fields = [(self.scene, k, getattr(self.scene, k)) for k in (quick.SETS, set_origins.OBJECT_LINKS)]
        fields.extend((obj, quick.TAGS, getattr(obj, quick.TAGS)) for obj in self.scene.objects)
        return list(self.scene.objects), fields

    def restore(self, snapshot):
        objects, fields = snapshot
        self.scene.objects[:] = self.data.objects[:] = objects
        sets.replace(fields)

    def finish(self, plan):
        changes, pins = join_objects.finish(self.data, self.scene, self.a, plan)
        sets.publish(changes, staged={})
        quick._known.update(pins)

    def join(self, other):
        plan = join_objects.prepare(self.data, self.scene, (self.a, other))
        self.scene.objects.remove(other)
        self.data.objects.remove(other)
        self.finish(plan)

    def verify(self, objects):
        (token, name, labels), = quick.rows(self.scene)
        self.assertEqual(name, 'Pair')
        self.assertEqual(set_origins.object_links(self.scene), {token: self.origin})
        self.assertEqual(len(labels), len(objects))
        self.assertNotIn(None, labels)
        self.assertEqual(quick.members(self.scene, token), objects)

    def history(self, separate):
        self.origin = quick.edit(self.data, self.scene, 'CREATE', name='Pair', members=[self.a, self.b])
        sets.replace(set_origins.link_objects(self.scene, [self.origin]))
        before = self.save_fields()
        self.join(self.b)
        self.verify((self.a,))
        shrunk = self.save_fields()
        new = self.add('D')
        setattr(new, quick.TAGS, getattr(self.a, quick.TAGS))
        if separate:
            self.assertTrue(component_partition.finish(self.a, [new]))
        else:
            duplicate_identity.apply(self.data, self.scene, [(self.a, new)], linked=False, maya=True)
        self.verify((self.a, new))
        expanded = self.save_fields()
        self.join(new)
        self.verify((self.a,))
        for state, wanted in ((expanded, (self.a, new)), (shrunk, (self.a,)),
                              (before, (self.a, self.b)), (shrunk, (self.a,)), (expanded, (self.a, new))):
            self.restore(state)
            quick.checkpoint([self.scene], saving=True)
            self.verify(wanted)
            if len(wanted) > 1:
                self.assertTrue(join_objects.prepare(self.data, self.scene, wanted))

    def test_join_duplicate_join_undo(self):
        self.history(False)

    def test_join_separate_join_undo(self):
        self.history(True)

    def shared(self, *, remove_c, only_bookmark=False):
        c = self.add('C')
        other = Item('T')
        other.objects = Objects([self.b])
        self.b.users_scene.append(other)
        self.data.scenes.append(other)
        if not only_bookmark:
            quick.edit(self.data, self.scene, 'CREATE', name='Group', members=self.scene.objects)
        iso.edit(self.data, self.scene, 'CREATE', name='View', members=self.scene.objects)
        external = quick.edit(self.data, other, 'CREATE', name='Other', members=[self.b])
        iso.edit(self.data, other, 'CREATE', name='Other view', members=[self.b])

        def external_state():
            return (getattr(other, quick.SETS), getattr(other, iso.BOOKMARKS), getattr(self.b, quick.TAGS),
                    getattr(self.b, iso.TAGS), quick.members(other, external))

        before = external_state()
        inputs = (self.a, self.b, c) if remove_c else (self.a, self.b)
        flat = [n for i in range(len(inputs)+1) for n in (3*i, 3*i, i)]
        initial = self.save_fields()
        known = deepcopy(quick._known)
        try:
            component_join._prepare(self.data, self.scene, inputs, flat)
        except ValueError as exc:
            self.assertIn(str(exc), ('SHARED', 'JOIN_MEMBERS'))
            self.assertEqual(initial, self.save_fields())
            self.assertEqual(known, quick._known)
            self.assertEqual(before, external_state())
            return
        plan = join_objects.prepare(self.data, self.scene, inputs)
        self.scene.objects.remove(self.b)
        self.b.users_scene.remove(self.scene)
        if remove_c:
            self.scene.objects.remove(c)
            self.data.objects.remove(c)
        self.finish(plan)
        self.assertEqual(before, external_state())
        current = (self.a,) if remove_c else (self.a, c)
        if not only_bookmark:
            (token, _, _), = quick.rows(self.scene)
            self.assertEqual(quick.members(self.scene, token), current)
        (mark, _, count), = iso.bookmarks(self.scene)
        self.assertEqual(count, len(current))
        self.assertEqual(tuple(o for o in self.scene.objects if mark in getattr(o, iso.TAGS).split()), current)

    def test_unlink_only(self):
        self.shared(remove_c=False)

    def test_unlink_and_delete(self):
        self.shared(remove_c=True)

    def test_bookmark_only(self):
        self.shared(remove_c=True, only_bookmark=True)


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0], *rest])
