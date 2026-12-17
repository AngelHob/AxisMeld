# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Isolated background checks of the pose set provider, with native undo and file reload."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def launch():
    from axismeld_test_environment import isolated_environment

    parser = argparse.ArgumentParser()
    parser.add_argument('--blender', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--source', action='store_true', help='Load providers from this source tree')
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=True)
    if any(root.iterdir()):
        parser.error('Use an empty output directory')
    env = isolated_environment(root)
    env['AXISMELD_POSE_SOURCE'] = str(int(args.source))
    command = [str(args.blender.resolve(strict=True)), '--background', '--factory-startup', '--offline-mode',
               '--disable-autoexec', '--python-exit-code', '1', '--python', str(Path(__file__).resolve())]
    with (root / 'events.log').open('wb') as log:
        result = subprocess.run(command, cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=150)
    if result.returncode or not (root / 'cases.json').exists():
        raise SystemExit((root / 'events.log').read_text(encoding='utf8', errors='replace')[-2200:])
    print((root / 'cases.json').read_text(encoding='utf8'))


if __name__ == '__main__' and 'bpy' not in sys.modules:
    launch()
    raise SystemExit


import bpy

sys.dont_write_bytecode = True
C = bpy.context
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.edit.use_global_undo = True
if os.environ['AXISMELD_POSE_SOURCE'] == '1':
    from importlib.util import module_from_spec, spec_from_file_location

    path = Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld'
    spec = spec_from_file_location('_test_source', path / '__init__.py')
    sys.modules[spec.name] = module_from_spec(spec)
    spec.loader.exec_module(sys.modules[spec.name])
    from _test_source import pose_sets as pose, set_management, set_membership
else:
    from axismeld import pose_sets as pose, set_management, set_membership

cases = []
pending = []


def passed(label):
    cases.append(label)
    print('PASS', label, flush=True)


def token(index):
    return pose.rows(C)[index][0]


def snapshot():
    return [(arm.name, arm.active_selection_set, arm.data.bones.active.name,
             [(g.name, tuple(g.bone_ids.keys()), g.is_selected) for g in arm.selection_sets],
             [(pb.name, pb.select, pb.hide, pb.bone.hide_select, tuple(pb.location), tuple(pb.scale))
              for pb in arm.pose.bones])
            for arm in sorted(C.objects_in_mode, key=lambda obj: obj.name)]


def animation():
    action = bpy.data.objects['Primary'].animation_data.action
    curves = [(curve.data_path, curve.array_index, [tuple(k.co) for k in curve.keyframe_points])
              for layer in action.layers for strip in layer.strips for bag in strip.channelbags
              for curve in bag.fcurves]
    assert curves
    return curves


def deny(code, fn, *args, **kwargs):
    before = snapshot()
    try:
        fn(C, *args, **kwargs)
    except set_management.SetError as exc:
        assert str(exc) == code, (str(exc), code)
    else:
        raise AssertionError(code + ' accepted')
    assert before == snapshot()


class AXISMELD_TEST_OT_pose_row(bpy.types.Operator):
    bl_idname = 'axismeld_test.pose_row'
    bl_label = 'Test pose row'
    bl_options = {'UNDO', 'INTERNAL'}

    def execute(self, context):
        pending.append(pending.pop()(context))
        return {'FINISHED'}


def history(label, operation):
    before, curves, old = snapshot(), animation(), token(0)
    pending.append(operation)
    assert bpy.ops.ed.undo_push(message='Before ' + label) == {'FINISHED'}
    assert bpy.ops.axismeld_test.pose_row('EXEC_DEFAULT', True) == {'FINISHED'}
    after = snapshot()
    assert before != after and before[1] == after[1] and curves == animation()
    if label != 'SELECT':
        assert before[0][2] == after[0][2] and before[0][4] == after[0][4]
    result = pending.pop()
    if isinstance(result, set_membership.Result):
        assert result.count == 1 and not result.warning
        result = result.token
    if result and isinstance(result, str):
        pose.details(C, result)
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert snapshot() == before and animation() == curves
    deny('MISSING', pose.details, old)
    assert bpy.ops.ed.redo() == {'FINISHED'}
    assert snapshot() == after and animation() == curves
    passed('undo-redo ' + label)
    return result


