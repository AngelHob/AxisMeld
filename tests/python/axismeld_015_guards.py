# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop. AXISMELD_015_GUARDS_CASES selects cases, commands or variants."""

import json
import os
from pathlib import Path
import sys
import tempfile
import traceback

import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import axismeld_015_keys as keys
finally:
    sys.path.pop(0)

C = bpy.context
REJECT = ('object_point', 'muted_nla', 'driver_point')
CASES = ('face.wrapper', 'tip.wrapper', 'bevel.wrapper', 'bevel.object_point',
         'bevel.muted_nla', 'face.key_name', 'tip.transform', 'bevel.driver_point',
         'face.driver_value', 'tip.driver_other')


def cases():
    wanted = set(os.environ.get('AXISMELD_015_GUARDS_CASES', 'all').replace(' ', '').split(','))
    menu = {}
    for name in CASES:
        command, variant = name.split('.')
        menu[name] = {name, command, variant, 'reject' if variant in REJECT else 'accept', 'all'}
    assert wanted <= set.union(*menu.values()), wanted
    return [name for name in menu if wanted & menu[name]]


def channels(action, slot):
    return [fc for layer in action.layers for strip in layer.strips for bag in strip.channelbags
            if bag.slot_handle == slot.handle for fc in bag.fcurves]


def configure(ob, variant, index):
    me = ob.data
    if variant in ('driver_point', 'driver_value', 'driver_other'):
        ob['probe'] = 0.
        curve = ob.driver_add('["probe"]')
        curve.mute = True
        curve.driver.type = 'AVERAGE'
        var = curve.driver.variables.new()
        var.type = 'SINGLE_PROP'
        target = var.targets[0]
        target.id_type = 'MESH'
        source = me
        if variant == 'driver_other':
            source = bpy.data.meshes.new('IndependentInput')
            source.from_pydata([(3., 2., 1.)], [], [])
            index = 0
        target.id = source
        if variant != 'driver_value':
            target.data_path = f'vertices[{index}].co[0]'
            assert source.path_resolve(target.data_path) == source.vertices[index].co.x
        else:
            target.data_path = 'shape_keys.' + me.shape_keys.key_blocks[1].path_from_id('value')
            assert me.path_resolve(target.data_path) == me.shape_keys.key_blocks[1].value
        assert target.id == source and curve.mute
        return target.data_path
    if variant in ('object_point', 'transform'):
        # Seed an Object slot explicitly. Inserting a nested property directly can bind its owner.
        assert ob.keyframe_insert(data_path='location', index=0, frame=1)
        ad = ob.animation_data
        fc, = channels(ad.action, ad.action_slot)
        assert fc.data_path == 'location' and fc.array_index == 0
        if variant == 'object_point':
            fc.data_path = f'data.vertices[{index}].co'
            assert tuple(ob.path_resolve(fc.data_path)) == tuple(me.vertices[index].co)
            fc.keyframe_points[0].co.y = me.vertices[index].co.x
            fc.update()
            assert not me.animation_data and fc.data_path == f'data.vertices[{index}].co'
        return fc.data_path
    if variant == 'muted_nla':
        for frame in (1, 10):
            assert me.vertices[index].keyframe_insert(data_path='co', index=0, frame=frame)
        ad = me.animation_data
        action, slot = ad.action, ad.action_slot
        track = ad.nla_tracks.new()
        strip = track.strips.new('Indexed', 1, action)
        strip.action_slot = slot
        track.mute = True
        ad.action = None
        assert track.mute and strip.action == action and strip.action_slot == slot and not ad.action
        fc, = channels(strip.action, strip.action_slot)
        assert fc.data_path == f'vertices[{index}].co' and fc.array_index == 0
        return fc.data_path
    assert variant == 'key_name'
    key = me.shape_keys
    block = key.key_blocks[1]
    block.name = 'Smile.data[0]'
    assert block.keyframe_insert(data_path='value', frame=13)
    path = block.path_from_id('value')
    assert '.data[0]' in path and path.endswith('.value') and key.path_resolve(path) == block.value
    assert path in [fc.data_path for fc in channels(key.animation_data.action, key.animation_data.action_slot)]
    return path


