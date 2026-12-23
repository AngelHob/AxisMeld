# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Project a cube in an isolated GUI. Exercise the three native region operators, not a mock."""
import os
from pathlib import Path
import traceback

import bmesh
import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Quaternion, Vector


ROOT = Path(os.environ['AXISMELD_TEST_ROOT']).resolve()
assert not bpy.app.background and not bpy.data.filepath
assert Path(bpy.app.tempdir).resolve().is_relative_to(ROOT)
assert Path(os.environ['BLENDER_USER_CONFIG']).resolve().is_relative_to(ROOT)
ctx = bpy.context
ctx.preferences.use_preferences_save = False
ctx.preferences.view.show_splash = False


def check_cage(gesture, xy):
    # A concave face should retain the hole in its projected envelope. A mirrored
    # copy shares one original ID, so XOR must run only once per source element.
    assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
    for ob in list(ctx.selected_objects):
        ob.select_set(False)
        ob.hide_set(True)
    mesh = bpy.data.meshes.new('Concave')
    mesh.from_pydata([(.4, -.9, 0), (1.6, -.9, 0), (1.6, -.3, 0),
                      (.9, -.3, 0), (.9, .9, 0), (.4, .9, 0)], [], [tuple(range(6))])
    mesh.update()
    obj = bpy.data.objects.new('Concave', mesh)
    ctx.collection.objects.link(obj)
    obj.select_set(True)
    ctx.view_layer.objects.active = obj
    mirror = obj.modifiers.new(name='Duplicate hits', type='MIRROR')
    mirror.show_in_editmode = mirror.show_on_cage = True
    assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
    ctx.tool_settings.mesh_select_mode = (False, False, True)
    assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
    ctx.view_layer.update()
    bm = bmesh.from_edit_mesh(mesh)

    def hit():
        return any(f.select for f in bm.faces)

    for kind in ('BOX', 'LASSO', 'CIRCLE'):
        gesture(kind, xy(1.35, .5), 2)
        assert not hit(), (kind, 'notch')
        gesture(kind, xy(1.35, -.51), 2)
        assert hit(), (kind, 'concave interior')
        gesture(kind, xy(-.65, .54), 3)
        assert hit(), (kind, 'mirrored lobe')
        if kind != 'CIRCLE':
            gesture(kind, xy(0, 0), round(abs(xy(1.9, 0)[0] - xy(0, 0)[0])), 'XOR')
            assert not hit(), (kind, 'mapped double hit')
    print('CAGE mapped faces passed', flush=True)


