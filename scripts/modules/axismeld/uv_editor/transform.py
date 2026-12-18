# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Numerical UV transforms, density and measurement in world-space units."""
from math import atan2, copysign, degrees, radians, sqrt

from mathutils import Matrix, Vector

from . import translate as t
from .geometry import anchor, apply, bounds, groups, maps


def region_box(fields, prefix):
    u, v = getattr(fields, prefix + '_u'), getattr(fields, prefix + '_v')
    return Vector((u[0], v[0])), Vector((u[1], v[1]))


def _step(value, step):
    return round(value / step) * step


def _pivot(context, fields, box):
    if fields.custom_pivot and context.space_data.pivot_point == 'CURSOR':
        return context.space_data.cursor_location.copy()
    if fields.pivot_region:
        box = region_box(fields, 'region')
    return anchor(box, fields.pivot)


def _translate(fields, pivot, key, value):
    if key == 'nudge':
        move = Vector((0, 0))
        move[abs(value) - 1] = copysign(fields.move_step, value)
    else:
        move = Vector(fields.position) - pivot if fields.absolute else Vector(fields.position)
    if fields.move_snap == 'STEP':
        move = Vector(_step(x, fields.move_increment) for x in move)

    def offset(co):
        target = co + move
        if fields.move_snap == 'ABS':
            point = pivot if fields.keep_spacing else co
            for d in (0, 1):
                if key == 'move' or d == abs(value) - 1:
                    target[d] = co[d] + _step(point[d] + move[d], fields.move_increment) - point[d]
        if not fields.keep_spacing and fields.absolute and key == 'move':
            target = pivot + move
            if fields.move_snap == 'ABS':
                target = Vector(_step(x, fields.move_increment) for x in target)
        if fields.axis != 'OFF':
            locked = 1 if fields.axis == 'U' else 0
            target[locked] = co[locked]
        return target

    return offset


def _scale(context, fields, box, key, value):
    if key == 'mirror':
        return Vector((1, -1) if fields.symmetry == 'V' else (-1, 1))
    if key in {'flip_u', 'flip_v'}:
        return Vector((-1, 1) if key == 'flip_u' else (1, -1))
    factors = Vector((1, 1))
    for d, length in enumerate(box[1] - box[0]):
        if value and value != d + 1:
            continue
        factor = fields.scale
        if fields.scale_snap == 'STEP':
            factor = 1 + _step(factor - 1, fields.scale_increment)
        elif fields.scale_snap == 'ABS' and length:
            factor = _step(length * factor, fields.scale_increment) / length
        if factor == 0 or (fields.prevent_negative and factor < 0):
            raise ValueError(t(context, 'Choose a nonzero, permitted scale', '请选择允许的非零比例'))
        factors[d] = factor
    return factors


def transform(context, key, value):
    fields = context.window_manager.axismeld_uv_fields
    space = context.space_data
    if key == 'reset_pivot':
        fields.pivot, fields.pivot_region, fields.custom_pivot = 4, False, False
        space.pivot_point = 'BOUNDING_BOX_CENTER'
        return {'FINISHED'}
    meshes = maps(context)
    selected = [(m, l, m.co(l)) for m in meshes for l in m.selected]
    if not selected:
        raise ValueError(t(context, 'Select UVs first', '请先选择 UV'))
    box = bounds(p for _, _, p in selected)
    if key == 'pivot':
        if value not in range(9):
            return {'CANCELLED'}
        fields.pivot, fields.custom_pivot = value, False
        space.cursor_location = _pivot(context, fields, box)
        space.pivot_point = 'CURSOR'
        return {'FINISHED'}
    center = _pivot(context, fields, box)
    if key == 'get_position':
        fields.position = center
        fields.absolute = True
        return {'FINISHED'}
    if key in {'move', 'nudge'}:
        if key == 'nudge' and abs(value) not in (1, 2):
            return {'CANCELLED'}
        function = _translate(fields, center, key, value)
    elif key in {'rotate_left', 'rotate_right'}:
        angle = fields.angle * (1 if key == 'rotate_left' else -1)
        if fields.angle_snap != 'OFF':
            origin = 0
            if fields.angle_snap == 'ABS':
                direction = next((co - center for _, _, co in selected if (co - center).length > 1e-8), None)
                if direction is not None:
                    origin = degrees(atan2(direction.y, direction.x))
            angle = _step(origin + angle, fields.angle_increment) - origin
        rotation = Matrix.Rotation(radians(angle), 2)

        def function(co):
            return center + rotation @ (co - center)
    else:
        factors = _scale(context, fields, box, key, value)

        def function(co):
            return center + (co - center) * factors

    return apply(context, ((m, l, function(co)) for m, l, co in selected))


