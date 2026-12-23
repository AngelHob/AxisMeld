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


def _pane_choice(win, area, wait, page, point, title_label, parent_name, command):
    ctx = bpy.context
    region = next(r for r in area.regions if r.type == 'WINDOW')
    center = region.x + region.width//2, region.y + region.height//2
    bounds = (region.x, region.y, region.width, region.height)
    native_fixture_surface((0, 0, win.width, win.height))
    blf.size(0, ctx.preferences.ui_styles[0].widget.points)
    with ctx.temp_override(window=win, area=area, region=region):
        menus = json.loads(runtime.snapshot(ctx))['menus']
        assert runtime.dispatch(ctx, command) == {'CANCELLED'}
    group = next(n for g in menus for n in g['children'] if n['id'] == 'pane.' + title_label.lower())
    title = primary_titles(menus, center, 1, lambda s: blf.dimensions(0, s)[0]+20)[title_label]
    parent_id = 'maya.' + group['id'] + '.' + parent_name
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
        yield from _pane_choice(win, area, wait, page, point, 'Panels', 'layouts', command)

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


def panel_maps(win, area, region, wait):
    from axismeld import viewport_actions
    from bl_ui import space_axismeld_dock as dock
    ctx = bpy.context

    def source():
        return ctx.temp_override(window=win, area=area, region=next(r for r in area.regions if r.type == 'WINDOW'))

    def show(key, editor):
        with source():
            available, reason = viewport_actions.available(ctx, key)
            assert available, (key, reason)
            assert runtime.dispatch(ctx, key) == {'FINISHED'}
        yield from wait(9)
        assert area.ui_type == editor and dock._has_view(area), (area.ui_type, editor)
        if editor == 'IMAGE_EDITOR':
            assert area.spaces.active.image == bpy.data.images['Render Result']
        with ctx.temp_override(window=win, area=area):
            assert bpy.ops.screen.axismeld_change_panel(
                editor='VIEW_3D', token=dock._panel_token(ctx, area)) == {'FINISHED'}
        yield from wait(6)
        assert area.type == 'VIEW_3D' and area.spaces.active.as_pointer() == initial
        assert untouched == (peer.type, peer.spaces.active.as_pointer(), peer.width, peer.height)
        print('PANEL_MAP_OK', key, flush=True)

    # Ask the native viewer for a result slot without running a render job.
    if not bpy.data.images.get('Render Result'):
        with source():
            assert not viewport_actions.available(ctx, 'panel.render_view')[0]
            ctx.preferences.view.render_display_type = 'SCREEN'
            assert bpy.ops.render.view_show('INVOKE_DEFAULT') == {'FINISHED'}
        yield from wait(8)
        render, = (a for a in win.screen.areas if a.type == 'IMAGE_EDITOR')
        with ctx.temp_override(window=win, area=render):
            assert bpy.ops.render.view_cancel() == {'FINISHED'}
        yield from wait(8)
        area, = (a for a in win.screen.areas if a.type == 'VIEW_3D')
    with source():
        assert bpy.ops.view3d.axismeld_side_by_side() == {'FINISHED'}
    yield from wait(8)
    peer, = (a for a in win.screen.areas if a.type == 'VIEW_3D' and a != area)
    untouched = (peer.type, peer.spaces.active.as_pointer(), peer.width, peer.height)
    initial = area.spaces.active.as_pointer()
    with source():
        win.workspace['axismeld_layout_locked'] = 1
        assert not viewport_actions.available(ctx, 'panel.content_browser')[0]
        assert not viewport_actions.available(ctx, 'panel.render_view')[0]
        win.workspace['axismeld_layout_locked'] = 0
    yield from show('panel.content_browser', 'ASSETS')
    yield from show('panel.render_view', 'IMAGE_EDITOR')
    with source():
        assert not bpy.ops.view3d.axismeld_previous_arrangement.poll()
        other = bpy.data.images.new('Other image', width=2, height=2)
        saved = next(s for s in area.spaces if s.type == 'IMAGE_EDITOR')
        saved.image = other
        assert not viewport_actions.available(ctx, 'panel.render_view')[0]
        assert runtime.dispatch(ctx, 'panel.render_view') == {'CANCELLED'} and saved.image == other
        assert area.type == 'VIEW_3D'
    print('PANEL_PROTECTED', flush=True)


