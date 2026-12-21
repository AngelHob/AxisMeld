# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Selection sets: membership, aliases, protected data and rollback."""
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import quick_sets as qs


class Item:
    library = override_library = None
    is_editable = True
    selected = False
    axismeld_quick_sets = axismeld_quick_members = ''

    def __init__(self, name):
        self.name = name
        self.session_uid = id(self)

    def property_unset(self, prop):
        delattr(self, prop)

    def select_set(self, value, *, view_layer):
        self.selected = value


class Tests(unittest.TestCase):
    def setUp(self):
        qs.clear_session()
        self.scene = Item('Scene')
        self.a, self.b, self.c = members = [Item(name) for name in ('甲', 'B', 'C')]
        self.scene.objects = members
        self.data = SimpleNamespace(objects=members, scenes=[self.scene])
        self.layer = SimpleNamespace(objects=SimpleNamespace(active=self.b))
        self.context = SimpleNamespace(scene=self.scene, selectable_objects=members.copy(),
                                       view_layer=self.layer, selected_objects=[self.a, self.b])
        self.a.selected = self.b.selected = True
        self.token = qs.edit(self.data, self.scene, 'CREATE', name=' 组 ', members=qs.selected(self.context))

    def test_edit_hidden_member_and_order(self):
        self.context.selectable_objects = [self.c]
        self.c.selected = True
        self.context.selected_objects = [self.c]
        self.assertEqual(qs.members(self.scene, self.token), (self.b, self.a))
        added = qs.edit(self.data, self.scene, 'ADD', token=self.token, members=qs.selected(self.context))
        self.assertNotEqual(added, self.token)
        self.assertEqual(qs.members(self.scene, added), (self.b, self.a, self.c))
        with self.assertRaisesRegex(qs.SetError, 'MISSING'):
            qs.members(self.scene, self.token)
        removed = qs.edit(self.data, self.scene, 'REMOVE', token=added, members=iter((self.b, self.b)))
        self.assertNotEqual(removed, added)
        self.assertEqual(qs.members(self.scene, removed), (self.a, self.c))
        self.assertIs(self.layer.objects.active, self.b)
        self.assertTrue(all(obj.selected for obj in self.scene.objects))
        qs.clear_session()
        self.assertEqual(qs.members(self.scene, removed), (self.a, self.c))

    def test_no_changes_do_not_rewrite(self):
        with patch.object(qs, 'replace') as write, patch.object(qs, 'new_token') as allocate:
            for verb, items in [('ADD', [self.a, self.b, self.a]), ('REMOVE', [self.c])]:
                token = qs.edit(self.data, self.scene, verb, token=self.token, members=iter(items))
                self.assertEqual(token, self.token)
            for verb, items, error in [('ADD', [], 'EMPTY'), ('REMOVE', [], 'EMPTY'),
                                       ('REMOVE', [self.a, self.c, self.b], 'LAST')]:
                with self.assertRaisesRegex(qs.SetError, error):
                    qs.edit(self.data, self.scene, verb, token=self.token, members=iter(items))
            write.assert_not_called()
            allocate.assert_not_called()

    def test_incremental_edit_requires_complete_identity(self):
        alias = Item('B')
        setattr(alias, qs.TAGS, getattr(self.b, qs.TAGS))
        with patch.object(qs, 'replace') as write:
            for objects, error in [([self.a, self.b, self.c, alias], 'AMBIGUOUS'),
                                   ([self.a, self.c], 'INCOMPLETE'),
                                   ([self.a, self.c, alias], 'INCOMPLETE')]:
                self.scene.objects = objects
                with self.assertRaisesRegex(qs.SetError, error):
                    qs.members(self.scene, self.token)
                for verb in ('ADD', 'REMOVE'):
                    with self.assertRaisesRegex(qs.SetError, error):
                        qs.edit(self.data, self.scene, verb, token=self.token, members=[self.c])
            write.assert_not_called()
        qs.checkpoint([self.scene], saving=True)
        qs.clear_session()
        self.scene.objects = self.data.objects
        with self.assertRaisesRegex(qs.SetError, 'INCOMPLETE'):
            qs.members(self.scene, self.token)
        token = qs.edit(self.data, self.scene, 'UPDATE', token=self.token, members=[self.b, self.b, self.a])
        self.assertEqual(qs.members(self.scene, token), (self.b, self.a))

    def test_shared_scene_membership_and_read_only(self):
        other = Item('Copy')
        other.objects = self.scene.objects
        setattr(other, qs.SETS, getattr(self.scene, qs.SETS))
        self.data.scenes.append(other)
        self.c.override_library = 'linked'
        with self.assertRaisesRegex(qs.SetError, 'READ_ONLY'):
            qs.edit(self.data, self.scene, 'ADD', token=self.token, members=[self.c])
        self.c.override_library = None
        added = qs.edit(self.data, self.scene, 'ADD', token=self.token, members=[self.c])
        self.assertEqual(qs.members(other, self.token), (self.b, self.a))
        self.assertEqual(qs.members(self.scene, added), (self.b, self.a, self.c))

    def test_incremental_write_rollback(self):
        from axismeld import set_management
        original = set_management._write
        before = [getattr(obj, qs.TAGS) for obj in self.data.objects]

        def reject_scene(owner, key, value):
            if owner == self.scene:
                raise RuntimeError('injected')
            original(owner, key, value)

        with patch.object(set_management, '_write', reject_scene):
            for verb, obj in [('ADD', self.c), ('REMOVE', self.b)]:
                with self.assertRaisesRegex(RuntimeError, 'injected'):
                    qs.edit(self.data, self.scene, verb, token=self.token, members=[obj])
                self.assertEqual([getattr(o, qs.TAGS) for o in self.data.objects], before)
                self.assertEqual(qs.members(self.scene, self.token), (self.b, self.a))

    def test_pose_uses_native_entries(self):
        from axismeld_menubar_ui_test import Layout, load_ui
        ui, lazy = load_ui()
        self.enterContext(patch.dict(sys.modules, lazy))
        self.context.mode = 'POSE'
        self.context.window_manager = SimpleNamespace(keyconfigs=SimpleNamespace(
            active=SimpleNamespace(name='AxisMeld_Maya_2026')))
        from axismeld import hotbox_sets, menubar_catalog, workspace_menu_catalog
        catalog = workspace_menu_catalog.build_workspace_menubar()
        nodes = {row['id']: row for row in menubar_catalog._walk(catalog['menus'])}
        create = nodes['maya.common.create.sets.quick_select_set']
        self.assertEqual(create['command'], 'sets.quick_create')
        self.context.area = self.context.space_data = SimpleNamespace(type='VIEW_3D')
        self.context.region = SimpleNamespace(type='WINDOW')
        self.context.object = Item('Rig')
        self.context.object.type, self.context.object.mode = 'ARMATURE', 'POSE'
        self.context.object.data = Item('Bones')
        self.context.object.data.users = 1
        self.context.object.selection_sets = []
        self.context.selected_pose_bones_from_active_object = ()
        with patch.object(ui.bpy, 'ops', create=True) as ops:
            ops.pose.selection_set_add_and_assign.return_value = {'FINISHED'}
            self.assertEqual(hotbox_sets.run(self.context, create['command']), {'FINISHED'})
            ops.pose.selection_set_add_and_assign.assert_called_once_with('INVOKE_DEFAULT', True)
        layout = Layout()
        ui._draw_item(layout, self.context, nodes[ui._QUICK_SELECT])
        self.assertEqual([row[1] for row in layout.log], ['POSE_MT_selection_sets_select'])
        self.context.objects_in_mode = (self.context.object, Item('Other'))
        ui._MENU_NAMES[ui._QUICK_SELECT] = 'CUSTOM_SELECT'
        ui._draw_item(layout, self.context, nodes[ui._QUICK_SELECT])
        self.assertEqual(layout.log[-1][1], 'CUSTOM_SELECT')

    def test_alias_and_renames(self):
        self.assertEqual(qs.rows(self.scene), [[self.token, '组', ['B', '甲']]])
        alias = Item('B')
        self.b.name = 'B.001'
        setattr(alias, qs.TAGS, getattr(self.b, qs.TAGS))
        self.scene.objects.append(alias)
        # Hide the duplicate from the source view. It must still be detected.
        with self.assertRaisesRegex(qs.SetError, 'AMBIGUOUS'):
            qs.recall(self.context, self.token)
        self.assertFalse(alias.selected)
        self.scene.objects.remove(alias)
        qs.clear_session()
        self.assertEqual(qs.recall(self.context, self.token), 0)
        self.assertIs(self.layer.objects.active, self.b)

    def test_unresolved_slot_and_refresh(self):
        alias = Item('B')
        setattr(alias, qs.TAGS, getattr(self.b, qs.TAGS))
        self.scene.objects[1] = alias
        self.context.selectable_objects = self.scene.objects
        qs.checkpoint([self.scene], saving=True)
        qs.clear_session()
        qs.checkpoint([self.scene], saving=False)
        self.assertEqual(qs.recall(self.context, self.token), 1)
        self.assertFalse(alias.selected)
        new = qs.edit(self.data, self.scene, 'UPDATE', token=self.token, members=[alias])
        self.assertEqual(qs.recall(self.context, new), 0)
        self.assertTrue(alias.selected)

    def test_legacy_scene_and_duplicate_scene(self):
        import json
        copy = Item('Second')
        copy.objects = [Item('New A'), Item('New B')]
        for a, b in zip(self.scene.objects, copy.objects):
            setattr(b, qs.TAGS, getattr(a, qs.TAGS))
        old = json.dumps([1, qs.rows(self.scene)])
        setattr(copy, qs.SETS, old)
        qs.checkpoint([self.scene, copy], saving=False)
        qs.checkpoint([self.scene, copy], saving=True)
        self.assertEqual(getattr(copy, qs.SETS), old)
        self.assertEqual(qs._known[copy.session_uid, self.token][0], copy.objects[1].session_uid)

    def test_empty_retains_selection(self):
        self.context.selectable_objects = [self.c]
        self.c.selected = True
        with self.assertRaisesRegex(qs.SetError, 'UNAVAILABLE'):
            qs.recall(self.context, self.token)
        self.assertTrue(self.c.selected)
        self.assertIs(self.layer.objects.active, self.b)

    def test_copy_scene_and_update(self):
        copy = Item('Copy')
        setattr(copy, qs.SETS, getattr(self.scene, qs.SETS))
        self.data.scenes.append(copy)
        qs.edit(self.data, self.scene, 'RENAME', token=self.token, name='A')
        new = qs.edit(self.data, self.scene, 'UPDATE', token=self.token, members=[self.c])
        self.assertNotEqual(new, self.token)
        self.assertEqual(qs.rows(self.scene), [[new, 'A', ['C']]])
        self.assertEqual(qs.rows(copy), [[self.token, '组', ['B', '甲']]])
        self.assertIn(self.token, getattr(self.b, qs.TAGS))
        with self.assertRaisesRegex(qs.SetError, 'MISSING'):
            qs.recall(self.context, self.token)
        qs.edit(self.data, copy, 'DELETE', token=self.token)
        self.assertFalse(getattr(self.b, qs.TAGS))
        self.assertIn(new, getattr(self.c, qs.TAGS))

    def test_reject_invalid_save(self):
        initial = getattr(self.scene, qs.SETS)
        self.c.library = 'lib'
        for name, members, error in [('组', [self.b], 'DUPLICATE'), ('New', [self.b, self.c], 'READ_ONLY'),
                                     ('x', [], 'EMPTY'), (' ', [self.a], 'NAME')]:
            with self.assertRaisesRegex(qs.SetError, error):
                qs.edit(self.data, self.scene, 'CREATE', name=name, members=members)
        self.assertEqual(initial, getattr(self.scene, qs.SETS))
        self.assertFalse(getattr(self.c, qs.TAGS))

    def test_corrupt_data_and_rollback(self):
        old = getattr(self.a, qs.TAGS)
        setattr(self.scene, qs.SETS, '[1, null]')
        with self.assertRaisesRegex(qs.SetError, 'DATA'):
            qs.edit(self.data, self.scene, 'DELETE', token=self.token)

        class Refuse(Item):
            def __setattr__(self, key, value):
                if key == qs.SETS:
                    raise RuntimeError('read-only')
                super().__setattr__(key, value)
        with self.assertRaisesRegex(RuntimeError, 'read-only'):
            qs.edit(self.data, Refuse('Scene'), 'CREATE', name='Another', members=[self.a])
        self.assertEqual(old, getattr(self.a, qs.TAGS))


if __name__ == '__main__':
    unittest.main()
