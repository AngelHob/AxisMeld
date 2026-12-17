# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Explicit parent membership, rollback and native undo in independent factory scenes."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch


def launch():
    from axismeld_test_environment import isolated_environment
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--blender', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--source', action='store_true', help='Use repository selection providers before packaging')
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True, exist_ok=False)
    binary = args.blender.resolve(strict=True)
    with binary.open('rb') as stream:
        report = {'binary': hashlib.file_digest(stream, 'sha256').hexdigest(), 'source': args.source}
    for case in ('objects', 'pose', 'mesh'):
        folder = root / case
        folder.mkdir()
        cmd = [binary, '--background', '--factory-startup', '--offline-mode', '--disable-autoexec',
               '--python-exit-code', '1', '--python', str(Path(__file__).resolve()), '--', case]
        if args.source:
            cmd.append('--source')
        log = folder / 'events.log'
        with log.open('xb') as stream:
            proc = subprocess.run(cmd, env=isolated_environment(folder), cwd=folder, stdout=stream,
                                  stderr=subprocess.STDOUT, timeout=120)
        data = log.read_bytes()
        if proc.returncode or b'REMOVE_MEMBER_OK' not in data or b'Traceback' in data:
            sys.stdout.buffer.write(data[-2200:])
            raise SystemExit(1)
        report[case] = json.loads((folder / 'result.json').read_text('utf8'))
        assert report[case]['scripts'] == report['objects']['scripts']
        print(case, report[case]['undo'])
    (root / 'result.json').write_text(json.dumps(report, indent=2), encoding='utf8')


if 'bpy' not in sys.modules:
    launch()
    raise SystemExit(0)


import bmesh
import bpy

ARGS = sys.argv[sys.argv.index('--') + 1:]
ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
C = bpy.context
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.utils.user_resource('CONFIG')).resolve().is_relative_to(ROOT)
C.preferences.use_preferences_save = False
C.preferences.edit.use_global_undo = True

if '--source' in ARGS:
    # Keep startup's installed modules untouched and resolve all relative imports in the source package.
    path = Path(__file__).resolve().parents[2] / 'scripts/modules/axismeld/__init__.py'
    spec = importlib.util.spec_from_file_location('_remove_source', path)
    package = sys.modules[spec.name] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(package)
    from _remove_source import component_sets, quick_sets, set_management as sets, set_membership as api
else:
    from axismeld import component_sets, quick_sets, set_management as sets, set_membership as api

print('PROVIDER', api.__file__, flush=True)
UNDO = []
pending = []


class AXISMELD_TEST_OT_remove_member(bpy.types.Operator):
    """Use native operator undo without a window or any production UI registration"""
    bl_idname = 'axismeld_test.remove_member'
    bl_label = 'Test explicit member removal'
    bl_options = {'UNDO', 'INTERNAL'}

    def execute(self, context):
        plan = pending.pop()
        try:
            pending.append(api.apply(context, plan))
        except (sets.SetError, RuntimeError) as error:
            pending.append(error)
            return {'CANCELLED'}
        return {'FINISHED'}


def submit(plan):
    assert not pending
    pending.append(plan)
    status = bpy.ops.axismeld_test.remove_member('EXEC_DEFAULT', True)
    result = pending.pop()
    if isinstance(result, Exception):
        assert status == {'CANCELLED'}
        raise result
    assert status == {'FINISHED'} and isinstance(result, api.Result)
    return result


def rejected(reason, fn, *args, **kwargs):
    try:
        fn(*args, **kwargs)
    except (sets.SetError, RuntimeError) as exc:
        assert str(exc) == reason, (reason, exc)
    else:
        raise AssertionError('Expected ' + reason)


