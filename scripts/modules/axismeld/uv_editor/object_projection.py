# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Stage native Edit Mesh projection off the source mesh and commit UV coordinates only."""
from array import array
from math import isfinite

import bpy

from . import translate as t


def _corners(data):
    result = array('i', [0]) * len(data.loops)
    data.loops.foreach_get('vertex_index', result)
    return result


def _solve(context, obj, data, key, execute):
    # A bare object excludes modifiers, constraints, parenting and user animation.
    # Keep the original mesh out of edit mode, including its hidden/selected state.
    layer = context.view_layer
    work = bpy.data.objects.new('UV Projection', data)
    try:
        context.scene.collection.objects.link(work)
        work.matrix_world = obj.matrix_world.copy()
        if not data.uv_layers.active:
            data.uv_layers.new(do_init=False)
        layer.update()
        obj.select_set(False, view_layer=layer)
        work.select_set(True, view_layer=layer)
        layer.objects.active = work
        if 'FINISHED' not in bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='EDIT'):
            return None
        if context.edit_object != work or tuple(context.objects_in_mode) != (work,):
            return None
        bpy.ops.mesh.reveal('EXEC_DEFAULT', False, select=False)
        if 'FINISHED' not in bpy.ops.mesh.select_all('EXEC_DEFAULT', False, action='SELECT'):
            return None
        if data.total_face_sel != len(obj.data.polygons) or 'FINISHED' not in execute(context, key):
            return None
        bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT')
        if work.mode != 'OBJECT' or _corners(data) != _corners(obj.data):
            return None
        coords = array('f', [0]) * (len(data.loops) * 2)
        data.uv_layers.active.uv.foreach_get('vector', coords)
        if not all(map(isfinite, coords)):
            raise ValueError(t(context, 'Invalid UV coordinate', 'UV 坐标无效'))
        return coords
    finally:
        try:
            if work.mode == 'EDIT':
                bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT')
        finally:
            layer.objects.active = obj
            obj.select_set(True, view_layer=layer)
            bpy.data.objects.remove(work, do_unlink=True)


def project(context, key, execute):
    obj = context.active_object
    mesh = obj.data
    data = mesh.copy()
    try:
        result = _solve(context, obj, data, key, execute)
    finally:
        bpy.data.meshes.remove(data)
    if result is None:
        raise ValueError(t(context, 'Cannot project this mesh', '无法投影此网格'))
    layer = mesh.uv_layers.active
    created = layer is None
    if created:
        layer = mesh.uv_layers.new(do_init=False)
    try:
        layer.uv.foreach_set('vector', result)
        mesh.update()
    except Exception:
        if created and layer:
            mesh.uv_layers.remove(layer)
        raise
    return {'FINISHED'}
