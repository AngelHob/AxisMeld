# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Whole-shell movement, independent of the selection flags on interior UVs."""
from collections import Counter, defaultdict
from math import floor

from mathutils import Matrix, Vector
from mathutils.geometry import box_fit_2d

from . import translate as t
from .geometry import anchor, apply, bounds, maps, selected_shells


def _extent(shell, axis):
    size = shell.box[1] - shell.box[0]
    return .5 * (size.x * abs(axis.x) + size.y * abs(axis.y))


def _space(shells, axis, gap, target):
    if not target:
        shells.sort(key=lambda s: s.center.dot(axis))
    center = shells[0].center
    previous = shells[0]
    for shell in shells[1:]:
        distance = _extent(previous, axis) + gap + _extent(shell, axis)
        center = center + axis * distance
        delta = center - shell.center
        yield from shell.offset(delta if target else axis * delta.dot(axis))
        previous = shell


def _signature(shell):
    """Compare local connectivity, not UV bounds or coincident positions."""
    m = shell.mesh
    degrees = Counter(m.key(l) for l in shell.loops)
    faces = {l.face for l in shell.loops}
    pattern = []
    for face in faces:
        ring = []
        for l in face.loops:
            sides = m.edges[m.segment(l)]
            around = tuple(sorted(len(s.face.loops) for s in sides))
            ring.append((degrees[m.key(l)], around))
        pattern.append(tuple(sorted(ring)))
    return tuple(sorted(pattern))


def _similar(context, shells):
    by_type = defaultdict(list)
    for shell in shells:
        by_type[_signature(shell)].append(shell)
    changes = []
    for group in by_type.values():
        if len(group) < 2:
            continue
        target = group[-1].center
        for shell in group[:-1]:
            changes.extend(shell.offset(target - shell.center))
    if not changes:
        raise ValueError(t(context, 'No shells with matching topology', '未找到拓扑相似的壳'))
    return changes


def arrange(context, key, value):
    fields = context.window_manager.axismeld_uv_fields
    shells = selected_shells(context, maps(context))
    if key == 'similar':
        return apply(context, _similar(context, shells))
    if key in {'target', 'distribute', 'unstack'}:
        if len(shells) < 2:
            raise ValueError(t(context, 'Select two or more shells', '请至少选择两个壳'))
        if key == 'target':
            shells.reverse()
            origin = shells[0].center
            shells.sort(key=lambda s: (s.center - origin).length_squared)
            axis = (shells[-1].center - origin).normalized()
            if not axis.length_squared:
                axis = Vector((1, 0))
        else:
            if key == 'unstack':
                value = 1
            if value not in (1, -1, 2, -2):
                return {'CANCELLED'}
            axis = Vector((0, 0))
            axis[abs(value) - 1] = 1 if value > 0 else -1
        gap = max(fields.gap, .001) if key == 'unstack' else fields.gap
        return apply(context, _space(shells, axis, gap, key == 'target'))
    changes = []
    center = Vector((.5, .5))
    for shell in shells:
        if key == 'gather':
            destination = shell.center - Vector(floor(x) for x in shell.center)
            for d, size in enumerate(shell.box[1] - shell.box[0]):
                destination[d] = min(1 - size * .5, max(size * .5, destination[d])) if size < 1 else .5
            changes.extend(shell.offset(destination - shell.center))
        elif key == 'stack_orient':
            points = [shell.mesh.co(l) for l in shell.loops]
            rotation = Matrix.Rotation(box_fit_2d(points), 2)
            rotated = [rotation @ (p - shell.center) for p in points]
            offset = center - anchor(bounds(rotated))
            changes.extend((shell.mesh, l, p + offset) for l, p in zip(shell.loops, rotated))
        else:
            changes.extend(shell.offset(center - shell.center))
    return apply(context, changes)


COMMANDS = dict.fromkeys(('target', 'distribute', 'stack', 'unstack', 'stack_orient', 'similar', 'gather'), arrange)