def attribute_table(win, area, region, wait):
    """Two committed cells undo separately. Closing the popup is inert."""
    ctx = bpy.context
    x, y = region.x + region.width // 2, region.y + region.height // 2
    factor = ctx.preferences.system.ui_scale

    def event(kind, value, dx=0, dy=0, **mods):
        win.event_simulate(type=kind, value=value, x=x+round(dx*factor), y=y-round(dy*factor), **mods)

    def click(kind, dx=0, dy=0, **mods):
        event('MOUSEMOVE', 'NOTHING', dx, dy)
        yield from wait(3)
        event(kind, 'PRESS', dx, dy, **mods)
        yield from wait(3)
        event(kind, 'RELEASE', dx, dy, **mods)
        yield from wait(5)

    def positions():
        return [tuple(bpy.data.objects[name].location) for name in ('Axis A', 'Axis B')]

    def depth():
        stack = ctx.window_manager.undo_stack
        return sum(not step.is_substep for step in stack.steps[:stack.active_index+1])

    with ctx.temp_override(window=win, area=area, region=region):
        ctx.active_object.name = 'Axis A'
        bpy.ops.mesh.primitive_cube_add(location=(3, 0, 0))
        ctx.active_object.name = 'Axis B'
        ctx.active_object.lock_location[1] = True
        bpy.data.objects['Axis A'].select_set(True)
        bpy.ops.ed.undo_push(message='Two cubes')
    event('MOUSEMOVE', 'NOTHING')
    yield from wait(5)
    start = depth()
    with ctx.temp_override(window=win, area=area, region=region):
        assert 'RUNNING_MODAL' in runtime.dispatch(ctx, 'window.attribute_spreadsheet')
    yield from wait(6)
    yield from click('LEFTMOUSE', 311, 111, alt=True)
    yield from click('A', 311, 111, ctrl=True)
    event('SEVEN', 'PRESS', 311, 111, unicode='7')
    event('SEVEN', 'RELEASE', 311, 111)
    yield from wait(3)
    yield from click('RET', 311, 111, alt=True)
    assert positions() == [(7, 0, 0), (3, 0, 0)] and depth() == start+1

    # Cross a row vertically first. Only the source object may move.
    event('MOUSEMOVE', 'NOTHING', 651, 111)
    yield from wait(3)
    event('LEFTMOUSE', 'PRESS', 651, 111)
    yield from wait(3)
    for dx in (651, 657, 665, 672, 706):
        event('MOUSEMOVE', 'NOTHING', dx, 136)
        yield from wait(3)
    event('LEFTMOUSE', 'RELEASE', 706, 136)
    yield from wait(6)
    yield from click('ESC', 635, 136)
    a, b = positions()
    assert a[:2] == (7, 0) and a[2] != 0 and b == (3, 0, 0) and depth() == start+2
    for value in (7, 0):
        yield from click('Z', ctrl=True)
        assert positions() == [(value, 0, 0), (3, 0, 0)]
    print('TABLE_CELL_UNDO_OK', flush=True)


