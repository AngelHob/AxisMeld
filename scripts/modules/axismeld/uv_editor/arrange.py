# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Whole-shell movement, independent of the selection flags on interior UVs."""
from bisect import insort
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


def _similar(context, shells, fields):
    by_type = defaultdict(list)
    for shell in shells:
        by_type[_signature(shell)].append(shell)
    if fields.stack_tolerance:
        # Compare the multiplicities of local face neighbourhoods. A group is
        # always matched to one reference, not a chain of weaker matches.
        groups = []
        for signature, group in by_type.items():
            counts = Counter(signature)
            for reference, count, others in groups:
                similarity = sum((reference & counts).values()) / max(count, len(signature))
                if 1. - similarity <= fields.stack_tolerance:
                    others.extend(group)
                    group.clear()
                    break
            else:
                groups.append((counts, len(signature), group))
    changes, selected = [], defaultdict(set)
    for group in by_type.values():
        if len(group) < 2:
            continue
        target = group[-1].center
        for shell in group:
            changes.extend(shell.offset(target - shell.center))
            selected[shell.mesh].update(l.face for l in shell.loops)
    if not changes:
        raise ValueError(t(context, 'No shells with matching topology', '未找到拓扑相似的壳'))
    result = apply(context, changes)
    if fields.select_stacked:
        for mesh in {shell.mesh for shell in shells}:
            mesh.select(faces=selected[mesh])
    return result


def _unstack(shells, fields):
    # Leave distant shells in place. Build a short row for each cluster with
    # overlapping extents, retaining the original V coordinate.
    placed = []
    gap = max(0., fields.gap)
    for shell in sorted(shells, key=lambda s: s.box[0].x):
        lo, hi = shell.box
        width = hi.x - lo.x
        x = lo.x
        for low, high, start, end in placed:
            if lo.y >= end + gap or hi.y + gap <= start:
                continue
            if x + width + gap > low and x < high + gap:
                x = high + gap
        insort(placed, (x, x + width, lo.y, hi.y))
        m = shell.mesh
        reverse = fields.unstack_flip and sum(
            m.co(l).cross(m.co(l.link_loop_next)) for l in shell.loops) < 0
        for loop in shell.loops:
            uv = m.co(loop)
            uv.x = x + (hi.x - uv.x if reverse else uv.x - lo.x)
            yield m, loop, uv


def arrange(context, key, value):
    fields = context.window_manager.axismeld_uv_fields
    shells = selected_shells(context, maps(context))
    if key == 'similar':
        return _similar(context, shells, fields)
    if key in {'target', 'distribute', 'unstack'}:
        if len(shells) < 2:
            raise ValueError(t(context, 'Select two or more shells', '请至少选择两个壳'))
        if key == 'unstack':
            return apply(context, _unstack(shells, fields))
        if key == 'target':
            shells.reverse()
            origin = shells[0].center
            shells.sort(key=lambda s: (s.center - origin).length_squared)
            axis = (shells[-1].center - origin).normalized()
            if not axis.length_squared:
                axis = Vector((1, 0))
        else:
            if value not in (1, -1, 2, -2):
                return {'CANCELLED'}
            axis = Vector((0, 0))
            axis[abs(value) - 1] = 1 if value > 0 else -1
        return apply(context, _space(shells, axis, fields.gap, key == 'target'))
    changes = []
    center = Vector((.5, .5))
    for shell in shells:
        if key == 'gather':
            # Preserve the fractional location, including shells straddling a tile border.
            changes.extend(shell.offset(Vector(-floor(x) for x in shell.center)))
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
