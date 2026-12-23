# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 runner. Confirm curve point values separately from rational weights."""

import bpy
from axismeld import maya_options, modeling_adapter


def _values(obj):
    return [(p.radius, p.weight_softbody, p.weight, tuple(p.co[:3]))
            for p in obj.data.splines[0].points]


def _case(api):
    ctx = bpy.context
    cells = maya_options.extension_options(set())
    for key, default in (('radius', 1.25), ('weight', 0.75)):
        assert cells['curve.' + key].id == 'curve.' + key + '.options'
        with api['view']():
            if key == 'radius':
                assert bpy.ops.curve.primitive_nurbs_curve_add(enter_editmode=False) == {'FINISHED'}
                obj = ctx.object
                assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
                for i, p in enumerate(obj.data.splines[0].points):
                    p.select = i == 1
                    p.weight = 0.5
                    p.weight_softbody = 0.25
            assert dict(modeling_adapter.resolve(ctx, 'curve.' + key).kwargs)[key] == default
            option = 'curve.' + key + '.options'
            assert modeling_adapter.run(ctx, option, invoke=False) == {'CANCELLED'}
            before = _values(obj)
            assert modeling_adapter.run(ctx, option) == {'RUNNING_MODAL'}
        yield from api['wait'](5)
        with api['view']():
            assert _values(obj) == before
            if key == 'weight':
                obj.data.splines[0].points[2].select = True
        yield from api['tap']('ESC' if key == 'radius' else 'RET', count=6)
        with api['view']():
            assert _values(obj) == before
            obj.data.splines[0].points[2].select = False
            call = modeling_adapter.resolve(ctx, option)
            value = 2.5 if key == 'radius' else 0.625
            args = dict(call.kwargs)
            args[key] = value
            assert bpy.ops.curve.axismeld_curve_value_options('INVOKE_DEFAULT', **args) == {'RUNNING_MODAL'}
        yield from api['wait'](5)
        yield from api['tap']('RET', count=6)
        with api['view']():
            expected = list(before)
            r, g, w, co = before[1]
            expected[1] = (value, g, w, co) if key == 'radius' else (r, value, w, co)
            assert _values(obj) == expected, (key, _values(obj))
    with api['view']():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        assert _values(obj) == expected


def cases():
    return [('curve_values', _case)]
