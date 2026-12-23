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
        assert bpy.ops.curve.axismeld_fit_bspline_options('EXEC_DEFAULT') == {'CANCELLED'}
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


def contiguous(win, area, region, invoke, wait):
    ctx = bpy.context

    def select(*pairs):
        data = ctx.edit_object.data
        bm = bmesh.from_edit_mesh(data)
        bpy.ops.mesh.select_all(action='DESELECT')
        for edge in bm.edges:
            ids = tuple(sorted(v.index for v in edge.verts))
            if ids in pairs:
                edge.select_set(True)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(data, loop_triangles=False, destructive=False)

    def selected():
        bm = bmesh.from_edit_mesh(ctx.edit_object.data)
        return {tuple(sorted(v.index for v in e.verts)) for e in bm.edges if e.select}

    def match():
        return ctx.temp_override(window=win, area=area, region=region)

    with match():
        bpy.ops.object.select_all(action='DESELECT')
        data = bpy.data.meshes.new('Strip')
        data.from_pydata([(x, y, 0) for y in (0, 1) for x in range(8)], [],
                         [(x, x+1, x+9, x+8) for x in range(7)])
        obj = bpy.data.objects.new('Strip', data)
        ctx.scene.collection.objects.link(obj)
        ctx.view_layer.objects.active = obj
        obj.select_set(True)
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='EDGE')
        select((3, 4))
        assert selected() == {(3, 4)}
        bpy.ops.ed.undo_push(message='Strip seed')
    assert invoke('selection.contiguous_edges', hot=True) == {'FINISHED'}
    yield from wait(3)
    with match():
        assert selected() == {(i, i+1) for i in range(7)}, selected()
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(3)
    with match():
        assert selected() == {(3, 4)}
        op = bpy.ops.mesh.axismeld_contiguous_edges
        assert op(edge_distance=1) == {'FINISHED'}
        assert selected() == {(2, 3), (3, 4), (4, 5)}
        select((0, 1), (3, 4))
        assert op() == {'CANCELLED'} and selected() == {(0, 1), (3, 4)}
        select((3, 4))
        bm = bmesh.from_edit_mesh(ctx.edit_object.data)
        for v in bm.verts:
            if v.co.x > 4:
                v.co.z = v.co.x-4
                v.co.x = 4
        bm.normal_update()
        bmesh.update_edit_mesh(ctx.edit_object.data, loop_triangles=True, destructive=False)
        assert op(max_3d_angle=0.4) == {'FINISHED'}
        assert selected() == {(i, i+1) for i in range(4)}, selected()
        select((3, 4))
    assert invoke('selection.contiguous_edges') == {'FINISHED'}
    with match():
        assert selected() == {(i, i+1) for i in range(7)}, selected()
        bpy.ops.object.mode_set(mode='OBJECT')
    print('CONTIGUOUS_OK', flush=True)


def gear_adjust(win, area, region, invoke, wait, click):
    ctx = bpy.context
    x, y = region.x + region.width//2, region.y + region.height//2
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=x, y=y)
    yield from wait(3)
    with ctx.temp_override(window=win, area=area, region=region):
        bpy.ops.ed.undo_push(message='Before adjusting a new gear')
    assert invoke('mesh.create_gear') == {'FINISHED'}
    yield from wait(4)
    with ctx.temp_override(window=win, area=area, region=region):
        assert len(ctx.active_object.data.vertices) == 256
        bpy.ops.screen.redo_last('INVOKE_DEFAULT')
    yield from wait(4)
    yield from click(293, -93)
    yield from wait(4)
    # An adjustment popup keeps keyboard focus while open, even beyond its bounds.
    # Confirm it before asking Blender for an undo or the next viewport command.
    yield from click(-100, 30)
    yield from wait(4)
    with ctx.temp_override(window=win, area=area, region=region):
        assert len(ctx.active_object.data.vertices) == 272, len(ctx.active_object.data.vertices)
        assert ctx.active_object.name == 'Gear' and 'Gear.001' not in bpy.data.objects
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(6)
    assert 'Gear' not in bpy.data.objects and 'Gear' not in bpy.data.meshes
    print('GEAR_ADJUST_UNDO_OK', flush=True)


