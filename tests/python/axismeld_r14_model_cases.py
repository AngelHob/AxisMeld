# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 isolated window. Check settings and restore, without applying sculpt strokes."""

import bpy
from axismeld import maya_options, modeling_adapter, sculpt_brushes
from axismeld.maya_menu_reference import REFERENCE_MENUS as SPACE
from axismeld.menubar_reference import REFERENCE_MENUS as TOP


def _stroke(b):
    return b.stroke_method, b.use_edge_to_edge, b.spacing, b.jitter_unit, b.jitter


def _strokes(api):
    for source in (TOP, SPACE):
        root = next(r for r in source if r['id'] == 'modeling.mesh_tools')
        group = next(r for r in root['children'] if r['id'].endswith('.sculpting_tools'))
        for name in ('spray', 'repeat', 'imprint'):
            row = next(r for r in group['children'] if r['id'].endswith('.' + name + '_tool'))
            key = 'sculpt.' + name
            assert maya_options.resolve(root['id'], row, key)[0] == key + '.options'

    with api['view']():
        ctx = bpy.context
        assert bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2) == {'FINISHED'}
        assert not modeling_adapter.available(ctx, 'sculpt.spray')[0] and ctx.mode == 'OBJECT'
        assert bpy.ops.object.mode_set('EXEC_DEFAULT', True, mode='SCULPT') == {'FINISHED'}
    yield from api['wait'](6)
    with api['view']():
        assert modeling_adapter.run(ctx, 'sculpt.smooth') == {'FINISHED'}
        assert not modeling_adapter.available(ctx, 'sculpt.imprint')[0]
        assert modeling_adapter.run(ctx, 'sculpt.sculpt') == {'FINISHED'}
    yield from api['wait'](6)
    with api['view']():
        assert sculpt_brushes.active(ctx, 'sculpt.sculpt')
        b = ctx.tool_settings.sculpt.brush
        original = _stroke(b)

        def protected():
            return (ctx.tool_settings.sculpt.brush.session_uid, b.strength, b.texture, b.direction,
                    tuple(v.co[:] for v in ctx.sculpt_object.data.vertices),
                    frozenset(item.session_uid for item in bpy.data.brushes))

        baseline = protected()
        assert modeling_adapter.run(ctx, 'sculpt.spray', invoke=False) == {'CANCELLED'}
        assert modeling_adapter.run(ctx, 'sculpt.spray') == {'RUNNING_MODAL'}
    yield from api['wait'](4)
    yield from api['tap']('ESC', count=5)
    with api['view']():
        assert _stroke(b) == original
        assert modeling_adapter.run(ctx, 'sculpt.repeat') == {'RUNNING_MODAL'}
    yield from api['wait'](4)
    # A native setting changed while the dialog was open. It must win.
    with api['view']():
        b.spacing = 38 if original[2] != 38 else 37
        outside = _stroke(b)
    yield from api['tap']('RET', count=6)
    with api['view']():
        assert _stroke(b) == outside
        b.spacing = original[2]

    for key, args, expect in (
        ('sculpt.spray.options', dict(spacing=31, jitter=0.625), ('SPACE', original[1], 31, 'BRUSH', 0.625)),
        ('sculpt.repeat', {}, ('SPACE', original[1], 120, 'BRUSH', 0.0)),
        ('sculpt.imprint.options', dict(edge=True), ('ANCHORED', True, 120, 'BRUSH', 0.0)),
        ('sculpt.imprint', dict(restore=True), original),
    ):
        with api['view']():
            assert modeling_adapter.available(ctx, key)[0]
            before = _stroke(b)
            if args:
                result = bpy.ops.axismeld.draw_stroke('INVOKE_DEFAULT', command=key, **args)
            else:
                result = modeling_adapter.run(ctx, key)
            assert result == {'RUNNING_MODAL'}
        yield from api['wait'](5)
        assert _stroke(b) == before
        yield from api['tap']('RET', count=6)
        with api['view']():
            assert _stroke(b) == expect, (key, _stroke(b), expect)
            assert protected() == baseline
    with api['view']():
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}


def cases():
    return [('sculpt_strokes', _strokes)]
