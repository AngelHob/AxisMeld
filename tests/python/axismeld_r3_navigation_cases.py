# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya viewport navigation with real window events and real Blender scene state."""

import json

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

from axismeld import hotbox_runtime, viewport_time


def _cube():
    assert bpy.context.mode == 'OBJECT'
    assert bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0)) == {'FINISHED'}
    return bpy.context.active_object


def _check_active(active, others=()):
    ctx = bpy.context
    assert ctx.active_object == active, (ctx.active_object, active)
    assert set(ctx.selected_objects) == {active, *others}, ctx.selected_objects


def _walk(api):
    ctx = bpy.context
    tap = api['tap']
    with api['view']():
        parent = _cube()
        children = []
        for name in ('Hidden', 'Unselectable', 'Zephyr', 'Alpha'):
            obj = bpy.data.objects.new(name, None)
            ctx.scene.collection.objects.link(obj)
            obj.parent = parent
            children.append(obj)
        hidden, locked, first, last = children
        hidden.hide_viewport = True
        locked.hide_select = True
        ctx.view_layer.update()
        order = [ob for ob in ctx.selectable_objects if ob.parent == parent]
        assert set(order) == {first, last}, order
        first, last = order
        ctx.scene.frame_set(54)
        _check_active(parent)
    for key, target in (('UP', parent), ('DOWN', first), ('LEFT', first), ('RIGHT', last),
                        ('RIGHT', last), ('DOWN', last), ('LEFT', first), ('UP', parent)):
        yield from tap(key + '_ARROW')
        with api['view']():
            _check_active(target)
            assert ctx.scene.frame_current == 54
    parent.select_set(False)
    first.select_set(True)
    last.select_set(True)
    ctx.view_layer.objects.active = last
    yield from tap('UP_ARROW')
    with api['view']():
        _check_active(parent)
        parent.select_set(False)
    for key in ('RIGHT_ARROW', 'LEFT_ARROW', 'UP_ARROW', 'DOWN_ARROW'):
        yield from tap(key)
        with api['view']():
            assert not ctx.selected_objects and ctx.scene.frame_current == 54, key
    api['log']('hierarchy', first.name, last.name, 'boundaries and empty selection held frame 54')


def _time(api):
    ctx = bpy.context
    scene = ctx.scene
    tap = api['tap']
    with api['view']():
        obj = _cube()
        for frame in (10, 50, 83):
            obj.location.x = frame * .01
            assert obj.keyframe_insert('location', index=0, frame=frame)
        scene.frame_set(31)
        # Keep the original two pie menus callable and registered in the native map.
        wm = ctx.window_manager
        km = wm.keyconfigs.user.keymaps['3D View']
        pies = {item.properties.name for item in km.keymap_items if item.idname == 'wm.call_menu_pie'}
        for key, (identifier, _caption, _icon) in viewport_time.PIES.items():
            assert viewport_time.available(ctx, key)[0] and identifier in pies, (identifier, pies)
    yield from api['wait'](5)
    for key, alt, target in (('COMMA', False, 10), ('PERIOD', False, 50), ('PERIOD', False, 83),
                             ('COMMA', True, 82), ('PERIOD', True, 83), ('COMMA', False, 50)):
        yield from tap(key, alt=alt)
        assert scene.frame_current == target, (key, alt, target, scene.frame_current)
        assert not api['win'].modal_operators, key
    with api['view']():
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    yield from tap('PERIOD', alt=True)
    assert scene.frame_current == 51 and ctx.mode == 'EDIT_MESH'
    with api['view']():
        bpy.ops.object.mode_set(mode='OBJECT')
    scene.use_preview_range = True
    scene.frame_preview_start = 21
    scene.frame_preview_end = 75
    yield from tap('V', alt=True, shift=True)
    assert scene.frame_current == 21, scene.frame_current
    yield from tap('V', alt=True)
    assert ctx.screen.is_animation_playing
    yield from tap('V', alt=True)
    assert not ctx.screen.is_animation_playing
    scene.use_preview_range = False
    scene.frame_set(1)
    api['log']('keyframes 10 50 83, steps 82 83, edit step 51, preview start 21, play and pause')


def _pixels(api):
    ctx = bpy.context
    with api['view']():
        obj = _cube()
    yield from api['wait'](5)

    def project(pos):
        with api['view']():
            return location_3d_to_region_2d(ctx.region, ctx.region_data, pos)

    start = project(obj.matrix_world.translation)
    for name, offset in (('LEFT', (-1, 0)), ('UP', (-1, 1)), ('RIGHT', (0, 1)), ('DOWN', (0, 0))):
        yield from api['tap'](name + '_ARROW', alt=True)
        delta = project(obj.matrix_world.translation) - start
        assert (delta - Vector(offset)).length < .005, (name, delta)
    with api['view']():
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='VERT')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bm.verts[0].select_set(True)
        before = [v.co.copy() for v in bm.verts]
        bmesh.update_edit_mesh(obj.data)
    start = project(obj.matrix_world @ before[0])
    yield from api['tap']('UP_ARROW', alt=True)
    with api['view']():
        after = [v.co.copy() for v in bmesh.from_edit_mesh(obj.data).verts]
        bpy.ops.object.mode_set(mode='OBJECT')
    delta = project(obj.matrix_world @ after[0]) - start
    assert (delta - Vector((0, 1))).length < .005 and before[1:] == after[1:], delta
    api['log']('pixel shift, object round trip and edit vertex', delta)