def polygon_extras(win, area, region, invoke, wait, root):
    from math import atan2, hypot, tau
    from axismeld import modeling_adapter

    ctx = bpy.context
    center = region.x + region.width//2, region.y + region.height//2
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=center[0], y=center[1])
    yield from wait(3)

    def scope():
        return ctx.temp_override(window=win, area=area, region=region)

    def state():
        return (sorted(bpy.data.objects.keys()), sorted(bpy.data.meshes.keys()),
                sorted(o.name for o in ctx.selected_objects), ctx.active_object.name,
                tuple(tuple(v.co) for v in bpy.data.objects['Cube'].data.vertices),
                ctx.preferences.edit.use_enter_edit_mode)

    with scope():
        ctx.scene.cursor.location = (2, 1.5, 0)
        before = state()
        bpy.ops.ed.undo_push(message='Before new polygon primitives')
        for kind, args in (('PIPE', dict(wall=2.0)), ('HELIX', dict(wire=0.7)), ('GEAR', dict(bore=1.0))):
            assert bpy.ops.mesh.axismeld_m3_polygon_extra(kind=kind, **args) == {'CANCELLED'}
            assert state() == before
    for kind, counts in (('pipe', (80, 80)), ('helix', (1208, 1202)), ('gear', (256, 256))):
        key = 'mesh.create_' + kind
        with scope():
            assert modeling_adapter.available(ctx, key)[0]
        assert invoke(key, hot=kind == 'helix') == {'FINISHED'}
        yield from wait(5)
        with scope():
            obj = ctx.active_object
            assert obj.name == kind.title() and obj.location == ctx.scene.cursor.location
            assert ctx.selected_objects == [obj] and ctx.mode == 'OBJECT'
            data = obj.data
            assert (len(data.vertices), len(data.polygons)) == counts, (kind, len(data.vertices), len(data.polygons))
            bm = bmesh.new()
            try:
                bm.from_mesh(data)
                assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
                assert all(v.is_manifold for v in bm.verts) and bm.calc_volume(signed=True) > 0
                if kind == 'helix':
                    caps = [f for f in bm.faces if len(f.verts) != 4]
                    assert [len(f.verts) for f in caps] == [8, 8]
                    ends = [f.calc_center_median().z for f in caps]
                    assert abs(abs(ends[1]-ends[0])-1.6) < 1e-4
                else:
                    radii = [hypot(v.co.x, v.co.y) for v in bm.verts]
                    assert abs(min(radii) - (.5 if kind == 'pipe' else .3)) < 1e-4
                    if kind == 'gear':
                        assert sum(r > 1.1 for r in radii) == 64
                        raised = {round(atan2(v.co.y, v.co.x)*64/tau) % 64 for v in bm.verts
                                  if v.co.xy.length > 1.1}
                        assert len(raised) == 32 and sum((i-1) % 64 not in raised for i in raised) == 16
            finally:
                bm.free()
            assert state()[-2:] == before[-2:]
            print('POLY_EXTRA_OK', kind, counts, flush=True)
            if kind == 'gear':
                assert bpy.ops.screen.redo_last.poll()
                bpy.ops.screen.redo_last('INVOKE_DEFAULT')
        if kind == 'gear':
            yield from wait(5)
            bpy.ops.screen.screenshot(filepath=str(root/'gear-parameters.png'))
            for value in ('PRESS', 'RELEASE'):
                win.event_simulate(type='ESC', value=value, x=center[0], y=center[1])
            yield from wait(4)
        with scope():
            assert bpy.ops.ed.undo() == {'FINISHED'}
        yield from wait(5)
        with scope():
            assert state() == before, state()
    print('POLY_UNDO_OK', flush=True)


