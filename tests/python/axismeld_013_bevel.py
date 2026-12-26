# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run with --background --factory-startup --offline-mode --disable-autoexec in a private test root."""
from math import isclose, radians
import os
from pathlib import Path
from types import SimpleNamespace

import bmesh
import bpy
from axismeld import smart_bevel as tool
from mathutils.bvhtree import BVHTree

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
if not hasattr(bpy.types, 'MESH_OT_axismeld_smart_bevel'):
    bpy.utils.register_class(tool.classes[0])
C = bpy.context
bevel = bpy.ops.mesh.axismeld_smart_bevel


def cube(scale=(1, 1, 1), *, plane=False, layers=False):
    if C.edit_object:
        bpy.ops.object.mode_set(mode='OBJECT')
    if plane:
        bpy.ops.mesh.primitive_plane_add()
    else:
        bpy.ops.mesh.primitive_cube_add()
    obj = C.object
    obj.scale = scale
    obj.location = (21, -12, 16)
    if layers:
        obj.data.uv_layers.new(name='UV2')
        obj.data.attributes.new('TestFace', 'INT', 'FACE')
        obj.data.attributes.new('TestPoint', 'FLOAT', 'POINT')
    C.view_layer.update()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='EDGE')
    bpy.ops.mesh.select_all(action='SELECT')
    return obj, bmesh.from_edit_mesh(obj.data)


def safe(bm):
    assert all(e.calc_length() > 1e-7 and e.is_manifold for e in bm.edges)
    assert all(f.calc_area() > 1e-12 for f in bm.faces)
    bm.faces.index_update()
    tree = BVHTree.FromBMesh(bm)
    assert not any(i != j for i, j in tree.overlap(tree))


def reject(obj, bm, **kwargs):
    before = tool._signature(obj, bm)
    assert bevel(**kwargs) == {'CANCELLED'}
    assert before == tool._signature(obj, bm)


for scale in ((2, 3, .25), (-2, 3, .25)):
    obj, bm = cube(scale)
    bpy.ops.mesh.select_all(action='DESELECT')
    edge, = [e for e in bm.edges if all(v.co.x == 1 and v.co.y == 1 for v in e.verts)]
    edge.select_set(True)
    assert bevel(width=.08, segments=1) == {'FINISHED'}
    assert len(bm.faces) == 7 and tuple(obj.scale) == scale
    points = [obj.matrix_world.to_3x3() @ v.co for v in bm.verts]
    for x, y in ((1.92, 3), (2, 2.92)):
        assert sum(isclose(abs(p.x), x, abs_tol=1e-6) and isclose(p.y, y, abs_tol=1e-6)
                   for p in points) == 2
    safe(bm)

obj, bm = cube()
bpy.ops.mesh.select_all(action='DESELECT')
reject(obj, bm)
reject(obj, bm, source='SHARP')
reject(obj, bm, source='ANGLE', angle=radians(91))
next(iter(bm.edges)).smooth = False
assert bevel(source='SHARP', width=.1, segments=2) == {'FINISHED'}
assert len(bm.faces) == 8
safe(bm)

obj, bm = cube()
bpy.ops.mesh.select_all(action='DESELECT')
assert bevel(source='ANGLE', angle=radians(89), width=.1, segments=1) == {'FINISHED'}
assert len(bm.faces) == 26
safe(bm)

obj, bm = cube(plane=True)
reject(obj, bm)
obj, bm = cube()
edge = next(iter(bm.edges))
edge.smooth = False
edge.link_faces[0].hide_set(True)
reject(obj, bm, source='SHARP')
obj, bm = cube((0, 1, 1))
reject(obj, bm)
obj, bm = cube()
reject(obj, bm, width=0)
clone = obj.copy()
C.collection.objects.link(clone)
assert not bevel.poll()
bpy.data.objects.remove(clone, do_unlink=True)
assert bevel.poll()
bpy.ops.object.mode_set(mode='OBJECT')
obj.shape_key_add(name='Basis')
bpy.ops.object.mode_set(mode='EDIT')
assert not bevel.poll()

obj, bm = cube((1, 1, .005))
op = SimpleNamespace(source='SELECTED', segments=3, width=100, profile=.5)
before = tool._signature(obj, bm)
slots, width, limit, lines = tool._preview(obj, bm, op, draw=True)
assert lines and len(slots) == 12 and 0 < width <= limit < .005
assert before == tool._signature(obj, bm)
assert bevel(width=100, segments=3) == {'FINISHED'}
safe(bm)
assert len(bm.faces) > 26

obj, bm = cube((1.321, 2.44, -.92), layers=True)
verts = bmesh.ops.create_cube(bm, size=.08)['verts']
for v in verts:
    v.co.x += 4.123
    v.hide_set(True)
face_layer = bm.faces.layers.int['TestFace']
point_layer = bm.verts.layers.float['TestPoint']
uv = bm.loops.layers.uv['UV2']
for f in bm.faces:
    f[face_layer] = 71
    for loop in f.loops:
        loop[uv].uv = (.25, .75)
for v in bm.verts:
    v[point_layer] = .625
hidden = tuple(tuple(v.co) for v in verts)
assert bevel(width=.025) == {'FINISHED'}
assert all(v.is_valid and v.hide and v[point_layer] == .625 for v in verts)
assert hidden == tuple(tuple(v.co) for v in verts)
assert len(bm.loops.layers.uv) == 2
assert all(f[face_layer] == 71 for f in bm.faces)
# Interpolation of a constant field can round by a few float32 ULPs.
assert all(abs(loop[uv].uv.x - .25) < 2e-7 and abs(loop[uv].uv.y - .75) < 2e-7
           for f in bm.faces for loop in f.loops)
safe(bm)
bpy.ops.object.mode_set(mode='OBJECT')
path = ROOT / 'smart-bevel.blend'
assert not path.exists()
assert bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True) == {'FINISHED'}
name = obj.name
assert bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False) == {'FINISHED'}
mesh = bpy.data.objects[name].data
assert len(mesh.uv_layers) == 2 and len(mesh.polygons) == 60
assert all(item.value == 71 for item in mesh.attributes['TestFace'].data)
assert 'TestPoint' in mesh.attributes
print('AXISMELD_013_BEVEL_PASS', flush=True)
