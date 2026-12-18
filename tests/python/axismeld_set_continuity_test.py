# SPDX-License-Identifier: GPL-2.0-or-later
"""Component quick-set labels across multi-object edit sessions."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import component_sets as sets, component_tracking as tracking


def entry(index, name, slot=0, size=1):
    token = f'{index:032x}'
    digest = tracking._signature(token, 'POINT', 3, 1).hexdigest()
    return [token, name, slot, size, dict(version=1, domain='POINT', total=3, count=1, digest=digest)]


def owner(name, *entries):
    mesh = object()
    return SimpleNamespace(name=name, session_uid=id(mesh), data=mesh, type='MESH',
                           axismeld_component_sets=sets._encode(entries))


class Menu(unittest.TestCase):
    def setUp(self):
        sets.clear_session()
        self.addCleanup(sets.clear_session)

    def labels(self, *objects):
        ctx = SimpleNamespace(mode='EDIT_MESH', objects_in_mode=objects)
        before = sets.rows(ctx)
        rows = list(sets.menu_rows(ctx))
        self.assertEqual(sets.rows(ctx), before)
        self.assertEqual([(token, kind) for token, _, kind in rows],
                         [(token, kind) for token, _, kind in before])
        names = [label for _, label, _ in rows]
        self.assertEqual(len(names), len(set(names)), names)
        return names

    def test_literal_name_reserved_across_switch_and_rename(self):
        a, b = owner('A', entry(1, 'Set 1')), owner('B', entry(2, 'Set 1'))
        reserved = ['Set 1  ·  A', 'Set 1  ·  A (2)']
        c = owner('C', entry(3, reserved[0]), entry(4, reserved[1]))
        self.assertEqual(self.labels(a, b), [reserved[0], 'Set 1  ·  B'])
        self.assertEqual(self.labels(a, c), ['Set 1', *reserved])
        names = self.labels(a, b, c)
        self.assertEqual(names, [reserved[0] + ' (3)', 'Set 1  ·  B', *reserved])
        self.assertEqual(self.labels(c, b, a), [*reserved, names[1], names[0]])
        a.name = 'Other'
        self.assertEqual(self.labels(a, b, c)[0], 'Set 1  ·  Other')
        a.name = 'A'
        self.assertEqual(self.labels(a, b, c), names)

    def test_joined_owner_names_do_not_collide_with_literal_object_name(self):
        a = owner('A', entry(1, 'Ring', 0, 2))
        b = owner('B', entry(1, 'Ring', 1, 2))
        c = owner('A, B', entry(2, 'Ring'))
        self.assertEqual(self.labels(a, b, c), ['Ring  ·  A, B', 'Ring  ·  A, B (2)'])


if __name__ == '__main__':
    unittest.main()
