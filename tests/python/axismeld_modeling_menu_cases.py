# SPDX-License-Identifier: GPL-2.0-or-later
"""Small, independently selectable modeling cases for the isolated menu driver."""
import bmesh
import bpy
from mathutils import Vector


def fit_curve(win, area, region, invoke, wait, click):
    ctx = bpy.context
    win.event_simulate(type='MOUSEMOVE', value='NOTHING',
                       x=region.x+region.width//2, y=region.y+region.height//2)
    yield from wait(3)
    with ctx.temp_override(window=win, area=area, region=region):
        bpy.ops.object.select_all(action='DESELECT')
        data = bpy.data.curves.new('Open profile', 'CURVE')
        data.dimensions = '3D'
        spline = data.splines.new('POLY')
        points = [(0, 0, 0), (.2, .6, .3), (.6, 1.1, .35), (1.1, 1.4, .2), (1.9, 1.6, 0)]
        spline.points.add(len(points) - 1)
        for bp, co in zip(spline.points, points):
            bp.co = (*co, 1)
            bp.radius = 0.75
        obj = bpy.data.objects.new('Fit Source', data)
        ctx.collection.objects.link(obj)
        data.materials.append(bpy.data.materials.new('Base material'))
        obj.material_slots[0].link = 'OBJECT'
        obj.material_slots[0].material = bpy.data.materials.new('Override material')
        obj.location = (2.5, -1.25, 1.0)
        obj.rotation_euler.z = 0.4
        obj.scale = (1.25, 1.1, 1.5)
        obj.select_set(True)
        ctx.view_layer.objects.active = obj
        ctx.view_layer.update()
        src = obj.name
        before = set(ctx.scene.objects.keys()), len(bpy.data.curves)
        assert bpy.ops.axismeld.fit_bspline('EXEC_DEFAULT') == {'CANCELLED'}
        bpy.ops.ed.undo_push(message='Linear curve baseline')
    assert 'RUNNING_MODAL' in invoke('curve.fit_bspline', hot=True)
    yield from wait(4)
    yield from click(-52)
    with ctx.temp_override(window=win, area=area, region=region):
        target = ctx.active_object
        assert target != obj and target.type == 'CURVE' and ctx.selected_objects == [target]
        assert len(bpy.data.curves) == before[1]+1 and target.matrix_world == obj.matrix_world
        assert target.data.materials[0] == data.materials[0] and target.active_material == obj.active_material
        assert target.material_slots[0].link == 'OBJECT'
        original = [tuple(p.co) for p in spline.points]
        result, = target.data.splines
        assert result.type == 'NURBS' and result.order_u == 4
        assert result.use_endpoint_u and result.use_bezier_u and not result.use_cyclic_u
        assert all(p.radius == 0.75 for p in result.points)
        assert (tuple(result.points[0].co), tuple(result.points[-1].co)) == (original[0], original[-1])
        geo = target.to_mesh()
        try:
            assert len(geo.vertices) > 1
            assert max((Vector(points[i])-geo.vertices[i].co).length for i in (0, -1)) < 0.0001
            print('Fitted CVs/samples', len(result.points), len(geo.vertices), flush=True)
        finally:
            target.to_mesh_clear()
        assert spline.type == 'POLY' and all((Vector(a) - Vector(b[:3])).length < 1e-6
                                             for a, b in zip(points, original))
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    with ctx.temp_override(window=win, area=area, region=region):
        assert (set(ctx.scene.objects.keys()), len(bpy.data.curves)) == before
        assert ctx.active_object.name == src
        data = ctx.active_object.data
        spline = data.splines[0]
        spline.type = 'NURBS'
        spline.order_u = 2
        spline.use_endpoint_u = True
        for point in spline.points:
            point.weight = 2.0
        spline.points[2].weight = 1.0
        op = bpy.ops.curve.axismeld_fit_bspline
        assert op(tolerance=0.005) == {'CANCELLED'}
        assert (set(ctx.scene.objects.keys()), len(bpy.data.curves)) == before
        spline.points[2].weight = 2.0
        assert op(tolerance=0.005) == {'FINISHED'}
        assert all(p.weight == 2.0 for p in ctx.active_object.data.splines[0].points)
        print('FIT_CURVE_OK', flush=True)


def loop_steps(win, area, region, invoke, wait):
    ctx = bpy.context

    def shortcut(key):
        x, y = region.x+region.width//2, region.y+region.height//2
        for event, state in (('MOUSEMOVE', 'NOTHING'), (key, 'PRESS'), (key, 'RELEASE')):
            win.event_simulate(type=event, value=state, x=x, y=y, ctrl=True, shift=True)
            yield from wait(3)

    def select(domain, marked):
        bpy.ops.mesh.select_mode(type=domain)
        bpy.ops.mesh.select_all(action='DESELECT')
        mesh = ctx.edit_object.data
        bm = bmesh.from_edit_mesh(mesh)
        elems = {'VERT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[domain]
        for e in elems:
            if marked(e):
                e.select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)

    def count():
        return tuple(ctx.edit_object.data.count_selected_items())

    grow, shrink = 'selection.grow_along_loop', 'selection.shrink_along_loop'
    with ctx.temp_override(window=win, area=area, region=region):
        bpy.ops.mesh.primitive_grid_add(x_subdivisions=6, y_subdivisions=4, size=6)
        bpy.ops.object.mode_set(mode='EDIT')
        select('EDGE', lambda e: all(abs(v.co.y) < 0.01 and -0.1 <= v.co.x <= 1.1 for v in e.verts))
        assert count()[1] == 1, count()
    yield from shortcut('PERIOD')
    assert count()[1] == 3, count()
    yield from shortcut('COMMA')
    assert count()[1] == 1, count()
    with ctx.temp_override(window=win, area=area, region=region):
        select('VERT', lambda v: abs(v.co.y) < 0.01 and -0.1 <= v.co.x <= 1.1)
        assert count()[0] == 2, count()
    assert invoke(grow, hot=True) == {'FINISHED'} and count()[0] == 4
    assert invoke(shrink) == {'FINISHED'} and count()[0] == 2
    with ctx.temp_override(window=win, area=area, region=region):
        select('FACE', lambda f: 0 < f.calc_center_median().y < 1 and abs(f.calc_center_median().x) < 1)
        assert count()[2] == 2, count()
        bpy.ops.ed.undo_push(message='Two selected faces')
    assert invoke(grow) == {'FINISHED'} and count()[2] == 4
    with ctx.temp_override(window=win, area=area, region=region):
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait()
    with ctx.temp_override(window=win, area=area, region=region):
        assert count()[2] == 2, count()
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, end_fill_type='NOTHING')
        bpy.ops.object.mode_set(mode='EDIT')
        select('FACE', lambda f: f.calc_center_median().x < 0.8 or f.calc_center_median().y < 0)
        assert count()[2] == 7, count()
    assert invoke(grow) == {'FINISHED'} and count()[2] == 8
    assert invoke(shrink) == {'CANCELLED'} and count()[2] == 8
    with ctx.temp_override(window=win, area=area, region=region):
        bpy.ops.object.mode_set(mode='OBJECT')
    print('LOOP_STEPS_OK', flush=True)