def fixture():
    bpy.ops.object.armature_add(enter_editmode=True)
    arm = C.object
    arm.name = 'Primary'
    for i in range(4):
        bone = arm.data.edit_bones.new('Control' + str(i))
        bone.head, bone.tail = (i + 1, 0, 0), (i + 1, 0, 1)
    bpy.ops.object.mode_set(mode='OBJECT')
    twin = arm.copy()
    twin.data = arm.data.copy()
    twin.name = 'Twin'
    C.collection.objects.link(twin)
    C.view_layer.update()
    twin.select_set(True)
    C.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')
    for obj in (arm, twin):
        for pb in obj.pose.bones:
            pb.select = False
        obj.data.bones.active = obj.data.bones[1]
    arm.pose.bones[2].hide = True
    arm.data.bones[3].hide_select = True
    arm.pose.bones[1].select = True
    twin.pose.bones[4].select = True
    arm.pose.bones[1].keyframe_insert(data_path='location', frame=2)
    for name, indices in [('Same', (1,)), ('Same', (0, 2, 3)), ('Empty', ()), ('Missing', ('Gone', 1)),
                          ('Duplicate', (1, 1)), ('Off', (2, 3)), ('Single', (1,))]:
        group = arm.selection_sets.add()
        group.name = name
        for i in indices:
            group.bone_ids.add().name = arm.data.bones[i].name if isinstance(i, int) else i
    arm.active_selection_set = 0
    arm.selection_sets[1].is_selected = True


def checks():
    fixture()
    rows = pose.rows(C)
    assert len(rows) == 7 and rows[0][0] != rows[1][0] and rows[0][1] != rows[1][1]
    key = token(1)
    items = pose.details(C, key)
    assert [item[3] for item in items] == [0, 1, 1] and all(item[4] for item in items)
    for index, code in ((3, 'INCOMPLETE'), (4, 'AMBIGUOUS')):
        assert not pose.editable(C, token(index)) and not pose.details(C, token(index))[0][4]
        deny(code, pose.recall, token(index))
        deny(code, pose.edit, 'ADD', token=token(index))
    deny('UNAVAILABLE', pose.recall, token(2))
    deny('UNAVAILABLE', pose.recall, token(5))
    deny('UNAVAILABLE', pose.recall, key, member=items[1][4])
    deny('MISSING', pose.recall, key, member=pose.details(C, token(0))[0][4])
    deny('LAST', pose.edit, 'REMOVE', token=token(6))
    deny('NAME', pose.edit, 'CREATE', name='  ')
    deny('DUPLICATE', pose.edit, 'RENAME', token=key, name='Empty')
    deny('DUPLICATE', pose.edit, 'CREATE', name='Same')
    assert pose.edit(C, 'ADD', token=token(0)) == token(0)
    assert pose.edit(C, 'REMOVE', token=key) == key
    from unittest.mock import patch

    before = snapshot()
    with patch.object(pose, '_append', side_effect=RuntimeError('injected append failure')):
        try:
            pose.edit(C, 'CREATE', name='Rollback')
        except RuntimeError as exc:
            assert str(exc) == 'injected append failure'
        else:
            raise AssertionError('missing failure')
    assert before == snapshot()
    passed('failed creation restored groups and active index')
    arm = C.object
    C.view_layer.objects.active = bpy.data.objects['Twin']
    deny('MISSING', pose.details, key)
    C.view_layer.objects.active = arm
    arm.selection_sets.move(0, 1)
    deny('MISSING', pose.details, key)
    arm.selection_sets.move(1, 0)
    passed('duplicate labels, missing, duplicate and locked bones, stale owner, reorder and no-ops')

    assert history('SELECT', lambda c: pose.recall(c, key)) == 2
    assert [pb.name for pb in C.object.pose.bones if pb.select] == ['Bone', 'Control0']
    assert not bpy.data.objects['Twin'].pose.bones[0].select
    C.object.pose.bones[0].select = False
    assert pose.recall(C, token(1), member=pose.details(C, token(1))[0][4]) == 0
    C.object.pose.bones[0].select = False
    history('ADD empty', lambda c: pose.edit(c, 'ADD', token=token(2)))
    history('ADD', lambda c: pose.edit(c, 'ADD', token=token(1)))
    assert C.object.selection_sets[1].bone_ids.keys() == ['Bone', 'Control1', 'Control2', 'Control0']
    history('REMOVE', lambda c: pose.edit(c, 'REMOVE', token=token(1)))
    key = token(1)
    hidden = pose.details(C, key)[1][4]
    plan = pose.prepare(C, key, hidden)
    deny('MISSING', pose.apply, key, pose.details(C, key)[0][4], plan)
    C.object.selection_sets[1].bone_ids[0].name = 'Control3'
    deny('MISSING', pose.apply, key, hidden, plan)
    C.object.selection_sets[1].bone_ids[0].name = 'Bone'
    set_membership.invalidate()
    deny('MISSING', pose.apply, key, hidden, plan)
    plan = pose.prepare(C, key, hidden)
    history('REMOVE hidden row', lambda c: pose.apply(c, key, hidden, plan))
    assert C.object.selection_sets[1].bone_ids.keys() == ['Bone', 'Control2']
    deny('MISSING', pose.apply, key, hidden, plan)
    assert C.object.active_selection_set == 0
    history('CREATE', lambda c: pose.edit(c, 'CREATE', name=' 手部 '))
    assert C.object.selection_sets[-1].name == '手部'
    assert C.object.selection_sets[-1].bone_ids.keys() == ['Control0']
    history('RENAME', lambda c: pose.edit(c, 'RENAME', token=token(-1), name='Hands'))
    assert C.object.selection_sets[-1].name == 'Hands' and C.object.active_selection_set == 0
    C.object.active_selection_set = 7
    assert history('DELETE before active', lambda c: pose.edit(c, 'DELETE', token=token(0))) == ''
    assert C.object.active_selection_set == 6 and C.object.selection_sets[6].name == 'Hands'
    history('DELETE active', lambda c: pose.edit(c, 'DELETE', token=token(-1)))
    assert C.object.active_selection_set == 5
    C.object.pose.bones[1].select = False
    deny('EMPTY', pose.edit, 'CREATE')
    deny('EMPTY', pose.edit, 'ADD', token=token(0))
    bpy.data.objects['Twin'].pose.bones[4].select = False
    history('CREATE default empty', lambda c: pose.edit(c, 'CREATE'))
    assert C.object.selection_sets[-1].name == 'SelectionSet' and not C.object.selection_sets[-1].bone_ids


