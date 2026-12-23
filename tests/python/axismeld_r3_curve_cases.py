# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Window-runner cases for the two R3 curve option dialogs."""
from functools import partial
from math import isclose

import bpy


def _profile(action, z):
    ctx = bpy.context
    data = bpy.data.curves.new('R3 ' + action, 'CURVE')
    data.dimensions = '2D' if action == 'OFFSET' else '3D'
    row = data.splines.new('NURBS' if action == 'LOFT' else 'POLY')
    row.points.add(2)
    if action == 'LOFT':
        row.order_u = 3
        row.use_endpoint_u = True
    for i, point in enumerate(row.points):
        point.co[:3] = (3 * i, 6 if i == 1 else 0, 0)
        point.weight = 0.5 if action == 'LOFT' and i == 1 else 1.0
    obj = bpy.data.objects.new(data.name, data)
    obj.location.z = z
    ctx.collection.objects.link(obj)
    ctx.view_layer.update()
    obj.select_set(True)
    return obj


def _points(obj):
    row, = obj.data.splines
    return tuple((*p.co[:3], p.weight) for p in row.points)


def _run(action, options, api):
    ctx = bpy.context
    edit = action in {'CURVE', 'SMOOTH'}
    with api['view']():
        assert ctx.mode == 'OBJECT', (action, ctx.mode)
        for old in ctx.selected_objects:
            old.select_set(False)
        a = _profile(action, 0)
        inputs = (a, _profile(action, 4)) if action == 'LOFT' else (a,)
        ctx.view_layer.objects.active = a
        ids = {ob.session_uid for ob in ctx.scene.objects}
        before = [(o.data.session_uid, o.matrix_world.copy(), _points(o)) for o in inputs]
        if edit:
            status = bpy.ops.object.mode_set(mode='EDIT')
            assert status == {'FINISHED'}, (action, status)
            for i, point in enumerate(a.data.splines[0].points):
                point.select = i < 2 if action == 'CURVE' else i == 1
    yield from api['wait'](6)
    with api['view']():
        ops = bpy.ops.curve
        op = ops.axismeld_curve_edit_options if edit else ops.axismeld_curve_shape_options
        status = op('INVOKE_DEFAULT', action=action, **options)
        assert status == {'RUNNING_MODAL'}, (action, status)
    yield from api['wait'](6)
    yield from api['tap']('RET', count=6)
    with api['view']():
        if edit:
            assert ctx.edit_object == a, action
            status = bpy.ops.object.mode_set(mode='OBJECT')
            assert status == {'FINISHED'}, (action, status)
        assert ctx.mode == 'OBJECT' and ctx.active_object, action
        result = ctx.active_object
        points = _points(result)
        api['log'](action, result.name, points, result.data.offset)
        assert a.data.session_uid == before[0][0] and a.matrix_world == before[0][1], action
        if action != 'LOFT':
            assert result == a and {ob.session_uid for ob in ctx.scene.objects} == ids, action
        if action == 'CURVE':
            expected = ((0, 0), (1, 2), (2, 4), (3, 6), (6, 0))
            assert len(points) == 5 and all(isclose(x, i, abs_tol=1e-5) and isclose(y, j, abs_tol=1e-5)
                                            and z == 0 and w == 1
                                            for (x, y, z, w), (i, j) in zip(points, expected)), points
        elif action == 'SMOOTH':
            # Each pass moves the middle point 1/6 toward the unchanged endpoints' midpoint.
            assert len(points) == 3 and points[::2] == before[0][2][::2], points
            x, y, z, w = points[1]
            assert (x, z, w) == (3, 0, 1) and isclose(y, 25 / 6, abs_tol=1e-5), points
        elif action == 'OFFSET':
            assert points == before[0][2] and a.data.offset == -0.375, action
        else:
            assert result.type == 'SURFACE' and result.session_uid not in ids, action
            assert {ob.session_uid for ob in ctx.scene.objects} == ids | {result.session_uid}, action
            assert [(o.data.session_uid, o.matrix_world, _points(o)) for o in inputs] == before, action
            row, = result.data.splines
            assert (row.type, row.order_u, row.order_v, row.point_count_u, row.point_count_v) == (
                'NURBS', 3, 2, 3, 2), action
            assert (row.resolution_u, row.resolution_v) == (7, 5), action
            assert (result.data.resolution_u, result.data.resolution_v) == (7, 5), action
            assert points == tuple((x, y, h, w) for h in (4, 0) for x, y, _, w in before[0][2]), points


