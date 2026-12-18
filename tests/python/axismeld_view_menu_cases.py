# SPDX-License-Identifier: GPL-2.0-or-later
"""Focused viewport interactions run by axismeld_workspace_menu_events in a private window."""
import json

import blf
import bmesh
import bpy
from mathutils import Vector

from axismeld import hotbox_runtime as runtime
from axismeld_hotbox_geometry_fixture import primary_titles, native_fixture_surface


def orientation(win, area, region, invoke, wait, cases):
    ctx = bpy.context
    ctx.preferences.view.smooth_view = 0
    view = area.spaces.active
    rv = view.region_3d
    scene_camera = win.scene.camera
    camera_matrix = scene_camera.matrix_world.copy()
    if 'view_axis' in cases:
        before = rv.view_location.copy(), rv.view_distance, view.lens
        for sign, mode, value in (('pos', 'PERSP', 1), ('neg', 'ORTHO', -1)):
            rv.view_perspective = mode
            for i, axis in enumerate('xyz'):
                command = 'view.along_' + sign + '_' + axis
                assert invoke(command, hot=i != 1) == {'FINISHED'}, command
                yield from wait(2)
                direction = rv.view_rotation @ Vector((0, 0, -1))
                assert abs(direction[i]-value) < 1e-5, (command, direction)
                assert rv.view_perspective == mode
                assert (rv.view_location, rv.view_distance, view.lens) == before
        print('SIX_DIRECTIONS_OK', flush=True)
    if 'view_face' in cases:
        rv.view_perspective = 'PERSP'
        obj = win.view_layer.objects.active
        obj.rotation_euler = (.47, .22, .16)
        obj.scale = (-1.1, 1.34, .85)
        obj.location = (1, 2, 0)
        key = 'view.align_camera_to_polygon'
        with ctx.temp_override(window=win, area=area, region=region):
            ctx.view_layer.update()
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_mode(type='FACE')
            assert not bpy.ops.view3d.axismeld_align_to_face.poll()
            bpy.ops.mesh.select_all(action='DESELECT')
            bm = bmesh.from_edit_mesh(obj.data)
            face = next(iter(bm.faces))
            face.select_set(True)
            bm.faces.active = face
            bm.select_history.add(face)
            bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
            center = obj.matrix_world @ face.calc_center_median()
            normal = (obj.matrix_world.to_3x3().inverted().transposed() @ face.normal).normalized()
        yield from wait(3)
        distance = rv.view_distance
        assert invoke(key, hot=True) == {'FINISHED'}
        yield from wait(3)
        assert (rv.view_location-center).length < 1e-5, rv.view_location
        assert rv.view_distance == distance and rv.view_perspective == 'PERSP'
        assert (rv.view_rotation @ Vector((0, 0, 1))).dot(normal) > .99999
        with ctx.temp_override(window=win, area=area, region=region):
            bpy.ops.mesh.flip_normals()
        assert invoke(key) == {'FINISHED'}
        assert (rv.view_rotation @ Vector((0, 0, 1))).dot(normal) < -.99999
        assert invoke('view.undo_view_change') == {'FINISHED'}
        assert (rv.view_rotation @ Vector((0, 0, 1))).dot(normal) > .99999
        with ctx.temp_override(window=win, area=area, region=region):
            bpy.ops.object.mode_set(mode='OBJECT')
        print('FACE_ALIGNMENT_OK', flush=True)
    assert win.scene.camera == scene_camera and scene_camera.matrix_world == camera_matrix


