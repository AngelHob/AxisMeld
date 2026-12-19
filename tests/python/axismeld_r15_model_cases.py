# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 window. Blend sibling positions, undo, then restore the same subset to Basis."""

import bmesh
import bpy
from axismeld import maya_options, modeling_adapter
from axismeld.maya_menu_reference import REFERENCE_MENUS as SPACE
from axismeld.menubar_reference import REFERENCE_MENUS as TOP


def _read(ctx):
    bm = bmesh.from_edit_mesh(ctx.edit_object.data)
    return tuple((v.co.z, v.select, v.hide) for v in bm.verts)


def _case(api):
    clone = 'sculpt.clone_target'
    erase = 'sculpt.erase_target'
    for menus in (TOP, SPACE):
        root = next(r for r in menus if r['id'] == 'modeling.mesh_tools')
        group = next(r for r in root['children'] if r['id'].endswith('.sculpting_tools'))
        for key in (clone, erase):
            row = next(r for r in group['children'] if r['id'].endswith('.' + key[7:] + '_tool'))
            assert maya_options.resolve(root['id'], row, key)[0] == key + '.options'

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
        obj.data.use_mirror_x = True
        assert not modeling_adapter.available(ctx, clone)[0]
        obj.data.use_mirror_x = False
        active.lock_shape = True
        assert not modeling_adapter.available(ctx, erase)[0]
        active.lock_shape = False
        assert bpy.ops.ed.undo_push(message='R15 target selection') == {'FINISHED'}
        assert modeling_adapter.run(ctx, erase, invoke=False) == {'CANCELLED'}
        assert modeling_adapter.run(ctx, erase) == {'RUNNING_MODAL'}
    yield from api['wait'](5)
    with api['view']():
        bm = bmesh.from_edit_mesh(ctx.edit_object.data)
        bm.verts.ensure_lookup_table()
        bm.verts[1].select_set(True)
        bmesh.update_edit_mesh(ctx.edit_object.data, destructive=False)
        changed = _read(ctx)
    yield from api['tap']('RET', count=6)
    with api['view']():
        assert _read(ctx) == changed
        bm.verts[1].select_set(False)
        bmesh.update_edit_mesh(ctx.edit_object.data, destructive=False)
        call = modeling_adapter.resolve(ctx, clone + '.options')
        assert modeling_adapter.operation(call)('INVOKE_DEFAULT', True, factor=0.5,
                                                **dict(call.kwargs)) == {'RUNNING_MODAL'}
    yield from api['wait'](5)
    yield from api['tap']('RET', count=7)
    with api['view']():
        assert _read(ctx) == ((4, True, False), *initial[1:])
    yield from api['tap']('Z', ctrl=True, count=8)
    with api['view']():
        assert _read(ctx) == initial
        assert modeling_adapter.run(ctx, erase) == {'RUNNING_MODAL'}
    yield from api['wait'](5)
    yield from api['tap']('RET', count=7)
    with api['view']():
        assert _read(ctx) == ((0, True, False), *initial[1:])
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        obj = ctx.object
        blocks = obj.data.shape_keys.key_blocks
        assert obj.active_shape_key_index == 2
        assert tuple(tuple(tuple(p.co) for p in blocks[i].points) for i in (0, 1)) == keep
        assert [p.co.z for p in blocks[2].points] == [0, 2, 2, 2]


def cases():
    return [('target_vertices', _case)]
