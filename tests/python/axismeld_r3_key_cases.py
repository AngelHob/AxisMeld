# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Physical viewport key events under the isolated Maya key configuration."""

import math

import bmesh
import bpy


def _cube():
    c = bpy.context
    assert c.mode == 'OBJECT'
    assert bpy.ops.mesh.primitive_cube_add() == {'FINISHED'}
    return c.active_object


def _tool():
    ctx = bpy.context
    return ctx.workspace.tools.from_space_view3d_mode(ctx.mode, create=False).idname


def _tools(api):
    ctx = bpy.context
    tap = api['tap']
    with api['view']():
        obj = _cube()
        original = obj.matrix_world.copy()
        assert bpy.ops.wm.tool_set_by_id(name='builtin.measure', space_type='VIEW_3D') == {'FINISHED'}
        assert _tool() == 'builtin.measure'
    yield from api['wait'](8)
    for key, name in (('Q', 'select_box'), ('W', 'move'), ('E', 'rotate'), ('R', 'scale'), ('Y', 'measure')):
        yield from tap(key)
        assert _tool() == 'builtin.' + name, (key, _tool())
    with api['view']():
        assert bpy.ops.view3d.axismeld_m3_default_manipulator(choice='ROTATE') == {'FINISHED'}
    yield from tap('T')
    assert _tool() == 'builtin.rotate', _tool()
    with api['view']():
        assert bpy.ops.view3d.axismeld_m3_default_manipulator(choice='NONE') == {'FINISHED'}
    yield from tap('W')
    assert obj.matrix_world == original and _tool() == 'builtin.move'


def _size(api):
    yield from api['tap']('W')
    with api['view']():
        view = bpy.context.space_data
        assert _tool() == 'builtin.move'
        assert view.show_gizmo and view.show_gizmo_tool
        initial = view.axismeld_manipulator_size
    for key, shift, factor in (('EQUAL', False, 1), ('EQUAL', True, 2),
                               ('MINUS', False, 1), ('MINUS', False, 0)):
        yield from api['tap'](key, shift=shift)
        actual = view.axismeld_manipulator_size
        assert math.isclose(actual, initial * 2 ** (factor / 4), rel_tol=1e-5), (key, shift, factor, actual)


def _pivot(api):
    with api['view']():
        obj = _cube()
        original = obj.matrix_world.copy()
    yield from api['tap']('W')

    def pivot():
        return any(op.bl_idname == 'VIEW3D_OT_axismeld_pivot' for op in api['win'].modal_operators)

    yield from api['tap']('INSERT')
    assert pivot(), 'Insert failed to open pivot editing'
    yield from api['tap']('INSERT')
    assert not pivot() and obj.matrix_world == original, 'Insert did not close pivot editing'
    api['put']('D')
    yield from api['wait'](5)
    assert pivot(), 'original D hold'
    api['put']('D', 'RELEASE')
    yield from api['wait'](6)
    assert not pivot() and obj.matrix_world == original


def _background(api):
    with api['view']():
        view = bpy.context.space_data
        shading = view.shading
        original = shading.background_type, tuple(shading.background_color)
        assert original[0] != 'VIEWPORT'
    steps = []
    for _ in range(4):
        yield from api['tap']('B', alt=True)
        steps.append((shading.background_type, tuple(shading.background_color)))
    assert all(typ == 'VIEWPORT' for typ, _ in steps[:3]) and steps[-1] == original, steps
    gray = [color[0] for _, color in steps[:3]]
    assert gray[0] == 0 < gray[1] < gray[2]
    api['log']('Background levels', gray, steps[-1])


def _isolate(api):
    ctx = bpy.context
    with api['view']():
        view = ctx.space_data
        assert not view.local_view
        first = _cube()
        second = _cube()
        first.select_set(True)
    yield from api['tap']('I', shift=True)
    assert view.local_view and first.local_view_get(view) and second.local_view_get(view), 'enter isolation'
    with api['view']():
        first.select_set(False)
    yield from api['tap']('I', shift=True)
    assert view.local_view and not first.local_view_get(view) and second.local_view_get(view), 'reload isolation'
    with api['view']():
        second.select_set(False)
    yield from api['tap']('I', shift=True)
    assert not view.local_view, 'clear isolation'
    with api['view']():
        assert first.visible_get(viewport=view) and second.visible_get(viewport=view)
        first.select_set(True)
        ctx.view_layer.objects.active = first
    for state in (True, False):
        yield from api['tap']('ONE', ctrl=True)
        assert bool(view.local_view) == state, ('Ctrl+1', state)


def _faces(api):
    ctx = bpy.context
    with api['view']():
        view = ctx.space_data
        obj = _cube()
        assert not view.local_view
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='FACE')
        bpy.ops.mesh.select_all(action='DESELECT')
        bm = bmesh.from_edit_mesh(obj.data)
        bm.faces.ensure_lookup_table()
        bm.faces[1].select_set(True)
        bm.faces[4].select_set(True)
        bmesh.update_edit_mesh(obj.data, loop_triangles=False, destructive=False)
    yield from api['wait'](4)
    with api['view']():
        from axismeld import isolate_selected
        ready, reason = isolate_selected.available(ctx, isolate_selected.KEY)
        assert ready and obj.data.total_face_sel == 2, (reason, obj.data.total_face_sel)
    yield from api['tap']('I', shift=True)
    with api['view']():
        mask = tuple(view.axismeld_isolate_faces() or ())
        assert view.local_view and mask == (1, 4), (mask, bool(view.local_view), ctx.mode,
                                                    obj.data.total_face_sel, list(api['win'].modal_operators))
        bpy.ops.mesh.select_all(action='DESELECT')
    yield from api['tap']('I', shift=True)
    assert not view.local_view, 'clear faces'
    with api['view']():
        assert not any(f.hide for f in bmesh.from_edit_mesh(obj.data).faces)
        bpy.ops.object.mode_set(mode='OBJECT')


def cases():
    return [('tools', _tools), ('size', _size), ('pivot', _pivot), ('background', _background),
            ('isolate', _isolate), ('faces', _faces)]
