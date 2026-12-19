# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Retain the actual parked origin when the child, but not its parent, needs the window."""

import bmesh
import bpy

from axismeld_r3_navigation_cases import _stroke


def _edge(api):
    ctx = bpy.context
    area, window = api['loc']()
    side = next(r for r in area.regions if r.type == 'UI')
    start = (side.x - 240, window.y + window.height // 2)
    assert side.width > 252 and start[0] - area.x > 360
    with api['view']():
        assert ctx.mode == 'OBJECT'
        active, selected = ctx.active_object, tuple(ctx.selected_objects)
        old = tuple(ctx.tool_settings.mesh_select_mode)
        assert bpy.ops.mesh.primitive_cube_add(enter_editmode=False) == {'FINISHED'}
        obj = ctx.active_object
        mesh = obj.data
        ctx.tool_settings.mesh_select_mode = (False, False, True)
    try:
        yield from api['wait'](5)
        yield from _stroke(api, 'boundary', [(80, 0), (80, -60)], start=start, shift=True)
        with api['view']():
            api['log']('BOUNDARY', start, side.x, ctx.mode, tuple(ctx.tool_settings.mesh_select_mode))
            assert ctx.edit_object == obj and tuple(ctx.tool_settings.mesh_select_mode) == (False, True, False)
            assert not any(v.select for v in bmesh.from_edit_mesh(mesh).verts)
    finally:
        with api['view']():
            if ctx.edit_object == obj:
                bpy.ops.object.mode_set(mode='OBJECT')
            bpy.data.objects.remove(obj, do_unlink=True)
            if not mesh.users:
                bpy.data.meshes.remove(mesh)
            for ob in selected:
                ob.select_set(True)
            ctx.view_layer.objects.active = active
            ctx.tool_settings.mesh_select_mode = old
    yield from api['wait'](4)


def cases():
    return [('nested_edge_dwell', _edge)]
