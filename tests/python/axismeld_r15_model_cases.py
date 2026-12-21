# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 window. Blend sibling positions, undo, then restore the same subset to Basis."""

import bmesh
import bpy
from axismeld_native_brush_fixture import check_retirement


def _read(ctx):
    bm = bmesh.from_edit_mesh(ctx.edit_object.data)
    return tuple((v.co.z, v.select, v.hide) for v in bm.verts)


def _case(api):
    check_retirement()
    ctx = bpy.context
    with api['view']():
        assert bpy.ops.mesh.primitive_plane_add(enter_editmode=False) == {'FINISHED'}
        obj = ctx.object
        basis = obj.shape_key_add(name='Base', from_mix=False)
        source = obj.shape_key_add(name='From', from_mix=False)
        active = obj.shape_key_add(name='To', from_mix=False)
        for p in source.points:
            p.co.z = 6
        for p in active.points:
            p.co.z = 2
        obj.active_shape_key_index = 2
        obj.show_only_shape_key = True
        keep = tuple(tuple(tuple(p.co) for p in k.points) for k in (basis, source))
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        bpy.ops.mesh.select_mode(type='VERT')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bm.verts[3].hide_set(True)
        bm.verts[0].select_set(True)
        bmesh.update_edit_mesh(obj.data, destructive=False)
        initial = _read(ctx)
        assert initial == ((2, True, False), (2, False, False), (2, False, False), (2, False, True))
        assert bpy.ops.ed.undo_push(message='R15 target selection') == {'FINISHED'}
        assert bpy.ops.mesh.blend_from_shape('EXEC_DEFAULT', True, shape='From',
                                             blend=0.5, add=False) == {'FINISHED'}
        assert _read(ctx) == ((4, True, False), *initial[1:])
    yield from api['tap']('Z', ctrl=True, count=8)
    with api['view']():
        assert _read(ctx) == initial
        assert bpy.ops.mesh.blend_from_shape('EXEC_DEFAULT', True, shape='Base',
                                             blend=1.0, add=False) == {'FINISHED'}
        assert _read(ctx) == ((0, True, False), *initial[1:])
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        obj = ctx.object
        blocks = obj.data.shape_keys.key_blocks
        assert obj.active_shape_key_index == 2
        assert tuple(tuple(tuple(p.co) for p in blocks[i].points) for i in (0, 1)) == keep
        assert [p.co.z for p in blocks[2].points] == [0, 2, 2, 2]


def cases():
    return [('target_vertices', _case)]
