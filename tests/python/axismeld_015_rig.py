# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private desktop, --enable-event-simulate. Exercise the unmodified face options dialog."""

import json
from math import pi
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy
from mathutils import Vector

C = bpy.context
BONES = ('Turn', 'Shift')
SHIFT = Vector((.25, -.5, .125))
BASE = [Vector((x, y, z)) for z in (-1, 1) for x, y in ((-2, -1), (2, -1), (2, 1), (-2, 1))]
TOP = [p + Vector((0, 0, .1)) for p in BASE[4:]]
FACES = [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5),
         (2, 3, 7, 6), (3, 0, 4, 7)]


def delta(i):
    return Vector(((i + 1) / 32, (i - 3) / 16, (8 - i) / 64))


def weights(i):
    w = (i + 1) / 16
    return w, 1 - w


def pose(rig, enabled):
    rig.pose.bones[BONES[0]].rotation_euler.x = pi / 2 if enabled else 0
    rig.pose.bones[BONES[1]].location = SHIFT if enabled else (0, 0, 0)
    C.view_layer.update()


def fixture():
    bpy.ops.object.select_all(action='DESELECT')
    rig = bpy.data.objects.new('TwoBones', bpy.data.armatures.new('TwoBones'))
    C.collection.objects.link(rig)
    rig.select_set(True)
    C.view_layer.objects.active = rig
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    for x, name in enumerate(BONES):
        bone = rig.data.edit_bones.new(name)
        bone.head, bone.tail = (x, 0, 0), (x, 1, 0)
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    rig.pose.bones[BONES[0]].rotation_mode = 'XYZ'
    rig.select_set(False)
    mesh = bpy.data.meshes.new('RigCage')
    mesh.from_pydata(BASE, [], FACES)
    mesh.update()
    ob = bpy.data.objects.new('RigCage', mesh)
    C.collection.objects.link(ob)
    ob.select_set(True)
    C.view_layer.objects.active = ob
    for col, name in enumerate(BONES):
        group = ob.vertex_groups.new(name=name)
        for i in range(8):
            group.add([i], weights(i)[col], 'REPLACE')
    ob.vertex_groups[0].lock_weight = True
    ob.shape_key_add(name='Basis', from_mix=False)
    key = ob.shape_key_add(name='Flex', from_mix=False)
    for i, p in enumerate(BASE):
        key.data[i].co = p + delta(i)
    ob.active_shape_key_index = 0
    ob.show_only_shape_key = False
    mod = ob.modifiers.new('Skin', 'ARMATURE')
    mod.object = rig
    mod.use_vertex_groups = True
    mod.use_bone_envelopes = mod.use_deform_preserve_volume = False
    mod.show_in_editmode = mod.show_viewport = True
    mod.show_on_cage = False
    key.value = .375
    pose(rig, True)
    return rig.name


def binding(ob, name):
    mod, = ob.modifiers
    assert mod.type == 'ARMATURE' and mod.name == 'Skin' and mod.object == bpy.data.objects[name]
    assert mod.use_vertex_groups and not mod.use_bone_envelopes and not mod.use_deform_preserve_volume
    assert mod.show_viewport and mod.show_in_editmode and not mod.show_on_cage and not mod.vertex_group
    assert [(g.name, g.lock_weight) for g in ob.vertex_groups] == [('Turn', True), ('Shift', False)]
    assert ob.active_shape_key_index == 0 and ob.data.shape_keys.use_relative
    basis, flex = ob.data.shape_keys.key_blocks
    assert (basis.name, flex.name, flex.relative_key, flex.value) == ('Basis', 'Flex', basis, .375)
    return mod.object