def history(label, plan, snapshot, *, warning=''):
    before = snapshot()
    assert bpy.ops.ed.undo_push(message='Before ' + label) == {'FINISHED'}
    result = submit(plan)
    assert result.warning == warning and result.count == plan.count
    after = snapshot()
    assert before != after
    assert bpy.ops.ed.undo() == {'FINISHED'}
    assert snapshot() == before
    rejected('MISSING', submit, plan)
    assert snapshot() == before
    assert bpy.ops.ed.redo() == {'FINISHED'}
    assert snapshot() == after
    UNDO.append(label)
    print('UNDO_REDO', label, flush=True)
    return result


def object_state():
    return (C.scene.axismeld_quick_sets, C.object.name,
            sorted((o.name, o.axismeld_quick_members, o.select_get(), o.hide_get()) for o in C.scene.objects))


def objects():
    active, target, keep = C.object, bpy.data.objects['Camera'], bpy.data.objects['Light']
    target.hide_set(True)

    def create(name):
        return quick_sets.edit(bpy.data, C.scene, 'CREATE', name=name, members=[target, keep])

    token, sibling = create('Main'), create('Sibling')
    copy = C.scene.copy()
    copy_name, directory = copy.name, copy.axismeld_quick_sets
    plan = api.prepare(C, token, target, 'OBJECT')
    before = object_state()
    write = sets._write

    def fail(owner, key, value):
        if key == quick_sets.SETS:
            raise RuntimeError('scene write')
        write(owner, key, value)

    with patch.object(sets, '_write', fail):
        rejected('scene write', submit, plan)
    assert before == object_state()
    rejected('MISSING', api.prepare, C, token, active, 'OBJECT')
    with C.temp_override(scene=copy, view_layer=copy.view_layers[0]):
        rejected('MISSING', api.apply, C, plan)
    assert before == object_state()
    result = history('hidden object', plan, object_state)
    target, keep = bpy.data.objects['Camera'], bpy.data.objects['Light']
    copy = bpy.data.scenes[copy_name]
    assert result.token != token and result.count == 1 and quick_sets.members(C.scene, result.token) == (keep,)
    assert copy.axismeld_quick_sets == directory and quick_sets.members(copy, token) == (target, keep)
    assert quick_sets.members(C.scene, sibling) == (target, keep)
    assert C.selected_objects == [C.scene.objects['Cube']] and target.hide_get()
    rejected('LAST', api.prepare, C, result.token, keep, 'OBJECT')
    rejected('MISSING', api.prepare, C, token, target, 'OBJECT')
    duplicate = target.copy()
    C.collection.objects.link(duplicate)
    C.view_layer.update()
    rejected('AMBIGUOUS', api.prepare, C, sibling, target, 'OBJECT')


def pose_state():
    arm = bpy.data.objects['Rig']
    assert C.mode == 'POSE' and C.object == arm
    return ([(g.name, [b.name for b in g.bone_ids]) for g in arm.selection_sets], arm.active_selection_set,
            [b.name for b in arm.pose.bones if b.select], arm.data.bones.active.name,
            [b.name for b in arm.data.bones if b.hide], [b.name for b in arm.pose.bones if b.hide],
            sorted(b.name for b in C.visible_pose_bones), sorted(b.name for b in C.selected_pose_bones))


