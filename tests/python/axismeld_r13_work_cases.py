# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private window. Switch away from Edit Mesh without leaving it."""

import bmesh
import bpy
from axismeld.modeling_common import BAR_BITS
from bl_ui import space_axismeld_workspaces as ws


def _expert(api):
    ctx, win = bpy.context, api['win']

    def layout():
        return (win.workspace.session_uid, win.screen.session_uid, win.workspace.get('axismeld_hidden_bars', 0),
                ctx.window_manager.axismeld_viewport_menus, ctx.window_manager.axismeld_shelf)

    def editing():
        assert ctx.mode == 'EDIT_MESH'
        return (win.scene.session_uid, win.view_layer.name, ctx.active_object.session_uid,
                tuple(v.index for v in bmesh.from_edit_mesh(ctx.edit_object.data).verts if v.select))

    def switch(key):
        assert api['dispatch']('workspace.' + key) == {'FINISHED'}
        yield from api['wait'](22)
        with api['view']():
            assert not ws._pending and ws._checked_preset(ctx) == key.upper()
            assert editing() == selected

    with api['view']():
        assert ws._checked_preset(ctx) == 'GENERAL' and ws._instance('MODELING_EXPERT', win) is None
        assert bpy.ops.mesh.primitive_cube_add(enter_editmode=True) == {'FINISHED'}
        bpy.ops.mesh.select_mode(type='VERT')
        bpy.ops.mesh.select_all(action='DESELECT')
        next(iter(bmesh.from_edit_mesh(ctx.edit_object.data).verts)).select_set(True)
        bmesh.update_edit_mesh(ctx.edit_object.data, loop_triangles=False, destructive=False)
        selected, initial = editing(), layout()
        assert len(selected[-1]) == 1

    yield from switch('modeling_expert')
    with api['view']():
        expert = layout()
        assert expert[2:] == (BAR_BITS['STATUS'] | BAR_BITS['SHELF'], 'MODELING', 'Poly Modeling')
        assert len(win.screen.areas) == 1 and not win.screen.show_fullscreen
        assert not ctx.space_data.show_region_ui and not ctx.space_data.show_region_toolbar
        ctx.space_data.show_region_ui = True
    yield from api['wait'](10)
    yield from switch('general')
    assert layout() == initial
    yield from switch('modeling_expert')
    with api['view']():
        assert layout() == expert and ctx.space_data.show_region_ui
    yield from switch('general')
    with api['view']():
        assert layout() == initial
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def cases():
    return [('modeling_expert_workspace', _expert)]
