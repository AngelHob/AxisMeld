# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 window. One native detail pass, back faces, hide, mask, axis limit and undo."""

from math import isclose

import bpy
from axismeld import maya_options, modeling_adapter, sculpt_detail_filter
from axismeld.maya_menu_reference import REFERENCE_MENUS as SPACE
from axismeld.menubar_reference import REFERENCE_MENUS as TOP


_BODY = 'sculpt.detail_filter'


def _fixture(ctx):
    bpy.ops.object.select_all(action='DESELECT')
    mesh = bpy.data.meshes.new('R10 Bumps')
    points, faces = [], []
    # One front, one back, half mask, full mask, hidden. Offset the tips on X as well.
    for patch in range(5):
        for j in range(9):
            points.append((4 * patch + j % 3 + (0.125 if j == 4 else 0), j // 3, 0.5 if j == 4 else 0))
        for i in (0, 1, 3, 4):
            a = 9 * patch + i
            face = (a, a + 1, a + 4, a + 3)
            faces.append(face[::-1] if patch == 1 else face)
    mesh.from_pydata(points, [], faces)
    mesh.update()
    mask = mesh.attributes.new('.sculpt_mask', 'FLOAT', 'POINT')
    for i, value in enumerate(mask.data):
        value.value = (0, 0, 0.5, 1, 0)[i // 9]
    for v in mesh.vertices:
        v.hide = v.index >= 36
    for e in mesh.edges:
        e.hide = e.vertices[0] >= 36
    for f in mesh.polygons:
        f.hide = f.index >= 16
    mesh.update()
    obj = bpy.data.objects.new('R10 Detail', mesh)
    ctx.collection.objects.link(obj)
    ctx.view_layer.update()
    obj.select_set(True)
    ctx.view_layer.objects.active = obj
    assert not modeling_adapter.available(ctx, _BODY)[0]
    # RNA construction bypasses the normal Add operator. Record the object
    # before entering sculpt so Undo has an actual previous scene to restore.
    assert bpy.ops.ed.undo_push(message='R10 Detail mesh') == {'FINISHED'}
    assert not sculpt_detail_filter.undo_ready(ctx)
    assert bpy.ops.object.mode_set('EXEC_DEFAULT', True, mode='SCULPT') == {'FINISHED'}


def _data(ctx):
    mesh = ctx.active_object.data
    brush = ctx.tool_settings.sculpt.brush
    return (tuple(tuple(v.co) for v in mesh.vertices), tuple(v.hide for v in mesh.vertices),
            tuple(p.value for p in mesh.attributes['.sculpt_mask'].data),
            (brush.session_uid, brush.stroke_method, brush.direction, brush.strength) if brush else None)


def _detail(api):
    key = _BODY + '.options'
    for menus in (TOP, SPACE):
        root = next(row for row in menus if row['id'] == 'modeling.mesh_tools')
        group = next(row for row in root['children'] if row['id'].endswith('.sculpting_tools'))
        row = next(entry for entry in group['children'] if entry['id'].endswith('.amplify_tool'))
        assert maya_options.resolve(root['id'], row, _BODY)[0] == key

    def history(stage):
        stack = ctx.window_manager.undo_stack
        api['log']('R10_STACK', stage, ctx.mode, ctx.active_object.name if ctx.active_object else None,
                   stack.active_index, [(s.name, s.type, s.is_substep) for s in stack.steps][-6:])

    with api['view']():
        ctx = bpy.context
        _fixture(ctx)
        history('fixture')
    yield from api['wait'](7)
    with api['view']():
        initial = _data(ctx)
        start_index = ctx.window_manager.undo_stack.active_index
        assert all(initial[1][36:]) and not any(initial[1][:36])
        assert initial[2][22] == 0.5 and initial[2][31] == 1
        ok, reason = modeling_adapter.available(ctx, _BODY)
        assert ok, reason
        assert modeling_adapter.run(ctx, _BODY) == {'RUNNING_MODAL'}
    yield from api['wait'](5)
    yield from api['tap']('ESC', count=7)
    with api['view']():
        assert _data(ctx) == initial
        call = modeling_adapter.resolve(ctx, key)
        assert call.invoke and call.undo and dict(call.kwargs)['show_options']
        status = modeling_adapter.operation(call)('INVOKE_DEFAULT', True, **dict(call.kwargs),
                                                  strength=0.2, axes=(False, False, True))
        assert status == {'RUNNING_MODAL'} and _data(ctx) == initial
    yield from api['wait'](5)
    yield from api['tap']('RET', count=8)
    with api['view']():
        updated = _data(ctx)
        assert updated[1:] == initial[1:]
        after, before = updated[0], initial[0]
        assert len(after) == len(before) and all(a[:2] == b[:2] for a, b in zip(after, before))
        assert after[27:] == before[27:]  # Full mask and hidden island.
        full, reverse, half = [after[i][2] - before[i][2] for i in (4, 13, 22)]
        assert full > 0 and isclose(reverse, full, abs_tol=1e-6) and isclose(2 * half, full, abs_tol=1e-6)
        history('confirm')
        stack = ctx.window_manager.undo_stack
        assert stack.active_index == start_index + 1 and stack.steps[stack.active_index].type == 'SCULPT'
    yield from api['tap']('Z', ctrl=True, count=9)
    with api['view']():
        history('undo')
        assert ctx.window_manager.undo_stack.active_index == start_index
        assert ctx.mode == 'SCULPT' and _data(ctx) == initial
        bpy.ops.object.mode_set(mode='OBJECT')


def cases():
    return [('sculpt_detail', _detail)]