def pose():
    bpy.ops.object.armature_add(enter_editmode=True)
    arm = C.object
    arm.name = 'Rig'
    for i in range(2):
        bone = arm.data.edit_bones.new('Extra' + str(i))
        bone.head, bone.tail = (i + 1, 0, 0), (i + 1, 0, 1)
    bpy.ops.object.mode_set(mode='POSE')
    bones = list(arm.data.bones)
    for bone in arm.pose.bones:
        bone.select = bone.name == bones[2].name
    arm.data.bones.active = bones[2]
    # Bone.hide only controls Edit Mode. Verify actual pose visibility independently.
    target = arm.pose.bones[bones[0].name]
    bones[0].hide = True
    assert not target.hide and target in C.visible_pose_bones
    target.hide = True
    assert target not in C.visible_pose_bones and arm.pose.bones[bones[1].name] in C.visible_pose_bones
    assert C.active_pose_bone.bone == bones[2] and C.selected_pose_bones == [C.active_pose_bone]
    for _ in range(2):
        group = arm.selection_sets.add()
        group.name = 'Same'
        for bone in bones[:2]:
            group.bone_ids.add().name = bone.name
    arm.active_selection_set = 1
    group = arm.selection_sets[0]
    assert arm.selection_sets[1].name == group.name == 'Same'
    plan = api.prepare(C, group, bones[0], 'BONE')
    assert plan == api.prepare(C, group, arm.pose.bones[bones[0].name], 'BONE')
    group.name = 'Changed'
    rejected('MISSING', submit, plan)
    group.name = 'Same'
    group.bone_ids.add().name = bones[0].name
    rejected('AMBIGUOUS', api.prepare, C, group, bones[0], 'BONE')
    group.bone_ids[2].name = 'Missing'
    rejected('INCOMPLETE', api.prepare, C, group, bones[0], 'BONE')
    group.bone_ids.remove(2)
    before = pose_state()
    assert before[4] == before[5] == [target.name] and target.name not in before[6]
    plan = api.prepare(C, group, target, 'BONE')
    result = history('non-active bone set', plan, pose_state)
    after = pose_state()
    assert result.token is None and result.count == 1
    assert after[0][0][1] == before[0][0][1][1:] and after[0][1] == before[0][1] and after[1:] == before[1:]
    print('POSE_HIDDEN_OK', after[4:], flush=True)
    arm = C.object
    rejected('LAST', api.prepare, C, arm.selection_sets[0], arm.data.bones[1], 'BONE')


def mesh_state():
    rows = []
    for obj in sorted(C.objects_in_mode, key=lambda o: o.name):
        bm = bmesh.from_edit_mesh(obj.data)
        layers = []
        for seq in (bm.verts, bm.edges, bm.faces):
            for store in (seq.layers.int, seq.layers.float_vector):
                for key in sorted(store.keys()):
                    layer = store[key]
                    layers.append((key, [v[layer] if type(v[layer]) is int else tuple(v[layer]) for v in seq]))
        rows.append((obj.name, obj.axismeld_component_sets, layers, getattr(obj.data.attributes.active, 'name', None),
                     C.edit_object.name, tuple(C.tool_settings.mesh_select_mode),
                     [(type(e).__name__, e.index) for e in bm.select_history],
                     bm.faces.active.index if bm.faces.active else -1,
                     tuple((e.select, e.hide) for seq in (bm.verts, bm.edges, bm.faces) for e in seq)))
    return rows