def snap_pairs(win, area, region, invoke, wait, click, root, count):
    from axismeld import point_to_point as snap
    ctx = bpy.context
    center = region.x + region.width//2, region.y + region.height//2
    win.event_simulate(type='MOUSEMOVE', value='NOTHING', x=center[0], y=center[1])
    yield from wait(3)
    source, target = f'Moving_{count}', f'Reference_{count}'
    key = 'snap.two_points' if count == 2 else 'snap.three_points'

    def scope():
        return ctx.temp_override(window=win, area=area, region=region)

    def select(name, order):
        obj = win.scene.objects[name]
        bm = bmesh.from_edit_mesh(obj.data)
        bm.verts.ensure_lookup_table()
        bm.select_history.clear()
        for i in order:
            v = bm.verts[i]
            v.select_set(True)
            bm.select_history.add(v)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)

    def state():
        def mesh(obj):
            bm = bmesh.from_edit_mesh(obj.data)
            return (tuple(tuple(v.co) for v in bm.verts), tuple(obj.scale),
                    tuple(tuple(obj.matrix_world @ v.co) for v in bm.verts))
        return mesh(win.scene.objects[source]), mesh(win.scene.objects[target])

    with scope():
        bpy.ops.object.select_all(action='DESELECT')
        for name, points in ((source, [(0,0,0), (1,0,0), (0,1,0)]),
                             (target, [(4,0,0), (4,4,0), (4,0,3)])):
            data = bpy.data.meshes.new(name)
            data.from_pydata(points, [], [(0,1,2)])
            obj = bpy.data.objects.new(name, data)
            ctx.scene.collection.objects.link(obj)
            if name == source:
                obj.scale.x = 2
                if count == 2:
                    obj.rotation_mode = 'QUATERNION'
            obj.select_set(True)
            ctx.view_layer.objects.active = obj
        ctx.view_layer.update()
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='VERT')
        bpy.ops.mesh.select_all(action='DESELECT')
        for name in (source, target):
            select(name, range(count))
        before = state()
        ordered = snap._ordered_snapshot(ctx, count)
        assert ordered, (count, ctx.active_object.name, snap._pair(ctx, count))
        pair, (a, b) = ordered[1:]
        ambiguous = [a[0], a[0]*2 - a[1]] if count == 2 else [a[0], a[1], (a[0]+a[1])/2]
        try:
            snap._placement(pair[0], a, ambiguous, 'START')
        except ValueError:
            pass
        else:
            raise AssertionError('Undefined rotation accepted')
        select(target, ())
        assert snap._ordered_snapshot(ctx, count) is None
        select(target, range(count))
        bpy.ops.ed.undo_push(message='Before whole-mesh point alignment')
    if count == 2:
        assert 'RUNNING_MODAL' in invoke(key)
        yield from wait(4)
        with scope():
            select(target, reversed(range(count)))
        yield from click(-72)
        yield from wait(4)
        with scope():
            assert state() == before
            select(target, range(count))
        print('PAIR_STALE_ORDER_OK', flush=True)
    assert 'RUNNING_MODAL' in invoke(key, hot=count == 3)
    yield from wait(6)
    if count == 2:
        yield from click(0, 53)
    bpy.ops.screen.screenshot(filepath=str(root/('align-%d.png' % count)))
    yield from click(-72)
    yield from wait(5)
    with scope():
        after = state()
        assert after[1] == before[1] and after[0][:2] == before[0][:2]
        expected = [(4,1,0), (4,3,0)] if count == 2 else [(4,0,0), (4,2,0), (4,0,1)]
        assert all((Vector(v)-Vector(w)).length < 1e-5 for v, w in zip(after[0][2], expected)), after[0]
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(5)
    with scope():
        assert state() == before
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from wait(5)
    with scope():
        assert state() == after
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        print('PAIRS_MOVE_UNDO_OK', count, after[0][2], flush=True)


