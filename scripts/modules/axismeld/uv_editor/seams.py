# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cut and sew UV corners without splitting or welding mesh vertices."""
from collections import defaultdict
from math import radians

from mathutils import Vector

from . import translate as t
from .geometry import apply, groups, maps


def _gap(loops, m, distance):
    # Even far from the origin a cut must survive a float32 round trip.
    return max(distance, max((abs(m.co(l).x) for l in loops), default=0.) * 2 ** -22)


def _fans(m, loops, cuts):
    """Keep corners joined across every uncut edge of this vertex fan."""
    pending = set(loops)
    for start in loops:
        if start not in pending:
            continue
        fan = [start]
        pending.remove(start)
        for loop in fan:
            for side in (loop, loop.link_loop_prev):
                if side.edge in cuts:
                    continue
                for other in m.edges[m.segment(side)]:
                    toe = other if other.vert == loop.vert else other.link_loop_next
                    if toe in pending:
                        pending.remove(toe)
                        fan.append(toe)
        yield fan


def _cut_segment(m, side, moved):
    return frozenset((p.vert, tuple(moved[p] if p in moved else m.co(p)))
                     for p in (side, side.link_loop_next))


def cut(context, key, value, *, brushed=None):
    fields = context.window_manager.axismeld_uv_fields
    meshes = maps(context) if brushed is None else brushed
    changes = []
    for m in meshes:
        selected = {l.edge for l in m.loops if m.edge(l)} if brushed is None else brushed[m]
        if key == 'auto_seams':
            angle = radians(fields.seam_angle)
            selected = {e for e in selected if e.is_manifold and e.calc_face_angle() >= angle}
        if key == 'create_shell' or (key == 'split' and m.mode == 'FACE' and brushed is None):
            faces = {f for f in m.faces if m.face(f)}
            if not faces:
                continue
            loops = [l for f in faces for l in f.loops]
            if any(any(other.face not in faces for other in m.edges[m.segment(l)]) for l in loops):
                offset = Vector((_gap(loops, m, fields.cut_gap), 0))
                changes.extend((m, l, m.co(l) + offset) for l in loops)
            continue

        # Only cut sides that still share a complete UV edge. Repeating a cut
        # cannot drift an existing border or move an unrelated overlapping UV.
        cuts = {l.edge for l in m.loops if l.edge in selected and len(m.edges[m.segment(l)]) > 1}
        moved = {}
        for loops in groups(m, m.loops).values():
            if len(loops) < 2:
                continue
            if key == 'separate':
                fans = [[l] for l in loops if m.vertex(l)]
                if len(fans) == len(loops):
                    fans = fans[1:]
            else:
                if not any(l.edge in cuts or l.link_loop_prev.edge in cuts for l in loops):
                    continue
                fans = []
                for component in _fans(m, loops, set()):
                    parts = list(_fans(m, component, cuts))
                    if m.mode == 'FACE' and brushed is None:
                        parts.sort(key=lambda part: all(m.face(l.face) for l in part))
                    fans.extend(parts[1:])
            gap = _gap(loops, m, fields.cut_gap)
            for i, fan in enumerate(fans, start=1):
                offset = Vector((i * gap, 0))
                moved.update((l, m.co(l) + offset) for l in fan)

        if key != 'separate':
            # A single edge in the middle of a closed fan cannot be split
            # using UV coordinates alone. Reject partial cuts atomically.
            for sides in m.edges.values():
                if len(sides) < 2 or sides[0].edge not in cuts:
                    continue
                if len({_cut_segment(m, side, moved) for side in sides}) == 1:
                    raise ValueError(t(context, 'Extend the cut to a border or make a closed loop',
                                       '请将切线延伸到边界，或选一圈闭合边'))
        changes.extend((m, l, co) for l, co in moved.items())

    if not changes:
        if key == 'auto_seams':
            raise ValueError(t(context, 'No joined UV edges meet the angle limit', '没有达到角度阈值的相连 UV 边'))
        raise ValueError(t(context, 'Select joined UV edges or part of a shell', '请选中相连的 UV 边或壳的一部分'))
    return apply(context, changes)


