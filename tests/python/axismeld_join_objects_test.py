# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Whole-object Join membership planning, without Blender."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest

ROOT = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser(add_help=False)
parser.add_argument('--modules', type=Path, default=ROOT / 'scripts/modules')
args, rest = parser.parse_known_args()
sys.path.insert(0, str(args.modules.resolve(strict=True)))
import axismeld
axismeld.__path__.insert(0, str(ROOT / 'scripts/modules/axismeld'))
from axismeld import join_objects as join, quick_sets as quick, set_management as sets
from axismeld import set_origins as origins, view_isolation as iso


class Item:
    library = override_library = None
    is_editable = True
    axismeld_quick_sets = axismeld_quick_members = axismeld_quick_origins = ''
    axismeld_isolate_tags = axismeld_isolate_bookmarks = ''
    type = 'MESH'

    def __init__(self, name):
        self.name, self.session_uid = name, id(self)

    def property_unset(self, key):
        vars(self).pop(key, None)


class Tests(unittest.TestCase):
    def setUp(self):
        quick.clear_session()
        self.addCleanup(quick.clear_session)
        self.scene = Item('Scene')
        self.scene.objects = [Item(n) for n in 'ABC']
        self.a, self.b, self.c = self.scene.objects
        self.data = NS(objects=self.scene.objects, scenes=[self.scene])
        self.tokens, self.marks = {}, {}
        for label in ('A', 'B', 'AB', 'BC', 'ABC'):
            members = [o for o in self.data.objects if o.name in label]
            self.tokens[label] = quick.edit(self.data, self.scene, 'CREATE', name=label, members=members)
            self.marks[label] = iso.edit(self.data, self.scene, 'CREATE', name=label, members=members)
        sets.replace(origins.link_objects(self.scene, [*self.tokens.values(), *self.marks.values()]))

    def state(self):
        return [(o, key, getattr(o, key)) for o in [self.scene, self.a, self.b, self.c]
                for key in (quick.SETS, quick.TAGS, origins.OBJECT_LINKS, iso.TAGS, iso.BOOKMARKS)]

    def plan(self, active, *others):
        plan = join.prepare(self.data, self.scene, (active, *others))
        return json.loads(json.dumps(plan))

    def apply(self, active, *deleted):
        original = self.state()
        pins_before = deepcopy(quick._known)
        plan = self.plan(active, *deleted)
        for obj in deleted:
            self.data.objects.remove(obj)
        changes, pins = join.finish(self.data, self.scene, active, plan)
        self.assertEqual(original, self.state())
        self.assertEqual(pins_before, quick._known)
        self.assertEqual(len(changes), len({(o, key) for o, key, _ in changes}))
        sets.publish(changes, staged={})
        quick._known.update(pins)

    def verify(self, deleted, *, rejoined=False):
        owners = dict(zip('ABC', (self.a, self.b, self.c)))
        links = origins.object_links(self.scene)
        self.assertEqual(len(links), 10)
        checked = {}
        for token, name, names in quick.rows(self.scene):
            expected = tuple(owners[k] for k in name if k not in deleted)
            old = self.tokens[name]
            self.assertEqual(links[token], old)
            changed = bool(expected) and (len(expected) != len(name) or (rejoined and 'A' in name))
            self.assertEqual(token != old, changed)
            if expected:
                self.assertEqual(quick.members(self.scene, token), expected)
                for i, obj in enumerate(expected):
                    self.assertIn(f'{token}:{i}', getattr(obj, quick.TAGS).split())
            else:
                self.assertEqual(names, [None]*len(name))
                with self.assertRaisesRegex(ValueError, 'INCOMPLETE'):
                    quick.members(self.scene, token)
            checked[name] = token
        self.assertEqual(checked.keys(), self.tokens.keys())
        for token, name, count in iso.bookmarks(self.scene):
            self.assertEqual(token, self.marks[name])
            self.assertEqual(links[token], token)
            expected = {owners[k] for k in name if k not in deleted}
            self.assertEqual(count, len(expected) or len(name))
            self.assertEqual({o for o in self.scene.objects if token in getattr(o, iso.TAGS).split()}, expected)
        return checked

    def test_history_and_origin(self):
        before = self.state()
        self.apply(self.a, self.b)
        after = self.state()
        tokens = self.verify('B')
        self.data.objects.insert(1, self.b)
        sets.replace(before)
        self.verify('')
        self.data.objects.remove(self.b)
        sets.replace(after)
        self.assertEqual(self.verify('B'), tokens)
        self.data.objects.insert(1, self.b)
        sets.replace(before)
        self.apply(self.b, self.a)
        self.verify('A')
        quick.clear_session()
        quick.checkpoint([self.scene], saving=False)
        self.verify('A')

    def test_no_adoption_after_reload(self):
        self.apply(self.a, self.b, self.c)
        self.verify('BC')
        fake = Item('B')
        setattr(fake, quick.TAGS, self.tokens['B'] + ':0')
        self.data.objects.append(fake)
        quick.clear_session()
        quick.checkpoint([self.scene], saving=False)
        with self.assertRaisesRegex(ValueError, 'INCOMPLETE'):
            quick.members(self.scene, self.tokens['B'])
        updated = quick.edit(self.data, self.scene, 'UPDATE', token=self.tokens['B'], members=[self.a])
        self.assertEqual(quick.members(self.scene, updated), (self.a,))
        self.assertEqual(origins.object_links(self.scene)[updated], self.tokens['B'])

    def test_separate_rejoin(self):
        extra = Item('Part')
        self.data.objects.append(extra)
        for key in (iso.TAGS, quick.TAGS):
            setattr(extra, key, getattr(self.a, key))
        from axismeld import duplicate_identity
        changes, dropped, pins = duplicate_identity._memberships(self.data, self.scene, [(self.a, extra)], True)
        self.assertFalse(dropped)
        sets.replace(changes)
        quick._known.update(pins)
        before = self.state()
        self.apply(self.a, extra)
        self.verify('', rejoined=True)
        self.data.objects.append(extra)
        sets.replace(before)
        self.assertEqual(quick.members(self.scene, self.tokens['AB']), (self.a, self.b, extra))

    def test_shared_directory(self):
        other = Item('Other')
        other.objects = list(self.scene.objects)
        for key in (quick.SETS, origins.OBJECT_LINKS, iso.BOOKMARKS):
            setattr(other, key, getattr(self.scene, key))
        self.data.scenes.append(other)
        other.objects.remove(self.b)
        old = getattr(other, quick.SETS)
        self.apply(self.a, self.b)
        self.verify('B')
        self.assertEqual(getattr(other, quick.SETS), old)
        self.assertIn(self.tokens['BC'] + ':1', getattr(self.c, quick.TAGS).split())
        self.assertIn(self.tokens['ABC'] + ':0', getattr(self.a, quick.TAGS).split())

    def test_reject_stale_or_ambiguous(self):
        fake = Item('B')
        setattr(fake, quick.TAGS, getattr(self.b, quick.TAGS))
        self.data.objects.append(fake)
        with self.assertRaises(ValueError):
            self.plan(self.a, self.b)
        self.data.objects.remove(self.b)
        with self.assertRaises(ValueError):
            self.plan(self.a, fake)
        self.data.objects.remove(fake)
        self.data.objects.append(self.b)
        plan = self.plan(self.a, self.b)
        self.data.objects.remove(self.b)
        self.data.objects.append(fake)
        with self.assertRaises(ValueError):
            join.finish(self.data, self.scene, self.a, plan)
        self.data.objects.remove(fake)
        self.c.is_editable = False
        with self.assertRaises(ValueError):
            join.finish(self.data, self.scene, self.a, plan)
        self.c.is_editable = True
        setattr(self.c, iso.TAGS, '')
        with self.assertRaises(ValueError):
            join.finish(self.data, self.scene, self.a, plan)

    def test_no_change(self):
        obj = Item('no membership')
        self.data.objects.append(obj)
        self.assertFalse(self.plan(self.a, obj))
        plan = self.plan(self.a, self.b)
        self.assertEqual(join.finish(self.data, self.scene, self.a, plan), ([], {}))
        with self.assertRaises(ValueError):
            join.finish(self.data, self.scene, self.c, plan)
        setattr(self.scene, quick.SETS, '')
        with self.assertRaises(ValueError):
            join.finish(self.data, self.scene, self.a, plan)


if __name__ == '__main__':
    unittest.main(argv=[sys.argv[0], *rest])
