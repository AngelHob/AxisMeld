# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise local mirror transforms with hidden and unselected cache entries."""
from itertools import product

import bmesh
import bpy
from mathutils import Vector


ctx = bpy.context
assert __debug__ and bpy.app.background and bpy.app.factory_startup and not bpy.app.online_access
assert not bpy.data.filepath and ctx.mode == 'OBJECT'
for other in ctx.selected_objects:
    other.select_set(False)
mesh = bpy.data.meshes.new('Local symmetry')
points = list(product((1, -1), repeat=3)) + [(4, 5, 6), (8, 7, 9)]
mesh.from_pydata(points, [], [])
obj = bpy.data.objects.new(mesh.name, mesh)
ctx.collection.objects.link(obj)
ctx.view_layer.objects.active = obj
obj.select_set(True)
ctx.view_layer.update()
assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
ctx.tool_settings.mesh_select_mode = (True, False, False)
ctx.tool_settings.use_mesh_automerge = False
mesh.use_mirror_topology = False
delta = (.125, .25, .375)


def case(axes, hidden, partners):
    mesh.use_mirror_x, mesh.use_mirror_y, mesh.use_mirror_z = (a in axes for a in 'XYZ')
    bm = bmesh.from_edit_mesh(mesh)
    for i, v in enumerate(bm.verts):
        v.hide_set(False)
        v.co = points[i]
        v.select_set(i == 0)
        if i in hidden:
            v.hide_set(True)
    bm.select_flush_mode()
    bmesh.update_edit_mesh(mesh, destructive=False)
    assert bpy.ops.transform.translate(value=delta, orient_type='GLOBAL', mirror=True,
                                       use_proportional_edit=False) == {'FINISHED'}
    bm = bmesh.from_edit_mesh(mesh)
    assert len(bm.verts) == len(points)
    for i, v in enumerate(bm.verts):
        expected = Vector(points[i])
        if i == 0 or i in partners:
            expected += Vector(tuple(x * d for x, d in zip(points[i], delta)))
        assert (v.co - expected).length < 1e-6, (axes, hidden, i, tuple(v.co), tuple(expected))
        assert v.hide == (i in hidden) and v.select == (i == 0), (i, v.hide, v.select)
    print('MIRROR_INDEX', axes, sorted(hidden), sorted(partners), flush=True)


# Coordinates are in XYZ product order. X, Y and Z flip bits 4, 2 and 1.
case('X', {3, 9}, {4})
case('X', {4, 8}, set())
case('XY', {1, 6, 9}, {2, 4})
case('XY', {3, 5, 8}, {2, 4, 6})
case('XYZ', {7, 9}, {1, 2, 3, 4, 5, 6})
assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
print('MIRROR_INDEX_PASS', 5, flush=True)
