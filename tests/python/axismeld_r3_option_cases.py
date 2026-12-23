# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 window cases for endpoint, direction and deformation target options."""
from functools import partial
from types import SimpleNamespace

import bpy


def _confirm(api, op, **options):
    yield from api['wait'](6)
    with api['view']():
        result = op('INVOKE_DEFAULT', **options)
        assert result == {'RUNNING_MODAL'}, (options, result)
    yield from api['wait'](6)
    yield from api['tap']('RET', count=6)


def _curve():
    data = bpy.data.curves.new('R3 Path', 'CURVE')
    data.dimensions = '3D'
    data.use_path = True
    row = data.splines.new('POLY')
    row.points.add(4)
    for i, point in enumerate(row.points):
        point.co[:3] = (i, int(i == 1), 0)
        point.weight = 1
    obj = bpy.data.objects.new(data.name, data)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.update()
    return obj


def _points(row):
    return tuple((*p.co[:3], p.weight) for p in row.points)


def _edit(action, options, api):
    ctx = bpy.context
    surface = action == 'SURFACE' or action.startswith('surface.')
    with api['view']():
        if surface:
            assert bpy.ops.surface.primitive_nurbs_surface_surface_add(
                enter_editmode=False, location=(0, 0, 0)) == {'FINISHED'}
            obj = ctx.active_object
            patch, = obj.data.splines
            assert (patch.point_count_u, patch.point_count_v) == (4, 4)
            patch.order_u = patch.order_v = 2
            patch.points[6].weight = 0.625
        else:
            obj = _curve()
            obj.select_set(True)
            ctx.view_layer.objects.active = obj
        obj.scale.x = 2
        ctx.view_layer.update()
        ids = {ob.session_uid for ob in ctx.scene.objects}
        source = obj.data.session_uid, obj.matrix_world.copy()
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        row, = obj.data.splines
        before = _points(row)
        for i, p in enumerate(row.points):
            p.select = {'EXTEND': i == 4, 'CURVE': i < 3, 'SURFACE': i < 8}.get(action, True)
    op = (bpy.ops.curve.axismeld_curve_direction_options if '.' in action else
          bpy.ops.curve.axismeld_curve_endpoint_options)
    yield from _confirm(api, op, action=action, **options)
    with api['view']():
        assert ctx.edit_object == obj, action
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        assert (obj.data.session_uid, obj.matrix_world) == source, action
        new = [ob for ob in ctx.scene.objects if ob.session_uid not in ids]
        assert len(new) == int(action == 'SURFACE'), (action, new)
        rows = obj.data.splines
        api['log'](action, [(r.point_count_u, r.point_count_v) for r in rows], len(new))
        if action == 'EXTEND':
            row, = rows
            points = _points(row)
            assert points[:-1] == before and points[-1][:3] == (5.5, 0, 0), points
        elif action == 'CURVE':
            assert len(rows) == 2 and {_points(r) for r in rows} == {before[:3], before[2:]}, action
        elif action == 'SURFACE':
            copy, = new
            assert copy.type == 'SURFACE' and copy.data != obj.data and copy.matrix_world == source[1]
            retained, = rows
            strip, = copy.data.splines
            assert _points(retained) == before[4:] and _points(strip) == before[:8], action
            assert [(r.point_count_u, r.point_count_v) for r in (retained, strip)] == [(4, 3), (4, 2)]
        else:
            original, result = rows
            assert _points(original) == before and not original.use_cyclic_u and not original.use_cyclic_v
            expected = before
            if action == 'surface.duplicate':
                expected = tuple((x + 1.5, y, z - 1, w) for x, y, z, w in before)
            elif action.endswith('.reverse'):
                width = original.point_count_u
                expected = tuple(p for i in range(0, len(before), width) for p in before[i:i + width][::-1])
            assert _points(result) == expected, (action, _points(result), expected)
            assert (result.use_cyclic_u, result.use_cyclic_v) == (
                action == 'curve.open_close', action == 'surface.choose_open_close'), action


