# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Application menus cannot inherit a hover target or switch subjects after opening."""
from contextlib import nullcontext
from pathlib import Path
import sys
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld import application_subjects as subjects, context_hotbox, menubar_runtime as runtime
from axismeld.workflows import uv
from axismeld.workspace_menu_catalog import build_workspace_menubar


class Catalog(unittest.TestCase):
    def test_partition_and_equivalents(self):
        rows = list(subjects.contributions())
        catalog = build_workspace_menubar()
        roots = set().union(*catalog['sets'].values())
        keys = []
        for root, en, zh, group in rows:
            self.assertTrue(en and zh and group and root in roots)
            for kind, key, label in group:
                self.assertEqual(kind, 'subject')
                self.assertTrue(label)
                keys.append(key)
        self.assertCountEqual(keys, subjects.COMMANDS)
        self.assertEqual(len(keys), 36)
        self.assertEqual(set(subjects.COMMON), {'common.channels', 'common.display_layers', 'common.animation_layers'})
        self.assertFalse(set(keys) & subjects.EQUIVALENTS.keys())
        self.assertEqual((set(keys) - subjects.COMMON.keys()) | subjects.EQUIVALENTS.keys(),
                         context_hotbox.TARGET_COMMANDS)
        self.assertEqual(len(context_hotbox.TARGET_COMMANDS), 38)
        self.assertFalse(context_hotbox.TARGET_SELECTION & set(keys))
        self.assertEqual(uv.VIEWPORT_ACTIONS['uv_set_editor'], 'map_list')
        pending = list(catalog['menus'])
        present = set()
        while pending:
            item = pending.pop()
            present.update((item['id'], item.get('command')))
            pending.extend(item.get('children', ()))
        for group in subjects.EQUIVALENTS.values():
            self.assertFalse(set(group) - present)


def block(uid, **kwargs):
    return NS(session_uid=uid, as_pointer=lambda: uid + 100, **kwargs)


def mesh(uid):
    return block(uid, data=block(uid + 20), name='Mesh', mode='OBJECT', hide_select=False,
                 visible_get=lambda **kw: True, select_get=lambda **kw: True,
                 active_material_index=0, material_slots=[])


class Objects(list):
    pass


