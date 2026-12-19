# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Current-type picking vs. the explicit polygon reset, in the R3 private window."""

import bmesh
import bpy
from axismeld import adapter, hotbox_runtime, mask_menu


def _points(api):
    ctx = bpy.context
    point = mask_menu.ROWS['tools.component_mask.points.all']
    reset = mask_menu.ROWS['tools.component_mask.points.vertices']
    assert point == 'selection.mask_points' and reset == 'selection.mask_vertices'
    with api['view']():
        assert ctx.mode == 'OBJECT'
        active = ctx.active_object
        selected = tuple(ctx.selected_objects)
        old_domain = tuple(ctx.tool_settings.mesh_select_mode)
        created = []
        try:
            assert bpy.ops.mesh.primitive_cube_add(enter_editmode=False) == {'FINISHED'}
            obj = ctx.active_object
            created.append(obj)
            # Simulate one old point selection while the scene is now in face mode.
            ctx.tool_settings.mesh_select_mode = (False, False, True)
            for face in obj.data.polygons:
                face.select = False
            for edge in obj.data.edges:
                edge.select = False
            for vert in obj.data.vertices:
                vert.select = vert.index == 3
            assert hotbox_runtime.dispatch(ctx, point) == {'FINISHED'}
            assert ctx.edit_object == obj and tuple(ctx.tool_settings.mesh_select_mode) == (True, False, False)
            assert [v.index for v in bmesh.from_edit_mesh(obj.data).verts if v.select] == [3]
            assert bpy.ops.mesh.select_mode(type='FACE') == {'FINISHED'}
            assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
            assert hotbox_runtime.dispatch(ctx, point) == {'FINISHED'}
            assert all(v.select for v in bmesh.from_edit_mesh(obj.data).verts)
            assert hotbox_runtime.dispatch(ctx, reset) == {'FINISHED'}
            assert not any(v.select for v in bmesh.from_edit_mesh(obj.data).verts)
            assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}

            for add, args, mode in (
                    (bpy.ops.curve.primitive_bezier_curve_add, {}, 'EDIT_CURVE'),
                    (bpy.ops.surface.primitive_nurbs_surface_surface_add, {}, 'EDIT_SURFACE'),
                    (bpy.ops.object.add, {'type': 'LATTICE'}, 'EDIT_LATTICE')):
                assert add(enter_editmode=False, **args) == {'FINISHED'}
                target = ctx.active_object
                created.append(target)
                obj.select_set(True)
                assert not adapter.available(ctx, point)[0]
                assert ctx.mode == 'OBJECT' and obj.select_get() and target.select_get()
                obj.select_set(False)
                assert hotbox_runtime.dispatch(ctx, point) == {'FINISHED'}, mode
                assert ctx.mode == mode and ctx.edit_object == target
                assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        finally:
            if ctx.edit_object in created:
                bpy.ops.object.mode_set(mode='OBJECT')
            for item in reversed(created):
                data = item.data
                store = {'MESH': bpy.data.meshes, 'CURVE': bpy.data.curves, 'SURFACE': bpy.data.curves,
                         'LATTICE': bpy.data.lattices}[item.type]
                bpy.data.objects.remove(item, do_unlink=True)
                if not data.users:
                    store.remove(data)
            ctx.tool_settings.mesh_select_mode = old_domain
            for item in selected:
                item.select_set(True)
            ctx.view_layer.objects.active = active
    yield from api['wait'](4)


def _mask_hold(api):
    from axismeld_r3_navigation_cases import _stroke
    ctx = bpy.context
    put, wait = api['put'], api['wait']
    x, y = api['mid']()
    with api['view']():
        obj = ctx.active_object
        assert ctx.mode == 'OBJECT' and obj.type == 'MESH'
        assert bpy.ops.object.mode_set(mode='EDIT') == {'FINISHED'}
        assert bpy.ops.mesh.select_mode(type='FACE') == {'FINISHED'}
        assert bpy.ops.mesh.select_all(action='SELECT') == {'FINISHED'}
    yield from wait(5)
    # Two north strokes, first for Points and then for the current object type.
    yield from _stroke(api, 'current-north', [(0, 80), (0, 160)], shift=True)
    with api['view']():
        assert tuple(ctx.tool_settings.mesh_select_mode) == (True, False, False)
        assert all(v.select for v in bmesh.from_edit_mesh(obj.data).verts)
        assert bpy.ops.object.mode_set(mode='OBJECT') == {'FINISHED'}
        assert bpy.ops.mesh.primitive_cube_add(enter_editmode=False) == {'FINISHED'}
        second = ctx.active_object
    yield from wait(5)
    try:
        # Switch to another editable mesh while the polygon mask is open.
        put('MOUSEMOVE', 'NOTHING')
        yield from wait(2)
        put('Q', alt=True)
        yield from wait(3)
        put('LEFTMOUSE', alt=True)
        yield from wait(6)
        end = (x + 80, y)
        put('MOUSEMOVE', 'NOTHING', end, alt=True)
        yield from wait(4)
        assert any(o.bl_idname == 'VIEW3D_OT_axismeld_hotbox' for o in api['win'].modal_operators)
        with api['view']():
            second.select_set(False)
            obj.select_set(True)
            ctx.view_layer.objects.active = obj
        put('LEFTMOUSE', 'RELEASE', end, alt=True)
        yield from wait(3)
        put('Q', 'RELEASE', end, alt=True)
        yield from wait(5)
        with api['view']():
            assert not api['win'].modal_operators and ctx.mode == 'OBJECT' and ctx.active_object == obj
            assert tuple(ctx.tool_settings.mesh_select_mode) == (True, False, False)
            assert all(v.select for v in obj.data.vertices)
    finally:
        with api['view']():
            if ctx.edit_object:
                bpy.ops.object.mode_set(mode='OBJECT')
            data = second.data
            bpy.data.objects.remove(second, do_unlink=True)
            if not data.users:
                bpy.data.meshes.remove(data)


def cases():
    return [('current_type_points', _points), ('mask_held_target', _mask_hold)]