def _targets(remove, api):
    from axismeld import menubar_runtime, target_choice_options as choice

    ctx = bpy.context
    with api['view']():
        assert bpy.ops.mesh.primitive_cube_add(enter_editmode=False) == {'FINISHED'}
        obj = ctx.active_object
        vertices = tuple(tuple(v.co) for v in obj.data.vertices)
        if remove:
            command = choice.REMOVE
            for i, name in enumerate(('Basis', 'Drop', 'Keep', 'Child', 'Other')):
                key = obj.shape_key_add(name=name, from_mix=False)
                key.value = 0
                key.points[0].co.x += i
            blocks = obj.data.shape_keys.key_blocks
            blocks['Child'].relative_key = blocks['Keep']
            blocks['Keep'].select = True
            obj.active_shape_key_index = 2

            def snapshot():
                return [(k.name, k.relative_key.name, tuple(tuple(p.co) for p in k.points)) for k in blocks]

            before = snapshot()
        else:
            command = choice.WIRE
            old, new = _curve(), _curve()
            new.location.y = 3
            new.select_set(True)
            for name in ('Change', 'Unchanged'):
                obj.modifiers.new(name, 'CURVE').object = old
            ctx.view_layer.update()
            before = [(_points(o.data.splines[0]), o.matrix_world.copy()) for o in (old, new)]
    yield from _confirm(api, bpy.ops.object.axismeld_target_choice_options, command=command)
    with api['view']():
        assert ctx.active_object == obj and ctx.mode == 'OBJECT'
        if remove:
            # Return on the default NONE must do nothing. Exercise explicit choice through
            # the actual execute method without relying on popup row pixel coordinates.
            assert snapshot() == before
            plan = choice._plan(ctx, command)
            assert plan and {item[1] for item in plan[-2]} == {'Drop', 'Other'}, plan
            op = SimpleNamespace(command=command, target='1', _plan=plan,
                                 _token=menubar_runtime.source_token(ctx), report=api['log'])
            assert choice.OBJECT_OT_axismeld_target_choice_options.execute(op, ctx) == {'FINISHED'}
            assert snapshot() == before[:1] + before[2:] and obj.active_shape_key.name == 'Keep'
        else:
            assert [(m.name, m.object) for m in obj.modifiers] == [('Change', new), ('Unchanged', old)]
            assert [(_points(o.data.splines[0]), o.matrix_world) for o in (old, new)] == before
        assert tuple(tuple(v.co) for v in obj.data.vertices) == vertices
        api['log'](command, obj.name)


def _isolated(case, api):
    ctx = bpy.context
    with api['view']():
        assert ctx.mode == 'OBJECT'
        previous, active = tuple(ctx.selected_objects), ctx.active_object
        ids = {ob.session_uid for ob in ctx.scene.objects}
        for ob in previous:
            ob.select_set(False)
    try:
        yield from case(api)
    finally:
        with api['view']():
            if ctx.edit_object:
                bpy.ops.object.mode_set(mode='OBJECT')
            for ob in list(ctx.scene.objects):
                if ob.session_uid not in ids:
                    data = ob.data
                    bpy.data.objects.remove(ob, do_unlink=True)
                    if data and not data.users:
                        pool = bpy.data.meshes if isinstance(data, bpy.types.Mesh) else bpy.data.curves
                        pool.remove(data)
            for ob in previous:
                ob.select_set(True)
            ctx.view_layer.objects.active = active


def cases():
    edits = (
        ('extend_end', 'EXTEND', dict(distance=3)),
        ('detach_curve', 'CURVE', dict(output='SPLIT')),
        ('detach_strip', 'SURFACE', dict(output='SEPARATE')),
        ('reverse_curve', 'curve.reverse', dict(keep_original=True)),
        ('close_curve', 'curve.open_close', dict(keep_original=True, close=True)),
        ('reverse_patch', 'surface.reverse', dict(keep_original=True)),
        ('close_patch', 'surface.choose_open_close', dict(keep_original=True, direction='V', close=True)),
        ('copy_patch', 'surface.duplicate', dict(world=True, offset=(3, 0, -1))),
    )
    return [(name, partial(_isolated, partial(_edit, action, options))) for name, action, options in edits] + [
        ('remove_target', partial(_isolated, partial(_targets, True))),
        ('wire_target', partial(_isolated, partial(_targets, False))),
    ]