def roundtrip():
    path = ROOT / 'roundtrip.blend'
    key = token(0)
    expected = snapshot(), animation()
    assert bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=False) == {'FINISHED'}
    assert key.encode() not in path.read_bytes()
    assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False) == {'FINISHED'}
    assert (snapshot(), animation()) == expected
    deny('MISSING', pose.details, key)
    assert pose.details(C, token(0))[0][0] == 'Bone'
    passed('saved native sets and keyframes, reopened without old token')


def linked():
    bpy.ops.object.mode_set(mode='OBJECT')
    data = bpy.data.objects['Primary'].data
    path = ROOT / 'arm.blend'
    bpy.data.libraries.write(str(path), {data})
    with bpy.data.libraries.load(str(path), link=True) as (_, out):
        out.armatures = [data.name]
    owner = bpy.data.objects.new('LocalOwner', out.armatures[0])
    C.scene.collection.objects.link(owner)
    C.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    owner.select_set(True)
    C.view_layer.objects.active = owner
    bpy.ops.object.mode_set(mode='POSE')
    group = owner.selection_sets.add()
    group.name = 'Linked'
    for pb in owner.pose.bones[:2]:
        group.bone_ids.add().name = pb.name
    key = token(0)
    assert owner.data.library and not pose.writable(C) and not pose.editable(C, key)
    for action in ('CREATE', 'RENAME', 'DELETE', 'ADD', 'REMOVE'):
        deny('READ_ONLY', pose.edit, action, token=key)
    deny('READ_ONLY', pose.prepare, key, pose.details(C, key)[0][4])
    passed('linked armature data, writable object, read-only provider')


def run():
    bpy.utils.register_class(AXISMELD_TEST_OT_pose_row)
    hooks = (bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre, bpy.app.handlers.load_pre)
    try:
        for hook in hooks:
            hook.append(pose.invalidate)
            hook.append(set_membership.invalidate)
        area = next(a for a in C.screen.areas if a.type == 'VIEW_3D')
        region = next(r for r in area.regions if r.type == 'WINDOW')
        with C.temp_override(window=C.window, area=area, region=region):
            checks()
        roundtrip()
        linked()
    finally:
        for hook in hooks:
            for handler in (pose.invalidate, set_membership.invalidate):
                if handler in hook:
                    hook.remove(handler)
        bpy.utils.unregister_class(AXISMELD_TEST_OT_pose_row)
    (ROOT / 'cases.json').write_text(json.dumps({'provider': pose.__file__, 'passed': cases}, indent=2),
                                     encoding='utf8')


if __name__ == '__main__':
    run()
