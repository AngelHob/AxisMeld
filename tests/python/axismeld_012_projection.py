# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""#86 delta. Factory-startup only. In the private GUI also open native popups and undo."""
import json
import os
from pathlib import Path
import sys
import traceback

import bmesh
import bpy

from axismeld import context_face_mapping as mapping, hotbox_runtime as runtime
from axismeld.uv_editor import seam_field, viewport

C = bpy.context
GUI = not bpy.app.background
assert __debug__ and bpy.app.factory_startup and not bpy.data.filepath
if GUI:
    assert not bpy.app.online_access and os.environ['AXISMELD_TEST_DESKTOP'].startswith('AxisMeldTest_')
    root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve(strict=True)
    assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
report = Path(os.environ['AXISMELD_TEST_ARTIFACTS']) / 'projection-012.json'
records = []


def record(command, **data):
    records.append(dict(command=command, **data))
    report.write_text(json.dumps(records, indent=2), encoding='utf8')
    print('PROJECTION_DELTA', records[-1], flush=True)


def wait(n=4):
    if GUI:
        yield from range(n)


def verify_row(command):
    root = {'object': 'context.modeling_object', 'edge': 'context.modeling_edge',
            'face': 'context.modeling_face', 'all': 'context.create'}[command.split('.')[1]]
    doc = json.loads(runtime.snapshot(C, direct_root=root, include_workflows=False))
    rows = list(doc['menus'])
    for row in rows:
        rows.extend(row['children'])
    item, = [row for row in rows if row['command'] == command]
    assert item['enabled'] and mapping.ALL_ROWS[item['id']] == command, item
    return item['id']


def attrs():
    obj = C.active_object
    mesh = obj.data
    return (obj.name, mesh.name, tuple(item.name for item in C.selected_objects),
            len(bpy.data.objects), len(bpy.data.meshes), C.mode,
            tuple((tuple(v.co), v.select, v.hide) for v in mesh.vertices),
            tuple((e.use_seam, e.use_edge_sharp, e.select, e.hide) for e in mesh.edges),
            tuple((f.select, f.hide, tuple(f.vertices)) for f in mesh.polygons),
            tuple(tuple(p.vector) for p in mesh.uv_layers['Keep'].uv))


def uv():
    data = C.active_object.data
    if C.mode == 'OBJECT':
        return tuple(tuple(p.vector) for p in data.uv_layers.active.uv)
    bm = bmesh.from_edit_mesh(data)
    layer = bm.loops.layers.uv.active
    return tuple(tuple(l[layer].uv) for f in bm.faces for l in f.loops)


def axis_check(axis):
    data = C.active_object.data
    values = uv()
    for q, loop in zip(values, data.loops):
        x, y, z = data.vertices[loop.vertex_index].co
        u, v = {'x': (y, z), 'y': (-x, z), 'z': (x, y)}[axis]
        assert q == ((u + 1) / 2, (v + 1) / 2), (axis, q, x, y, z)