def image_attributes(win, area, region, wait, page, point, root):
    from axismeld import camera_background, menubar_runtime, viewport_actions
    ctx = bpy.context
    ctx.preferences.view.smooth_view = 0
    x, y = region.x + region.width//2, region.y + region.height//2

    def scope():
        return ctx.temp_override(window=win, area=area, region=region)

    def key(kind):
        for state in ('PRESS', 'RELEASE'):
            win.event_simulate(type=kind, value=state, x=x, y=y)
        yield from wait(6)

    with scope():
        cam = win.scene.camera
        view = ctx.space_data
        view.use_local_camera = True
        view.camera = cam
        ctx.region_data.view_perspective = 'CAMERA'
        cam.data.show_background_images = False
        other = bpy.data.objects.new('Other camera', cam.data.copy())
        ctx.scene.collection.objects.link(other)
        bpy.ops.object.select_all(action='DESELECT')
        other.select_set(True)
        ctx.view_layer.objects.active = other
        command = 'view.image_plane_attributes'
        assert not viewport_actions.available(ctx, command)[0]
        media = bpy.data.images.new('Reference sheet', width=40, height=30)
        bg = cam.data.background_images.new()
        bg.image, bg.alpha, bg.show_expanded = media, .25, False
        token = camera_background._token(cam)
        origin = menubar_runtime.source_token(ctx)
        op = bpy.ops.object.axismeld_image_plane_attributes
        assert viewport_actions.available(ctx, command)[0]
        assert op('INVOKE_DEFAULT', camera_token=camera_background._token(other),
                  source=origin) == {'CANCELLED'}
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from wait(4)
    with scope():
        assert 'RUNNING_MODAL' in op('INVOKE_DEFAULT', camera_token=token, source=origin)
    yield from wait(6)
    bpy.ops.screen.screenshot(filepath=str(root/'plate-off.png'))
    yield from key('ESC')
    assert not cam.data.show_background_images and bg.alpha == .25 and not bg.show_expanded
    print('PLATE_HIDDEN_SOURCE_OK', flush=True)
    with scope():
        cam.data.show_background_images = True
        second = cam.data.background_images.new()
        second.image, second.alpha, second.show_expanded = media, .75, False
        bpy.ops.ed.undo_push(message='Before camera background edit')
    yield from _pane_choice(win, area, wait, page, point, 'View', 'image_plane', command)
    yield from wait(5)
    bpy.ops.screen.screenshot(filepath=str(root/'plate-choices.png'))
    yield from key('TWO')
    bpy.ops.screen.screenshot(filepath=str(root/'plate-edit.png'))
    assert bg.alpha == .25 and second.alpha == .75 and not other.data.background_images
    assert ctx.view_layer.objects.active == other
    print('PLATE_ATTRIBUTE_CONTROLS', x, win.height-y, flush=True)

    # Move the second opacity slider, keeping the original and selected cameras separate.
    stack = ctx.window_manager.undo_stack
    start = stack.active_index
    scale = ctx.preferences.system.ui_scale
    for kind, state, offset in (('MOUSEMOVE', 'NOTHING', 150), ('LEFTMOUSE', 'PRESS', 150),
                                ('MOUSEMOVE', 'NOTHING', 163), ('MOUSEMOVE', 'NOTHING', 174),
                                ('MOUSEMOVE', 'NOTHING', 191), ('LEFTMOUSE', 'RELEASE', 191)):
        win.event_simulate(type=kind, value=state, x=x+round(offset*scale), y=y-round(93*scale))
        yield from wait(3)
    yield from key('ESC')
    print('PLATE_OPACITY', bg.alpha, second.alpha, 'steps', stack.active_index-start, flush=True)
    assert bg.alpha == .25 and .75 < second.alpha < 1.0 and stack.active_index == start + 1
    assert ctx.view_layer.objects.active == other and not other.data.background_images
    with scope():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(7)
    assert [slot.alpha for slot in win.scene.camera.data.background_images] == [.25, .75]
    assert win.scene.camera.data.show_background_images
    assert ctx.view_layer.objects.active.name == 'Other camera'
    assert not ctx.view_layer.objects.active.data.background_images
    print('PLATE_UNDO_OK', flush=True)