def _stroke(command, count, handoff, api):
    ctx = bpy.context
    x, y = api['mid']()
    pts = [(x - 90, y - 70), (x, y + 50), (x + 90, y - 70)]
    ep = command == 'curve.ep_curve.options'
    arc = 'CURVE_OT_axismeld_create_ep' if ep else 'CURVE_OT_axismeld_create_arc'
    before = {ob.session_uid for ob in ctx.scene.objects}
    with api['view']():
        settings = {} if ep else dict(resolution_u=23, minimum_spans=6)
        result = bpy.ops.curve.axismeld_curve_create_options('INVOKE_DEFAULT', command=command, **settings)
        assert 'RUNNING_MODAL' in result, result
    yield from api['wait'](6)
    yield from api['tap']('RET', count=10)
    assert arc in {op.bl_idname for op in api['win'].modal_operators}, command
    for pt in pts[:count]:
        yield from api['tap']('LEFTMOUSE', pt=pt, count=3)
    assert before == {ob.session_uid for ob in ctx.scene.objects}
    yield from api['tap'](handoff, pt=pts[count - 1], count=9)
    with api['view']():
        assert not api['win'].modal_operators, (command, handoff, list(api['win'].modal_operators))
        created = [ob for ob in ctx.scene.objects if ob.session_uid not in before]
        assert len(created) == 1 and created[0].type == 'CURVE', (command, handoff, created)
        curve = created[0].data
        spline, = curve.splines
        resolution = 12 if ep else 23
        api['log'](command, handoff, spline.type, len(spline.points), spline.resolution_u)
        assert curve.resolution_u == spline.resolution_u == resolution
        assert spline.type == 'NURBS'
        if not ep:
            assert len(spline.points) == 13 and spline.order_u == 3
        if handoff != 'RET':
            tool = ctx.workspace.tools.from_space_view3d_mode(ctx.mode)
            assert tool.idname == {'W': 'builtin.move', 'Q': 'builtin.select_box'}[handoff], tool.idname


def _prefix(api):
    from axismeld import modeling_adapter
    ctx = bpy.context
    with api['view']():
        assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
        obj = ctx.active_object
        obj.modifiers.new('First', 'TRIANGULATE')
        obj.modifiers.new('Twist', 'SIMPLE_DEFORM')
        obj.modifiers.new('Later', 'BEVEL')
        ctx.view_layer.update()
        key = 'edit.bake_selected_non_deform'
        assert not modeling_adapter.available(ctx, key)[0]
        assert modeling_adapter.available(ctx, key + '.options')[0]
        name = obj.name
        bpy.ops.ed.undo_push(message='Before prefix')
        assert 'RUNNING_MODAL' in modeling_adapter.run(ctx, key + '.options')
    yield from api['wait'](7)
    assert len(obj.modifiers) == 3 and len(obj.data.polygons) == 6
    yield from api['tap']('RET', count=9)
    assert list(obj.modifiers.keys()) == ['Twist', 'Later'] and len(obj.data.polygons) == 12
    with api['view']():
        assert bpy.ops.ed.undo() == {'FINISHED'}
    yield from api['wait'](5)
    obj = bpy.data.objects[name]
    assert list(obj.modifiers.keys()) == ['First', 'Twist', 'Later'] and len(obj.data.polygons) == 6


def cases():
    return [
        ('ep', partial(_stroke, 'curve.ep_curve.options', 3, 'Q')),
        ('arc-two', partial(_stroke, 'curve.two_point_arc.options', 2, 'W')),
        ('arc-three', partial(_stroke, 'curve.three_point_arc.options', 3, 'RET')),
        ('prefix', _prefix),
        ('subdivide', partial(_run, 'CURVE', dict(number_cuts=2))),
        ('smooth', partial(_run, 'SMOOTH', dict(passes=2))),
        ('offset', partial(_run, 'OFFSET', dict(distance=-0.375))),
        ('loft', partial(_run, 'LOFT', dict(resolution_u=7, resolution_v=5, reverse=True))),
    ]
