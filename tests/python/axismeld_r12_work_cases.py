# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run in a fresh R3 private Maya window. No layout/profile file writes."""

import bpy
from bl_ui import space_axismeld_workspaces as ws


def _sculpting(api):
    ctx, win = bpy.context, api['win']
    command = 'workspace.sculpting'
    assert ws.WORKSPACE_COMMANDS[command] == 'maya.common.windows.workspaces.sculpting'

    def identity():
        return (win.scene.session_uid, win.view_layer.name, ctx.mode, ctx.active_object.session_uid,
                tuple(sorted(obj.session_uid for obj in ctx.selected_objects)))

    def controls():
        return (win.workspace.session_uid, win.screen.session_uid,
                ctx.window_manager.axismeld_viewport_menus, ctx.window_manager.axismeld_shelf)

    def switch(key):
        with api['view']():
            before = identity()
        assert api['dispatch']('workspace.' + key) == {'FINISHED'}
        yield from api['wait'](22)
        with api['view']():
            assert not ws._pending and identity() == before, (key, before, identity())
            assert ws._checked_preset(ctx) == key.upper()

    with api['view']():
        assert ctx.mode == 'OBJECT' and ws._checked_preset(ctx) == 'GENERAL'
        assert ws._instance('SCULPTING', win) is None
        assert bpy.ops.mesh.primitive_cube_add(enter_editmode=False) == {'FINISHED'}
        source = controls()
        original = {w.session_uid for w in bpy.data.workspaces}
    yield from switch('sculpting')
    with api['view']():
        sculpt = win.workspace
        layout = controls()
        assert layout[2:] == ('MODELING', 'Sculpting')
        assert {w.session_uid for w in bpy.data.workspaces} == original | {sculpt.session_uid}
        assert not ctx.space_data.show_region_toolbar
        screen = ws._capture_screen(ctx, win)
        viewport = next(a for a in screen['areas'] if a['spaces'][0]['type'] == 'VIEW_3D')
        if viewport['w'] >= 580 * ctx.preferences.system.ui_scale:
            assert viewport['spaces'][0]['sidebar'] == 'Tool' and ctx.space_data.show_region_ui
    yield from switch('general')
    with api['view']():
        assert controls() == source
        sculpt.use_pin_scene = True
        try:
            assert api['dispatch'](command) == {'CANCELLED'}
            assert not ws._pending and controls() == source
        finally:
            sculpt.use_pin_scene = False
        assert bpy.ops.object.mode_set(mode='SCULPT') == {'FINISHED'}
    yield from api['wait'](5)
    yield from switch('sculpting')
    with api['view']():
        assert controls() == layout and ctx.mode == 'SCULPT'
        assert not ctx.space_data.show_region_toolbar
        assert {w.session_uid for w in bpy.data.workspaces} == original | {sculpt.session_uid}
    yield from switch('general')
    with api['view']():
        assert controls() == source and ctx.mode == 'SCULPT'
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def cases():
    return [('sculpting_workspace', _sculpting)]
