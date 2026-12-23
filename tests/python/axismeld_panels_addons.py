# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise a full Rigify human with the object/pose sets, channel protection and Pose Library."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


def digest(path):
    with path.open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def launch():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--repo', type=Path, default=Path.cwd())
    args = parser.parse_args()
    sys.path.insert(0, str((args.repo / 'tests/python').resolve(strict=True)))
    from axismeld_test_environment import isolated_environment

    binary = args.blender.resolve(strict=True)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    path = output / 'rig.blend'
    result = {'binarySha256': digest(binary), 'passed': False}
    for stage in ('generate', 'reopen'):
        folder = output / stage
        folder.mkdir()
        env = isolated_environment(folder)
        command = [str(binary), '--background', '--factory-startup', '--disable-autoexec', '--offline-mode',
                   '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
        log = folder / 'events.log'
        with log.open('wb') as file:
            process = subprocess.run(command, stdout=file, stderr=subprocess.STDOUT, env=env, timeout=240)
        lines = log.read_text(encoding='utf8', errors='replace')
        good = (not process.returncode and 'Blender quit' in lines and 'PANELS_ADDONS_PASS ' + stage in lines
                and not any(text in lines for text in ('Traceback', 'Not freed memory blocks', 'Error: Python'))
                and path.is_file())
        if good and stage == 'generate':
            result['sceneSha256'] = digest(path)
        elif good:
            good = digest(path) == result['sceneSha256'] and digest(binary) == result['binarySha256']
            result['passed'] = good
        result[stage] = {'returncode': process.returncode, 'cases': lines.count('ADDON_CASE '), 'passed': good}
        (output / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
        if not good:
            sys.stdout.buffer.write(log.read_bytes()[-4000:])
            raise SystemExit(1)
        print(stage, result[stage], flush=True)
    print('AXISMELD_PANELS_ADDONS_PASS', result['sceneSha256'])


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bpy
import addon_utils
from axismeld import channel_actions as ch, menubar_runtime, quick_sets as qs
from bpy_extras.anim_utils import action_get_channelbag_for_slot

C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
STAGE = ROOT.name
FILE = ROOT.parent / 'rig.blend'
STATE = ROOT.parent / 'state.json'
HANDS = ('hand_ik.L', 'hand_ik.R')
AXIS = ('location', 0)
DELTA = .03125
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve() == ROOT / 'user/config'
assert not C.preferences.filepaths.use_scripts_auto_execute
C.preferences.use_preferences_save = False


def done(result):
    assert result == {'FINISHED'}, result


def activate(rig):
    for obj in C.selectable_objects:
        obj.select_set(obj == rig)
    C.view_layer.objects.active = rig


def evaluate(rig):
    C.view_layer.update()
    evaluated = rig.evaluated_get(C.evaluated_depsgraph_get())
    return {key: list(evaluated.pose.bones[key].head) for key in ('DEF-hand.L', 'DEF-hand.R', 'DEF-spine')}


def check_shape(rig, baseline):
    from mathutils import Vector
    seen = evaluate(rig)
    for key, values in baseline.items():
        distance = (Vector(seen[key]) - Vector(values)).length
        assert distance < .00002, (key, distance)
    return seen


def objects(rig, *, creating):
    assert C.mode == 'OBJECT'
    if creating:
        activate(rig)
        users = rig.users
        done(bpy.ops.object.axismeld_quick_set(action='CREATE', name='角色', source=menubar_runtime.source_token(C)))
        rig.name = 'Actor 01'
        assert users == rig.users
    activate(bpy.data.objects['Cube'])
    token, label, names = qs.rows(C.scene)[0]
    assert label == '角色' and len(names) == 1 and names[0] != rig.name
    done(bpy.ops.object.axismeld_quick_set(action='SELECT', token=token, source=menubar_runtime.source_token(C)))
    assert C.active_object == rig and C.selected_objects == [rig]
    done(bpy.ops.object.mode_set(mode='POSE'))
    if creating:
        for bone in rig.pose.bones:
            bone.select = bone.name in HANDS
        rig.data.bones.active = rig.pose.bones[HANDS[0]].bone
        done(bpy.ops.pose.selection_set_add_and_assign())
        rig.selection_sets[rig.active_selection_set].name = 'Hands'
    for bone in rig.pose.bones:
        bone.select = False
    idx = rig.selection_sets.find('Hands')
    assert idx >= 0
    done(bpy.ops.pose.selection_set_select(selection_set_index=idx))
    rig.data.bones.active = rig.pose.bones[HANDS[0]].bone
    assert {b.name for b in C.selected_pose_bones_from_active_object} == set(HANDS)
    assert not bpy.ops.object.axismeld_quick_set.poll()
    assert qs.rows(C.scene) == [[token, label, names]]
    print('ADDON_CASE independent-object-and-pose-sets', flush=True)


def keys(rig):
    data = rig.animation_data
    bag = action_get_channelbag_for_slot(data.action, data.action_slot)
    return [[fc.data_path, fc.array_index, [list(k.co) for k in fc.keyframe_points]] for fc in bag.fcurves]


def protect(rig):
    left, right = [rig.pose.bones[name] for name in HANDS]
    data = rig.animation_data
    assert keys(rig) == [[left.path_from_id('location'), 0, [[12, DELTA]]]], keys(rig)
    assert left.location.x == DELTA and right.lock_location[0] and right.location.x == 0
    fc = action_get_channelbag_for_slot(data.action, data.action_slot).fcurves[0]
    fc.lock = True
    result = ch.apply_selected(C, 'RESET', [AXIS])
    assert result.skipped == 2 and not result.changed and left.location.x == DELTA
    fc.lock = False
    original = keys(rig)
    ref = rig.pose.bones['head'].constraints.get('Shared Slot')
    assert ref and ref.mute and ref.action == data.action and ref.action_slot == data.action_slot
    assert list(data.action_slot.users()) == [rig]
    assert not right.lock_location[1] and not left.lock_location[0]
    C.scene.frame_set(13)
    C.scene.tool_settings.use_keyframe_insert_auto = True
    for operation in ('KEY', 'RESET', 'PASTE'):
        result = ch.apply_selected(C, operation, {AXIS: .125})
        assert result.shared_constraint == 2 and not result.changed, (operation, result)
        assert keys(rig) == original and left.location.x == DELTA and right.location.x == 0
    C.scene.tool_settings.use_keyframe_insert_auto = False
    C.scene.frame_set(12)
    driven = rig.pose.bones['MCH-f_index.02_drv.L']
    assert data.drivers.find(driven.path_from_id('rotation_euler'), index=0)
    assert driven.rotation_mode not in {'QUATERNION', 'AXIS_ANGLE'}
    was_locked = driven.lock_rotation[0]
    driven.lock_rotation[0] = False
    before = driven.rotation_euler[0]
    assert ch.apply([driven], 'PASTE', {('rotation_euler', 0): .5}).skipped == 1
    assert driven.rotation_euler[0] == before and keys(rig) == original
    driven.lock_rotation[0] = was_locked
    print('ADDON_CASE protected-locked-driven-shared-slot', flush=True)


def structure(rig):
    bones = rig.pose.bones
    result = {'bones': len(bones), 'drivers': len(rig.animation_data.drivers),
              'constraints': sum(len(p.constraints) for p in bones),
              'widgets': len({p.custom_shape for p in bones if p.custom_shape}),
              'collections': len(rig.data.collections_all)}
    assert rig.data.get('rig_id') and all(result.values()) and result['bones'] > 300, result
    return result


def asset(rig, creating):
    if creating:
        assert addon_utils.check('pose_library')[1]
        from pose_library.pose_creation import PoseActionCreator, PoseCreationParams
        data = rig.animation_data
        params = PoseCreationParams(armature_ob=rig, src_action=data.action, src_action_slot=data.action_slot,
                                    src_frame_nr=12, bone_names=frozenset(HANDS), new_asset_name='Hand Pose')
        pose = PoseActionCreator(params).create()
        pose.asset_mark()
    pose = bpy.data.actions['Hand Pose']
    assert pose.asset_data and len(pose.slots) == 1
    curves = action_get_channelbag_for_slot(pose, pose.slots[0]).fcurves
    assert {fc.group.name for fc in curves} == set(HANDS)
    assert all(len(fc.keyframe_points) == 1 and fc.keyframe_points[0].co.x == 12 for fc in curves)
    for key, expected in zip(HANDS, [DELTA, 0]):
        fc = curves.find(rig.pose.bones[key].path_from_id('location'), index=0)
        assert fc and fc.keyframe_points[0].co.y == expected, key
    # Verify all 24 channels per hand against the live rig as well as comparing
    # the generated and reopened asset. A matching count cannot detect a swap.
    sizes = {'location': 3, 'rotation_quaternion': 4, 'scale': 3,
             'bbone_scalein': 3, 'bbone_scaleout': 3, 'bbone_easein': 1, 'bbone_easeout': 1,
             'bbone_rollin': 1, 'bbone_rollout': 1, 'bbone_curveinx': 1, 'bbone_curveinz': 1,
             'bbone_curveoutx': 1, 'bbone_curveoutz': 1}
    expected_channels = {}
    for name in HANDS:
        bone = rig.pose.bones[name]
        for prop, size in sizes.items():
            value = getattr(bone, prop)
            for index in range(size):
                expected_channels[bone.path_from_id(prop), index] = (name, value if size == 1 else value[index])
    assert len(curves) == len(expected_channels) == 48
    channels = []
    for fc in sorted(curves, key=lambda item: (item.data_path, item.array_index)):
        point = fc.keyframe_points[0]
        group, value = expected_channels.pop((fc.data_path, fc.array_index))
        assert fc.group.name == group and point.co.y == value, (fc.data_path, fc.array_index, point.co.y, value)
        channels.append({
            'path': fc.data_path, 'index': fc.array_index, 'group': fc.group.name,
            'key': list(point.co), 'interpolation': point.interpolation,
            'left': [point.handle_left_type, *point.handle_left],
            'right': [point.handle_right_type, *point.handle_right],
        })
    print('ADDON_CASE pose-library-asset', len(channels), flush=True)
    return channels


def generate():
    done(bpy.ops.object.armature_human_metarig_add())
    meta = C.active_object
    done(bpy.ops.pose.rigify_generate())
    rig = meta.data.rigify_target_rig
    assert rig and meta != rig
    print('ADDON_CASE full-human-rig', structure(rig), flush=True)
    objects(rig, creating=True)
    C.scene.frame_set(12)
    C.scene.tool_settings.use_keyframe_insert_auto = False
    left, right = [rig.pose.bones[name] for name in HANDS]
    baseline = evaluate(rig)
    right.lock_location[0] = True
    for operation in ('PASTE', 'KEY'):
        result = ch.apply_selected(C, operation, {AXIS: DELTA})
        assert result.changed == result.skipped == 1 and not result.failed_keys, (operation, result)
    after = evaluate(rig)
    from mathutils import Vector
    movement = {key: (Vector(after[key]) - Vector(value)).length for key, value in baseline.items()}
    assert movement['DEF-hand.L'] > .01 and max(movement['DEF-hand.R'], movement['DEF-spine']) < .00002, movement
    print('ADDON_CASE one-handed-deformation', movement, flush=True)
    channels = asset(rig, True)
    ref = rig.pose.bones['head'].constraints.new('ACTION')
    ref.name, ref.target, ref.mute = 'Shared Slot', bpy.data.objects['Cube'], True
    ref.action = rig.animation_data.action
    ref.action_slot = rig.animation_data.action_slot
    protect(rig)
    check_shape(rig, after)
    done(bpy.ops.object.mode_set(mode='OBJECT'))
    data = dict(meta=meta.name, rig=rig.name, structure=structure(rig), asset=len(channels),
                assetCurves=channels, keys=keys(rig),
                after=after, movement=movement, rig_id=rig.data['rig_id'])
    STATE.write_text(json.dumps(data, indent=2), encoding='utf8')
    done(bpy.ops.wm.save_as_mainfile(filepath=str(FILE), check_existing=False))


def reopen():
    done(bpy.ops.wm.open_mainfile(filepath=str(FILE), load_ui=False, use_scripts=False))
    expected = json.loads(STATE.read_text(encoding='utf8'))
    rig = bpy.data.objects[expected['rig']]
    assert bpy.data.objects[expected['meta']].data.rigify_target_rig == rig
    assert structure(rig) == expected['structure'] and rig.data['rig_id'] == expected['rig_id']
    objects(rig, creating=False)
    assert keys(rig) == expected['keys']
    channels = asset(rig, False)
    assert len(channels) == expected['asset'] == len(expected['assetCurves'])
    for actual, reference in zip(channels, expected['assetCurves']):
        assert actual == reference, (actual, reference)
    check_shape(rig, expected['after'])
    protect(rig)
    check_shape(rig, expected['after'])
    print('ADDON_CASE reopen-deformation-and-keys', flush=True)


preset = next(Path(p) / 'AxisMeld_Maya_2026.py' for p in bpy.utils.preset_paths('keyconfig')
              if (Path(p) / 'AxisMeld_Maya_2026.py').exists())
assert bpy.utils.keyconfig_set(str(preset))
if STAGE == 'generate':
    generate()
elif STAGE == 'reopen':
    reopen()
else:
    raise ValueError(STAGE)
print('PANELS_ADDONS_PASS', STAGE, flush=True)
