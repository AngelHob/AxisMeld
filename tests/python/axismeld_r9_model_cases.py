# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 window. Choose a non-active Wire while leaving two other bindings intact."""
from types import SimpleNamespace

import bpy
from axismeld import maya_options, menubar_runtime, modeling_adapter, wire_choice
from axismeld.maya_menu_reference import REFERENCE_MENUS as HOTBOX
from axismeld.menubar_reference import REFERENCE_MENUS as TOP


def _make(ctx, x):
    bpy.ops.object.select_all(action='DESELECT')
    bpy.ops.mesh.primitive_cube_add(location=(x, 0, 0))
    obj = ctx.active_object
    data = bpy.data.curves.new('R9 Control', 'CURVE')
    data.dimensions = '3D'
    row = data.splines.new('POLY')
    row.points.add(2)
    for point, y in zip(row.points, (-2, 0, 2)):
        point.co[:3] = (0, y, 0)
        point.weight = point.radius = 1
    curve = bpy.data.objects.new('R9 Control', data)
    curve.location.x = x
    ctx.collection.objects.link(curve)
    ctx.view_layer.update()
    curve.select_set(True)
    assert modeling_adapter.run(ctx, 'deform.curve') == {'FINISHED'}
    assert obj.modifiers[0].object == curve
    return obj, curve


def _operation(ctx, key, target):
    call = modeling_adapter.resolve(ctx, key)
    assert call.invoke and call.undo
    action = dict(call.kwargs)['action']
    plan = wire_choice._plan(ctx, action)
    assert plan and str(target.session_uid) in plan[-1]
    return SimpleNamespace(action=action, _plan=plan, _token=menubar_runtime.source_token(ctx),
                           target=str(target.session_uid), report=lambda level, msg: print(level, msg))


def _wires(api):
    for menus in (TOP, HOTBOX):
        root = next(m for m in menus if m['id'] == 'modeling.deform')
        group = next(item for item in root['children'] if item['id'] == 'maya.modeling.deform.wire_10bc1ffd33_1')
        for leaf, body in (('parent_base_wire', 'parent'), ('reset', 'reset'), ('remove', 'detach')):
            row = next(r for r in group['children'] if r['id'] == group['id'] + '.' + leaf)
            key = 'deform.wire_' + body
            assert maya_options.resolve(root['id'], row, key)[0] == key + '.options'
    with api['view']():
        ctx = bpy.context
        a, drive_a = _make(ctx, -5)
        c, drive_c = _make(ctx, 5)
        b, drive_b = _make(ctx, 0)
        old = set(bpy.data.objects)
        assert modeling_adapter.run(ctx, 'deform.wire_reference') == {'FINISHED'}
        ref, = set(bpy.data.objects) - old
        bpy.ops.object.select_all(action='DESELECT')
        a.select_set(True)
        b.select_set(True)
        ctx.view_layer.objects.active = a
        detach = 'deform.wire_detach.options'
        assert modeling_adapter.run(ctx, detach) == {'RUNNING_MODAL'}
    yield from api['wait'](5)
    yield from api['tap']('RET', count=7)
    with api['view']():
        assert all(o.modifiers[0].object == curve for o, curve in ((a, drive_a), (b, drive_b), (c, drive_c)))
        # As in R3, exercise the actual confirmation separately from popup-pixel targeting.
        execute = wire_choice.OBJECT_OT_axismeld_wire_choice.execute
        stale = _operation(ctx, detach, b)
        assert set(stale._plan[-1]) == {str(a.session_uid), str(b.session_uid)}
        b.select_set(False)
        assert execute(stale, ctx) == {'CANCELLED'} and b.modifiers[0].object == drive_b
        b.select_set(True)
        group = 'deform.wire_parent.options'
        # Additional scene users are real dependencies. Normal view layer links are not.
        with_extra_user = _operation(ctx, group, b)
        ctx.scene['r9_extra_reference'] = ref
        try:
            assert execute(with_extra_user, ctx) == {'CANCELLED'}
            assert drive_b.parent is None and ref.parent is None
        finally:
            del ctx.scene['r9_extra_reference']
        assert execute(_operation(ctx, group, b), ctx) == {'FINISHED'}
        assert drive_b.parent and drive_b.parent == ref.parent and drive_b.parent.type == 'EMPTY'
        point = drive_b.data.splines[0].points[1]
        point.co.x = 1
        ctx.view_layer.update()
        assert execute(_operation(ctx, 'deform.wire_reset.options', b), ctx) == {'FINISHED'}
        restored = b.modifiers[0].object
        assert restored not in (None, drive_b, ref) and restored.parent == ref.parent
        assert restored.data.splines[0].points[1].co.x == 0 and point.co.x == 1
        assert execute(_operation(ctx, detach, b), ctx) == {'FINISHED'}
        assert b.modifiers[0].object is None and restored.name in bpy.data.objects
        assert ctx.active_object == a and set(ctx.selected_objects) == {a, b}
        for obj, target in ((a, drive_a), (c, drive_c)):
            assert obj.modifiers[0].object == target and target.parent is None


def cases():
    return [('wire_choice', _wires)]
