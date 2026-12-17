# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check overlap, previous scope, failure and expiry across simulated SpaceView3D sessions."""
import itertools
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import face_isolation as faces, view_isolation


class View:
    ids = itertools.count(1)

    def __init__(self, initial):
        self.scope = initial
        self.fail = False
        self.local_view = None if initial is None else object()
        self.axismeld_isolate_session = next(self.ids)

    def axismeld_isolate_faces(self):
        return self.scope

    def axismeld_restore_faces(self, indices):
        if self.fail:
            return False
        self.scope = tuple(indices)
        self.local_view = object()
        self.axismeld_isolate_session = next(self.ids)
        return True

    def axismeld_clear_isolated_faces(self):
        return self.axismeld_restore_faces(())


class Toggle(unittest.TestCase):
    def setUp(self):
        faces.reset()
        self.addCleanup(faces.reset)
        self.data = {'a': (0, 2), 'b': (1, 2), 'c': (0, 2)}
        self.ctx = NS(space_data=View((3,)))
        self.enterContext(patch.object(faces, 'supported', return_value=True))
        self.enterContext(patch.object(faces, 'members', side_effect=lambda c, t: self.data[t]))
        self.enterContext(patch.object(faces, 'rows', side_effect=lambda c: [(t, t, 'FACE') for t in self.data]))

        def leave(*args, **kw):
            self.ctx.space_data.local_view = None
            self.ctx.space_data.scope = None
            self.ctx.space_data.axismeld_isolate_session = 0
            return {'FINISHED'}
        self.enterContext(patch.dict(sys.modules, bpy=NS(ops=NS(view3d=NS(localview=leave)))))

    def pick(self, token, expected, keys, *, toggle=True):
        self.assertEqual(faces.change(self.ctx, token, toggle), {'FINISHED'})
        self.assertEqual(self.ctx.space_data.scope, expected)
        actual = faces.checks(self.ctx)
        self.assertEqual(actual, frozenset(keys))
        self.assertEqual(faces.checked(self.ctx), keys[-1:] or '')

    def test_overlap_restore_manual(self):
        self.pick('a', (0, 2), 'a')
        self.pick('b', (0, 1, 2), 'ab')
        self.pick('a', (1, 2), 'b')
        self.pick('b', (3,), '')

    def test_identical_members_not_same_key(self):
        self.pick('a', (0, 2), 'a')
        self.pick('c', (0, 2), 'ac')
        self.pick('c', (0, 2), 'a')
        self.pick('a', (3,), '')

    def test_exit_from_regular(self):
        self.ctx.space_data = View(None)
        self.pick('a', (0, 2), 'a')
        self.pick('a', None, '')

    def test_local_view_without_face_mask(self):
        self.ctx.space_data = View(())
        self.pick('a', (0, 2), 'a')
        self.pick('a', (), '')
        self.assertIsNotNone(self.ctx.space_data.local_view)

    def test_stale_session_cannot_restore_old_scope(self):
        self.pick('a', (0, 2), 'a')
        self.ctx.space_data = View((4,))
        self.assertEqual(faces.checked(self.ctx), '')
        self.pick('b', (1, 2), 'b')
        self.pick('b', (4,), '')

    def test_rejected_change_keeps_selection(self):
        self.pick('a', (0, 2), 'a')
        self.ctx.space_data.fail = True
        with self.assertRaises(view_isolation.IsolationError):
            faces.change(self.ctx, 'b', True)
        self.assertEqual(self.ctx.space_data.scope, (0, 2))
        self.assertEqual(faces.checks(self.ctx), frozenset('a'))
        self.ctx.space_data.fail = False
        self.pick('a', (3,), '')

    def test_explicit_load_replaces(self):
        self.pick('a', (0, 2), 'a')
        self.pick('b', (1, 2), 'b', toggle=False)

    def test_deleted_entry_does_not_resurface(self):
        self.pick('a', (0, 2), 'a')
        del self.data['a']
        self.assertEqual(faces.checks(self.ctx), frozenset())
        self.pick('b', (1, 2), 'b')
        self.pick('b', (0, 2), '')


if __name__ == '__main__':
    unittest.main()