class Binding(unittest.TestCase):
    def setUp(self):
        self.obj = mesh(1)
        layer = Objects([self.obj])
        layer.active = self.obj
        space = block(7)
        self.ctx = NS(area=NS(type='VIEW_3D', spaces=NS(active=space)), space_data=space,
                      region=NS(type='WINDOW'), view_layer=NS(objects=layer),
                      scene=block(5), workspace=block(6), mode='OBJECT',
                      active_object=self.obj, object=self.obj, selected_objects=layer,
                      window_manager=NS(is_interface_locked=False))
        self.calls = []
        self.status = {'FINISHED'}
        self.provider = NS(available=lambda *a, **kw: (True, ''),
                           run=lambda ctx, key: self.calls.append((ctx.active_object.session_uid, key)) or self.status)
        self.key = 'context.mesh_attributes'
        self.live = True
        self.enterContext(patch.dict(sys.modules, {
            'bpy': NS(context=self.ctx), 'bl_ui': NS(space_axismeld_layout=NS(is_maya=lambda c: True))}))
        self.enterContext(patch.object(runtime, 'source_token', lambda c: 'viewport'))
        self.enterContext(patch.object(runtime, '_from_token', lambda c, t, v: self.live and t == 'viewport' and v))
        self.enterContext(patch.object(runtime, '_override', lambda source: nullcontext()))
        self.enterContext(patch.object(context_hotbox, 'target_provider', lambda k: self.provider))

    def capture(self, key=None):
        key = key or self.key
        token, proof, reason = subjects.capture(self.ctx, key)
        self.assertTrue(token and proof and not reason, (key, reason))
        return self.ctx, key, token, proof

    def test_poll_denial_is_quiet_but_provider_exceptions_are_logged(self):
        args = self.capture()
        with self.assertNoLogs(subjects.__name__):
            with patch.object(self.provider, 'available', return_value=(False, 'No selection')):
                self.assertFalse(subjects.capture(self.ctx, self.key)[1])
                self.assertEqual(subjects.run(*args), {'CANCELLED'})
        with patch.object(self.provider, 'available', side_effect=RuntimeError('unexpected')):
            with self.assertLogs(subjects.__name__) as logged:
                self.assertFalse(subjects.capture(self.ctx, self.key)[1])
            self.assertIn(self.key, logged.output[0])
        with patch.object(self.provider, 'run', side_effect=ValueError('unexpected')):
            with self.assertLogs(subjects.__name__) as logged:
                self.assertEqual(subjects.run(*args), {'CANCELLED'})
            self.assertIn(self.key, logged.output[0])
        self.assertFalse(self.calls)

    def test_same_name_replacement_and_data_change(self):
        args = self.capture()
        self.obj.data = block(60)
        self.assertEqual(subjects.run(*args), {'CANCELLED'})
        alternate = mesh(2)
        alternate.data = self.obj.data
        args = self.capture()
        self.ctx.object = self.ctx.active_object = self.ctx.view_layer.objects.active = alternate
        self.assertEqual(subjects.run(*args), {'CANCELLED'})
        self.assertFalse(self.calls)

    def test_source_mode_selection_and_provider_rechecked(self):
        args = self.capture()
        for name, value in (('hide_select', True), ('visible_get', lambda **kw: False),
                            ('select_get', lambda **kw: False)):
            with patch.object(self.obj, name, value):
                self.assertEqual(subjects.run(*args), {'CANCELLED'})
        for name, value in (('mode', 'SCULPT'), ('workspace', block(42)), ('scene', block(43))):
            with patch.object(self.ctx, name, value):
                self.assertEqual(subjects.run(*args), {'CANCELLED'})
        self.live = False
        self.assertEqual(subjects.run(*args), {'CANCELLED'})
        self.live = True
        self.provider.available = lambda *a, **kw: (False, 'Read only')
        self.assertEqual(subjects.run(*args), {'CANCELLED'})
        self.assertFalse(self.calls)

    def test_context_override_and_camera_exclusion_do_not_retarget(self):
        args = self.capture()
        with patch.object(self.ctx, 'object', mesh(2)):
            self.assertFalse(subjects.capture(self.ctx, self.key)[1])
            self.assertEqual(subjects.run(*args), {'CANCELLED'})
        with patch.object(subjects.context_view, 'camera_hidden', lambda ctx, obj: True):
            self.assertFalse(subjects.capture(self.ctx, self.key)[1])
            self.assertEqual(subjects.run(*args), {'CANCELLED'})
        self.assertFalse(self.calls)

    def test_no_unbound_command_or_replayed_proof(self):
        ctx, key, token, proof = self.capture()
        for other in ('context.select_target', 'context.object.bounds', 'context.object_attributes', 'unknown'):
            self.assertEqual(subjects.run(ctx, other, token, proof), {'CANCELLED'})
        self.assertEqual(subjects.run(ctx, key, '', proof), {'CANCELLED'})
        self.assertEqual(subjects.run(ctx, key, token, ''), {'CANCELLED'})
        self.assertFalse(self.calls)

    def test_assignment_cannot_expand_to_another_selected_mesh_or_switch_slot(self):
        args = self.capture('context.assign_new_material')
        self.ctx.selected_objects.append(mesh(2))
        self.assertEqual(subjects.run(*args), {'CANCELLED'})
        self.assertFalse(subjects.capture(self.ctx, args[1])[1])
        self.ctx.selected_objects.pop()
        self.obj.material_slots.append(NS(material=block(79)))
        self.assertEqual(subjects.run(*args), {'CANCELLED'})
        self.assertFalse(self.calls)

    def test_nla_selection_change(self):
        args = self.capture('context.object.time_editor.select_clip.include_parent.all')
        self.ctx.selected_objects.append(mesh(2))
        self.assertEqual(subjects.run(*args), {'CANCELLED'})
        self.assertFalse(self.calls)

    def test_edit_faces_revalidated_even_with_equal_count(self):
        import axismeld
        self.obj.mode = 'EDIT'
        self.ctx.edit_object = self.obj
        self.ctx.mode = 'EDIT_MESH'
        key = 'context.assign_existing_material'
        self.provider.COMMANDS = {key}
        self.provider.MANAGE = 'context.material_favorites'
        self.provider._capture = lambda *args: (1, 2)
        with patch.object(axismeld, 'face_material_assign', self.provider, create=True):
            args = self.capture(key)
            self.assertFalse(subjects.capture(self.ctx, self.key)[1])
            self.provider._capture = lambda *args: (1, 3)
            self.assertEqual(subjects.run(*args), {'CANCELLED'})
        self.assertFalse(self.calls)

    def test_child_owns_modal_and_popup(self):
        args = self.capture()
        for code in ('INTERFACE', 'RUNNING_MODAL', 'FINISHED', 'CANCELLED'):
            self.status = {code}
            self.assertEqual(subjects.run(*args), {'CANCELLED'} if code == 'CANCELLED' else {'FINISHED'})
        self.assertEqual(self.calls, [(1, self.key)] * 4)


if __name__ == '__main__':
    unittest.main()