def run():
    preset = bpy.utils.preset_find('AxisMeld_Maya_2026', 'keyconfig')
    assert bpy.utils.keyconfig_set(preset)
    yield .3
    assert bpy.ops.workspace.axismeld_maya_layout() == {'FINISHED'}
    yield .7
    area, = [a for a in ctx.screen.areas if a.type == 'VIEW_3D']
    region = next(r for r in area.regions if r.type == 'WINDOW')

    def override():
        return ctx.temp_override(area=area, region=region)

    with override():
        view = ctx.space_data
        rv = ctx.region_data
        view.shading.type = 'SOLID'
        view.shading.show_xray = False
        default = view.axismeld_selection_depth
        print('Initial depth', default, flush=True)
        # The explicit policy also lets the old binary serve as an overlap counterexample.
        view.axismeld_selection_depth = 'THROUGH'
        if ctx.active_object is None:
            assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        obj = ctx.active_object
        assert obj.type == 'MESH' and len(obj.data.polygons) == 6
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        rv.view_perspective = 'ORTHO'
        rv.view_rotation = Quaternion((1, 0, 0, 0))
        rv.view_location = (0, 0, 0)
        rv.view_distance = 7
        area.tag_redraw()
    yield .5

    with override():
        def xy(x, y):
            p = location_3d_to_region_2d(region, rv, Vector((x, y, 0)))
            return round(p.x), round(p.y)

        def gesture(kind, point, r, mode='SET'):
            x, y = point
            if kind == 'BOX':
                result = bpy.ops.view3d.select_box(xmin=x-r, xmax=x+r, ymin=y-r, ymax=y+r,
                                                   mode=mode, wait_for_input=False)
            elif kind == 'LASSO':
                path = [(x-r, y-r), (x+r, y-r), (x+r, y+r), (x-r, y+r)]
                result = bpy.ops.view3d.select_lasso(path=[dict(name='', loc=p, time=0.) for p in path], mode=mode)
            else:
                result = bpy.ops.view3d.select_circle(x=x, y=y, radius=r, mode=mode,
                                                      wait_for_input=False)
            assert result in ({'FINISHED'}, {'CANCELLED'}), (kind, result)

        def selected(domain):
            bm = bmesh.from_edit_mesh(obj.data)
            elements = (bm.verts, bm.edges, bm.faces)[domain]
            return {item.index for item in elements if item.select}

        def switch(domain):
            assert bpy.ops.mesh.select_all(action='DESELECT') == {'FINISHED'}
            ctx.tool_settings.mesh_select_mode = tuple(i == domain for i in range(3))

        bm = bmesh.from_edit_mesh(obj.data)
        top_bottom = {f.index for f in bm.faces if abs(f.normal.z) > .9}
        right = {f.index for f in bm.faces if f.normal.x > .9}
        assert len(top_bottom) == 2 and len(right) == 1
        half = round((xy(1, 0)[0] - xy(0, 0)[0]) * .65)
        for kind in ('BOX', 'LASSO', 'CIRCLE'):
            switch(2)
            # The gesture lies inside the face, away from every center and boundary.
            gesture(kind, xy(.72, .55), 3)
            assert selected(2) == top_bottom, (kind, 'interior', selected(2), top_bottom)
            gesture(kind, xy(1, .4), 2, 'ADD')
            assert selected(2) == top_bottom | right, (kind, 'boundary', selected(2))
            gesture(kind, xy(.18, .33), 2, 'SUB')
            assert selected(2) == right, (kind, 'sub', selected(2))
            gesture(kind, xy(1.2, .1), 2)
            assert not selected(2), (kind, 'outside', selected(2))
            switch(0)
            gesture(kind, xy(1, 1), 2)
            assert len(selected(0)) == 2, (kind, 'vertex', selected(0))
            switch(1)
            # The vertical Z edge is fully enclosed. Four partial edges must also hit.
            gesture(kind, xy(1, 1), half)
            assert len(selected(1)) == 5, (kind, 'mixed edges', selected(1))
            gesture(kind, xy(1, 1), half, 'SUB')
            assert not selected(1), (kind, 'edge subtract', selected(1))
            if kind != 'CIRCLE':
                switch(2)
                gesture(kind, xy(.71, .57), 2)
                gesture(kind, xy(1, .4), 3, 'XOR')
                assert selected(2) == right, (kind, 'xor once', selected(2))
                gesture(kind, xy(.71, .57), 2, 'AND')
                assert not selected(2), (kind, 'intersection', selected(2))
            assert not view.shading.show_xray
            print(kind, 'through passed', flush=True)
        switch(2)
        hidden = next(f for f in bm.faces if f.normal.z < -.9)
        hidden.hide_set(True)
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        for kind in ('BOX', 'LASSO', 'CIRCLE'):
            gesture(kind, xy(.7, .45), 2)
            assert selected(2) == top_bottom - {hidden.index}, (kind, 'hidden', selected(2))
        hidden.hide_set(False)
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        assert default == 'THROUGH', default
        view.axismeld_selection_depth = 'VISIBLE'
        area.tag_redraw()
    yield .3
    with override():
        for kind in ('BOX', 'LASSO', 'CIRCLE'):
            gesture(kind, xy(.7, .45), 4)
            assert len(selected(2)) == 1, (kind, 'visible', selected(2))
        # A brush can move across the entire cube in a single event. Neither
        # endpoint alone hits geometry. The intervening sweep must still count.
        view.axismeld_selection_depth = 'THROUGH'
        switch(2)
        start, end = xy(-1.25, .41), xy(1.25, .41)
        assert 0 < start[0] < end[0] < region.width
        win = ctx.window

    def event(key, value, point):
        win.event_simulate(type=key, value=value, x=region.x + point[0], y=region.y + point[1])

    event('MOUSEMOVE', 'NOTHING', start)
    yield .12
    with override():
        result = bpy.ops.view3d.select_circle('INVOKE_DEFAULT', radius=3, wait_for_input=False, mode='SET')
        assert result == {'RUNNING_MODAL'} and not selected(2)
    yield .12
    event('MOUSEMOVE', 'NOTHING', end)
    yield .12
    event('RET', 'PRESS', end)
    yield .12
    event('RET', 'RELEASE', end)
    yield .15
    with override():
        assert not win.modal_operators, [op.bl_idname for op in win.modal_operators]
        swept = {f.index for f in bm.faces if abs(f.normal.y) < .1}
        assert selected(2) == swept, ('brush sweep', selected(2), swept)
        print('SWEEP through passed', flush=True)
        switch(2)
    event('MOUSEMOVE', 'NOTHING', start)
    yield .12
    with override():
        result = bpy.ops.view3d.select_circle('INVOKE_DEFAULT', radius=3, wait_for_input=True, mode='ADD')
        assert result == {'RUNNING_MODAL'}
    yield .12
    for p in (start, end):
        event('MOUSEMOVE', 'NOTHING', p)
        yield .1
        event('LEFTMOUSE', 'PRESS', p)
        yield .1
        event('LEFTMOUSE', 'RELEASE', p)
        yield .1
    event('RET', 'PRESS', end)
    yield .1
    event('RET', 'RELEASE', end)
    yield .1
    with override():
        assert not win.modal_operators and not selected(2), ('disconnected strokes', selected(2))
        print('SEPARATE strokes passed', flush=True)
        ctx.workspace['axismeld_maya_layout'] = 0
        area.tag_redraw()
    yield .3
    with override():
        gesture('BOX', xy(.7, .45), 4)
        assert len(selected(2)) == 1 and not view.shading.show_xray
        ctx.workspace['axismeld_maya_layout'] = 1
        check_cage(gesture, xy)
    print('AXISMELD_MESH_OVERLAP_PASS', flush=True)


steps = run()


def next_step():
    try:
        return next(steps)
    except StopIteration:
        bpy.ops.wm.quit_blender()
    except Exception:
        traceback.print_exc()
        os._exit(1)


bpy.app.timers.register(next_step, first_interval=.5)
