# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 window runner. Distinguish rational NURBS weights from soft body goals."""

import bpy
from axismeld import modeling_adapter


def _read(obj):
    return [(tuple(p.co[:3]), p.weight, p.weight_softbody, p.select, p.hide)
            for p in obj.data.splines[0].points]


def _weights(api):
    ctx = bpy.context
    for key, add in (('curve.nurbs_weight', bpy.ops.curve.primitive_nurbs_curve_add),
                     ('surface.nurbs_weight', bpy.ops.surface.primitive_nurbs_surface_surface_add)):
        with api['view']():
            assert ctx.mode == 'OBJECT'
            assert add(enter_editmode=False) == {'FINISHED'}
            obj = ctx.object
            assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
            row = obj.data.splines[0]
            last = len(row.points) - 1
            for i, p in enumerate(row.points):
                p.weight = 0.5
                p.weight_softbody = 0.25
                p.hide = i == 0
                p.select = i in {0, 1, last}
            before = _read(obj)
            assert before[0][-1] and before[last][-2]
            assert modeling_adapter.run(ctx, key, invoke=False) == {'CANCELLED'}
            assert modeling_adapter.run(ctx, key) == {'RUNNING_MODAL'}
        yield from api['wait'](5)
        if key.startswith('surface'):
            with api['view']():
                obj.data.splines[0].points[1].select = False
                changed = _read(obj)
            yield from api['tap']('RET', count=6)
            with api['view']():
                assert _read(obj) == changed
                obj.data.splines[0].points[1].select = True
                assert modeling_adapter.run(ctx, key) == {'RUNNING_MODAL'}
            yield from api['wait'](5)
        yield from api['tap']('RET', count=6)
        with api['view']():
            expected = [(xyz, 1.0 if selected and not hidden else w, goal, selected, hidden)
                        for xyz, w, goal, selected, hidden in before]
            assert _read(obj) == expected, (key, _read(obj))
            if key.startswith('curve'):
                obj.data.splines[0].points[0].select = False
                assert modeling_adapter.run(ctx, 'curve.weight') == {'FINISHED'}
                assert [(p.weight, p.weight_softbody) for p in obj.data.splines[0].points] == [
                    (w, 0.75 if selected and not hidden else goal) for _, w, goal, selected, hidden in expected]
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
            assert [p.weight for p in obj.data.splines[0].points] == [item[1] for item in expected]


def cases():
    return [('nurbs_weights', _weights)]