def _match_transform(context, pairs):
    """Least squares 2D similarity, followed by exact matches at seam vertices."""
    src = sum(pairs, Vector((0, 0))) / len(pairs)
    dst = sum(pairs.values(), Vector((0, 0))) / len(pairs)
    dot = cross = denom = 0.
    for a, b in pairs.items():
        x, y = a - src, b - dst
        dot += x.dot(y)
        cross += x.cross(y)
        denom += x.length_squared
    if denom <= 1e-16 or dot * dot + cross * cross <= 1e-16 * denom * denom:
        raise ValueError(t(context, 'Choose a non-degenerate pair of edges', '请选择两条非零长度的匹配边'))

    def transform(point):
        x, y = point - src
        return dst + Vector((dot * x - cross * y, cross * x + dot * y)) / denom

    return transform


def _sew_sides(context, m, sides, reverse):
    islands = {l: i for i, shell in enumerate(m.shells) for l in shell}
    # Treat the active side as B. UV selection may carry no active face,
    # in which case edit-mesh face order provides a stable A/B convention.
    active = m.bm.faces.active
    target = islands.get(active.loops[0]) if active else None
    moved, fixed = None, None
    pairs = {}
    for left, right in sides:
        a, b = islands[left], islands[right]
        if a == b:
            raise ValueError(t(context, 'Select two separate shells', '请选择两个分开的壳'))
        swap = (a == target if target in (a, b) else a > b) != reverse
        if swap:
            left, right, a, b = right, left, b, a
        if moved is not None and (a, b) != (moved, fixed):
            raise ValueError(t(context, 'Sew one pair of shells at a time', '每次只缝合一对壳'))
        moved, fixed = a, b
        ends = {l.vert: l for l in (right, right.link_loop_next)}
        for l in (left, left.link_loop_next):
            dest = m.co(ends[l.vert])
            if m.key(l) in pairs and pairs[m.key(l)] != dest:
                raise ValueError(t(context, 'Ambiguous seam', '接缝对应关系不唯一'))
            pairs[m.key(l)] = dest
    fit = _match_transform(context, {Vector(key[1]).freeze(): dest for key, dest in pairs.items()})
    for l in m.shells[moved]:
        point = pairs.get(m.key(l))
        yield m, l, point if point is not None else fit(m.co(l))


def sew(context, key, value, *, brushed=None):
    meshes = maps(context) if brushed is None else brushed
    changes = []
    for m in meshes:
        by_edge = defaultdict(list)
        for l in m.loops:
            by_edge[l.edge].append(l)
        sides = []
        for edge, loops in by_edge.items():
            selected = any(m.edge(l) for l in loops) if brushed is None else edge in brushed[m]
            if len(loops) != 2 or not selected:
                continue
            a, b = loops
            if m.segment(a) != m.segment(b):
                sides.append((a, b))
        if not sides:
            continue
        if key != 'sew':
            changes.extend(_sew_sides(context, m, sides, key == 'sew_ba'))
            continue
        # Every selected pair forms a link between two UVs of the same
        # vertex. A junction shared by several cuts needs one common mean.
        graph = defaultdict(set)
        for left, right in sides:
            ends = {l.vert: l for l in (right, right.link_loop_next)}
            for l in (left, left.link_loop_next):
                a, b = m.key(l), m.key(ends[l.vert])
                graph[a].add(b)
                graph[b].add(a)
        corners = groups(m, m.loops)
        pending = set(graph)
        while pending:
            cluster = [pending.pop()]
            for point in cluster:
                for other in graph[point]:
                    if other in pending:
                        pending.remove(other)
                        cluster.append(other)
            mean = sum((Vector(p[1]) for p in cluster), Vector((0, 0))) / len(cluster)
            changes.extend((m, l, mean) for p in cluster for l in corners[p])
    if not changes:
        raise ValueError(t(context, 'Select matching UV borders to sew', '请选中可缝合的 UV 接缝'))
    return apply(context, changes)


COMMANDS = {
    **dict.fromkeys(('split', 'create_shell', 'separate', 'auto_seams'), cut),
    **dict.fromkeys(('sew', 'move_sew', 'sew_ab', 'sew_ba'), sew),
}
