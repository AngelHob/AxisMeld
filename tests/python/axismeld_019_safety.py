# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A valid active mesh must not authorize a destructive fallback on the other mesh."""

from pathlib import Path
import sys

import bmesh
import bpy
from axismeld import connect_options, merge_options

sys.path.insert(0, str(Path(__file__).resolve().parent))
from axismeld_019_window import C, mouse_in_view, run_cases, send_key, view, wait

DONE = {'FINISHED'}
WELD = dict(threshold=.125, use_centroid=True)


def state():
    result = {}
    for obj in C.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.index_update()
        result[obj.name] = (sorted((tuple(v.co), v.select) for v in bm.verts),
                            sorted(sorted(v.index for v in e.verts) for e in bm.edges),
                            sorted(tuple(v.index for v in f.verts) for f in bm.faces))
    assert len(result) == 2
    return result


def seed(kind):
    if C.mode == 'EDIT_MESH':
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
    if C.selected_objects:
        assert bpy.ops.object.select_all(action='DESELECT') == DONE
    for index in range(2):
        mesh = bpy.data.meshes.new('Guard')
        if kind == 'faces':
            mesh.from_pydata([(x, y, 0) for y in range(2) for x in range(3)],
                             [], [(0, 1, 4, 3), (1, 2, 5, 4)])
        else:
            mesh.from_pydata([(x, 0, 0) for x in (0, .0625, 2, 4)], [], [])
        mesh.update()
        obj = bpy.data.objects.new('Participating', mesh)
        C.collection.objects.link(obj)
        obj.select_set(True)
        if not index:
            C.view_layer.objects.active = obj
        elif kind == 'mesh':
            for frame in (1, 3):
                mesh.vertices[3].co.z = frame - 1
                assert mesh.vertices[3].keyframe_insert('co', index=2, frame=frame)
        elif kind == 'object':
            # Blender forbids keyframe_insert across IDs. A driver can reference a mesh.
            driver = obj.driver_add('location', 1).driver
            driver.type = 'AVERAGE'
            variable = driver.variables.new()
            variable.type = 'SINGLE_PROP'
            target = variable.targets[0]
            target.id_type = 'MESH'
            target.id = mesh
            target.data_path = 'vertices[3].co[0]'
        elif kind == 'transform':
            assert obj.keyframe_insert('location', index=2, frame=1)
    second = obj.name
    C.scene.frame_set(1)
    assert bpy.ops.object.mode_set(mode='EDIT') == DONE
    C.tool_settings.mesh_select_mode = (True, False, False)
    bpy.ops.mesh.select_all(action='DESELECT')
    for ob in C.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(ob.data)
        bm.verts.ensure_lookup_table()
        last = (5 if ob.name == second else 4) if kind == 'faces' else 1
        for i in (0, last):
            bm.verts[i].select_set(True)
            bm.select_history.add(bm.verts[i])
        bmesh.update_edit_mesh(ob.data, destructive=False)
    assert second != C.edit_object.name
    return second


def edit(command):
    return bpy.ops.wm.axismeld_command('EXEC_DEFAULT', True, command=command)


def blocked_dialog(op, **choices):
    yield from mouse_in_view()
    with view():
        before = state()
        result = op('INVOKE_DEFAULT', True, operation='APPLY', **choices)
        assert result == {'RUNNING_MODAL'}, result
    yield from wait(6)
    send_key('RET')
    yield from wait(9)
    with view():
        assert state() == before


def two_strips(report):
    with view():
        second = seed('faces')
        initial = state()
        connect_options._vertex.remember(method='PAIRS')
        assert edit('mesh.connect_path') == {'CANCELLED'}
        assert state() == initial
        connect_options._vertex.reset()
    yield from blocked_dialog(bpy.ops.mesh.axismeld_connect_options, method='PAIRS')
    with view():
        assert connect_options._vertex.values is None
        mesh = bpy.data.objects[second].data
        bm = bmesh.from_edit_mesh(mesh)
        bm.verts.ensure_lookup_table()
        bm.verts[5].select_set(False)
        bm.verts[4].select_set(True)
        bm.select_history.clear()
        bmesh.update_edit_mesh(mesh, destructive=False)
        del bm, mesh
        before = state()
        assert bpy.ops.ed.undo_push(message='Two valid face diagonals') == DONE
        connect_options._vertex.remember(method='PAIRS')
        assert edit('mesh.connect_path') == DONE
        assert all([0, 4] in edges and len(faces) == 3 for _, edges, faces in state().values())
        report['faces_after'] = [len(faces) for _, _, faces in state().values()]
    yield from wait()
    with view():
        assert bpy.ops.ed.undo() == DONE
    yield from wait(8)
    with view():
        assert state() == before


def animation(report):
    kind = report['current']
    with view():
        second = seed(kind)
        initial = state()
        merge_options._settings.remember(**WELD)
        if kind == 'transform':
            assert edit(merge_options.COMMAND) == DONE
            assert all(len(points) == 3 for points, _, _ in state().values())
            return
        assert edit(merge_options.COMMAND) == {'CANCELLED'}
        assert state() == initial
        merge_options._settings.reset()
    yield from blocked_dialog(bpy.ops.mesh.axismeld_merge_options, **WELD)
    with view():
        assert merge_options._settings.values is None
        assert bpy.ops.object.mode_set(mode='OBJECT') == DONE
        C.scene.frame_set(3)
        ob = bpy.data.objects[second]
        assert len(ob.data.vertices) == 4
        if kind == 'mesh':
            assert ob.data.vertices[3].co.z == 2
        if kind == 'object':
            assert ob.location.y == ob.data.vertices[3].co.x == 4
        report[kind] = tuple(ob.data.vertices[3].co)


run_cases('safety', {'faces': two_strips, 'mesh': animation, 'object': animation, 'transform': animation})