def mesh():
    obj = C.object
    other = obj.copy()
    other.data = obj.data.copy()
    other.name = 'Twin'
    C.collection.objects.link(other)
    C.view_layer.update()
    other.select_set(True)
    bpy.ops.object.mode_set(mode='EDIT')
    C.tool_settings.mesh_select_mode = (False, False, True)
    bpy.ops.mesh.select_all(action='SELECT')
    token = component_sets.edit(C, 'CREATE', name='Main')
    sibling = component_sets.edit(C, 'CREATE', name='Sibling')
    C.tool_settings.mesh_select_mode = (True, False, False)
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bm.verts[0].select_set(True)
    token = component_sets.edit(C, 'ADD', token=token)
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bm.faces[0].hide_set(True)
    bm.faces[3].select_set(True)
    bm.faces.active = bm.faces[3]
    bm.select_history.add(bm.faces[3])
    bm.select_flush_mode()
    bmesh.update_edit_mesh(obj.data)
    plan = api.prepare(C, token, obj, 'FACE', subset=(0, 1, 1))
    assert plan.count == 2
    for subset in ((), (0, 12), (-1,), (1, True), (2.0,)):
        rejected('MISSING', api.prepare, C, token, obj, 'FACE', subset=subset)
    rejected('MISSING', api.prepare, C, token, obj, 'ALL', subset=(0,))
    rejected('MISSING', api.prepare, C, token, obj, 'EDGE')
    bm.faces[0].verts[0].co.x += 2
    rejected('MISSING', submit, plan)
    bm.faces[0].verts[0].co.x -= 2
    before = mesh_state()
    write = sets._write
    writes = []

    def fail(owner, key, value):
        writes.append(key)
        if len(writes) == 2:
            raise RuntimeError('second write')
        write(owner, key, value)

    with patch.object(sets, '_write', fail):
        rejected('second write', submit, plan)
    assert mesh_state() == before
    plan = api.prepare(C, token, obj, 'FACE', subset=(0, 1))
    result = history('partial face set', plan, mesh_state)
    obj, other = C.scene.objects['Cube'], C.scene.objects['Twin']
    members = component_sets.members(C, result.token)
    assert set(members[obj]['FACE']) == {2, 3, 4, 5} and set(members[obj]['POINT']) == {0}
    assert len(members[other]['FACE']) == 6 and len(component_sets.members(C, sibling)[obj]['FACE']) == 6
    assert [row[3:] for row in mesh_state()] == [row[3:] for row in before]
    result = history('point domain', api.prepare(C, result.token, obj, 'POINT'), mesh_state)
    obj = C.scene.objects['Cube']
    assert list(component_sets.members(C, result.token)[obj]) == ['FACE']
    result = history('all domains on owner', api.prepare(C, result.token, obj, 'ALL'), mesh_state)
    obj, other = C.scene.objects['Cube'], C.scene.objects['Twin']
    assert set(component_sets.members(C, result.token)) == {other} and result.count == 4
    rejected('LAST', api.prepare, C, result.token, other, 'ALL')
    assert len(component_sets.members(C, sibling)[obj]['FACE']) == 6
    plan = api.prepare(C, result.token, other, 'FACE', subset=(2,))
    with patch.object(component_sets.evidence, 'remove', side_effect=RuntimeError('cleanup')):
        result = history('committed cleanup warning', plan, mesh_state, warning='CLEANUP')
    assert len(component_sets.members(C, result.token)[C.scene.objects['Twin']]['FACE']) == 5

    for mode, domain in (((True, False, False), 'POINT'), ((False, True, False), 'EDGE')):
        C.tool_settings.mesh_select_mode = mode
        bpy.ops.mesh.select_all(action='SELECT')
        token = component_sets.edit(C, 'CREATE', name=domain)
        obj = C.scene.objects['Twin']
        old = set(component_sets.members(C, token)[obj][domain])
        plan = api.prepare(C, token, obj, domain, subset=(0, 1))
        result = history('partial ' + domain, plan, mesh_state)
        assert set(component_sets.members(C, result.token)[C.scene.objects['Twin']][domain]) == old - {0, 1}


bpy.utils.register_class(AXISMELD_TEST_OT_remove_member)
hooks = bpy.app.handlers
# The installed UI owns the normal invalidation hooks. The source-only alias
# needs separate callbacks because its module state is deliberately isolated.
callbacks = (hooks.load_pre, hooks.undo_pre, hooks.redo_pre) if '--source' in ARGS else ()
for hook in callbacks:
    hook.append(api.invalidate)
try:
    {'objects': objects, 'pose': pose, 'mesh': mesh}[ARGS[0]]()
    modules = (sets, quick_sets, component_sets, api)
    hashes = {m.__name__: hashlib.sha256(Path(m.__file__).read_bytes()).hexdigest() for m in modules}
    (ROOT / 'result.json').write_text(json.dumps(dict(undo=UNDO, scripts=hashes), indent=2), encoding='utf8')
finally:
    for hook in callbacks:
        if api.invalidate in hook:
            hook.remove(api.invalidate)
    bpy.utils.unregister_class(AXISMELD_TEST_OT_remove_member)
print('REMOVE_MEMBER_OK', ARGS[0], flush=True)
