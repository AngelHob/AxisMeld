# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Background-only rig/Channel Box regression. Pass a new output directory after --."""

import hashlib
import json
from pathlib import Path
import sys

import bpy
from axismeld import channel_actions as ch
from bpy_extras.anim_utils import action_get_channelbag_for_slot

C = bpy.context
assert bpy.app.background and not bpy.data.filepath and sys.flags.optimize == 0
out = Path(sys.argv[sys.argv.index('--') + 1]).resolve()
out.mkdir(parents=True, exist_ok=False)
cases = []


def write(name, payload):
    (out / (name + '.json')).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf8')


def select(*objects):
    bpy.ops.object.select_all(action='DESELECT')
    for obj in objects:
        obj.select_set(True)
    C.view_layer.objects.active = objects[0]
    assert set(C.selected_editable_objects) == set(objects)


def make(name, data=None):
    obj = bpy.data.objects.new(name, data)
    C.collection.objects.link(obj)
    return obj


def build_rig():
    rig = make('Rig', bpy.data.armatures.new('Bones'))
    select(rig)
    bpy.ops.object.mode_set(mode='EDIT')
    parent = None
    for i, name in enumerate(('Root', 'Tip')):
        bone = rig.data.edit_bones.new(name)
        bone.head, bone.tail = (0, i, 0), (0, i + 1, 0)
        if parent:
            bone.parent, bone.use_connect = parent, True
        parent = bone
    bpy.ops.object.mode_set(mode='POSE')
    rig.data.bones.active = rig.data.bones['Tip']
    tip = rig.pose.bones['Tip']
    tip.rotation_mode = 'XYZ'
    for frame, angle in ((1, 0), (9, .8)):
        tip.rotation_euler.z = angle
        assert tip.keyframe_insert(data_path='rotation_euler', index=2, frame=frame)
    rig.location.x = 3
    assert C.mode == 'POSE' and C.active_pose_bone == tip
    assert ch.apply_selected(C, 'RESET', ch.fields(rig, 1)) == ch.Result()
    assert rig.location.x == 3
    bpy.ops.object.mode_set(mode='OBJECT')
    mesh = make('Skin', bpy.data.meshes.new('Cloth'))
    mesh.data.from_pydata([(-.2, 0, 0), (.2, 0, 0), (0, 2, 0)], [], [(0, 1, 2)])
    mesh.location.x = 3
    mesh.vertex_groups.new(name='Root').add([0, 1], 1, 'REPLACE')
    mesh.vertex_groups.new(name='Tip').add([2], 1, 'REPLACE')
    mesh.modifiers.new('Skin', 'ARMATURE').object = rig
    keys = C.scene.keying_sets.new(idname='TipOnly', name='Tip Only')
    keys.paths.add(rig, tip.path_from_id('rotation_euler'), index=2)
    C.scene.keying_sets.active = keys
    assert C.scene.keying_sets_all.active == keys
    cases.append('pose-mode-no-object-edit')


def curves(action, slot):
    bag = action_get_channelbag_for_slot(action, slot)
    if not bag:
        return {}
    return {f'{f.data_path}[{f.array_index}]': {
        'lock': f.lock, 'group': (f.group.name, f.group.lock) if f.group else None,
        'keys': [(tuple(p.co), p.interpolation) for p in f.keyframe_points],
        'samples': [tuple(p.co) for p in f.sampled_points],
    } for f in bag.fcurves}


def bag(obj):
    d = obj.animation_data
    return action_get_channelbag_for_slot(d.action, d.action_slot)


def state(obj):
    d = obj.animation_data
    return {
        'values': list(ch.snapshot(obj, 1023).values()),
        'locks': [tuple(obj.lock_location), tuple(obj.lock_rotation), obj.lock_rotation_w, tuple(obj.lock_scale)],
        'drivers': [(f.data_path, f.array_index, f.driver.expression) for f in d.drivers] if d else [],
        'action': ((d.action.name, d.action_slot.identifier, curves(d.action, d.action_slot))
                   if d and d.action else None),
        'tracks': [(t.name, s.name, s.action.name, s.action_slot.identifier, s.blend_type,
                    s.frame_start, s.frame_end, curves(s.action, s.action_slot))
                   for t in d.nla_tracks for s in t.strips] if d else [],
    }


def untouched():
    rig, mesh = bpy.data.objects['Rig'], bpy.data.objects['Skin']
    samples = []
    for frame in (1, 9, 5):
        C.scene.frame_set(frame)
        graph = C.evaluated_depsgraph_get()
        tip = rig.evaluated_get(graph).pose.bones['Tip']
        samples.append((frame, tuple(tip.tail), [tuple(v.co) for v in mesh.evaluated_get(graph).data.vertices]))
    assert samples[0][1] != samples[1][1] and samples[0][2] != samples[1][2]
    ks = C.scene.keying_sets_all.active
    return {
        'bones': [(b.name, b.parent.name if b.parent else None, tuple(b.head_local), tuple(b.tail_local))
                  for b in rig.data.bones],
        'evaluated': samples, 'rig': state(rig), 'skin': state(mesh),
        'keying_set': (ks.bl_idname, [(p.id.name, p.data_path, p.array_index) for p in ks.paths]),
        'source': state(bpy.data.objects['Source']),
    }


