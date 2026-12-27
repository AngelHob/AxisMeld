# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Placement, snapping and UV-space alignment."""
from math import atan2, copysign, cos, floor, isfinite, sin, tau

import bmesh
from mathutils import Vector
from mathutils.kdtree import KDTree

from . import translate as t
from .geometry import anchor, apply, bounds, groups, maps, selected_shells
from .transform import region_box


def grid_point(point, steps):
    """Use the native grid convention (half steps away from zero, unlike J)."""
    cells = Vector(x / step for x, step in zip(point, steps))  # Round the quotient to float32 first.
    return Vector(copysign(floor(abs(x) + .5) * step, x) for x, step in zip(cells, steps))


def snap_targets(region, meshes, points):
    # UVMap.loops only includes editable visible faces. Exclude moving corners
    # by identity, never by coordinate: a different shell can share this UV.
    moving = {loop for _, loop, _, _ in points}
    origin = Vector(region.view2d.region_to_view(0, 0))
    extent = Vector(region.view2d.region_to_view(region.width, region.height)) - origin
    scale = Vector((region.width / extent.x, region.height / extent.y))

    def pixel(co):
        return ((co - origin) * scale).to_3d()

    targets = []
    capacity = sum(len(mesh.loops) for mesh in meshes) - len(moving)
    if capacity <= 0:
        return lambda point: None
    tree = KDTree(capacity)
    for mesh in meshes:
        for loop in mesh.loops:
            if loop not in moving:
                co = mesh.co(loop)
                if all(map(isfinite, co)):
                    tree.insert(pixel(co), len(targets))
                    targets.append(co)
    if not targets:
        return lambda point: None
    tree.balance()

    def nearest(point):
        _, index, distance = tree.find(pixel(point))
        # Match the native UV transform's SNAP_MIN_DISTANCE in region pixels.
        return targets[index] if distance < 30 else None

    return nearest


def snap(context, key, value):
    fields = context.window_manager.axismeld_uv_fields
    shells = selected_shells(context, maps(context))
    if key == 'snap':
        if value not in range(9):
            return {'CANCELLED'}
        dest = anchor(region_box(fields, 'snap'), value)
        return apply(context, (change for shell in shells
                               for change in shell.offset(dest - anchor(shell.box, value))))
    if len(shells) < 2 or (key != 'snap_stack' and len(shells) != 2):
        raise ValueError(t(context, 'Select one point on each of two shells', '请在两个壳上各选择一个点'))
    if key == 'snap_pair' and fields.snap_direction != 'MID':
        key = 'snap_' + fields.snap_direction.lower()
    if key == 'snap_ba':
        shells.reverse()
    dest = shells[-1].chosen()
    if key == 'snap_pair':
        dest = (shells[0].chosen() + dest) * .5
    else:
        shells.pop()
    return apply(context, (change for shell in shells for change in shell.offset(dest - shell.chosen())))


def _match(points, tolerance):
    tree = KDTree(len(points))
    for i, (_, _, co) in enumerate(points):
        tree.insert(co.to_3d(), i)
    tree.balance()
    pending = set(range(len(points)))
    for i, (_, _, p) in enumerate(points):
        if i not in pending:
            continue
        neighbors = [j for _, j, _ in tree.find_range(p.to_3d(), tolerance) if j in pending]
        pending.difference_update(neighbors)
        if len(neighbors) > 1:
            mean = sum((points[j][2] for j in neighbors), Vector((0, 0))) / len(neighbors)
            for j in neighbors:
                m, loops, _ = points[j]
                for l in loops:
                    yield m, l, mean


def _circle(context, points):
    if len(points) < 3:
        raise ValueError(t(context, 'Choose at least three UVs', '请至少选择三个 UV'))
    center = sum((p for _, _, p in points), Vector((0, 0))) / len(points)
    radius = sum((p - center).length for _, _, p in points) / len(points)
    if not radius:
        raise ValueError(t(context, 'Coincident UVs have no radius', '重合的 UV 无法确定半径'))
    points.sort(key=lambda item: atan2(*(item[2] - center).yx))
    angle = atan2(*(points[0][2] - center).yx)
    for i, (m, loops, _) in enumerate(points):
        a = angle + tau * i / len(points)
        dest = center + radius * Vector((cos(a), sin(a)))
        for l in loops:
            yield m, l, dest


def cycle(context, key, value):
    # mesh.uvs_rotate uses the mesh selection even in a UV editor. Use the
    # same BMesh operation with explicit faces so UV-only selection is honored.
    targets = [(m, [f for f in m.faces if m.face(f)]) for m in maps(context)]
    if not any(faces for _, faces in targets):
        raise ValueError(t(context, 'Select complete UV faces', '请先选择完整的 UV 面'))
    for m, faces in targets:
        if faces:
            bmesh.ops.rotate_uvs(m.bm, faces=faces)
            m.update()
    return {'FINISHED'}


def coordinates(context, key, value):
    fields = context.window_manager.axismeld_uv_fields
    meshes = maps(context)
    points = [(m, loops, m.co(loops[0])) for m in meshes for loops in groups(m, m.selected).values()]
    if not points:
        raise ValueError(t(context, 'Select UVs first', '请先选择 UV'))
    if key == 'circularize':
        return apply(context, _circle(context, points))
    if key == 'match_uvs':
        changes = list(_match(points, fields.match_distance))
        if not changes:
            raise ValueError(t(context, 'No UVs within the match distance', '没有满足匹配距离的 UV'))
        return apply(context, changes)
    if key == 'match_grid':
        editor = context.space_data.uv_editor
        image = context.space_data.image
        size = (fields.grid_steps,) * 2
        if editor.grid_shape_source == 'FIXED':
            size = editor.custom_grid_subdivisions
        elif editor.grid_shape_source == 'PIXEL':
            size = image.size if image and all(image.size) else (fields.texture_size,) * 2
        for _, _, p in points:
            for d in (0, 1):
                p[d] = round(p[d] * size[d]) / size[d]
    else:
        low, high = bounds(p for _, _, p in points)
        size = high - low
        for _, _, p in points:
            for d, axis in enumerate('UV'):
                if fields.normalize_axis in {'BOTH', axis} and size[d] > 0:
                    if fields.normalize_axis == 'BOTH' and not fields.fill_square:
                        p[d] = (p[d] - low[d] - .5 * size[d]) / max(size) + .5
                    else:
                        p[d] = (p[d] - low[d]) / size[d]
    return apply(context, ((m, l, co) for m, loops, co in points for l in loops))


COMMANDS = {
    'cycle': cycle,
    **dict.fromkeys(('snap', 'snap_pair', 'snap_ab', 'snap_ba', 'snap_stack'), snap),
    **dict.fromkeys(('circularize', 'match_uvs', 'match_grid', 'normalize'), coordinates),
}
