# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run in a fresh R3 private Maya window. No layout/profile file writes."""

import bpy
from bl_ui import space_axismeld_workspaces as ws


def _hair_groom(api):
    ctx, win = bpy.context, api['win']
    command = 'workspace.xgen_interactive_groom'
    assert ws.WORKSPACE_COMMANDS[command] == 'maya.common.windows.workspaces.xgen_interactive_groom'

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
            identifier = ws.WORKSPACE_COMMANDS['workspace.' + key]
            target = (ws.LEGACY_ROWS.get(identifier) or ws.WORKSPACE_ROWS[identifier])[1]
            assert ws._checked_preset(ctx) == target
            if identifier in ws.LEGACY_ROWS:
                assert target not in ws.PRESETS

    with api['view']():
        assert ctx.mode == 'OBJECT' and ws._checked_preset(ctx) == 'GENERAL'
        assert ws._instance('HAIR_GROOM', win) is None
        assert bpy.ops.mesh.primitive_cube_add(enter_editmode=False) == {'FINISHED'}
        source = controls()
        original = {w.session_uid for w in bpy.data.workspaces}
    yield from switch('xgen_interactive_groom')
    with api['view']():
        groom = win.workspace
        layout = controls()
        assert layout[2:] == ('MODELING', 'Curves')
        assert {w.session_uid for w in bpy.data.workspaces} == original | {groom.session_uid}
        assert not ctx.space_data.show_region_toolbar
        screen = ws._capture_screen(ctx, win)
        viewport, = (a for a in screen['areas'] if a['spaces'][0]['type'] == 'VIEW_3D')
        assert not viewport['spaces'][0]['show_sidebar'] and not ctx.space_data.show_region_ui
        properties, = (a for a in screen['areas'] if a['spaces'][0]['type'] == 'PROPERTIES')
        prop, = properties['spaces']
        assert prop['navigation_right'] and not prop['properties_tool']
        assert prop['properties_visible_tabs'] == (1 << 21) - 1 - (1 << 14)
        props, = (a for a in win.screen.areas if a.type == 'PROPERTIES')
        original_properties = props.spaces.active.as_pointer()
        nav, = (r for r in props.regions if r.type == 'NAVIGATION_BAR')
        assert nav.alignment == 'RIGHT' and nav.width > 1 and not props.spaces.active.show_properties_tool
        assert props.x >= ctx.area.x + ctx.area.width - 2
        group, = (a for a in screen['areas'] if a['spaces'][0]['type'] == 'OUTLINER')
        outline, tool = group['spaces']
        assert outline['rank'] == 1 and tool['rank'] == 2 and tool['type'] == 'VIEW_3D'
        assert tool['sidebar'] == 'Tool' and tool['detached'] and tool['show_sidebar']
        assert ctx.area.axismeld_outliner_tool
        left, = (a for a in win.screen.areas if a.type == 'OUTLINER')
        original_outline = left.spaces.active.as_pointer()
        old_filter = left.spaces.active.filter_text
        left.spaces.active.filter_text = 'Cube'
        before = identity()
        properties_width = props.width

    def check_right():
        assert props.type == 'PROPERTIES' and props.spaces.active.as_pointer() == original_properties
        assert nav.alignment == 'RIGHT' and not props.spaces.active.show_properties_tool
        assert not ctx.space_data.show_region_ui and props.width == properties_width

    with ctx.temp_override(window=win, area=left):
        assert bpy.ops.screen.axismeld_dock('EXEC_DEFAULT', False, action='SELECT', index=2) == {'FINISHED'}
    yield from api['wait'](8)
    assert left.type == 'VIEW_3D' and not left.axismeld_active_view_region
    panel, = (r for r in left.regions if r.type == 'UI' and r.width > 40 and r.height > 1)
    with ctx.temp_override(window=win, area=left, region=panel):
        assert left.axismeld_tool_source() == api['loc']()[0]
    with api['view']():
        assert identity() == before
        check_right()
        assert bpy.ops.screen.axismeld_focus_outliner('EXEC_DEFAULT', False) == {'FINISHED'}
    yield from api['wait'](8)
    assert left.type == 'OUTLINER' and left.spaces.active.as_pointer() == original_outline
    assert left.spaces.active.filter_text == 'Cube'
    with api['view']():
        assert identity() == before
        check_right()
    with ctx.temp_override(window=win, area=props):
        props.spaces.active.context = 'OBJECT'
    yield from api['wait'](8)
    assert props.spaces.active.context == 'OBJECT'
    assert api['dispatch']('properties.channel') == {'FINISHED'}
    yield from api['wait'](12)
    with api['view']():
        assert props.spaces.active.context == 'AXISMELD_CHANNEL' and identity() == before
        check_right()
    yield from switch('general')
    with api['view']():
        assert controls() == source
        groom.use_pin_scene = True
        try:
            assert api['dispatch'](command) == {'CANCELLED'}
            assert not ws._pending and controls() == source
        finally:
            groom.use_pin_scene = False
        assert bpy.ops.object.mode_set(mode='SCULPT') == {'FINISHED'}
    yield from api['wait'](5)
    yield from switch('xgen_interactive_groom')
    with api['view']():
        assert controls() == layout and ctx.mode == 'SCULPT'
        assert left.type == 'OUTLINER' and left.spaces.active.as_pointer() == original_outline
        assert left.spaces.active.filter_text == 'Cube'
        left.spaces.active.filter_text = old_filter
        assert not ctx.space_data.show_region_toolbar
        assert {w.session_uid for w in bpy.data.workspaces} == original | {groom.session_uid}
    yield from switch('general')
    with api['view']():
        assert controls() == source and ctx.mode == 'SCULPT'
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def cases():
    # Keep the original test ID for the historical catalog.
    return [('sculpting_workspace', _hair_groom)]
