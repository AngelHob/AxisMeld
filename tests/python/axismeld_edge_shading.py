# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cylinder corner normals. Run with --factory-startup --background --offline-mode."""
import bmesh
import bpy
from mathutils import Vector


def setup():
    bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=1, depth=2)
    obj = bpy.context.active_object
    mesh = obj.data
    for polygon in mesh.polygons:
        polygon.use_smooth = False
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    bpy.ops.mesh.select_mode(type='EDGE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(mesh)
    edge, = [e for e in bm.edges if all(v.co.y < -.99 for v in e.verts)]
    edge.select_set(True)
    bmesh.update_edit_mesh(mesh, destructive=False)
    return obj


def apply(soft):
    from axismeld.modeling_mesh import SPECS
    key = 'normals.soften_edges' if soft else 'normals.harden_edges'
    call, = next(s.calls for s in SPECS if s.id == key)
    group, name = call.operator.split('.')
    assert call.undo
    assert getattr(getattr(bpy.ops, group), name)('EXEC_DEFAULT', True, **dict(call.kwargs)) == {'FINISHED'}


def geometry(mesh):
    bm = bmesh.from_edit_mesh(mesh)
    return (tuple((tuple(v.co), v.select, v.hide) for v in bm.verts),
            tuple((tuple(v.index for v in e.verts), e.select, e.hide) for e in bm.edges),
            tuple((tuple(v.index for v in f.verts), f.select, f.hide) for f in bm.faces))


def normals(mesh):
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    result = {(face.index, mesh.loops[i].vertex_index): Vector(mesh.corner_normals[i].vector)
              for face in mesh.polygons for i in face.loop_indices}
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    return result


def check():
    mesh = setup().data
    bm = bmesh.from_edit_mesh(mesh)
    target, = [e for e in bm.edges if e.select]
    ends = [v.index for v in target.verts]
    left, right = (f.index for f in target.link_faces)
    affected = {(f, v) for v in ends for f in (left, right)}
    sides = {e.index for f in target.link_faces for e in f.edges if e != target}
    original = geometry(mesh)
    raw = normals(mesh)
    for soft in (True, False, True):
        apply(soft)
        assert geometry(mesh) == original
        bm = bmesh.from_edit_mesh(mesh)
        actual = normals(mesh)
        dots = [actual[left, v].dot(actual[right, v]) for v in ends]
        print('EDGE_NORMALS', soft, dots, flush=True)
        assert all(d > .99999 if soft else d < .8 for d in dots), dots
        assert all((raw[k] - n).length < 1e-5 for k, n in actual.items() if k not in affected or not soft)
        bm = bmesh.from_edit_mesh(mesh)
        assert {f.index for f in bm.faces if f.smooth} == {left, right}
        assert all(not e.smooth for e in bm.edges if e.index in sides)
        assert all(e.smooth for e in bm.edges if not e.select and e.index not in sides)
    print('AXISMELD_EDGE_SHADING_PASS', flush=True)


if __name__ == '__main__':
    assert bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
    check()
