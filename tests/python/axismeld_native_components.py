# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Small in-process smoke check for a disposable scene with a 3D View."""
from collections import Counter

import bmesh
import bpy
from axismeld import modeling_adapter as adapter


def _id(v):
    return int(v.co.x + 5 * v.co.y)


def _geometry(mesh):
    bm = bmesh.from_edit_mesh(mesh)
    return (Counter(map(_id, bm.verts)),
            Counter(tuple(sorted(map(_id, e.verts))) for e in bm.edges),
            Counter(tuple(sorted(map(_id, f.verts))) for f in bm.faces))


def _case(command, mode, keys, *, triangles=False, hidden=False, reject=False):
    c = bpy.context
    mesh = bpy.data.meshes.new('Component smoke')
    obj = bpy.data.objects.new('Component smoke', mesh)
    c.scene.collection.objects.link(obj)
    try:
        faces = [(i, i + 1, i + 6, i + 5) for i in range(20) if i % 5 != 4]
        if triangles:
            faces[5:6] = [(6, 7, 12), (6, 12, 11)]
        mesh.from_pydata([(i % 5, i // 5, 0) for i in range(25)], [], faces)
        mesh.update()
        c.view_layer.objects.active = obj
        obj.select_set(True)
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        c.tool_settings.mesh_select_mode = tuple(mode == i for i in range(3))
        assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
        bm = bmesh.from_edit_mesh(mesh)
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()
        if hidden:
            bm.faces[5].hide_set(True)
        for key in keys:
            if mode == 1:
                item = bm.edges.get(tuple(bm.verts[i] for i in key))
            else:
                item = (bm.verts if mode == 0 else bm.faces)[key]
            assert item is not None and not item.hide
            item.select_set(True)
            bm.select_history.add(item)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        before = _geometry(mesh)
        valid, why = adapter.available(c, command)
        assert valid != reject, (command, keys, why)
        if reject:
            try:
                adapter.run(c, command, invoke=False)
            except ValueError:
                assert _geometry(mesh) == before
                return
            raise AssertionError(('unexpected dispatch', command, keys))
        assert adapter.run(c, command, invoke=False) == {'FINISHED'}, (command, keys)
        return _geometry(mesh)
    finally:
        if obj.mode == 'EDIT':
            bpy.ops.object.mode_set(mode='OBJECT')
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.meshes.remove(mesh)


def check():
    c = bpy.context
    assert c.mode == 'OBJECT'
    target = next(((w, a, r) for w in c.window_manager.windows
                   for a in w.screen.areas if a.type == 'VIEW_3D'
                   for r in a.regions if r.type == 'WINDOW'), None)
    if not target:
        raise RuntimeError('Component smoke requires a 3D View window region')
    w, area, region = target
    with c.temp_override(window=w, area=area, region=region):
        old, selected = c.view_layer.objects.active, tuple(c.selected_objects)
        mode = tuple(c.tool_settings.mesh_select_mode)
        flip, detach, delete = 'mesh.flip_triangle_edge', 'mesh.detach_components', 'mesh.delete_edge_vertex'
        try:
            for obj in selected:
                obj.select_set(False)
            _case(flip, 1, [(11, 12)], reject=True)
            _case(flip, 1, [(6, 12)], triangles=True, hidden=True, reject=True)
            _case(delete, 1, [(0, 1)], reject=True)
            _case(detach, 1, [(11, 12)], reject=True)
            v, e, f = _case(flip, 1, [(6, 12)], triangles=True)
            assert not e[6, 12] and e[7, 11] == f[6, 7, 11] == f[7, 11, 12] == 1
            v, e, f = _case(delete, 0, [12])
            assert not v[12] and f[6, 7, 8, 11, 13, 16, 17, 18] == 1 and sum(f.values()) == 13
            v, e, f = _case(delete, 1, [(11, 12)])
            assert not e[11, 12] and f[6, 7, 11, 12, 16, 17] == 1 and sum(f.values()) == 15
            v, e, f = _case(detach, 0, [12])
            assert v[12] == 4 and sum(v.values()) == 28 and sum(f.values()) == 16
            v, e, f = _case(detach, 1, [(11, 12), (12, 13)])
            assert v[11] == v[13] == 1 and v[12] == e[11, 12] == e[12, 13] == 2
            v, e, f = _case(detach, 2, [5])
            assert all(v[i] == 2 for i in (6, 7, 11, 12)) and sum(v.values()) == 29 and sum(f.values()) == 16
        finally:
            c.tool_settings.mesh_select_mode = mode
            for obj in selected:
                obj.select_set(True)
            c.view_layer.objects.active = old
    print('NATIVE_COMPONENTS_OK 6 accepted, 4 rejected', flush=True)


if __name__ == '__main__':
    check()