def snap_points(win, area, region, invoke, wait, click):
    ctx = bpy.context
    names = ('Snap source', 'Snap target')

    def match():
        return ctx.temp_override(window=win, area=area, region=region)

    def state():
        assert ctx.mode == 'EDIT_MESH' and ctx.active_object.name == names[1]
        result = []
        for name in names:
            obj = win.scene.objects[name]
            bm = bmesh.from_edit_mesh(obj.data)
            vert, = [v for v in bm.verts if v.select]
            result.append((obj.location.copy(), obj.matrix_world @ vert.co, tuple(tuple(v.co) for v in bm.verts)))
        return result

    win.event_simulate(type='MOUSEMOVE', value='NOTHING',
                       x=region.x+region.width//2, y=region.y+region.height//2)
    yield from wait(4)
    with match():
        bpy.ops.object.select_all(action='DESELECT')
        for i, name in enumerate(names):
            data = bpy.data.meshes.new(name)
            data.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
            obj = bpy.data.objects.new(name, data)
            ctx.scene.collection.objects.link(obj)
            obj.location = (i*4-2, i, 3-i)
            obj.rotation_euler.z = i+0.25
            obj.scale = (1+i, 2-i, 1)
            obj.select_set(True)
            ctx.view_layer.objects.active = obj
        ctx.view_layer.update()
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='VERT')
        bpy.ops.mesh.select_all(action='DESELECT')
        for i, name in enumerate(names):
            obj = win.scene.objects[name]
            bm = bmesh.from_edit_mesh(obj.data)
            bm.verts.ensure_lookup_table()
            bm.verts[1+i].select_set(True)
            bm.select_flush_mode()
            bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
        before = state()
        assert before[0][1] != before[1][1]
        assert bpy.ops.transform.axismeld_m3_point_to_point.poll()
        bpy.ops.ed.undo_push(message='Snap pair')
    assert 'RUNNING_MODAL' in invoke('snap.point_to_point')
    yield from wait(4)
    yield from click(-52)
    yield from wait(4)
    with match():
        after = state()
        assert after[1] == before[1] and after[0][2] == before[0][2]
        assert (after[0][1]-before[1][1]).length < 1e-5, (after[0][1], before[1][1])
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(4)
    with match():
        assert state() == before, (state(), before)
        assert bpy.ops.ed.redo() == {'FINISHED'}
    yield from wait(4)
    with match():
        assert state() == after
        ctx.active_object.lock_location[0] = True
        assert not bpy.ops.transform.axismeld_m3_point_to_point.poll()
        ctx.active_object.lock_location[0] = False
        bpy.ops.object.mode_set(mode='OBJECT')
    print('SNAP_POINTS_OK', flush=True)


def boolean_split(win, area, region, invoke, wait):
    ctx = bpy.context

    def scope():
        return ctx.temp_override(window=win, area=area, region=region)

    def original():
        return tuple((o.name, o.data.name, tuple(o.location), tuple(tuple(v.co) for v in o.data.vertices),
                      tuple(tuple(p.vertices) for p in o.data.polygons), o.select_get()) for o in
                     (win.scene.objects['Cross A'], win.scene.objects['Cross B']))

    with scope():
        bpy.ops.object.select_all(action='DESELECT')
        for name, position in (('Cross A', (0, 0, 0)), ('Cross B', (0.7, 0.8, 0.9))):
            bpy.ops.mesh.primitive_cube_add(size=2, location=position)
            ctx.active_object.name = name
        a, b = (win.scene.objects[n] for n in ('Cross A', 'Cross B'))
        a.select_set(True)
        ctx.view_layer.objects.active = a
        ctx.view_layer.update()
        op = bpy.ops.mesh.axismeld_split_edges_copy
        assert op.poll()
        before = set(win.scene.objects.keys()), len(bpy.data.meshes)
        overlap = b.location.copy()
        for pos in ((4, 0, 0), (2, 0, 0), (0, 0, 0)):
            b.location = pos
            ctx.view_layer.update()
            assert op() == {'CANCELLED'}, pos
            assert (set(win.scene.objects.keys()), len(bpy.data.meshes)) == before
        b.location = overlap
        ctx.view_layer.update()
        start = original()
        bpy.ops.ed.undo_push(message='Intersection pair')
    assert invoke('mesh.boolean_split_edges', hot=True) == {'FINISHED'}
    yield from wait(4)
    with scope():
        fresh, = set(win.scene.objects.keys()) - before[0]
        result = win.scene.objects[fresh]
        assert result.hide_render and result.display_type == 'WIRE' and not result.select_get()
        assert original() == start and ctx.active_object.name == 'Cross A'
        bm = bmesh.new()
        try:
            bm.from_mesh(result.data)
            assert all(e.is_contiguous and e.is_manifold for e in bm.edges)
            assert abs(bm.calc_volume(signed=True) - 8) < 1e-4
            assert abs(sum(f.calc_area() for f in bm.faces) - 24) < 1e-4
            assert all(abs(max(map(abs, v.co))-1) < 1e-5 for v in bm.verts)
            # Every end of the six intersection segments must be on both boxes.
            for i in range(3):
                for j in range(3):
                    if j == i:
                        continue
                    hit = Vector((1, 1, 1))
                    hit[i] = overlap[i]-1
                    assert any((v.co-hit).length < 1e-5 for v in bm.verts)
                    hit[j] = overlap[j]-1
                    assert any((v.co-hit).length < 1e-5 for v in bm.verts)
            print('SPLIT_COPY', len(bm.verts), len(bm.edges), len(bm.faces), flush=True)
        finally:
            bm.free()
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from wait(4)
    with scope():
        assert (set(win.scene.objects.keys()), len(bpy.data.meshes)) == before
        assert original() == start and ctx.active_object.name == 'Cross A'
        win.scene.objects['Cross B'].select_set(False)
        assert not bpy.ops.mesh.axismeld_split_edges_copy.poll() and bpy.ops.mesh.axismeld_uniform_copy.poll()
    print('BOOLEAN_SPLIT_OK', flush=True)


