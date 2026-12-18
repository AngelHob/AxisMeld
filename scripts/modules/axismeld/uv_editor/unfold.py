# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Single-axis unwrap and angle-limited straightening."""
from collections import defaultdict
from math import atan2, degrees

import bpy
from mathutils import Matrix, Vector

from . import translate as t
from .boundaries import solver_input
from .geometry import apply, groups, maps


def _fit_axis(context, before, after, axis):
    # Unwrap may rotate and pack each island. Remove that rigid motion before
    # taking just one coordinate, or a 90-degree result can collapse the shell.
    old = sum(before, Vector((0, 0))) / len(before)
    new = sum(after, Vector((0, 0))) / len(after)
    dot = cross = norm = 0.
    for a, b in zip(before, after):
        x, y = a - old, b - new
        dot += y.dot(x)
        cross += y.cross(x)
        norm += y.length_squared
    if norm < 1e-18:
        raise ValueError(t(context, 'Unwrap produced a zero-area result', '展开结果面积为零'))
    rotation = Matrix.Rotation(atan2(cross, dot), 2)
    rotated = [rotation @ (co - new) for co in after]
    locked = 1 - axis
    weight = sum(p[locked] ** 2 for p in rotated)
    scale = sum(p[locked] * (a - old)[locked] for p, a in zip(rotated, before)) / weight if weight else 0
    if scale <= 0:
        scale = (dot * dot + cross * cross) ** .5 / norm
    if not scale:
        raise ValueError(t(context, 'Choose a shell with area', '请选择具有面积的壳'))
    for src, aligned in zip(before, rotated):
        result = src.copy()
        result[axis] = old[axis] + aligned[axis] * scale
        yield result


def along(context, key, value):
    meshes = maps(context)
    axis = 0 if key == 'unfold_u' else 1
    before = {(m, l): m.co(l) for m in meshes for l in m.loops}
    patches = [(m, [l for l in shell if m.vertex(l)]) for m in meshes for shell in m.selected_shells()]
    if not any(m.face(f) for m in meshes for f in m.faces):
        raise ValueError(t(context, 'Choose complete UV faces', '请选择完整的 UV 面'))
    changes = []
    try:
        with solver_input(context):
            result = bpy.ops.uv.unwrap('EXEC_REGION_WIN', False, method='ANGLE_BASED')
        if result != {'FINISHED'}:
            return {'CANCELLED'}
        for m, loops in patches:
            old = [before[m, l] for l in loops]
            new = [m.co(l) for l in loops]
            if len(loops) < 3 or old == new:
                continue
            for loop, point in zip(loops, _fit_axis(context, old, new, axis)):
                if not loop[m.layer].pin_uv:
                    changes.append((m, loop, point))
    finally:
        # Native unwrap is used only as a solver and cannot leave a partial edit.
        for (m, l), point in before.items():
            l[m.layer].uv = point
        for m in meshes:
            m.update()
    if not changes:
        raise ValueError(t(context, 'No movable UVs to unwrap', '没有可展开的活动 UV'))
    return apply(context, changes)


def straighten(context, key, value):
    fields = context.window_manager.axismeld_uv_fields
    changes = []
    for m in maps(context):
        corners = groups(m, m.selected)
        positions = {p: Vector(p[1]) for p in corners}
        links = [defaultdict(set), defaultdict(set)]
        for l in (m.borders if key == 'straight_border' else m.loops):
            if not m.edge(l):
                continue
            a, b = m.key(l), m.key(l.link_loop_next)
            if a not in positions or b not in positions:
                continue
            d = positions[a] - positions[b]
            angle = degrees(atan2(abs(d.y), abs(d.x)))
            axis = 1 if angle <= 45 else 0
            if min(angle, 90 - angle) > fields.tolerance:
                continue
            if fields.straight_axis not in ('BOTH', 'U' if axis else 'V'):
                continue
            links[axis][a].add(b)
            links[axis][b].add(a)
        for axis, graph in enumerate(links):
            pending = set(graph)
            while pending:
                group = [pending.pop()]
                for point in group:
                    for other in graph[point]:
                        if other in pending:
                            pending.remove(other)
                            group.append(other)
                mean = sum(positions[p][axis] for p in group) / len(group)
                for p in group:
                    positions[p][axis] = mean
        changes.extend((m, l, positions[p]) for p in links[0].keys() | links[1].keys() for l in corners[p])
    if not changes:
        raise ValueError(t(context, 'No selected edges within the angle tolerance', '没有符合角度容差的选中边'))
    return apply(context, changes)


COMMANDS = {
    'unfold_u': along, 'unfold_v': along, 'straight_uv': straighten, 'straight_border': straighten,
}