def distribute(context, key, value):
    axis = 0 if key == 'distribute_u' else 1
    meshes = maps(context)
    points = [(m, loops, m.co(loops[0])) for m in meshes for loops in groups(m, m.selected).values()]
    points.sort(key=lambda item: item[2][axis])
    if len(points) < 3:
        raise ValueError(t(context, 'Select at least three UVs', '请至少选择三个 UV'))
    first, last = points[0][2][axis], points[-1][2][axis]
    changes = []
    for i, (m, loops, co) in enumerate(points):
        co[axis] = first + (last - first) * i / (len(points) - 1)
        changes.extend((m, l, co) for l in loops)
    return apply(context, changes)


def density(context, key, value):
    """Compare triangulated UV area with transformed mesh area, including object scale."""
    fields = context.window_manager.axismeld_uv_fields
    total_uv = total_world = 0.
    changes = []
    for m in maps(context):
        shells = list(m.selected_shells())
        if not shells:
            continue
        indices = {l.face: i for i, shell in enumerate(shells) for l in shell}
        areas = [[0., 0.] for _ in shells]
        world = m.obj.matrix_world.to_3x3()
        for tri in m.bm.calc_loop_triangles():
            i = indices.get(tri[0].face)
            if i is None:
                continue
            a, b, c = (m.co(l) for l in tri)
            areas[i][0] += abs((b - a).cross(c - a))
            p, q, r = (l.vert.co for l in tri)
            areas[i][1] += (world @ (q - p)).cross(world @ (r - p)).length
        for shell, (uv_area, world_area) in zip(shells, areas):
            if min(uv_area, world_area) <= 1e-16:
                raise ValueError(t(context, 'Cannot measure a zero-area shell', '无法测量零面积的壳'))
            total_uv += uv_area
            total_world += world_area
            if key == 'density_set':
                factor = fields.density / (fields.texture_size * sqrt(uv_area / world_area))
                center = anchor(bounds(m.co(l) for l in shell))
                changes.extend((m, l, center + (m.co(l) - center) * factor) for l in shell)
    if not total_world:
        raise ValueError(t(context, 'Select a UV shell', '请选择 UV 壳'))
    if key == 'density_get':
        fields.density = fields.texture_size * sqrt(total_uv / total_world)
        return {'FINISHED'}
    return apply(context, changes)


def measure(context, key, value):
    fields = context.window_manager.axismeld_uv_fields
    meshes = maps(context)
    points = [(m, loops[0]) for m in meshes for loops in groups(m, m.selected).values()]
    if len(points) != 2:
        raise ValueError(t(context, 'Select two UVs or one edge', '请选择两个 UV 或一条边'))
    if fields.measure_mode == 'WORLD':
        a, b = (m.obj.matrix_world @ l.vert.co for m, l in points)
    else:
        a, b = (m.co(l) for m, l in points)
        if fields.measure_mode == 'PIXEL':
            image = context.space_data.image
            size = image.size if image and all(image.size) else (fields.texture_size,) * 2
            a, b = a * Vector(size), b * Vector(size)
    if fields.measure_mode in {'U', 'V'}:
        fields.distance = abs((b - a)[int(fields.measure_mode == 'V')])
    elif fields.measure_mode == 'ANGLE':
        delta = b - a
        fields.distance = degrees(atan2(abs(delta.y), abs(delta.x)))
    else:
        fields.distance = (a - b).length
    return {'FINISHED'}


COMMANDS = {
    **dict.fromkeys(('move', 'nudge', 'rotate_left', 'rotate_right', 'scale', 'flip_u', 'flip_v', 'mirror'), transform),
    'distribute_u': distribute, 'distribute_v': distribute, 'density_set': density,
}
VIEWS = {
    'pivot': transform, 'reset_pivot': transform, 'get_position': transform, 'measure': measure, 'density_get': density,
}
