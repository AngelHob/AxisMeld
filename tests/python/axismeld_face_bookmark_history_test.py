# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the real Python check lists across simulated native session changes."""
import itertools
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

MODULES = Path(__file__).resolve().parents[2] / 'scripts/modules'
sys.path.insert(0, str(MODULES.resolve(strict=True)))
from axismeld import face_isolation as faces, view_isolation as objects


class Owner:
    library = override_library = None
    is_editable = True
    axismeld_isolate_bookmarks = axismeld_isolate_tags = ''
    ids = itertools.count(1)

    def __init__(self):
        self.session_uid = next(self.ids)
        self.local = set()

    def as_pointer(self):
        return self.session_uid

    def local_view_get(self, view):
        return view in self.local

    def local_view_set(self, view, enabled):
        (self.local.add if enabled else self.local.discard)(view)


class View(Owner):
    def __init__(self, scope):
        super().__init__()
        self.id_data = Owner()
        self.reset(scope)

    def reset(self, scope):
        self.local_view = None if scope is None else Owner()
        self.scope = scope
        self.axismeld_isolate_session = 0 if scope is None else next(self.ids)

    def axismeld_isolate_faces(self):
        return self.scope

    def axismeld_restore_faces(self, indices):
        # session_set replaces the filter and serial, retaining an existing localvd.
        if self.local_view is None:
            self.local_view = Owner()
        self.axismeld_isolate_session = next(self.ids)
        self.scope = tuple(indices)
        return True

    def axismeld_clear_isolated_faces(self):
        return self.axismeld_restore_faces(())


def panel(scope):
    scene, layer, view, area, window = Owner(), Owner(), View(scope), Owner(), Owner()
    scene.objects = layer.objects = [Owner(), Owner()]
    layer.update = area.tag_redraw = lambda: None
    area.spaces = NS(active=view)
    window.scene, window.view_layer, window.screen = scene, layer, view.id_data
    return NS(scene=scene, view_layer=layer, window=window, area=area, space_data=view, mode='EDIT_MESH')


class History(unittest.TestCase):
    def setUp(self):
        for clean in (faces.reset, objects.clear_previous):
            clean()
            self.addCleanup(clean)
        self.catalog = {'a': ('Amber', (0, 2)), 'b': ('Blue', (1, 2))}
        self.enterContext(patch.object(faces, 'supported', side_effect=lambda c: c.mode == 'EDIT_MESH'))
        self.enterContext(patch.object(faces, 'rows', side_effect=lambda c: [
            (key, name, 'FACE') for key, (name, _) in self.catalog.items()]))
        self.enterContext(patch.object(faces, 'members', side_effect=lambda c, t: self.catalog[t][1]))

    def toggle(self, c, token):
        self.assertEqual(faces.change(c, token, True), {'FINISHED'})

    def test_other_panel_exit_does_not_evict_live_manual_scope(self):
        left = panel((3,))
        right = NS(**vars(left))
        right.area, right.space_data = Owner(), View(None)
        right.area.spaces = NS(active=right.space_data)
        right.space_data.id_data = left.window.screen
        self.toggle(left, 'a')
        session = left.space_data.axismeld_isolate_session
        for view in (left.space_data, right.space_data):
            view.type = 'VIEW_3D'
        left.area.spaces = [left.space_data]
        right.area.spaces = [right.space_data]
        left.window.screen.areas = [left.area, right.area]
        screens = [left.window.screen]
        self.enterContext(patch.dict(sys.modules, bpy=NS(data=NS(screens=screens))))
        for _ in range(16):
            self.toggle(right, 'b')
            right.space_data.reset(None)  # Ctrl+1 bypasses Python face toggles.
            self.assertFalse(faces.checks(right))
        self.assertEqual(left.space_data.axismeld_isolate_session, session)
        self.assertEqual(faces.visible(left), (0, 2))
        prior = faces.checks(left)
        self.toggle(left, 'a')
        self.assertEqual((prior, faces.visible(left), faces.checks(left)), (frozenset('a'), (3,), frozenset()))

    def roundtrip(self, c):
        local = c.space_data.local_view
        for token, expected in zip('abab', ((0, 2), (0, 1, 2), (1, 2), ())):
            self.toggle(c, token)
            self.assertEqual(faces.visible(c), expected)
            self.assertIs(c.space_data.local_view, local)
        self.assertFalse(faces.checks(c))

    def test_whole_object_handoff(self):
        c = panel(())
        c.mode = 'OBJECT'
        x, y = c.scene.objects
        x.local.add(c.space_data)
        data = NS(objects=c.scene.objects, scenes=[c.scene])
        objects.edit(data, c.scene, 'CREATE', name='Whole', members=[y])
        rows = objects.bookmarks(c.scene)
        token = rows[0][0]
        objects.change(c, 'BOOKMARK', token, toggle=True)
        self.assertEqual(objects.current(c), (y,))
        self.assertEqual(objects.checked(c), {token})
        origin = objects.session(c)
        c.mode = 'EDIT_MESH'
        self.roundtrip(c)
        c.mode = 'OBJECT'
        self.assertNotEqual(origin, objects.session(c))
        self.assertEqual(objects.current(c), (y,))
        checks, proof = objects.menu_state(c, rows)
        objects.change(c, 'BOOKMARK', token, toggle=True, proof=proof[token])
        restored = objects.current(c)
        self.assertIn(token, checks)
        self.assertEqual(restored, (x,))

    def test_same_label_new_identity_and_workspace_reset(self):
        c = panel((3,))
        self.toggle(c, 'a')
        old, _ = self.catalog.pop('a')
        self.catalog['new'] = (old, (1,))
        self.assertFalse(faces.checks(c))
        self.toggle(c, 'new')
        self.assertEqual(faces.checks(c), {'new'})
        self.assertEqual(faces.visible(c), (1,))
        c.space_data.reset(())  # New native session after leaving the workspace.
        self.assertFalse(faces.checks(c))
        self.toggle(c, 'new')
        self.toggle(c, 'new')
        self.assertEqual(faces.visible(c), ())
        self.assertIsNotNone(c.space_data.local_view)
        self.assertFalse(faces.checks(c))


if __name__ == '__main__':
    unittest.main()