def navigation(win, area, region, cases, wait, page, point):
    ctx = bpy.context
    ctx.preferences.view.smooth_view = 0
    rv = area.spaces.active.region_3d
    rv.view_perspective = 'PERSP'
    center = region.x+region.width//2, region.y+region.height//2
    before = win.scene.camera, win.scene.camera.matrix_world.copy(), win.view_layer.objects.active
    start = rv.view_rotation.copy(), rv.view_location.copy(), rv.view_distance

    def pose():
        return tuple(rv.view_rotation), tuple(rv.view_location), rv.view_distance

    def modal():
        return tuple(op.bl_idname for op in win.modal_operators)

    def send(kind, state, pos):
        win.event_simulate(type=kind, value=state, x=pos[0], y=pos[1])
        yield from wait(3)

    def hotbox(command):
        bounds = (region.x, region.y, region.width, region.height)
        native_fixture_surface((0, 0, win.width, win.height))
        blf.size(0, ctx.preferences.ui_styles[0].widget.points)
        with ctx.temp_override(window=win, area=area, region=region):
            menus = json.loads(runtime.snapshot(ctx))['menus']
            assert runtime.dispatch(ctx, command) == {'CANCELLED'}
        group = next(n for g in menus for n in g['children'] if n['id'] == 'pane.view')
        title = primary_titles(menus, center, 1, lambda s: blf.dimensions(0, s)[0]+20)['View']
        parent_id = 'maya.pane.view.camera_tools'
        items = next(n['children'] for n in group['children'] if n['id'] == parent_id)
        parent = page(title, group['children'], bounds, parent_id)
        row = next(n for n in items if n['command'] == command)
        assert row['enabled'] and not row['children'][0]['enabled'], row
        item = point(page(parent, items, bounds, row['id']))
        for kind, state, pos in (
                ('MOUSEMOVE', 'NOTHING', center), ('SPACE', 'PRESS', center),
                ('MOUSEMOVE', 'NOTHING', point(title)), ('LEFTMOUSE', 'PRESS', point(title)),
                ('MOUSEMOVE', 'NOTHING', point(parent)), ('MOUSEMOVE', 'NOTHING', item),
                ('LEFTMOUSE', 'RELEASE', item), ('SPACE', 'RELEASE', item)):
            yield from send(kind, state, pos)

    for case, native in (('track', 'move'), ('tumble', 'rotate'), ('roll', 'view_roll'),
                         ('dolly', 'dolly'), ('zoom_box', 'zoom_border')):
        if case not in cases:
            continue
        rv.view_rotation, rv.view_location, rv.view_distance = start
        yield from wait(4)
        old = pose()
        if case == 'track':
            yield from hotbox('view.track')
        else:
            with ctx.temp_override(window=win, area=area, region=region):
                assert bpy.ops.view3d.axismeld_camera_tool(action='view.' + case) == {'FINISHED'}
        for step in range(2 if case == 'track' else 1):
            x, y = center
            a, b = (x-85, y-43), (x+59, y+72)
            yield from send('MOUSEMOVE', 'NOTHING', a)
            assert old == pose() and not modal(), (case, step, modal())
            yield from send('LEFTMOUSE', 'PRESS', a)
            assert 'VIEW3D_OT_' + native in modal(), (case, step, modal())
            if case == 'roll':
                # The dial uses the first motion to establish its reference vector.
                yield from send('MOUSEMOVE', 'NOTHING', (x-65, y+20))
            yield from send('MOUSEMOVE', 'NOTHING', b)
            yield from send('LEFTMOUSE', 'RELEASE', b)
            yield from wait(3)
            assert pose() != old and not modal(), (case, step, pose(), modal())
            old = pose()
        key = 'W' if case == 'track' else 'ESC'
        yield from send(key, 'PRESS', center)
        yield from send(key, 'RELEASE', center)
        if key == 'W':
            assert win.workspace.tools.from_space_view3d_mode('OBJECT').idname == 'builtin.move'
            yield from send('Q', 'PRESS', center)
            yield from send('Q', 'RELEASE', center)
        assert before == (win.scene.camera, win.scene.camera.matrix_world, win.view_layer.objects.active)
        print('CAMERA_TOOL_OK', case, step+1, flush=True)