def image_plane(win, area, region, cases, wait, page, point, root):
    import os
    from axismeld import camera_background, menubar_runtime, viewport_actions
    ctx = bpy.context
    ctx.preferences.view.smooth_view = 0

    def scope():
        return ctx.temp_override(window=win, area=area, region=region)

    def start(movie):
        with scope():
            camera = ctx.space_data.camera
            op = bpy.ops.object.axismeld_camera_background
            result = op('INVOKE_DEFAULT', camera_token=camera_background._token(camera),
                        source=menubar_runtime.source_token(ctx), movie=movie)
            assert 'RUNNING_MODAL' in result, result

    def choose(filename=None):
        yield from wait(16)
        browser = next(((w, a) for w in ctx.window_manager.windows for a in w.screen.areas
                        if a.type == 'FILE_BROWSER' and a.spaces.active.active_operator), None)
        assert browser, [(a.type, a.ui_type) for w in ctx.window_manager.windows for a in w.screen.areas]
        picker, target = browser
        assert target.spaces.active.active_operator.bl_idname == 'OBJECT_OT_axismeld_camera_background'
        if filename:
            params = target.spaces.active.params
            params.directory = os.fsencode(str(root) + os.sep)
            params.filename = filename
            yield from wait(12)
            assert os.fsdecode(params.directory).rstrip('/\\') == str(root) and params.filename == filename
        window_region = next(r for r in target.regions if r.type == 'WINDOW')
        with ctx.temp_override(window=picker, area=target, region=window_region):
            action = bpy.ops.file.execute if filename else bpy.ops.file.cancel
            assert action('EXEC_DEFAULT', False) == {'FINISHED'}
        yield from wait(14)
        assert len(ctx.window_manager.windows) == 1

    with scope():
        cam = win.scene.camera
        view = ctx.space_data
        view.use_local_camera = True
        view.camera = cam
        ctx.region_data.view_perspective = 'CAMERA'
        assert not cam.data.background_images
        other = bpy.data.objects.new('Alternative', cam.data.copy())
        ctx.scene.collection.objects.link(other)
        ctx.view_layer.update()
    yield from wait(6)
    if 'image_plane' in cases:
        img = bpy.data.images.new('Test plate', width=16, height=16)
        img.save_render(str(root / 'plate.png'), scene=win.scene)
        bpy.data.images.remove(img)
        before = set(bpy.data.images.keys())
        yield from _pane_choice(win, area, wait, page, point, 'View', 'image_plane', 'view.import_image')
        yield from choose()
        assert not cam.data.background_images and set(bpy.data.images.keys()) == before
        start(False)
        view.camera = other
        yield from choose('plate.png')
        assert not other.data.background_images and not cam.data.background_images
        assert set(bpy.data.images.keys()) == before
        view.camera = cam
        print('IMAGE_CANCEL_AND_SOURCE_OK', flush=True)
    for key, filename, movie in (('image_plane', 'plate.png', False), ('image_movie', 'plate.avi', True)):
        if key not in cases:
            continue
        with scope():
            cam = win.scene.camera
            name = cam.name
            before = set(bpy.data.images.keys())
            hidden = cam.data.show_background_images
            assert viewport_actions.background_target(ctx) == cam
            bpy.ops.ed.undo_push(message='Before image plane')
        start(movie)
        yield from choose(filename)
        with scope():
            assert cam.data.show_background_images and len(cam.data.background_images) == 1
            slot = cam.data.background_images[0]
            assert os.path.basename(slot.image.filepath) == filename
            assert slot.image.source == ('MOVIE' if movie else 'FILE')
            if movie:
                assert slot.image_user.use_auto_refresh and slot.image_user.frame_duration == 4
                assert slot.image_user.frame_start == win.scene.frame_start
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from wait(6)
        with scope():
            cam = win.scene.camera
            assert cam.name == name and not cam.data.background_images
            assert cam.data.show_background_images == hidden and set(bpy.data.images.keys()) == before
        print('IMAGE_PLANE_UNDO_OK', filename, flush=True)


def view_manage(win, area, region, wait, dialog_click, root):
    from axismeld import view_bookmarks as bookmarks
    from bl_ui import space_axismeld_view as ui

    ctx = bpy.context
    x, y = region.x + region.width//2, region.y + region.height//2
    view = area.spaces.active.region_3d

    def scope():
        return ctx.temp_override(window=win, area=area, region=region)

    def names():
        return [item.title for item in getattr(win.scene, bookmarks.BOOKMARKS)]

    def popup():
        win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
        yield from wait(3)
        with scope():
            assert runtime.dispatch(ctx, 'view.bookmark_list') == {'FINISHED'}
        yield from wait()

    with scope():
        original = win.scene
        source = ui._view_origin(ctx)
        edit = bpy.ops.view3d.axismeld_view_bookmark
        for name, distance in (('Long bookmark A', 12), ('View B', 19)):
            view.view_distance = distance
            assert edit(action='CREATE', source=source, name=name) == {'FINISHED'}
        token = getattr(original, bookmarks.BOOKMARKS)[0].token
        view.view_distance = 6
    for number, distance in (('TWO', 19), ('ONE', 12)):
        yield from popup()
        for key in ('PRESS', 'RELEASE'):
            win.event_simulate(type=number, value=key, x=x, y=y)
        yield from wait()
        assert view.view_distance == distance, (number, view.view_distance)
    print('VIEW_NUMBERS_OK', x, win.height-y, flush=True)
    with scope():
        assert edit(action='RENAME', source=source, token=token, name='View A') == {'FINISHED'}
        assert names() == ['View A', 'View B']
        view.view_distance = 22
        assert edit(action='UPDATE', source=source, token=token) == {'FINISHED'}
        view.view_distance = 7
        assert bpy.ops.view3d.axismeld_view_recall(source=source, token=token) == {'FINISHED'}
        assert view.view_distance == 22
        bpy.ops.ed.undo_push(message='Before view bookmark delete')
    yield from popup()
    bpy.ops.screen.screenshot(filepath=str(root/'bookmarks.png'))
    yield from dialog_click(-9, -1)
    yield from wait(4)
    bpy.ops.screen.screenshot(filepath=str(root/'bookmark-edit.png'))
    yield from dialog_click(91, 54)
    yield from dialog_click(-61, 0)
    yield from wait()
    assert names() == ['View B'], names()
    with scope():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(6)
    assert names() == ['View A', 'View B'] and getattr(win.scene, bookmarks.BOOKMARKS)[0].token == token
    print('VIEW_GEAR_DELETE_UNDO_OK', flush=True)
    original = win.scene
    area = next(a for a in win.screen.areas if a.type == 'VIEW_3D')
    region = next(r for r in area.regions if r.type == 'WINDOW')
    with scope():
        source = ui._view_origin(ctx)
        other = original.copy()
    win.scene = other
    yield from wait(5)
    with scope():
        assert getattr(other, bookmarks.BOOKMARKS)[0].token == token
        assert edit(action='DELETE', token=token, source=source) == {'CANCELLED'}
        assert bpy.ops.view3d.axismeld_view_recall(token=token, source=source) == {'CANCELLED'}
        assert names() == ['View A', 'View B']
    win.scene = original
    yield from wait(4)
    path = str(root/'bookmarks.blend')
    bpy.data.libraries.write(path, {other})
    with bpy.data.libraries.load(path, link=True) as (src, dest):
        dest.scenes = [other.name]
    win.scene = dest.scenes[0]
    yield from wait(5)
    with scope():
        assert not edit.poll() and names() == ['View A', 'View B']
        assert bpy.ops.view3d.axismeld_view_recall(token=token) == {'FINISHED'}
    win.scene = original
    yield from wait(5)
    print('VIEW_ORIGIN_AND_LINK_OK', flush=True)


