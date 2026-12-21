# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check object channel selection, value transfer, protection and exact key targets."""

from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts/modules'))
from axismeld import channel_actions as channels


class Object:
    def __init__(self, rotation='XYZ'):
        self.rotation_mode = rotation
        self.location = [2, 3, 4]
        self.scale = [5, 6, 7]
        self.rotation_euler = [8, 9, 10]
        self.rotation_quaternion = [0, 1, 0, 0]
        self.rotation_axis_angle = [1, 0, 0, 1]
        self.lock_location = [False] * 3
        self.lock_rotation = [False] * 3
        self.lock_rotation_w = False
        self.lock_rotations_4d = True
        self.lock_scale = [False] * 3
        self.is_editable = True
        self.readonly = set()
        self.is_property_readonly = self.readonly.__contains__
        self.driven = set()
        drivers = SimpleNamespace(find=lambda path, index: (path, index) in self.driven)
        self.animation_data = SimpleNamespace(drivers=drivers, action=None, use_nla=False,
                                              nla_tracks=[], use_tweak_mode=False, action_tweak_storage=None)
        self.keys = []
        defaults = {'location': [0] * 3, 'rotation_euler': [0] * 3, 'scale': [1] * 3,
                    'rotation_quaternion': [1, 0, 0, 0], 'rotation_axis_angle': [0, 0, 1, 0]}
        self.bl_rna = SimpleNamespace(properties={key: SimpleNamespace(default_array=value)
                                                  for key, value in defaults.items()})

    def keyframe_insert(self, *, data_path, index, frame, options):
        self.keys.append((data_path, index, frame, options))
        return True


