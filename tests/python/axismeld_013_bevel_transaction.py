# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Only exercise the 0.1.13 bevel write transaction and parameter boundaries."""
import os
from pathlib import Path
from unittest.mock import patch

import bmesh
import bpy
from axismeld import smart_bevel as tool

root = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(root)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(root)
if not hasattr(bpy.types, 'MESH_OT_axismeld_smart_bevel'):
    bpy.utils.register_class(tool.classes[0])
C = bpy.context
bevel = bpy.ops.mesh.axismeld_smart_bevel


def fixture():
    if C.edit_object:
        bpy.ops.object.mode_set(mode='OBJECT')
    bpy.ops.mesh.primitive_cube_add()
    obj = C.object
    obj.scale = (-1.21, .68, 2.33)
    mesh = obj.data
    mesh.uv_layers.new(name='Detail')
    for name, kind, domain in (('PointId', 'INT', 'POINT'), ('EdgeWeight', 'FLOAT', 'EDGE'),
                               ('Patch', 'INT', 'FACE'), ('Sample', 'INT', 'CORNER')):
        mesh.attributes.new(name, kind, domain)
    C.view_layer.update()
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_mode(type='EDGE')
    bpy.ops.mesh.select_all(action='DESELECT')
    bm = bmesh.from_edit_mesh(mesh)
    for v in bmesh.ops.create_cube(bm, size=.3)['verts']:
        v.co.x += 6
        v.hide_set(True)
    for i, v in enumerate(bm.verts):
        v[bm.verts.layers.int['PointId']] = i + 81
    for i, e in enumerate(bm.edges):
        e[bm.edges.layers.float['EdgeWeight']] = i / 32
        e.smooth = i % 2 == 0
        e.seam = i % 3 == 0
    for i, f in enumerate(bm.faces):
        f[bm.faces.layers.int['Patch']] = -i
        f.uv_select = i % 2 == 0
        for j, loop in enumerate(f.loops):
            loop[bm.loops.layers.int['Sample']] = 10 * i + j
            loop.uv_select_vert = j % 2 == 0
            loop.uv_select_edge = j == 1
            for k, layer in enumerate(bm.loops.layers.uv.values()):
                loop[layer].uv = (i * .21 + k, j * .13 + .04)
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    bm.faces.active = bm.faces[2]
    for e in (bm.edges[3], bm.edges[0]):
        e.select_set(True)
        bm.select_history.add(e)
    bm.uv_select_sync_valid = True
    bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=True)
    return obj, bm


def snapshot(obj, bm):
    for seq in (bm.verts, bm.edges, bm.faces):
        seq.index_update()
    return dict(
        topology=tool._signature(obj, bm),
        points=[v[bm.verts.layers.int['PointId']] for v in bm.verts],
        edges=[(e.seam, e[bm.edges.layers.float['EdgeWeight']]) for e in bm.edges],
        faces=[(f.uv_select, f[bm.faces.layers.int['Patch']]) for f in bm.faces],
        loops=[(l.uv_select_vert, l.uv_select_edge, l[bm.loops.layers.int['Sample']],
                tuple(tuple(l[layer].uv) for layer in bm.loops.layers.uv.values()))
               for f in bm.faces for l in f.loops],
        layers=bm.loops.layers.uv.keys(),
        history=[(type(e).__name__, e.index) for e in bm.select_history],
        active=(bm.select_history.active.index, bm.faces.active.index),
        uv_sync=bm.uv_select_sync_valid,
    )


obj, bm = fixture()
before = snapshot(obj, bm)
assert before['active'] == (0, 2) and before['history'] == [('BMEdge', 3), ('BMEdge', 0)]
for module, name in ((tool, '_bevel'), (bmesh, 'update_edit_mesh')):
    original = getattr(module, name)
    failed = []

    def inject(*args, **kwargs):
        result = original(*args, **kwargs)
        if not failed and len(bm.faces) != len(before['faces']):
            failed.append(len(bm.faces))
            raise RuntimeError('Injected after ' + name)
        return result

    with patch.object(module, name, inject):
        assert bevel(width=.045) == {'CANCELLED'}
    assert failed
    after = snapshot(obj, bm)
    for key, expected in before.items():
        assert after[key] == expected, (key, after[key], expected)
    print('RESTORED', name, failed, before['active'], flush=True)
assert bevel(width=.045) == {'FINISHED'}
assert len(bm.faces) > len(before['faces'])

for profile, segments in ((0., 2), (1., 2), (.5, 64), (1., 1)):
    obj, bm = fixture()
    bpy.ops.mesh.select_all(action='DESELECT')
    next(e for e in bm.edges if not e.hide).select_set(True)
    assert bevel(profile=profile, segments=segments, width=.05) == {'FINISHED'}, (profile, segments)
    assert len(bm.faces) == 12 + segments
    assert all(e.calc_length() > 0 for e in bm.edges)
    assert all(f.calc_area() > 0 for f in bm.faces)
    print('BOUNDARY', profile, segments, len(bm.faces), flush=True)
print('AXISMELD_013_BEVEL_TRANSACTION_PASS', flush=True)
