# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Private background checks for sculpt data that is not a Mesh attribute."""
import os
from pathlib import Path

import bmesh
import bpy

from axismeld import construction_history_data as data, construction_history_mesh as history
from axismeld import smart_extrude_geometry as geometry

ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert __debug__ and bpy.app.background and not bpy.app.online_access and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
C = bpy.context
OK = {'FINISHED'}
C.preferences.use_preferences_save = False


def activate(mesh):
    obj = bpy.data.objects.new('Grid probe', mesh)
    C.scene.collection.objects.link(obj)
    C.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    C.view_layer.objects.active = obj
    assert not obj.modifiers and mesh.users == 1
    return obj


def edit(obj):
    assert C.object == obj and bpy.ops.object.mode_set(mode='EDIT') == OK
    if tuple(C.tool_settings.mesh_select_mode) != (False, False, True):
        assert bpy.ops.mesh.select_mode(type='FACE') == OK
    assert tuple(C.tool_settings.mesh_select_mode) == (False, False, True)
    return bmesh.from_edit_mesh(obj.data)


def select_top(mesh, bm):
    bpy.ops.mesh.select_all(action='DESELECT')
    bm.normal_update()
    top = next(f for f in bm.faces if f.normal.z > .99)
    top.select_set(True)
    bm.faces.active = top
    bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=True)


def refused(fn, *args):
    try:
        fn(*args)
    except ValueError as exc:
        return str(exc)
    raise AssertionError(fn)


def protected(obj, bm):
    mesh = obj.data
    assert mesh.is_editmode and mesh.axismeld_has_sculpt_grids
    assert not obj.modifiers and not data.header(bm)

    def state():
        return (history.snapshot(bm), tuple(v.select for v in bm.verts), tuple(e.select for e in bm.edges),
                tuple(f.select for f in bm.faces), bm.faces.active, data.header(bm),
                tuple(mesh.attributes.keys()), len(bpy.data.meshes), len(bpy.data.objects))

    before = state()
    message = refused(geometry._check_sculpt_grids, mesh)
    assert message and refused(geometry._target, C) == message
    assert refused(history._supported, obj, bm) == message
    probe = bm.copy()
    try:
        assert refused(geometry._check_layers, probe) == message
    finally:
        probe.free()
    for op in (bpy.ops.mesh.axismeld_history_enable, bpy.ops.mesh.axismeld_history_extrude,
               bpy.ops.mesh.axismeld_smart_extrude):
        assert op() == {'CANCELLED'}, op
        assert state() == before and mesh.axismeld_has_sculpt_grids


assert bpy.ops.mesh.primitive_cube_add() == OK
source = C.object
plain = source.data.copy()
assert not plain.axismeld_has_sculpt_grids
assert plain.is_property_readonly('axismeld_has_sculpt_grids')
assert refused(geometry._check_sculpt_grids, object())  # Missing getter never implies a clean mesh.
mod = source.modifiers.new('Grid source', 'MULTIRES')
assert bpy.ops.object.multires_subdivide(modifier=mod.name) == OK
C.view_layer.update()
assert mod.total_levels >= 1 and source.data.axismeld_has_sculpt_grids

cases = set(os.environ.get('AXISMELD_014_GRID_CASES', 'copy,edit,plain').split(','))
assert cases and cases <= {'copy', 'edit', 'plain'}

if 'copy' in cases:
    # Copy only the mesh, without the object modifier. This is the original data-loss case.
    copied = activate(source.data.copy())
    assert copied.data.axismeld_has_sculpt_grids and not copied.modifiers
    bm = edit(copied)
    select_top(copied.data, bm)
    protected(copied, bm)
    assert bpy.ops.object.mode_set(mode='OBJECT') == OK
    assert copied.data.axismeld_has_sculpt_grids
    print('AXISMELD_014_GRIDS_COPY_PASS', flush=True)

if 'edit' in cases:
    # Unflushed edit data is the only owner here. The original mesh started empty.
    isolated = activate(bpy.data.meshes.new('Edit only'))
    bm = edit(isolated)
    assert not isolated.data.axismeld_has_sculpt_grids
    bm.from_mesh(source.data)
    assert isolated.data.axismeld_has_sculpt_grids
    select_top(isolated.data, bm)
    protected(isolated, bm)
    assert bpy.ops.object.mode_set(mode='OBJECT') == OK
    assert isolated.data.axismeld_has_sculpt_grids
    print('AXISMELD_014_GRIDS_EDIT_PASS', flush=True)

if 'plain' in cases:
    # The same cube without grids must still accept both shared guards.
    ordinary = activate(plain)
    bm = edit(ordinary)
    select_top(plain, bm)
    assert not plain.axismeld_has_sculpt_grids
    assert geometry._target(C)
    history._supported(ordinary, bm)
    assert bpy.ops.mesh.axismeld_history_enable() == OK
    assert data.header(bm) and not plain.axismeld_has_sculpt_grids
    assert bpy.ops.mesh.axismeld_history_clear() == OK
    assert not data.header(bm) and not plain.axismeld_has_sculpt_grids
    assert bpy.ops.object.mode_set(mode='OBJECT') == OK
    assert source.data.axismeld_has_sculpt_grids
    print('AXISMELD_014_GRIDS_PLAIN_PASS', flush=True)
print('AXISMELD_014_GRIDS_PASS', sorted(cases), flush=True)