def solid_colors(win, area, region, invoke, wait):
    from axismeld import menubar_runtime, viewport_actions
    ctx = bpy.context
    texture = viewport_actions.TEXTURES
    single = viewport_actions.DEFAULT_MATERIAL
    shade = area.spaces.active.shading
    original = tuple(shade.single_color), win.scene.render.engine
    shade.type = 'SOLID'
    shade.color_type = 'RANDOM'
    assert invoke(texture, hot=True) == {'FINISHED'} and shade.color_type == 'TEXTURE'
    assert invoke(single) == {'FINISHED'} and shade.color_type == 'SINGLE'
    with ctx.temp_override(window=win, area=area, region=region):
        token = menubar_runtime.source_token(ctx)
        assert not menubar_runtime.available(ctx, 'command', texture, token)[0]
        menus = json.loads(runtime.snapshot(ctx))['menus']
        group = next(n for g in menus for n in g['children'] if n['id'] == 'pane.shading')
        rows = {n['command']: n for n in group['children']}
        assert rows[single]['checked'] and not rows[texture]['enabled']
        assert runtime.dispatch(ctx, texture) == {'CANCELLED'}
    assert invoke(single, hot=True) == {'FINISHED'} and shade.color_type == 'TEXTURE'
    assert invoke(texture) == {'FINISHED'} and shade.color_type == 'RANDOM'
    assert invoke(texture) == {'FINISHED'}
    shade.color_type = 'OBJECT'
    assert invoke(single) == {'FINISHED'} and invoke(single) == {'FINISHED'}
    assert shade.color_type == 'OBJECT'
    shade.type = 'WIREFRAME'
    assert invoke(texture, hot=True) == {'CANCELLED'} and invoke(single, hot=True) == {'CANCELLED'}
    shade.type = 'SOLID'
    assert (tuple(shade.single_color), win.scene.render.engine) == original and shade.color_type == 'OBJECT'
    yield from wait(3)
    print('SOLID_COLOR_OK', flush=True)


