# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 window runner: Shift+Q east/east preserves edge picks, south still resets."""

import bmesh
import bpy

from axismeld import hotbox_runtime, mask_menu
from axismeld_r3_navigation_cases import _stroke


def _lines(api):
    ctx = bpy.context
    command = mask_menu.ROWS['tools.component_mask.lines.all']
    reset = mask_menu.ROWS['tools.component_mask.lines.edges']
    assert command == 'selection.mask_lines' and reset == 'selection.mask_edges'
    with api['view']():
        assert ctx.mode == 'OBJECT'
        active, selected = ctx.active_object, tuple(ctx.selected_objects)
        previous = tuple(ctx.tool_settings.mesh_select_mode)
        assert bpy.ops.mesh.primitive_cube_add(enter_editmode=False) == {'FINISHED'}
        obj = ctx.active_object
        mesh = obj.data
    try:
        with api['view']():
            ctx.tool_settings.mesh_select_mode = (False, False, True)
            pair = set(mesh.edges[2].vertices)
            for face in mesh.polygons:
                face.select = False
            for edge in mesh.edges:
                edge.select = edge.index == 2
            for vertex in mesh.vertices:
                vertex.select = vertex.index in pair
        yield from api['wait'](5)
        yield from _stroke(api, 'lines-east', [(80, 0), (160, 0)], shift=True)
        with api['view']():
            assert ctx.edit_object == obj and tuple(ctx.tool_settings.mesh_select_mode) == (False, True, False)
            bm = bmesh.from_edit_mesh(mesh)
            assert [{v.index for v in e.verts} for e in bm.edges if e.select] == [pair]
            assert hotbox_runtime.dispatch(ctx, reset) == {'FINISHED'}
            assert not any(v.select for v in bm.verts)
            assert bpy.ops.mesh.select_mode(type='FACE') == {'FINISHED'}
            face = next(iter(bm.faces))
            face.select_set(True)
            bm.select_flush_mode()
            expected = {e.index for e in face.edges}
            assert hotbox_runtime.dispatch(ctx, command) == {'FINISHED'}
            assert {e.index for e in bm.edges if e.select} == expected
            assert bpy.ops.mesh.select_mode(type='VERT') == {'FINISHED'}
            assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
            vertex = next(iter(bm.verts))
            vertex.select_set(True)
            assert hotbox_runtime.dispatch(ctx, command) == {'CANCELLED'}
            assert tuple(ctx.tool_settings.mesh_select_mode) == (True, False, False)
            assert [v for v in bm.verts if v.select] == [vertex]
            api['log']('R14_LINES', sorted(pair), sorted(expected))
    finally:
        with api['view']():
            if ctx.edit_object == obj:
                bpy.ops.object.mode_set(mode='OBJECT')
            bpy.data.objects.remove(obj, do_unlink=True)
            if not mesh.users:
                bpy.data.meshes.remove(mesh)
            ctx.tool_settings.mesh_select_mode = previous
            for item in selected:
                item.select_set(True)
            ctx.view_layer.objects.active = active
    yield from api['wait'](4)


def cases():
    return [('mask_lines', _lines)]