def surface_cut(win, area, region, invoke, wait):
    ctx = bpy.context

    def scope():
        return ctx.temp_override(window=win, area=area, region=region)

    def state():
        return tuple((o.name, o.data.name, tuple(o.location), o.select_get(),
                      tuple(tuple(v.co) for v in o.data.vertices), tuple(tuple(p.vertices) for p in o.data.polygons))
                     for o in (win.scene.objects['Active surface'], win.scene.objects['Operand']))

    def audit(obj, expected_area, expected_groups, borders):
        assert obj.display_type == 'WIRE' and obj.hide_render and not obj.select_get()
        bm = bmesh.new()
        try:
            bm.from_mesh(obj.data)
            area_sum = sum(f.calc_area() for f in bm.faces)
            assert abs(area_sum-expected_area) < 1e-4, area_sum
            assert all(any(all(abs(v.co[i]-c) < 1e-5 for v in f.verts)
                           for i in range(3) for c in (-1, 1)) for f in bm.faces)
            assert all(e.is_contiguous or e.is_boundary for e in bm.edges)
            boundary = [tuple(sorted(tuple(v.co) for v in e.verts)) for e in bm.edges if e.is_boundary]
            assert len(boundary) == borders, (len(boundary), borders)
            if expected_groups > 1 and expected_area == 24:
                assert len(set(boundary))*2 == len(boundary)
            unvisited = set(bm.verts)
            groups = 0
            while unvisited:
                groups += 1
                todo = [unvisited.pop()]
                while todo:
                    v = todo.pop()
                    for edge in v.link_edges:
                        other = edge.other_vert(v)
                        if other in unvisited:
                            unvisited.remove(other)
                            todo.append(other)
            assert groups == expected_groups, (groups, expected_groups)
            print('SURFACE_CUT', obj.name, round(area_sum, 4), groups, len(boundary), flush=True)
        finally:
            bm.free()

    for slab in (False, True):
        with scope():
            if not slab:
                bpy.ops.object.select_all(action='DESELECT')
                for name, position in (('Active surface', (0, 0, 0)), ('Operand', (0.7, 0.8, 0.9))):
                    bpy.ops.mesh.primitive_cube_add(size=2, location=position)
                    ctx.active_object.name = name
                a = win.scene.objects['Active surface']
                a.select_set(True)
                ctx.view_layer.objects.active = a
            else:
                cutter = win.scene.objects['Operand']
                cutter.location = (0, 0, 0)
                for v in cutter.data.vertices:
                    v.co = (2*v.co.x, 2*v.co.y, 0.5*v.co.z)
                cutter.data.update()
            ctx.view_layer.update()
            before = set(win.scene.objects.keys()), len(bpy.data.meshes)
            original = state()
            bpy.ops.ed.undo_push(message='Cutter')
        for action, geometry in (('slice', (24, 3, 16) if slab else (24, 2, 12)),
                                 ('hole_punch', (16, 2, 8) if slab else (19.69, 1, 6)),
                                 ('cut_out', (8, 1, 8) if slab else (4.31, 1, 6))):
            assert invoke('mesh.boolean_' + action, hot=action == 'slice') == {'FINISHED'}, action
            yield from wait(3)
            with scope():
                name, = set(win.scene.objects.keys())-before[0]
                assert original == state() and ctx.active_object.name == 'Active surface'
                audit(win.scene.objects[name], *geometry)
                assert bpy.ops.ed.undo() == {'FINISHED'}
            yield from wait(3)
            with scope():
                assert (set(win.scene.objects.keys()), len(bpy.data.meshes)) == before
                assert original == state() and ctx.active_object.name == 'Active surface'
    with scope():
        # A previous trim must not leak into a later direct Split Edges call.
        assert bpy.ops.mesh.axismeld_split_edges_copy() == {'FINISHED'}
        name, = set(win.scene.objects.keys()) - before[0]
        audit(win.scene.objects[name], 24, 1, 0)
    print('SURFACE_CUT_OK', flush=True)