def check(label, operation, channels, expected):
    result = ch.apply_selected(C, operation, channels)
    assert result == expected, (label, result, expected)
    cases.append(label)


def exercise_tweak(name):
    obj = make(name)
    obj.location.x = 2
    obj.rotation_mode = 'QUATERNION'
    for frame in (1, 9):
        assert obj.keyframe_insert(data_path='location', index=0, frame=frame)
    d = obj.animation_data
    track = d.nla_tracks.new()
    strip = track.strips.new('Edit', 1, d.action.copy() if name == 'Tweak' else d.action)
    if name == 'TweakOtherSlot':
        strip.action_slot = d.action.slots.new(id_type='OBJECT', name='Strip')
    track.select = strip.select = True
    d.nla_tracks.active = track
    select(obj)
    main = state(obj)['action']
    d.use_tweak_mode = True
    assert d.use_tweak_mode and d.action == strip.action
    assert (d.action_tweak_storage == d.action) == (name != 'Tweak')
    assert (d.action_slot_handle_tweak_storage == d.action_slot_handle) == (name != 'TweakOtherSlot')
    before = state(obj)
    if name == 'TweakShared':
        check('tweak-main-shared-no-key', 'KEY', [('location', 0)], ch.Result(shared_nla=1))
        check('tweak-main-shared-no-reset', 'RESET', [('location', 0)], ch.Result(shared_nla=1))
        assert state(obj) == before
    else:
        if name == 'Tweak':
            check('tweak-partial-quaternion', 'KEY', ch.fields(obj, 8), ch.Result(grouped_rotation=1))
            assert state(obj) == before
        label = 'single-tweak-writable' if name == 'Tweak' else 'tweak-main-different-slot-writable'
        check(label, 'KEY', [('location', 0)], ch.Result(changed=1))
        points = bag(obj).fcurves.find('location', index=0).keyframe_points
        assert [p.co.x for p in points] == ([1, 5, 9] if name == 'Tweak' else [5])
    d.use_tweak_mode = False
    assert state(obj)['action'] == main


