# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R4 shape and Grease Pencil cases for the private R3 window driver."""
from functools import partial
from math import isclose, isfinite

import bpy

from axismeld import maya_options, modeling_adapter
from axismeld.maya_menu_reference import REFERENCE_MENUS


def _option(root, leaf, command):
    rows = next(m['children'] for m in REFERENCE_MENUS if m['id'] == root)
    path = 'maya.' + root
    for part in leaf.split('.'):
        path += '.' + part
        row = next(r for r in rows if r['id'] == path)
        rows = row['children']
    resolved = maya_options.resolve(root, row, command)
    assert resolved and resolved[0] == command + '.options', (path, resolved)
    return resolved[0]


def _dialog(api, key, *, cancel=False, **values):
    yield from api['wait'](5)
    with api['view']():
        ctx = bpy.context
        ok, why = modeling_adapter.available(ctx, key)
        assert ok, (key, why)
        if values:
            call = modeling_adapter.resolve(ctx, key)
            assert call.invoke and call.undo, call
            status = modeling_adapter.operation(call)('INVOKE_DEFAULT', True, **dict(call.kwargs), **values)
        else:
            status = modeling_adapter.run(ctx, key)
        assert status == {'RUNNING_MODAL'}, (key, status)
    yield from api['wait'](5)
    yield from api['tap']('ESC' if cancel else 'RET', count=6)


def _link(data):
    ctx = bpy.context
    obj = bpy.data.objects.new(data.name, data)
    ctx.collection.objects.link(obj)
    ctx.view_layer.update()
    obj.select_set(True)
    ctx.view_layer.objects.active = obj
    return obj


def _poly(*paths):
    data = bpy.data.curves.new('R4 Path', 'CURVE')
    data.dimensions = '3D'
    data.use_path = False
    for path in paths:
        row = data.splines.new('POLY')
        row.points.add(len(path) - 1)
        for point, xy in zip(row.points, path):
            point.co[:3] = (*xy, 0)
            point.radius = point.weight = 1
    return _link(data)


def _points(row):
    return tuple((*p.co[:3], p.weight) for p in row.points)