def next_panes(win, area, wait, page, point):
    ctx = bpy.context
    ops = bpy.ops.view3d

    def local():
        return ctx.temp_override(window=win, area=area, region=next(r for r in area.regions if r.type == 'WINDOW'))

    def copies():
        return sorted((a for a in win.screen.areas if a.type == 'VIEW_3D' and a != area),
                      key=lambda a: (a.x, a.y))

    def pose(a):
        v = a.spaces.active
        return (a.x, a.y, tuple(v.region_3d.view_location), v.region_3d.view_distance,
                v.lens, v.clip_start, v.clip_end)

    with local():
        assert not ops.axismeld_next_arrangement.poll()
    for index, split in enumerate((ops.axismeld_side_by_side, ops.axismeld_split_left), 1):
        with local():
            assert split() == {'FINISHED'}
        yield from wait(6)
        assert len(copies()) == index
        for i, part in enumerate(copies(), 1):
            view = part.spaces.active
            view.region_3d.view_location = (i, i+2, i+4)
            view.region_3d.view_distance = 10 + i
            view.lens, view.clip_start, view.clip_end = 35 + i, .25, 320 + i
        expected = list(map(pose, copies()))
        with local():
            assert ops.axismeld_previous_arrangement() == {'FINISHED'}
        yield from wait(6)
        assert not copies()
        with local():
            win.workspace['axismeld_layout_locked'] = 1
            assert not ops.axismeld_next_arrangement.poll()
            win.workspace['axismeld_layout_locked'] = 0
            area.spaces.active.region_3d.view_location = (-index, 4, -5)
            assert ops.axismeld_next_arrangement.poll()
            original = pose(area)[2:]
        if index == 1:
            yield from _pane_choice(win, area, wait, page, point, 'Panels', 'layouts', 'panel.next_arrangement')
        else:
            with local():
                assert ops.axismeld_next_arrangement() == {'FINISHED'}
        yield from wait(7)
        assert list(map(pose, copies())) == expected, (expected, list(map(pose, copies())))
        assert pose(area)[2:] == original
        with local():
            assert not ops.axismeld_next_arrangement.poll()
            assert ops.axismeld_previous_arrangement() == {'FINISHED'}
        yield from wait(6)
        assert not copies()
        print('PANE_FORWARD_OK', index + 1, flush=True)
    with local():
        assert ops.axismeld_next_arrangement.poll()
        assert bpy.ops.screen.area_split(direction='VERTICAL', factor=.4) == {'FINISHED'}
    yield from wait(8)
    assert len(copies()) == 1
    with local():
        assert not ops.axismeld_next_arrangement.poll()
    print('PANE_FORWARD_STALE_OK', flush=True)


def three_panes(win, area, wait, page, point, root):
    ctx = bpy.context
    ops = bpy.ops.view3d
    ctx.preferences.view.smooth_view = 0
    source = area.as_pointer()
    sidebar = area.spaces.active.show_region_ui

    def layout():
        return [(a.as_pointer(), a.type, a.x, a.y, a.width, a.height) for a in win.screen.areas]

    def local(a):
        return ctx.temp_override(window=win, area=a, region=next(r for r in a.regions if r.type == 'WINDOW'))

    before = layout()
    for i, side in enumerate(('top', 'left', 'bottom', 'right')):
        if side == 'top':
            yield from _pane_choice(win, area, wait, page, point, 'Panels', 'layouts',
                                    'panel.three_panes_split_top')
        else:
            with local(area):
                assert getattr(ops, 'axismeld_split_' + side)() == {'FINISHED'}
        yield from wait(8)
        added = [a for a in win.screen.areas if a.type == 'VIEW_3D' and a.as_pointer() != source]
        assert len(added) == 2, (side, layout())
        assert area.spaces.active.show_region_ui == sidebar
        for a in added:
            assert not a.spaces.active.show_region_ui
            assert {'top': a.y > area.y, 'bottom': a.y < area.y, 'left': a.x < area.x,
                    'right': a.x > area.x}[side], (side, layout())
            with local(a):
                assert not ops.axismeld_previous_arrangement.poll()
        if not i:
            color = area.spaces.active.shading.color_type
            with local(added[0]):
                assert runtime.dispatch(ctx, 'view.hardware_texturing') == {'FINISHED'}
            assert added[0].spaces.active.shading.color_type == 'TEXTURE'
            assert added[1].spaces.active.shading.color_type == area.spaces.active.shading.color_type == color
            with ctx.temp_override(window=win):
                bpy.ops.screen.screenshot(filepath=str(root / 'three.png'))
        with local(area):
            ctx.region_data.view_location = (i, -3, 5)
            assert ops.axismeld_previous_arrangement.poll(), (side, layout())
            assert ops.axismeld_previous_arrangement() == {'FINISHED'}
        yield from wait(8)
        assert layout() == before and tuple(area.spaces.active.region_3d.view_location) == (i, -3, 5)
        print('THREE_PANES_OK', side, flush=True)