def evaluated(name, extruded):
    ob = C.active_object
    rig = binding(ob, name)
    me = ob.data
    basis, flex = me.shape_keys.key_blocks
    remaining = BASE + (TOP if extruded else [])
    assert len(me.vertices) == len(basis.data) == len(flex.data) == len(remaining)
    expected = []
    for v, b, f in zip(me.vertices, basis.data, flex.data):
        p, = [q for q in remaining if (q - v.co).length < 2e-6]
        remaining.remove(p)
        # A new point's source is the matching top corner of the initial box.
        i = BASE.index(p) if p in BASE else 4 + TOP.index(p)
        assert (b.co - p).length < 2e-6 and (f.co - p - delta(i)).length < 2e-6, (i, p, b.co, f.co)
        assert sorted((g.group, g.weight) for g in v.groups) == list(enumerate(weights(i))), (i, p)
        expected.append((p, i))
    measurements = []
    for posed, mix in ((False, 0.), (False, 1.), (True, 0.), (True, .375)):
        flex.value = mix
        pose(rig, posed)
        mesh = ob.evaluated_get(C.evaluated_depsgraph_get()).data
        assert len(mesh.vertices) == len(expected)
        deviations = []
        for vertex, (p, i) in zip(mesh.vertices, expected):
            q = p + mix * delta(i)
            if posed:
                a, b = weights(i)
                q = a * Vector((q.x, -q.z, q.y)) + b * (q + SHIFT)
            error = (vertex.co - q).length
            assert error < 3e-6, (posed, mix, i, p, vertex.co, q)
            deviations.append(error)
        measurements.append(dict(posed=posed, mix=mix, vertices=len(deviations), max_error=max(deviations)))
    return measurements


def select_top():
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.mesh.select_mode(type='FACE')
    bpy.ops.mesh.select_all(action='DESELECT')
    me = C.edit_object.data
    bm = bmesh.from_edit_mesh(me)
    face, = [f for f in bm.faces if all(v.co.z == 1 for v in f.verts)]
    face.select_set(True)
    bm.faces.active = face
    bm.select_history.add(face)
    bm.normal_update()
    bmesh.update_edit_mesh(me)


def suite():
    from axismeld import menubar_runtime as menu

    with view():
        name = fixture()
        select_top()
        assert bpy.ops.ed.undo_push(message='Rig before face options') == {'FINISHED'}
        win = C.window
        r = C.region
        xy = dict(x=r.x + r.width // 2, y=r.y + r.height // 2)
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', **xy)
    yield from wait()
    with view():
        binding(C.edit_object, name)
        before = edit_snapshot()
        for command in ('mesh.check_point_data', 'mesh.extrude_region.options'):
            token = menu.source_token(C)
            ok, reason = menu.available(C, 'command', command, token)
            assert token and ok, (command, reason)
            status = menu.run(C, 'command', command, token)
            print('RIG015', command, status, flush=True)
            assert status == ({'FINISHED'} if command == 'mesh.check_point_data' else {'RUNNING_MODAL'})
            identical(before, edit_snapshot())
    yield from wait()
    with view():
        identical(before, edit_snapshot())
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type='RET', value=value, **xy)
    yield from wait(10)
    with view():
        last = C.window_manager.operators[-1]
        assert last.bl_idname == 'MESH_OT_axismeld_extrude_faces', last.bl_idname
        props = last.properties
        assert props.keep_faces_together and props.divisions == 1 and props.offset == 0
        assert abs(props.thickness - .1) < 1e-7
        after = edit_snapshot()
        assert tuple(len(after[k]) for k in ('points', 'edges', 'faces')) == (12, 20, 10)
        cap, = [verts for verts, selected, hidden in after['faces'] if selected and not hidden]
        assert len(cap) == 4 and all(abs(after['points'][j][0][2] - 1.1) < 2e-6 for j in cap)
        del last, props
    for op, state in ((bpy.ops.ed.undo, before), (bpy.ops.ed.redo, after)):
        with view():
            assert op() == {'FINISHED'}
        yield from wait()
        with view():
            identical(state, edit_snapshot())
            binding(C.edit_object, name)
    with view():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        measurements = evaluated(name, True)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        binding(C.edit_object, name)
        current = edit_snapshot()
        for field in ('layers', 'points', 'meta'):
            assert current[field] == after[field], field
    with (ART / 'rig015.json').open('x', encoding='utf8') as report:
        json.dump(measurements, report, indent=2)
    print('AXISMELD_015_RIG_PASS', flush=True)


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
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    # Run isolation checks and disable the splash before the first window event.
    from axismeld_015_keys import ART, edit_snapshot, identical, view, wait
    steps = suite()
    bpy.app.timers.register(tick, first_interval=1.)