def animation(ob):
    ad = ob.data.animation_data
    tracks = tuple((track.mute, tuple((s.action.name, s.action_slot_handle,
                                      tuple((fc.data_path, fc.array_index, tuple(tuple(p.co) for p in fc.keyframe_points))
                                            for fc in channels(s.action, s.action_slot))) for s in track.strips))
                   for track in ad.nla_tracks) if ad else ()
    drivers = tuple((fc.data_path, fc.mute, var.type, var.targets[0].id, var.targets[0].data_path)
                    for fc in ob.animation_data.drivers for var in fc.driver.variables) if ob.animation_data else ()
    return keys.curves(ob), keys.curves(ob.data), keys.curves(ob.data.shape_keys), tracks, drivers


def prepare(command, variant):
    keys.prepare(command, 'parent')
    if variant == 'wrapper':
        return None
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    ob = C.active_object
    index = next(v.index for v in ob.data.vertices if v.select)
    path = configure(ob, variant, index)
    C.view_layer.update()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bm = bmesh.from_edit_mesh(ob.data)
    bm.verts.ensure_lookup_table()
    assert bm.verts[index].select
    if command != 'tip':
        cap, = [f for f in bm.faces if f.select]
        assert bm.verts[index] in cap.verts
    return path


def check(case):
    command, variant = case.split('.')
    name, kwargs = keys.OPS[command]
    op = getattr(bpy.ops.mesh, name)
    guard = bpy.ops.mesh.axismeld_check_point_data
    ob = C.edit_object
    me = ob.data
    before = keys.edit_snapshot()
    binding = animation(ob)
    bm = bmesh.from_edit_mesh(me)
    face = next(iter(bm.faces))
    old = (next(iter(bm.verts)), next(iter(bm.edges)), face, next(iter(face.loops)))
    assert bm.is_valid and bm.is_wrapped and all(el.is_valid for el in old)
    assert guard.poll() and op.poll(), case
    reject = variant in REJECT
    expected = {'CANCELLED'} if reject else {'FINISHED'}
    assert guard('EXEC_DEFAULT') == expected
    keys.identical(before, keys.edit_snapshot())
    assert animation(ob) == binding
    keys.record(case, 'execute')
    status = op('EXEC_DEFAULT', True, **kwargs)
    assert bmesh.from_edit_mesh(me) is bm, 'edit mesh wrapper changed'
    assert bm.is_valid and status == expected, (case, status)
    assert all(el.is_valid == reject for el in old), 'element lifetime'
    if reject:
        keys.identical(before, keys.edit_snapshot())
    else:
        assert len(bm.verts) > len(before['points'])
    fresh = next(iter(bm.verts))
    assert fresh.is_valid and animation(ob) == binding
    keys.record(case, 'wrapper', status=sorted(status), old_valid=[el.is_valid for el in old],
                vertices=len(bm.verts), same_wrapper=True)
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    assert not bm.is_valid and not fresh.is_valid
    assert animation(ob) == binding
    keys.record(case, 'exit_edit', wrapper_valid=bm.is_valid, element_valid=fresh.is_valid)
    external = binding[-1][0][3] if variant == 'driver_other' else None
    bpy.data.objects.remove(ob, do_unlink=True)
    if external is not None:
        assert external != me and not external.users
        bpy.data.meshes.remove(external)
    if not me.users:
        bpy.data.meshes.remove(me)


def suite():
    selected = cases()
    passed = []
    result = dict(selected=selected, passed=passed)
    print('GUARDS015_OUTPUT', keys.OUT, flush=True)
    for case in selected:
        try:
            with keys.view():
                path = prepare(*case.split('.'))
                keys.record(case, 'prepared', path=path)
            yield from keys.wait()
            with keys.view():
                check(case)
            passed.append(case)
            keys.record(case, 'pass')
        except Exception:
            result.update(failed=case, traceback=traceback.format_exc())
            keys.record(case, 'fail', traceback=result['traceback'])
            raise
        finally:
            (keys.OUT / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf8')
        yield from keys.wait(2)
    assert passed and passed == selected
    print('AXISMELD_015_GUARDS_PASS', len(passed), flush=True)


def tick():
    try:
        next(steps)
        return .025
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)
    return None


if __name__ == '__main__':
    keys.OUT = Path(tempfile.mkdtemp(prefix='guards015-', dir=keys.ART))
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.)