def pane_layouts(win, area, wait, page, point, root):
    from axismeld import viewport_actions
    ctx = bpy.context
    ops = bpy.ops.view3d
    ctx.preferences.view.smooth_view = 0
    original = area.as_pointer()
    original_size = area.width, area.height
    sidebar = area.spaces.active.show_region_ui
    camera = win.scene.camera

    def others():
        return {(a.as_pointer(), a.type, a.x, a.y, a.width, a.height)
                for a in win.screen.areas if a.type != 'VIEW_3D'}

    def local(a):
        return ctx.temp_override(window=win, area=a, region=next(r for r in a.regions if r.type == 'WINDOW'))

    def views():
        return [a for a in win.screen.areas if a.type == 'VIEW_3D']

    def hotbox(command):
        region = next(r for r in area.regions if r.type == 'WINDOW')
        center = region.x + region.width//2, region.y + region.height//2
        bounds = (region.x, region.y, region.width, region.height)
        native_fixture_surface((0, 0, win.width, win.height))
        blf.size(0, ctx.preferences.ui_styles[0].widget.points)
        with local(area):
            menus = json.loads(runtime.snapshot(ctx))['menus']
            assert runtime.dispatch(ctx, command) == {'CANCELLED'}
        group = next(n for g in menus for n in g['children'] if n['id'] == 'pane.panels')
        title = primary_titles(menus, center, 1, lambda s: blf.dimensions(0, s)[0]+20)['Panels']
        parent_id = 'maya.pane.panels.layouts'
        items = next(n['children'] for n in group['children'] if n['id'] == parent_id)
        parent = page(title, group['children'], bounds, parent_id)
        row = next(n for n in items if n['command'] == command)
        assert row['enabled'], row
        item = point(page(parent, items, bounds, row['id']))
        for kind, state, pos in (
                ('MOUSEMOVE', 'NOTHING', center), ('SPACE', 'PRESS', center),
                ('MOUSEMOVE', 'NOTHING', point(title)), ('LEFTMOUSE', 'PRESS', point(title)),
                ('MOUSEMOVE', 'NOTHING', point(parent)), ('MOUSEMOVE', 'NOTHING', item),
                ('LEFTMOUSE', 'RELEASE', item), ('SPACE', 'RELEASE', item)):
            win.event_simulate(type=kind, value=state, x=pos[0], y=pos[1])
            yield from wait(4)

    assert len(views()) == 1
    before = others()
    with local(area):
        win.workspace['axismeld_layout_locked'] = 1
        assert not ops.axismeld_side_by_side.poll()
        win.workspace['axismeld_layout_locked'] = 0
        assert ops.axismeld_side_by_side.poll() and ops.axismeld_stacked.poll()
        assert not ops.axismeld_previous_arrangement.poll()
    for side in (True, False):
        if side:
            yield from hotbox('panel.two_panes_side_by_side')
        else:
            with local(area):
                assert ops.axismeld_stacked() == {'FINISHED'}
        yield from wait(9)
        assert len(views()) == 2 and others() == before, (len(views()), others() ^ before)
        copy, = (a for a in views() if a.as_pointer() != original)
        assert (area.x > copy.x if side else area.y > copy.y)
        assert area.spaces.active.show_region_ui == sidebar and not copy.spaces.active.show_region_ui
        with local(copy):
            assert not ops.axismeld_previous_arrangement.poll()
            assert not ops.axismeld_side_by_side.poll()
            ctx.region_data.view_location = (1, 3, 5)
        with local(area):
            ctx.region_data.view_location = (2, 6, 4) if side else (7, 0, 3)
            expected = tuple(ctx.region_data.view_location)
            assert ops.axismeld_previous_arrangement.poll(), viewport_actions.available(ctx, 'panel.previous_arrangement')
            win.workspace['axismeld_layout_locked'] = 1
            assert not ops.axismeld_previous_arrangement.poll()
            win.workspace['axismeld_layout_locked'] = 0
        yield from wait(4)
        if side:
            with ctx.temp_override(window=win):
                bpy.ops.screen.screenshot(filepath=str(root / 'panes.png'))
            with local(area):
                assert ops.axismeld_previous_arrangement() == {'FINISHED'}
        else:
            yield from hotbox('panel.previous_arrangement')
        yield from wait(10)
        assert len(views()) == 1 and area.as_pointer() == original
        assert (area.width, area.height) == original_size and others() == before
        assert tuple(area.spaces.active.region_3d.view_location) == expected and win.scene.camera == camera
        print('PANE_RESTORE_OK', side, expected, flush=True)
