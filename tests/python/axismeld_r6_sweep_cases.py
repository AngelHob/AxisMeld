# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""R3 private-window driver, Create > Sweep Tube (Curve Copy)."""

from math import isclose

import bpy
from axismeld import maya_options, modeling_adapter
from axismeld.maya_menu_catalog import visible_children
from axismeld.maya_menu_reference import REFERENCE_MENUS
from axismeld.menubar_reference import REFERENCE_MENUS as TOP


def _sweep(api):
    key = 'curve.sweep_copy'
    for menus in (REFERENCE_MENUS, TOP):
        root = next(item for item in menus if item['id'] == 'common.create')
        row, = (item for item in visible_children(root) if item['id'] == 'maya.common.create.sweep_mesh')
        assert maya_options.resolve(root['id'], row, key)[0] == key + '.options'
    with api['view']():
        ctx = bpy.context
        previous, active = tuple(ctx.selected_objects), ctx.active_object
        bpy.ops.object.select_all(action='DESELECT')
        data = bpy.data.curves.new('R6 Path', 'CURVE')
        data.dimensions = '3D'
        row = data.splines.new('POLY')
        row.points.add(2)
        for point, xyz in zip(row.points, ((0, 0, 0), (1, 0, 0), (2, 1, 0))):
            point.co[:3] = xyz
            point.radius = point.weight = 1
        original = tuple(tuple(point.co) for point in row.points)
        obj = bpy.data.objects.new('R6 Path', data)
        obj.location.x = 3
        ctx.collection.objects.link(obj)
        ctx.view_layer.update()
        obj.select_set(True)
        ctx.view_layer.objects.active = obj
        shared = bpy.data.objects.new('Other user', data)
        try:
            assert not modeling_adapter.available(ctx, key)[0]
        finally:
            bpy.data.objects.remove(shared, do_unlink=True)
        counts = len(bpy.data.objects), len(bpy.data.curves)
    for action in ('cancel', 'stale', 'confirm'):
        yield from api['wait'](5)
        with api['view']():
            assert counts == (len(bpy.data.objects), len(bpy.data.curves))
            assert ctx.active_object == obj and not data.bevel_depth
            call = modeling_adapter.resolve(ctx, key + '.options')
            assert call.invoke and call.undo
            status = modeling_adapter.operation(call)('INVOKE_DEFAULT', True, **dict(call.kwargs),
                                                      radius=0.25, resolution=4, caps=True)
            assert status == {'RUNNING_MODAL'}, status
            if action == 'stale':
                row.points[1].radius = 0.75
        yield from api['wait'](5)
        yield from api['tap']('ESC' if action == 'cancel' else 'RET', count=6)
    with api['view']():
        result = ctx.active_object
        assert result != obj and result.type == 'CURVE' and result.data != data
        assert result.matrix_world == obj.matrix_world and not result.hide_render and not obj.hide_render
        assert result.data.bevel_depth == 0.25 and result.data.bevel_resolution == 4 and result.data.use_fill_caps
        assert result.data.splines[0].points[1].radius == 0.75 and not obj.select_get()
        evaluated = result.evaluated_get(ctx.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        try:
            assert mesh and len(mesh.polygons) >= 24
        finally:
            evaluated.to_mesh_clear()
        result.select_set(False)
        obj.select_set(True)
        ctx.view_layer.objects.active = obj
        assert modeling_adapter.run(ctx, key) == {'FINISHED'}
        other = ctx.active_object
        assert other not in (obj, result) and isclose(other.data.bevel_depth, 0.15, abs_tol=1e-6)
        assert other.data.bevel_resolution == 3 and not other.data.use_fill_caps
        assert result.data.bevel_depth == 0.25 and obj.data == data and not data.bevel_depth
        assert tuple(tuple(point.co) for point in row.points) == original and row.points[1].radius == 0.75
        for created in (other, result, obj):
            curve = created.data
            bpy.data.objects.remove(created, do_unlink=True)
            assert not curve.users
            bpy.data.curves.remove(curve)
        for original_object in previous:
            original_object.select_set(True)
        ctx.view_layer.objects.active = active


def cases():
    return [('sweep_copy', _sweep)]
