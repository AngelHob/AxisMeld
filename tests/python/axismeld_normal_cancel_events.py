# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Offline factory GUI on a private desktop with --enable-event-simulate."""
import os
from pathlib import Path
import struct
import sys
import traceback

import bmesh
import bpy
from mathutils import Quaternion, Vector

from axismeld import menubar_runtime

C = bpy.context
assert __debug__ and bpy.app.factory_startup and not bpy.app.background and not bpy.app.online_access
assert not bpy.data.filepath and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
assert Path(bpy.app.tempdir).resolve().is_relative_to(Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True))

TOOLS = {
    'point_to_target': ('MESH_OT_point_normals', bpy.ops.mesh.point_normals),
    'rotate': ('TRANSFORM_OT_rotate_normal', bpy.ops.transform.rotate_normal),
}


def wait(frames=3):
    for _ in range(frames):
        yield


def seed(layer, partial):
    if C.mode != 'OBJECT':
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    bpy.ops.object.select_all(action='DESELECT')
    mesh = bpy.data.meshes.new('Normal cancel')
    mesh.from_pydata(
        [(-1, -1, -1), (1, -1, -1), (1, 1, -1), (-1, 1, -1),
         (-1, -1, 2), (1, -1, 2), (1, 1, 2), (-1, 1, 2)], [],
        [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
    for face in mesh.polygons:
        face.use_smooth = True
    mesh.update()
    if layer == 'packed':
        mesh.normals_split_custom_set([tuple(Vector((.1 + i % 3, 1, .2 + i % 2)).normalized())
                                       for i in range(len(mesh.loops))])
    elif layer != 'empty':
        attr = mesh.attributes.new('custom_normal', 'FLOAT_VECTOR', layer)
        assert attr.name == 'custom_normal' and attr.domain == layer
        for i, value in enumerate(attr.data):
            # Include the automatic-normal sentinel and non-unit free vectors.
            value.vector = (i + .25, 1, -.75) if i else (0, 0, 0)
    mesh.update()
    obj = bpy.data.objects.new('Normal cancel', mesh)
    C.collection.objects.link(obj)
    obj.select_set(True)
    C.view_layer.objects.active = obj
    C.view_layer.update()
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.mesh.select_mode(type='VERT')
    bpy.ops.mesh.select_all(action='SELECT')
    if partial:
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(mesh)
        bm.verts.ensure_lookup_table()
        for i in (0, 1, 4, 5):
            bm.verts[i].select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)


def snapshot(obj=None):
    """Inspect a disposable BMesh copy. Never initialize loop-normal spaces on the subject."""
    assert C.mode == 'EDIT_MESH' and C.edit_object == C.active_object
    mesh = bpy.data.meshes.new('Normal inspection')
    obj = obj if obj is not None else C.edit_object
    bm = bmesh.from_edit_mesh(obj.data).copy()
    try:
        bm.to_mesh(mesh)
        attr = mesh.attributes.get('custom_normal')
        storage = (attr.domain, attr.data_type) if attr else None
        if not attr:
            raw = b''
        elif attr.data_type == 'INT16_2D':
            raw = b''.join(struct.pack('=2h', *v.value) for v in attr.data)
        else:
            assert attr.data_type == 'FLOAT_VECTOR', storage
            raw = b''.join(struct.pack('=3f', *v.vector) for v in attr.data)
        normals = tuple(tuple(n.vector) for n in mesh.corner_normals)
        assert len(normals) == 24
        return dict(name=obj.name, storage=storage, raw=raw, normals=normals,
                    verts=tuple(tuple(v.co) for v in mesh.vertices),
                    faces=tuple(tuple(f.vertices) for f in mesh.polygons),
                    selected=tuple(v.index for v in mesh.vertices if v.select),
                    smooth=tuple(f.use_smooth for f in mesh.polygons),
                    sharp=tuple(e.use_edge_sharp for e in mesh.edges))
    finally:
        bm.free()
        bpy.data.meshes.remove(mesh)


def begin(key, route):
    if route == 'menu':
        command = 'normals.' + key
        token = menubar_runtime.source_token(C)
        enabled, reason = menubar_runtime.available(C, 'command', command, token)
        assert enabled, (command, reason)
        assert bpy.ops.wm.axismeld_menubar_execute(
            'EXEC_DEFAULT', True, kind='command', key=command, token=token) == {'FINISHED'}
    else:
        assert TOOLS[key][1]('INVOKE_DEFAULT', True) == {'RUNNING_MODAL'}


def suite():
    win, = C.window_manager.windows
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = C.preferences.view.show_tooltips = False
    C.preferences.edit.use_global_undo = True
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(20)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')
    region.data.view_rotation = Quaternion((1, 0, 0, 0))
    region.data.view_location = (0, 0, 0)
    region.data.view_perspective = 'ORTHO'
    region.data.view_distance = 12
    area.spaces.active.show_gizmo = False
    x, y = region.x + region.width // 2, region.y + region.height // 2

    def view():
        return C.temp_override(window=win, area=area, region=region)

    def move(dx, dy):
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x + dx, y=y + dy)

    def tap(key):
        for value in ('PRESS', 'RELEASE'):
            win.event_simulate(type=key, value=value, x=x, y=y + 105)

    def owners():
        return [op.bl_idname for op in win.modal_operators]

    failures = []
    checks = 0

    def compare(label, baseline, actual):
        nonlocal checks
        checks += 1
        changed = [k for k in baseline if baseline[k] != actual[k]]
        if changed:
            failures.append((label, changed))
        print('NORMAL_CHECK', label, changed, baseline['storage'], actual['storage'],
              'changed corners', sum(a != b for a, b in zip(baseline['normals'], actual['normals'])), flush=True)

    def case(key, route, layer, partial, action):
        desc = (key, route, layer, 'partial' if partial else 'full', action)
        print('NORMAL_START', desc, flush=True)
        with view():
            seed(layer, partial)
        yield from wait()
        with view():
            before = snapshot()
            expected = {'empty': None, 'packed': ('CORNER', 'INT16_2D')}.get(layer, (layer, 'FLOAT_VECTOR'))
            assert before['storage'] == expected, (desc, before['storage'])
            assert len(before['selected']) == (4 if partial else 8), desc
            assert bpy.ops.ed.undo_push(message='Normal edit baseline') == {'FINISHED'}
        for trial in range(2 if action == 'repeat' else 1):
            move(125, 0)
            yield from wait()
            assert not owners(), owners()
            with view():
                begin(key, route)
            yield from wait()
            assert TOOLS[key][0] in owners(), (desc, owners())
            if action != 'escape' and (action != 'repeat' or trial):
                if key == 'point_to_target':
                    tap('O')  # Custom Normals Modal Map: use object origin.
                else:
                    move(0, 105)
                yield from wait()
                with view():
                    preview = snapshot()
                    assert preview['normals'] != before['normals'], (desc, 'no preview')
            if action == 'switch':
                tap('G')
                yield from wait()
                assert 'TRANSFORM_OT_translate' in owners(), owners()
                with view():
                    switched = snapshot()
                    changed = [k for k in ('storage', 'raw') if switched[k] != before[k]]
                    print('NORMAL_SWITCH', desc, changed, flush=True)
                    if changed:
                        failures.append(((*desc, 'before Esc'), changed))
            tap('RET' if action == 'confirm' else 'ESC')
            yield from wait(5)
            assert not owners(), (desc, owners())
            if action == 'confirm':
                with view():
                    committed = snapshot()
                    assert committed['normals'] != before['normals'] and committed['storage'], desc
                    assert committed['verts'] == before['verts'] and committed['faces'] == before['faces'], desc
                    assert bpy.ops.ed.undo() == {'FINISHED'}
                yield from wait(7)
            with view():
                compare((*desc, trial), before, snapshot())

    for key in TOOLS:
        for route in ('menu', 'native'):
            for layer in ('empty', 'packed'):
                yield from case(key, route, layer, False, 'escape')
            yield from case(key, route, 'packed', True, 'repeat')
            yield from case(key, route, 'empty' if route == 'native' else 'packed', True, 'confirm')
        for domain in ('CORNER', 'POINT', 'FACE', 'EDGE'):
            yield from case(key, 'native', domain, True, 'escape')
    for layer in ('empty', 'packed'):
        yield from case('rotate', 'menu', layer, True, 'switch')
    print('NORMAL_CANCEL_SUMMARY', checks, len(failures), flush=True)
    assert checks == 30, checks
    assert not failures, failures
    # Enter a second normal edit while the first still has a preview. Cancelling the inner
    # operation clears its normal spaces. The first operation must release its own snapshot too.
    with view():
        seed('packed', True)
        original = snapshot()
        begin('point_to_target', 'native')
    yield from wait()
    tap('O')  # Point Normals starts in coordinates mode. Target the origin.
    yield from wait()
    with view():
        assert snapshot()['raw'] != original['raw']
        begin('point_to_target', 'native')
    yield from wait()
    assert owners().count(TOOLS['point_to_target'][0]) == 2, owners()
    tap('ESC')
    yield from wait()
    move(-42, 17)
    yield from wait()
    assert not owners(), owners()
    with view():
        assert original == snapshot()
    print('NORMAL_NESTED_RESTORED', flush=True)

    # Rotate edits every participating mesh. Keep their storage and selections independent.
    with view():
        seed('packed', False)
        first = C.edit_object
        seed('empty', True)
        second = C.edit_object
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        first.select_set(True)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert set(C.objects_in_mode_unique_data) == {first, second}
        pair = [snapshot(obj) for obj in (first, second)]
        assert pair[0]['storage'] == ('CORNER', 'INT16_2D') and pair[1]['storage'] is None
    move(125, 0)
    yield from wait()
    with view():
        begin('rotate', 'native')
    yield from wait()
    move(0, 105)
    yield from wait()
    with view():
        assert all(snapshot(obj)['raw'] != saved['raw'] for obj, saved in zip((first, second), pair))
    tap('ESC')
    yield from wait()
    assert not owners(), owners()
    with view():
        assert pair == [snapshot(obj) for obj in (first, second)]
        del first, second
    print('NORMAL_MULTI_RESTORED', flush=True)

    # Non-modal execution also shares the cleanup path. It must retain the confirmed edit.
    with view():
        seed('empty', False)
        original = snapshot()
        assert bpy.ops.ed.undo_push(message='Before point normals script') == {'FINISHED'}
        assert bpy.ops.mesh.point_normals(
            'EXEC_DEFAULT', True, target_location=(3, 2, 5)) == {'FINISHED'}
    yield from wait()
    with view():
        applied = snapshot()
        assert applied['storage'] == ('CORNER', 'INT16_2D') and applied['normals'] != original['normals']
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(7)
    with view():
        assert snapshot() == original
    print('NORMAL_SCRIPT_CONFIRM_UNDO', flush=True)
    print('NORMAL_CANCEL_EVENTS_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .035
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


bpy.app.timers.register(tick, first_interval=.8)