def _join(patch, api):
    ctx = bpy.context
    kind = 'surface' if patch else 'curve'
    key = _option('modeling.' + kind + 's', 'attach', kind + '.attach_segments')
    with api['view']():
        if patch:
            assert bpy.ops.surface.primitive_nurbs_surface_surface_add(
                enter_editmode=True, location=(0, 0, 0)) == {'FINISHED'}
            obj = ctx.edit_object
            assert bpy.ops.curve.select_all(action='SELECT') == {'FINISHED'}
            assert bpy.ops.curve.duplicate() == {'FINISHED'}
            for i, row in enumerate(obj.data.splines):
                assert (row.point_count_u, row.point_count_v) == (4, 4)
                for j, point in enumerate(row.points):
                    point.co[:3] = (i * 5 + j % 4, j // 4, 0)
                    point.weight = 0.75 if j == 5 else 1.0
                    point.select = j % 4 == (0 if i else 3)
        else:
            obj = _poly(((0, 0), (1, 1), (2, 0)), ((4, 0), (5, 2)))
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            for i, row in enumerate(obj.data.splines):
                for j, point in enumerate(row.points):
                    point.select = j == (0 if i else 2)
        rows = obj.data.splines
        before = tuple(_points(r) for r in rows)
        assert len(before) == 2
        rows[0].points[1].select = True
        assert not modeling_adapter.available(ctx, key)[0], key
        rows[0].points[1].select = False
        selection = tuple(tuple(p.select for p in r.points) for r in rows)
    if not patch:
        yield from _dialog(api, key, cancel=True)
        with api['view']():
            assert tuple(_points(r) for r in rows) == before
            assert tuple(tuple(p.select for p in r.points) for r in rows) == selection
    yield from _dialog(api, key, offset=(0, 0, 2))
    with api['view']():
        assert ctx.edit_object == obj and len(rows) == 3, key
        assert all(not p.select for r in rows[:2] for p in r.points)
        assert all(p.select for p in rows[2].points)
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        first, second, result = obj.data.splines
        assert (_points(first), _points(second)) == before
        assert (result.point_count_u, result.point_count_v) == ((8, 4) if patch else (5, 1))
        expected = [(x, y, z + 2, w) for r in before for x, y, z, w in r]
        assert sorted(_points(result)) == sorted(expected)
        for i in range(result.point_count_v):
            band = _points(result)[i * result.point_count_u:(i + 1) * result.point_count_u]
            if patch:
                assert len({p[1] for p in band}) == 1
            xs = [p[0] for p in band]
            assert xs in (sorted(xs), sorted(xs, reverse=True)), xs


def _generate(fit, api):
    key = _option('modeling.curves', 'fit_b_spline' if fit else 'fillet',
                  'curve.fit_bspline' if fit else 'curve.fillet_segments')
    ctx = bpy.context
    with api['view']():
        if fit:
            sources = [_poly(((0, 0), (1, 1), (2, 1), (3, 0), (4, -1)))]
        else:
            sources = [_poly(((0, 0), (2, 0))), _poly(((0, 0), (0, 2)))]
        before = [_points(o.data.splines[0]) for o in sources]
        ids = {o.session_uid for o in ctx.scene.objects}
    yield from _dialog(api, key, resolution=17, **({'tolerance': .05} if fit else {'radius': .5}))
    with api['view']():
        result = ctx.active_object
        assert result.session_uid not in ids and len(ctx.scene.objects) == len(ids) + 1
        assert [_points(o.data.splines[0]) for o in sources] == before
        row, = result.data.splines
        assert result.data.resolution_u == row.resolution_u == 17
        if fit:
            points = _points(row)
            assert row.type == 'NURBS' and row.order_u == 4 and len(points) >= 4
            assert all(isfinite(x) for point in points for x in point)
            assert (points[0], points[-1]) == (before[0][0], before[0][-1])
        else:
            assert row.type == 'BEZIER' and len(row.bezier_points) == 2
            ends = {tuple(round(x, 5) for x in result.matrix_world @ p.co) for p in row.bezier_points}
            assert ends == {(.5, 0, 0), (0, .5, 0)}, ends


def _drawing(layer, number, points, closed=False):
    drawing = layer.frames.new(number).drawing
    drawing.add_strokes([len(points)])
    stroke = drawing.strokes[0]
    stroke.cyclic = closed
    for point, co in zip(stroke.points, points):
        point.position = co


def _source(obj):
    return (obj.data.session_uid, obj.matrix_world.copy(), obj.data.layers.active.name,
            tuple((layer.name, layer.hide, tuple(layer.translation), frame.frame_number, s.cyclic,
                   tuple(tuple(p.position) for p in s.points))
                  for layer in obj.data.layers for frame in layer.frames for s in frame.drawing.strokes))


def _strokes(mesh, api):
    ctx = bpy.context
    command = 'object.strokes_to_mesh' if mesh else 'object.strokes_to_curves'
    key = _option('common.modify', 'convert.paint_effects_to_' + ('polygons' if mesh else 'curves'), command)
    with api['view']():
        gp = bpy.data.grease_pencils.new('R4 Strokes')
        frame = ctx.scene.frame_current
        ring = gp.layers.new('Ring')
        _drawing(ring, frame, [(0, 0, 0), (1, 0, 0), (0, 1, 0)], True)
        hidden = gp.layers.new('Hidden')
        _drawing(hidden, frame, [(0, 0, 5), (1, 0, 5)])
        hidden.hide = True
        line = gp.layers.new('Line')
        line.translation = (0, 2, 0)
        _drawing(line, frame - 1, [(0, 0, 0), (2, 0, 0)])
        _drawing(line, frame + 1, [(0, 0, 0), (0, 0, 10)])
        gp.layers.active = line
        obj = _link(gp)
        obj.scale = (2, 1, 1)
        ctx.view_layer.update()
        before = _source(obj)
        curves = {c.session_uid for c in bpy.data.curves}
        ids = {o.session_uid for o in ctx.scene.objects}
        if not mesh:
            assert modeling_adapter.run(ctx, command) == {'FINISHED'}
            result = ctx.active_object
            assert result.type == 'CURVE' and result.hide_render
            assert sorted((s.use_cyclic_u, len(s.points)) for s in result.data.splines) == [(False, 2), (True, 3)]
            assert _source(obj) == before
            result.select_set(False)
            obj.select_set(True)
            ctx.view_layer.objects.active = obj
            ids.add(result.session_uid)
    options = dict(radius=.125, resolution=3, caps=True) if mesh else {}
    yield from _dialog(api, key, active_only=True, offset_x=7, **options)
    with api['view']():
        copy, = [o for o in ctx.scene.objects if o.session_uid not in ids]
        assert ctx.active_object == copy and copy.hide_render and not copy.material_slots
        assert not copy.animation_data and not copy.modifiers and _source(obj) == before
        if mesh:
            assert copy.type == 'MESH' and copy.data.polygons
            assert {c.session_uid for c in bpy.data.curves} == curves
            verts = [copy.matrix_world @ v.co for v in copy.data.vertices]
            assert {round(p.x, 4) for p in verts} == {7, 11}
            assert all(isclose((p.y - 2)**2 + p.z**2, .125**2, abs_tol=1e-6) for p in verts)
            assert len([p for p in copy.data.polygons if abs(p.normal.x) > .99]) >= 2
        else:
            assert copy.type == 'CURVE'
            row, = copy.data.splines
            assert row.type == 'POLY' and not row.use_cyclic_u
            assert [tuple(copy.matrix_world @ p.co.to_3d()) for p in row.points] == [(7, 2, 0), (11, 2, 0)]


def _isolated(case, api):
    ctx = bpy.context
    pools = (bpy.data.objects, bpy.data.curves, bpy.data.meshes, bpy.data.grease_pencils)
    with api['view']():
        assert ctx.mode == 'OBJECT'
        selected, active = tuple(ctx.selected_objects), ctx.active_object
        existing = [{item.session_uid for item in pool} for pool in pools]
        for obj in selected:
            obj.select_set(False)
    try:
        yield from case(api)
    finally:
        with api['view']():
            if ctx.edit_object:
                bpy.ops.object.mode_set(mode='OBJECT')
            for pool, ids in zip(pools, existing):
                for item in list(pool):
                    if item.session_uid not in ids:
                        if isinstance(item, bpy.types.Object):
                            pool.remove(item, do_unlink=True)
                        elif not item.users:
                            pool.remove(item)
            for obj in selected:
                obj.select_set(True)
            ctx.view_layer.objects.active = active


def cases():
    return [(name, partial(_isolated, partial(case, flag))) for name, case, flag in (
        ('join_curve', _join, False), ('join_surface', _join, True),
        ('fit_sampling', _generate, True), ('fillet_sampling', _generate, False),
        ('stroke_curve', _strokes, False), ('stroke_tube', _strokes, True),
    )]