class ChannelActions(unittest.TestCase):
    def test_select_and_range_backwards(self):
        pick = channels.select
        first = pick(0, -1, 5)
        self.assertEqual(first, (32, 5))
        self.assertEqual(pick(*first, 2, shift=True), (60, 5))
        self.assertEqual(pick(*first, 5, ctrl=True), (0, -1))
        extra = pick(*first, 2, ctrl=True)
        self.assertEqual(extra, (36, 2))
        self.assertEqual(pick(*extra, 0, shift=True, ctrl=True), (39, 2))
        self.assertEqual(pick(*extra, 0, shift=True), (7, 2))
        self.assertEqual(pick(0, -1, 4, shift=True), (16, 4))

    def test_component_offsets_are_local_to_the_edit_object(self):
        animation = SimpleNamespace(AutoKeying=SimpleNamespace(autokeying_options=lambda context: None))
        with patch.dict(sys.modules, {'bpy_extras.anim_utils': animation}):
            for mode in ('EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_LATTICE'):
                with self.subTest(mode=mode):
                    active, peer = Object(), Object()
                    active.session_uid, peer.session_uid = 1, 2
                    active.lock_location[1] = True
                    active.driven.add(('location', 2))
                    context = SimpleNamespace(active_object=active, edit_object=active, mode=mode,
                                              selected_editable_objects=(peer, active),
                                              scene=SimpleNamespace(frame_current=7, frame_subframe=.25))
                    offsets = {('location', axis): -.5 for axis in range(3)}
                    preview = {}
                    channels.apply_selected(context, 'OFFSET', offsets, preview=preview)
                    self.assertEqual(preview, {(1, 'location', 0): 2})
                    self.assertEqual(active.location, [2, 3, 4])
                    self.assertEqual(channels.apply_selected(context, 'OFFSET', offsets), channels.Result(1, 2))
                    self.assertEqual(active.location, [1.5, 3, 4])
                    self.assertEqual(peer.location, [2, 3, 4])
                    self.assertEqual(channels.apply_selected(context, 'PASTE', offsets), channels.Result())
                    for target in (peer, None):
                        context.edit_object = target
                        self.assertEqual(channels.apply_selected(context, 'OFFSET', offsets), channels.Result())
                    context.edit_object = active
                    active.is_editable = False
                    self.assertEqual(channels.apply_selected(context, 'OFFSET', offsets), channels.Result())
                    self.assertEqual(active.location, [1.5, 3, 4])

    def test_mask_to_visible_components(self):
        for mode, path in (('XYZ', 'rotation_euler'), ('ZXY', 'rotation_euler'),
                           ('QUATERNION', 'rotation_quaternion'), ('AXIS_ANGLE', 'rotation_axis_angle')):
            with self.subTest(mode):
                obj = Object(mode)
                rows = channels.fields(obj, 1023)
                self.assertEqual(len(rows), 9 if path == 'rotation_euler' else 10)
                self.assertEqual(rows[3], (path, 0))
                self.assertEqual(rows[-1], ('scale', 2))
                self.assertEqual(channels.fields(obj, 0), ())

    def test_defaults_and_protected_targets(self):
        active, other, linked = Object(), Object(), Object()
        active.lock_location[0] = True
        other.driven.add(('location', 1))
        other.readonly.add('scale')
        linked.is_editable = False
        result = channels.apply([active, other, linked], 'RESET', channels.fields(active, 7 | 64))
        self.assertEqual(result, channels.Result(5, 7))
        self.assertEqual(active.location, [2, 0, 0])
        self.assertEqual(other.location, [0, 3, 0])
        self.assertEqual(linked.location, [2, 3, 4])
        self.assertEqual(active.scale, [1, 6, 7])
        self.assertEqual(other.scale, [5, 6, 7])

    def test_snapshot_survives_source_change_and_different_rotation(self):
        a, b = Object(), Object('QUATERNION')
        copied = channels.snapshot(a, 1 | 8 | 64)
        a.location[0] = b.location[0] = 77
        b.scale[0] = 33
        self.assertEqual(channels.apply([b], 'PASTE', copied), channels.Result(2, 1))
        self.assertEqual(b.location[0], 2)
        self.assertEqual(b.scale[0], 5)
        self.assertEqual(b.rotation_quaternion, [0, 1, 0, 0])
        self.assertEqual(b.rotation_euler, [8, 9, 10])

    def test_rotation_w_and_axis_lock_are_distinct(self):
        for mode in ('QUATERNION', 'AXIS_ANGLE'):
            with self.subTest(mode):
                obj = Object(mode)
                fields = channels.fields(obj, 8 | 32)
                self.assertEqual(channels.apply([obj], 'LOCK', fields), channels.Result(2, 0))
                self.assertTrue(obj.lock_rotation_w)
                self.assertEqual(obj.lock_rotation, [False, True, False])
                self.assertEqual(channels.apply([obj], 'RESET', fields), channels.Result(0, 2))
                self.assertEqual(channels.apply([obj], 'UNLOCK', fields), channels.Result(2, 0))
                self.assertFalse(obj.lock_rotation_w)
                self.assertFalse(any(obj.lock_rotation))
                channels.apply([obj], 'RESET', fields)
                path = channels.rotation_path(obj)
                self.assertEqual(getattr(obj, path)[0], obj.bl_rna.properties[path].default_array[0])

    def test_rotation_when_4d_locks_are_disabled(self):
        for mode in ('QUATERNION', 'AXIS_ANGLE'):
            obj = Object(mode)
            obj.lock_rotations_4d = False
            fields = channels.fields(obj, 8)
            path = channels.rotation_path(obj)
            result = channels.apply([obj], 'LOCK', fields)
            self.assertEqual(result, channels.Result(unsupported_locks=1))
            self.assertFalse(obj.lock_rotation_w)
            self.assertFalse(obj.lock_rotations_4d)
            obj.lock_rotation = [True] * 3
            before = tuple(getattr(obj, path))
            self.assertEqual(channels.apply([obj], 'KEY', fields), channels.Result(skipped=1))
            self.assertEqual(channels.apply([obj], 'PASTE', {(path, 0): .3}), channels.Result(skipped=1))
            self.assertEqual(tuple(getattr(obj, path)), before)
            self.assertEqual(obj.keys, [])

    def test_lock_flags_can_be_driven_or_readonly(self):
        obj = Object('QUATERNION')
        obj.driven.add(('lock_rotation_w', 0))
        obj.readonly.add('lock_scale')
        self.assertEqual(channels.apply([obj], 'LOCK', channels.fields(obj, 8 | 128)), channels.Result(0, 2))
        self.assertFalse(obj.lock_rotation_w)
        self.assertFalse(any(obj.lock_scale))

    def test_autokey_only_writes_changed_components(self):
        obj = Object()
        copied = {('location', 0): 9, ('scale', 1): 6}
        self.assertEqual(channels.apply([obj], 'PASTE', copied, frame=4.5, options=set()), channels.Result(1, 0))
        self.assertEqual(obj.keys, [('location', 0, 4.5, set())])
        self.assertEqual(channels.apply([obj], 'PASTE', copied, frame=5, options=set()), channels.Result(0, 0))

    def test_failed_keys_are_distinct_from_skipped_values(self):
        for option, state in (('INSERTKEY_REPLACE', False), ('INSERTKEY_AVAILABLE', RuntimeError('No curve'))):
            obj = Object()
            with patch.object(obj, 'keyframe_insert', return_value=False,
                              side_effect=state if isinstance(state, Exception) else None):
                fields = channels.fields(obj, 1)
                result = channels.apply([obj], 'RESET', fields, options={option})
                self.assertEqual(result, channels.Result(changed=1, failed_keys=1))
                self.assertEqual(obj.location[0], 0)
                result = channels.apply([obj], 'KEY', fields)
                self.assertEqual(result, channels.Result(failed_keys=1))

    def test_keys_ignore_drivers_and_locks(self):
        obj = Object()
        obj.lock_location[0] = True
        obj.driven.add(('location', 1))
        self.assertEqual(channels.apply([obj], 'KEY', channels.fields(obj, 7), frame=7), channels.Result(1, 2))
        self.assertEqual(obj.keys, [('location', 2, 7, set())])

    def test_curve_or_group_lock_overrides_auto_key(self):
        obj = Object()
        obj.animation_data.action = SimpleNamespace(is_editable=True)
        obj.animation_data.action_slot = SimpleNamespace(users=lambda: [obj])
        curves = [SimpleNamespace(data_path='location', array_index=i, lock=i == 0, sampled_points=[],
                                  group=SimpleNamespace(lock=i == 1)) for i in range(3)]
        bag = SimpleNamespace(fcurves=curves, groups={})
        animation = SimpleNamespace(action_get_channelbag_for_slot=lambda action, slot: bag)
        with patch.dict(sys.modules, {'bpy_extras.anim_utils': animation}):
            result = channels.apply([obj], 'RESET', channels.fields(obj, 7), options=set())
            self.assertEqual(result, channels.Result(1, 2))
            self.assertEqual(obj.location, [2, 3, 0])
            self.assertEqual(obj.keys, [('location', 2, 0, set())])

    def test_missing_locked_group_and_sampled_preserve_other_curves(self):
        obj = Object()
        data = obj.animation_data
        data.action = SimpleNamespace(is_editable=True)
        data.action_slot = SimpleNamespace(users=lambda: [obj])
        curves = [SimpleNamespace(data_path='location', array_index=i, lock=False,
                                  sampled_points=[1] if i == 0 else [], group=None) for i in (0, 1)]
        default = SimpleNamespace(lock=True)
        bag = SimpleNamespace(fcurves=curves, groups={'Object Transforms': default})
        animation = SimpleNamespace(action_get_channelbag_for_slot=lambda action, slot: bag)
        fields = channels.fields(obj, 7)
        with patch.dict(sys.modules, {'bpy_extras.anim_utils': animation}):
            self.assertEqual(channels.apply([obj], 'RESET', fields, options=set()),
                             channels.Result(changed=1, unkeyable=2))
            self.assertEqual(obj.location, [2, 0, 4])
            self.assertEqual(channels.apply([obj], 'KEY', fields), channels.Result(changed=1, unkeyable=2))
            self.assertEqual(obj.keys, [('location', 1, 0, set())] * 2)
            self.assertEqual(channels.apply([obj], 'RESET', fields), channels.Result(changed=2))
            default.lock = False
            self.assertEqual(channels.apply([obj], 'KEY', fields), channels.Result(changed=2, unkeyable=1))

    def test_sampled_nla_quaternion_protects_whole_group(self):
        obj = Object('QUATERNION')
        data = obj.animation_data
        data.use_nla, data.nla_tracks = True, [SimpleNamespace(strips=[])]
        data.action_blend_type = 'COMBINE'
        data.action = SimpleNamespace(is_editable=True)
        data.action_slot = SimpleNamespace(users=lambda: [obj])
        curve = SimpleNamespace(data_path='rotation_quaternion', array_index=2, lock=False,
                                sampled_points=[1], group=None)
        bag = SimpleNamespace(fcurves=[curve], groups={})
        animation = SimpleNamespace(action_get_channelbag_for_slot=lambda action, slot: bag)
        with patch.dict(sys.modules, {'bpy_extras.anim_utils': animation}):
            result = channels.apply([obj], 'RESET', channels.fields(obj, 120), options=set())
            self.assertEqual(result, channels.Result(unkeyable=1, grouped_rotation=3))
            self.assertEqual(obj.rotation_quaternion, [0, 1, 0, 0])
            self.assertFalse(obj.keys)

    def test_same_object_nla_slot_protected_except_single_tweak_target(self):
        obj, other = Object(), Object()
        data = obj.animation_data
        data.action = SimpleNamespace(is_editable=True)
        data.action_slot = SimpleNamespace(users=lambda: [obj])
        clip = SimpleNamespace(type='CLIP', action=data.action, action_slot=data.action_slot)
        meta = SimpleNamespace(type='META', strips=[clip])
        data.nla_tracks = [SimpleNamespace(strips=[meta])]
        animation = SimpleNamespace(action_get_channelbag_for_slot=lambda action, slot: None)
        fields = channels.fields(obj, 1)
        with patch.dict(sys.modules, {'bpy_extras.anim_utils': animation}):
            result = channels.apply([obj, other], 'RESET', fields, options=set())
            self.assertEqual(result, channels.Result(changed=1, shared_nla=1))
            self.assertEqual((obj.location[0], other.location[0]), (2, 0))
            self.assertEqual(channels.apply([obj], 'KEY', fields), channels.Result(shared_nla=1))
            self.assertEqual(channels.apply([obj], 'RESET', fields), channels.Result(changed=1))
            self.assertFalse(obj.keys)
            data.use_tweak_mode = True
            self.assertEqual(channels.apply([obj], 'KEY', fields), channels.Result(changed=1))
            meta.strips.append(clip)
            self.assertEqual(channels.apply([obj], 'KEY', fields), channels.Result(shared_nla=1))
            data.use_tweak_mode = False
            clip.action_slot = object()
            self.assertEqual(channels.apply([obj], 'KEY', fields), channels.Result(changed=1))

    def test_tweak_storage_must_match_action_and_slot(self):
        obj = Object()
        data = obj.animation_data
        data.action = SimpleNamespace(is_editable=True)
        data.action_slot = SimpleNamespace(users=lambda: [obj])
        data.action_slot_handle = 1
        clip = SimpleNamespace(type='CLIP', action=data.action, action_slot=data.action_slot)
        data.nla_tracks = [SimpleNamespace(strips=[clip])]
        data.use_tweak_mode = True
        data.action_tweak_storage = data.action
        data.action_slot_handle_tweak_storage = 1
        fields = channels.fields(obj, 1)
        animation = SimpleNamespace(action_get_channelbag_for_slot=lambda action, slot: None)
        with patch.dict(sys.modules, {'bpy_extras.anim_utils': animation}):
            self.assertEqual(channels.apply([obj], 'KEY', fields), channels.Result(shared_nla=1))
            self.assertEqual(channels.apply([obj], 'RESET', fields, options=set()), channels.Result(shared_nla=1))
            self.assertFalse(obj.keys)
            self.assertEqual(obj.location[0], 2)
            data.action_slot_handle_tweak_storage = 2
            self.assertEqual(channels.apply([obj], 'KEY', fields), channels.Result(changed=1))
            data.action_tweak_storage = object()
            data.action_slot_handle_tweak_storage = 1
            self.assertEqual(channels.apply([obj], 'KEY', fields), channels.Result(changed=1))

    def test_shared_action_slot_and_readonly_action_protected(self):
        obj = Object()
        obj.animation_data.action = SimpleNamespace(is_editable=True)
        obj.animation_data.action_slot = SimpleNamespace(users=lambda: [obj, Object()])
        self.assertEqual(channels.apply([obj], 'KEY', channels.fields(obj, 7)), channels.Result(0, 3))
        obj.animation_data.action.is_editable = False
        obj.animation_data.action_slot = None
        self.assertEqual(channels.apply([obj], 'KEY', channels.fields(obj, 7)), channels.Result(0, 3))
        self.assertEqual(obj.keys, [])

    def test_nla_quaternion_group_requires_four_writable_components(self):
        obj = Object('QUATERNION')
        data = obj.animation_data
        data.use_nla, data.nla_tracks, data.use_tweak_mode = True, [object()], False
        data.action_blend_type = 'COMBINE'
        single, whole = channels.fields(obj, 8), channels.fields(obj, 120)
        self.assertEqual(channels.apply([obj], 'KEY', single), channels.Result(grouped_rotation=1))
        self.assertEqual(channels.apply([obj], 'RESET', single, options=set()), channels.Result(grouped_rotation=1))
        self.assertEqual(obj.rotation_quaternion, [0, 1, 0, 0])
        obj.lock_rotation[0] = True
        self.assertEqual(channels.apply([obj], 'KEY', whole), channels.Result(grouped_rotation=4))
        obj.lock_rotation[0] = False
        obj.driven.add(('rotation_quaternion', 2))
        self.assertEqual(channels.apply([obj], 'KEY', whole), channels.Result(grouped_rotation=4))
        self.assertEqual(obj.keys, [])
        obj.driven.clear()
        self.assertEqual(channels.apply([obj], 'KEY', whole), channels.Result(changed=4))
        data.action_blend_type = 'REPLACE'
        data.action_influence = .5
        self.assertEqual(channels.apply([obj], 'KEY', single), channels.Result(grouped_rotation=1))
        data.action_influence = 1.0
        self.assertEqual(channels.apply([obj], 'KEY', single), channels.Result(changed=1))
        data.use_tweak_mode = True
        self.assertEqual(channels.apply([obj], 'KEY', single), channels.Result(grouped_rotation=1))

    def test_reject_arbitrary_fields_and_operations(self):
        obj = Object()
        self.assertEqual(channels.apply([obj], 'PASTE', {('name', 0): 2, ('scale', -1): 4}), channels.Result(0, 2))
        with self.assertRaises(ValueError):
            channels.apply([obj], 'DELETE', channels.fields(obj, 7))


if __name__ == '__main__':
    unittest.main()