def _history(api):
    with api['view']():
        ctx = bpy.context
        space = ctx.space_data
        assert space.axismeld_view_history
        key = 'view.undoable_movement'
        for target in (False, True):
            assert api['dispatch'](key) == {'FINISHED'}
            assert space.axismeld_view_history == target
            menus = json.loads(hotbox_runtime.snapshot(ctx))['menus']

            def checked(rows):
                for item in rows:
                    if item['command'] == key:
                        yield item['checked']
                    yield from checked(item['children'])

            assert list(checked(menus)) == [target]
    yield from api['wait'](2)


def _open(api):
    ctx = bpy.context
    prefs = ctx.preferences.view
    previous = prefs.language, prefs.use_translate_interface
    prefs.language = 'zh_HANS'
    prefs.use_translate_interface = True
    yield from api['wait'](8)
    put = api['put']
    put('MOUSEMOVE', 'NOTHING')
    put('SPACE')
    yield from api['wait'](19)
    modals = [op.bl_idname for op in api['win'].modal_operators]
    assert 'VIEW3D_OT_axismeld_hotbox' in modals, modals
    api['grab']('space-zh')
    put('SPACE', 'RELEASE')
    yield from api['wait'](7)
    assert not api['win'].modal_operators
    prefs.language, prefs.use_translate_interface = previous


def _stroke(api, name, points, *, start=None, **mods):
    put, wait = api['put'], api['wait']
    x, y = start or api['mid']()
    put('MOUSEMOVE', 'NOTHING', start)
    yield from wait(2)
    put('Q', pt=start, **mods)
    yield from wait(3)
    opened = [op.bl_idname for op in api['win'].modal_operators]
    assert 'VIEW3D_OT_axismeld_hotbox' in opened, (mods, opened)
    put('LEFTMOUSE', pt=start, **mods)
    yield from wait(6)
    for i, (dx, dy) in enumerate(points):
        end = (x + dx, y + dy)
        put('MOUSEMOVE', 'NOTHING', end, **mods)
        yield from wait(12 if not i and len(points) > 1 else 4)
        if name:
            api['grab'](name + str(i))
    put('LEFTMOUSE', 'RELEASE', end, **mods)
    yield from wait(3)
    put('Q', 'RELEASE', end, **mods)
    # Release the simulated modifiers too. A subsequent operator invoked by a timer
    # receives the window's last keyboard modifier state, not a new mouse event.
    held = dict(mods)
    for key, flag in (('LEFT_SHIFT', 'shift'), ('LEFT_ALT', 'alt'), ('LEFT_CTRL', 'ctrl')):
        if held.pop(flag, False):
            put(key, 'RELEASE', end, **held)
    yield from wait(6)
    assert not api['win'].modal_operators


def _masks(api):
    ctx = bpy.context
    with api['view']():
        obj = _cube()
    yield from api['wait'](5)
    for name, mods, points, domain in (
            ('poly', {'alt': True}, [(80, 0)], (False, True, False)),
            ('component', {'shift': True}, [(65, -65)], (False, False, True)),
            ('', {'alt': True}, [(0, 80)], (True, False, False)),
            ('', {'alt': True}, [(0, -80)], (False, False, True))):
        yield from _stroke(api, name, points, **mods)
        with api['view']():
            assert ctx.mode == 'EDIT_MESH', (name, ctx.mode)
            assert tuple(ctx.tool_settings.mesh_select_mode) == domain, tuple(ctx.tool_settings.mesh_select_mode)
            bm = bmesh.from_edit_mesh(obj.data)
            assert not any(x.select for seq in (bm.verts, bm.edges, bm.faces) for x in seq)
            bpy.ops.mesh.select_all(action='SELECT')
    with api['view']():
        bpy.ops.object.mode_set(mode='OBJECT')


def _nested(api):
    with api['view']():
        obj = _cube()
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='SELECT')
    yield from api['wait'](5)
    yield from _stroke(api, 'points', [(0, 80), (72, 8)], shift=True)
    with api['view']():
        actual = tuple(bpy.context.tool_settings.mesh_select_mode)
        assert actual == (True, False, False), actual
        assert not any(v.select for v in bmesh.from_edit_mesh(obj.data).verts)
        bpy.ops.object.mode_set(mode='OBJECT')


def cases():
    return [('walk', _walk), ('time', _time), ('pixels', _pixels), ('history', _history),
            ('space', _open), ('masks', _masks), ('nested', _nested)]
