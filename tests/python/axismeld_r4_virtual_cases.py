# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Virtual time slider cases for the private R3 window driver."""

import bpy


def _tool():
    c = bpy.context
    return c.workspace.tools.from_space_view3d_mode(c.mode, create=False).idname


def _stroke(api, key, *, cancel=False, release_key_first=False):
    put, wait = api['put'], api['wait']
    scene = api['win'].scene
    start = scene.frame_current, scene.frame_subframe
    span = (scene.frame_preview_end - scene.frame_preview_start if scene.use_preview_range
            else scene.frame_end - scene.frame_start)
    p = api['mid']()
    width = api['loc']()[1].width
    dx = width // 10
    end = p[0] + dx, p[1]
    put('MOUSEMOVE', 'NOTHING', p)
    yield from wait(3)
    put(key)
    yield from wait(3)
    put('MIDDLEMOUSE')
    yield from wait(2)
    put('MOUSEMOVE', 'NOTHING', end)
    yield from wait(5)
    target = (start[0] + round(dx * span / width), 0.0)
    actual = scene.frame_current, scene.frame_subframe
    api['log']('VIRTUAL_DRAG', key, start, actual, target, cancel, release_key_first)
    assert actual == target and actual != start, actual
    if cancel:
        put('ESC', 'PRESS', end)
        put('ESC', 'RELEASE', end)
        yield from wait(3)
    for button in ((key, 'MIDDLEMOUSE') if release_key_first else ('MIDDLEMOUSE', key)):
        put(button, 'RELEASE', end)
        yield from wait(3)
    assert (scene.frame_current, scene.frame_subframe) == (start if cancel else target)
    assert all(op.bl_idname != 'ANIM_OT_axismeld_virtual_time' for op in api['win'].modal_operators)


def _time(api):
    scene = api['win'].scene
    saved = scene.frame_current, scene.frame_subframe
    ranges = scene.frame_start, scene.frame_end, scene.use_preview_range
    try:
        scene.frame_set(scene.frame_start + 2, subframe=0.25)
        yield from _stroke(api, 'K', cancel=True)
        yield from _stroke(api, 'K', release_key_first=True)
        assert ranges == (scene.frame_start, scene.frame_end, scene.use_preview_range)
    finally:
        scene.frame_set(saved[0], subframe=saved[1])


def _mesh(api, rebind=False):
    from axismeld import hotkey_keyboard, runtime

    ctx = bpy.context
    scene = api['win'].scene
    saved = scene.frame_current, scene.frame_subframe
    with api['view']():
        assert ctx.mode == 'OBJECT'
        selected, active = tuple(ctx.selected_objects), ctx.active_object
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        cube = ctx.active_object
        mesh = cube.data
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        original = _tool()
    key = 'F19' if rebind else 'K'
    try:
        if rebind:
            runtime.load(session={'schema_version': 1, 'bindings': {'time.virtual_slider': {'type': key}}})
        yield from api['wait'](8)
        with api['view']():
            km = ctx.window_manager.keyconfigs.user.keymaps['Mesh']
            item, = [i for i in km.keymap_items if i.idname == 'anim.axismeld_virtual_time' and i.active]
            assert item.type == key and hotkey_keyboard.binding_command(km, item).id == 'time.virtual_slider'
            assert item.properties.fallback == 'NONE'
            assert bpy.ops.wm.tool_set_by_id(name='builtin.select_box') == {'FINISHED'}
            scene.frame_set(scene.frame_start + 2)
        yield from api['wait'](5)
        yield from _stroke(api, key)
        if rebind:
            yield from api['tap'](key)
        with api['view']():
            assert _tool() == 'builtin.select_box' and ctx.active_object == cube
            assert mesh.total_vert_sel == 8
            current = scene.frame_current
        yield from api['tap']('K', count=7)
        with api['view']():
            # Keep the historic case ID while verifying the new tap policy.
            assert _tool() == 'builtin.select_box', _tool()
            assert scene.frame_current == current and ctx.active_object == cube and mesh.total_vert_sel == 8
    finally:
        with api['view']():
            if ctx.mode == 'EDIT_MESH':
                bpy.ops.wm.tool_set_by_id(name=original)
                bpy.ops.object.mode_set(mode='OBJECT')
            bpy.data.objects.remove(cube, do_unlink=True)
            if not mesh.users:
                bpy.data.meshes.remove(mesh)
            for obj in selected:
                obj.select_set(True)
            ctx.view_layer.objects.active = active
            scene.frame_set(saved[0], subframe=saved[1])
            if rebind:
                runtime.load()


def cases():
    return [('virtual_time', _time), ('virtual_knife', _mesh),
            ('virtual_rebind', lambda api: _mesh(api, rebind=True))]
