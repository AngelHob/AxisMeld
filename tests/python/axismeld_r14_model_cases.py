# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 isolated window. Check settings and restore, without applying sculpt strokes."""

import bpy
from axismeld_native_brush_fixture import activate, check_retirement


def _stroke(b):
    return b.stroke_method, b.use_edge_to_edge, b.spacing, b.jitter_unit, b.jitter


def _strokes(api):
    check_retirement()
    ctx = bpy.context
    with api['view']():
        assert bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2) == {'FINISHED'}
        assert bpy.ops.object.mode_set('EXEC_DEFAULT', True, mode='SCULPT') == {'FINISHED'}
    yield from api['wait'](6)
    with api['view']():
        b = activate(ctx, 'Draw')
        original = _stroke(b)

        def protected():
            return (ctx.tool_settings.sculpt.brush.session_uid, b.strength, b.texture, b.direction,
                    tuple(v.co[:] for v in ctx.sculpt_object.data.vertices),
                    frozenset(item.session_uid for item in bpy.data.brushes))

        baseline = protected()
    try:
        for method, edge, spacing, jitter in (('SPACE', False, 31, 0.625),
                                              ('SPACE', False, 120, 0.0),
                                              ('ANCHORED', True, 120, 0.0)):
            with api['view']():
                b.stroke_method, b.use_edge_to_edge = method, edge
                b.spacing, b.jitter_unit, b.jitter = spacing, 'BRUSH', jitter
            yield from api['wait'](4)
            with api['view']():
                assert _stroke(b) == (method, edge, spacing, 'BRUSH', jitter)
                assert protected() == baseline
    finally:
        with api['view']():
            b.stroke_method, b.use_edge_to_edge, b.spacing, b.jitter_unit, b.jitter = original
            assert _stroke(b) == original
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def cases():
    return [('sculpt_strokes', _strokes)]