def exercise():
    ts = C.scene.tool_settings
    C.preferences.edit.use_keyframe_insert_available = False
    C.preferences.edit.use_keyframe_insert_needed = False
    ts.auto_keying_mode = 'ADD_REPLACE_KEYS'
    ctrl, free = make('Control'), make('Free')
    ctrl.location, ctrl.scale = (1, 2, 3), (2, 3, 4)
    for i in range(3):
        assert ctrl.keyframe_insert(data_path='location', index=i, frame=1, group='Outside')
    ctrl.lock_location[1] = True
    ctrl.driver_add('location', 2).driver.expression = '8.0'
    for i, group in enumerate(('Protected', 'Object Transforms', 'Outside')):
        assert ctrl.keyframe_insert(data_path='scale', index=i, frame=1, group=group)
    bag(ctrl).fcurves.find('scale', index=0).lock = True
    bag(ctrl).groups['Object Transforms'].lock = True
    C.scene.frame_set(5)
    select(ctrl, free)
    copied = ch.snapshot(bpy.data.objects['Source'], 7 | 448)
    ts.use_keyframe_insert_auto = ts.use_keyframe_insert_keyingset = True
    before = state(ctrl), state(free)
    check('custom-set-no-paste', 'PASTE', copied, None)
    check('custom-set-no-reset', 'RESET', tuple(copied), None)
    assert before == (state(ctrl), state(free))
    check('explicit-key-selected-only', 'KEY', [('location', 0)], ch.Result(changed=2))
    assert len(bag(free).fcurves) == 1 and bag(free).fcurves[0].data_path == 'location'
    ts.use_keyframe_insert_keyingset = False
    check('mixed-paste', 'PASTE', copied, ch.Result(changed=8, skipped=4))
    assert tuple(ctrl.location) == (7, 2, 8) and tuple(ctrl.scale) == (2, 3, 9)
    assert ch.snapshot(free, 7 | 448) == copied
    assert len(bag(ctrl).fcurves) == 6
    assert [len(bag(ctrl).fcurves.find('location', index=i).keyframe_points) for i in range(3)] == [2, 1, 1]
    assert [len(bag(ctrl).fcurves.find('scale', index=i).keyframe_points) for i in range(3)] == [1, 1, 2]
    select(ctrl)
    check('temporary-lock', 'LOCK', [('scale', 2)], ch.Result(changed=1))
    check('temporary-unlock', 'UNLOCK', [('scale', 2)], ch.Result(changed=1))
    ctrl.rotation_euler.x = .5
    missing = [('rotation_euler', 0)]
    before = state(ctrl)
    check('locked-group-no-empty-curve', 'KEY', missing, ch.Result(unkeyable=1))
    check('locked-group-no-auto-reset', 'RESET', missing, ch.Result(unkeyable=1))
    assert state(ctrl) == before
    ts.use_keyframe_insert_auto = False
    check('plain-reset-no-new-curve', 'RESET', missing, ch.Result(changed=1))
    assert len(bag(ctrl).fcurves) == 6
    ts.use_keyframe_insert_auto = True
    select(free)
    C.preferences.edit.use_keyframe_insert_available = True
    free.rotation_euler.x = .5
    check('available-only-reports-missing', 'RESET', missing, ch.Result(changed=1, failed_keys=1))
    assert free.rotation_euler.x == 0 and not bag(free).fcurves.find('rotation_euler', index=0)
    C.preferences.edit.use_keyframe_insert_available = False
    sampled = make('Sampled')
    sampled.location = (1, 2, 3)
    assert sampled.keyframe_insert(data_path='location', index=0, frame=1)
    bag(sampled).fcurves[0].convert_to_samples(start=1, end=10)
    select(sampled)
    before = state(sampled)
    check('sampled-no-auto-reset', 'RESET', [('location', 0)], ch.Result(unkeyable=1))
    assert state(sampled) == before

    shared = make('Shared')
    shared.location.x = 2
    assert shared.keyframe_insert(data_path='location', index=0, frame=1)
    d = shared.animation_data
    strip = d.nla_tracks.new().strips.new('Base', 1, d.action)
    assert strip.action_slot == d.action_slot and list(d.action_slot.users()) == [shared]
    select(shared)
    before = state(shared)
    check('same-slot-no-key', 'KEY', [('location', 0)], ch.Result(shared_nla=1))
    check('same-slot-no-reset', 'RESET', [('location', 0)], ch.Result(shared_nla=1))
    assert state(shared) == before
    other = make('Independent')
    assert other.keyframe_insert(data_path='location', index=0, frame=1)
    d = other.animation_data
    strip = d.nla_tracks.new().strips.new('Base', 1, d.action)
    strip.action_slot = d.action.slots.new(id_type='OBJECT', name='Independent')
    assert strip.action_slot != d.action_slot
    select(other)
    before = state(other)['tracks']
    check('different-slot-writable', 'KEY', [('location', 0)], ch.Result(changed=1))
    assert state(other)['tracks'] == before and len(bag(other).fcurves[0].keyframe_points) == 2

    for name in ('TweakShared', 'TweakOtherSlot', 'Tweak'):
        exercise_tweak(name)

    quat = make('Quaternion')
    quat.rotation_mode = 'QUATERNION'
    quat.rotation_quaternion = (.8, .6, 0, 0)
    assert quat.keyframe_insert(data_path='location', index=0, frame=1)
    d = quat.animation_data
    d.nla_tracks.new().strips.new('Reference', 1, d.action.copy())
    d.action_blend_type, d.use_nla = 'COMBINE', True
    C.scene.frame_set(5)
    select(quat)
    before = state(quat)
    one, whole = ch.fields(quat, 8), ch.fields(quat, 120)
    check('nla-one-no-key', 'KEY', one, ch.Result(grouped_rotation=1))
    check('nla-one-no-auto-reset', 'RESET', one, ch.Result(grouped_rotation=1))
    quat.lock_rotation[0] = True
    check('nla-locked-no-key', 'KEY', whole, ch.Result(grouped_rotation=4))
    quat.lock_rotation[0] = False
    assert state(quat) == before
    check('nla-all-four', 'KEY', whole, ch.Result(changed=4))
    assert state(quat)['tracks'] == before['tracks']
    for path, index in whole:
        points = bag(quat).fcurves.find(path, index=index).keyframe_points
        assert len(points) == 1 and points[0].co.x == 5
    bag(quat).fcurves.find('rotation_quaternion', index=2).convert_to_samples(start=1, end=10)
    before = state(quat)
    check('nla-sampled-no-reset', 'RESET', whole, ch.Result(unkeyable=1, grouped_rotation=3))
    assert state(quat) == before
    ts.use_keyframe_insert_auto = False


def snapshot():
    return {'untouched': untouched(),
            'objects': {name: state(bpy.data.objects[name])
                        for name in ('Control', 'Free', 'Sampled', 'Shared', 'Independent', 'Tweak', 'TweakShared',
                                     'TweakOtherSlot', 'Quaternion')}}


build_rig()
source = make('Source')
source.location, source.scale = (7, 6, 5), (7, 8, 9)
baseline = untouched()
write('baseline', baseline)
exercise()
expected = snapshot()
write('before-save', expected)
assert expected['untouched'] == baseline
path = out / 'rig.blend'
assert bpy.ops.wm.save_as_mainfile(filepath=str(path)) == {'FINISHED'}
digest = hashlib.sha256(path.read_bytes()).hexdigest()
assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
actual = snapshot()
write('reopened', actual)
assert actual == expected
assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
write('result', {'cases': cases, 'sha256': digest, 'module': ch.__file__, 'version': bpy.app.version_string,
                 'module_sha256': hashlib.sha256(Path(ch.__file__).read_bytes()).hexdigest()})
print('RIG_CHANNEL_ROUNDTRIP_PASS', len(cases), digest)