def suite():
    win, = C.window_manager.windows
    C.preferences.use_preferences_save = False
    C.preferences.view.show_splash = False
    C.preferences.edit.use_global_undo = True
    assert bpy.utils.keyconfig_set(bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig'))
    yield from wait(10)
    if not GUI:
        win.workspace['axismeld_maya_layout'] = 1
    elif not win.workspace.get('axismeld_maya_layout'):
        assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
        yield from wait(24)
    area = max((a for a in win.screen.areas if a.type == 'VIEW_3D'), key=lambda a: a.width * a.height)
    region = area.axismeld_active_view_region or next(r for r in area.regions if r.type == 'WINDOW')

    def view():
        return C.temp_override(window=win, area=area, region=region)

    with view():
        bpy.ops.object.camera_add(location=(0, 0, 9))
        C.scene.camera = C.active_object
        bpy.ops.mesh.primitive_cube_add()
        mesh = C.active_object.data
        mesh.uv_layers.active.name = 'Keep'
        mesh.uv_layers.new(name='Project', do_init=False)
        mesh.uv_layers.active_index = 1
        mesh.edges[1].use_seam = True
        mesh.edges[2].use_edge_sharp = True
        mesh.vertices[3].select = False
        mesh.polygons[2].hide = True
        duplicate = C.active_object.copy()
        C.scene.collection.objects.link(duplicate)
        assert not mapping.available(C, 'mapping.object.planar')[0]
        bpy.data.objects.remove(duplicate, do_unlink=True)
        camera, C.scene.camera = C.scene.camera, None
        assert not mapping.available(C, 'mapping.object.camera')[0]
        C.scene.camera = camera
        camera.location.z = -8
        C.view_layer.update()
        before = attrs(), uv()
        assert runtime.dispatch(C, 'mapping.object.camera') == {'CANCELLED'}
        assert before == (attrs(), uv())
        camera.location.z = 9
        C.view_layer.update()
        del camera, mesh
    yield from wait()
    for command in mapping.OBJECT_ROWS.values():
        with view():
            row = verify_row(command)
            if not command.endswith('.options'):
                for point in C.active_object.data.uv_layers.active.uv:
                    point.vector = (2, 3)
            if GUI:
                bpy.ops.ed.undo_push(message=command)
            original, before = attrs(), uv()
            if command.endswith('.options'):
                action = mapping._key(command)
                fields = C.window_manager.axismeld_uv_fields
                assert all(hasattr(fields, field) for field in viewport._OPTIONS[action])
                if GUI:
                    result = runtime.dispatch(C, command, polygon_row=row)
                    assert result & {'RUNNING_MODAL', 'INTERFACE', 'FINISHED'}, (command, result)
            else:
                assert runtime.dispatch(C, command, polygon_row=row + '.forged') == {'CANCELLED'}
                assert runtime.dispatch(C, command, polygon_row=row) == {'FINISHED'}, command
                assert attrs() == original and uv() != before, command
                if 'planar_' in command:
                    axis_check(command[-1])
        yield from wait()
        if command.endswith('.options'):
            if GUI:
                for value in ('PRESS', 'RELEASE'):
                    win.event_simulate(type='ESC', value=value)
                yield from wait()
            with view():
                assert before == uv() and original == attrs()
            record(command, row=row, popup=GUI, unchanged=True)
        else:
            if GUI:
                with view():
                    assert bpy.ops.ed.undo() == {'FINISHED'}
                yield from wait()
                with view():
                    assert before == uv() and original == attrs(), command
            record(command, row=row, data=True, undo=GUI)

    for command in (mapping.OBJECT_BORDER, mapping.ALL_BORDER, mapping.EDGE_BORDER):
        with view():
            obj = C.active_object
            if command == mapping.ALL_BORDER:
                obj.select_set(False)
            if command == mapping.EDGE_BORDER:
                obj.select_set(True)
                obj.data.polygons[2].hide = False
                bpy.ops.object.mode_set(mode='EDIT')
                bpy.ops.mesh.select_mode(type='EDGE')
                bpy.ops.mesh.select_all(action='SELECT')
            row = verify_row(command)
            fields = C.window_manager.axismeld_uv_fields
            field = seam_field(C) if C.mode == 'EDIT_MESH' else 'object_uv_borders'
            initial = getattr(fields, field)
            before = uv()
            source = row if command != mapping.EDGE_BORDER else ''
            assert runtime.dispatch(C, command, polygon_row=source) == {'FINISHED'} and getattr(fields, field) != initial
        yield from wait()
        with view():
            assert runtime.dispatch(C, command) == {'FINISHED'} and getattr(fields, field) == initial
            assert uv() == before
            record(command, row=row, toggled=True)
    for index, axis in enumerate('xyz'):
        command = 'mapping.face.planar_' + axis
        with view():
            bpy.ops.mesh.select_mode(type='FACE')
            bpy.ops.mesh.select_all(action='DESELECT')
            assert not mapping.available(C, command)[0]
            mesh = C.edit_object.data
            bm = bmesh.from_edit_mesh(mesh)
            face = next(f for f in bm.faces if f.normal[index] < -.9)
            face.select_set(True)
            layer = bm.loops.layers.uv.active
            for loop in face.loops:
                loop[layer].uv = (3, 4)
            bmesh.update_edit_mesh(mesh)
            row = verify_row(command)
            before = uv()
            if GUI:
                bpy.ops.ed.undo_push(message=command)
            assert runtime.dispatch(C, command) == {'FINISHED'}
            assert sum(a != b for a, b in zip(before, uv())) == 4
            del face, bm, mesh, layer
        if GUI:
            yield from wait()
            with view():
                assert bpy.ops.ed.undo() == {'FINISHED'}
            yield from wait()
            with view():
                assert before == uv()
        record(command, row=row, undo=GUI, changed=4)
    with view():
        bpy.ops.object.mode_set(mode='OBJECT')
        mesh = C.active_object.data
        while mesh.uv_layers:
            mesh.uv_layers.remove(mesh.uv_layers.active)
        assert runtime.dispatch(C, 'mapping.object.planar_z') == {'FINISHED'}
        assert len(mesh.uv_layers) == 1
        axis_check('z')
    assert len(records) == 21
    print('AXISMELD_PROJECTION_012_PASS', flush=True)


steps = suite()


def tick():
    try:
        next(steps)
        return .04
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(1)


if GUI:
    bpy.app.timers.register(tick, first_interval=1)
else:
    list(steps)
