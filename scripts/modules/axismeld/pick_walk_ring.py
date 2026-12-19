# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only quad edge-ring pick walk. Selection and undo belong to pick_walk."""

from collections import deque


def _order(seed):
    """Walk opposite edges from the seed in both directions, stopping at real boundaries."""
    ordered = deque([seed])
    seen = {seed}
    for reverse, start in enumerate(seed.link_loops):
        loop = start
        while True:
            if loop.face.hide or len(loop.face.verts) != 4:
                return None
            opposite = loop.link_loop_next.link_loop_next
            edge = opposite.edge
            if edge == seed:
                if reverse or len(ordered) < 3:
                    return None
                return list(ordered), True
            if edge in seen or edge.hide:
                return None
            seen.add(edge)
            if reverse:
                ordered.appendleft(edge)
            else:
                ordered.append(edge)
            if edge.is_boundary:
                break
            if not edge.is_contiguous:
                return None
            loop = opposite.link_loop_radial_next
    return (list(ordered), False) if len(ordered) > 1 else None


def _strip(edges, closed):
    """Return each oriented rung's endpoints and whether each entire rail is boundary."""
    from .pick_walk import _regular

    if len(set(edges)) != len(edges):
        return None
    ends = {}
    boundary = None
    faces = set()
    for i, edge in enumerate(edges):
        end = not closed and i in (0, len(edges) - 1)
        if edge.hide or edge.is_boundary != end or (not end and not edge.is_contiguous):
            return None
        if not closed and i == len(edges) - 1:
            break
        other = edges[(i + 1) % len(edges)]
        links = [loop for loop in edge.link_loops if len(loop.face.verts) == 4 and
                 loop.link_loop_next.link_loop_next.edge == other]
        if len(links) != 1:
            return None
        loop = links[0]
        if loop.face.hide or loop.face in faces:
            return None
        faces.add(loop.face)
        before, after = loop.link_loop_prev, loop.link_loop_next
        rails = (before.edge.is_boundary, after.edge.is_boundary)
        if boundary is not None and boundary != rails:
            return None
        boundary = rails
        # The opposite edge runs backwards on this face. Reverse it to orient the next rung.
        for key, pair in ((edge, (loop.vert, after.vert)), (other, (before.vert, after.link_loop_next.vert))):
            if ends.setdefault(key, pair) != pair:
                return None
    if len({v for pair in ends.values() for v in pair}) != 2 * len(edges):
        return None
    for edge, pair in ends.items():
        degree = 1 if edge.is_boundary else 2
        if not all(_regular(v, degree, border) for v, border in zip(pair, boundary)):
            return None
    return ends, boundary


def target(bm, edges, up):
    """Return None for fallback, () for a boundary, or ordered rungs for selection."""
    if not edges or edges[0].hide or not (edges[0].is_boundary or edges[0].is_contiguous):
        return None
    walk = _order(edges[0])
    if walk is None:
        return None
    ordered, closed = walk
    if len(edges) > 1:
        if len(edges) != len(ordered) or set(edges) != set(ordered):
            return None
        recent = deque(bm.select_history, maxlen=2)
        if len(recent) == 2 and all(edge in ordered for edge in recent):
            step = ordered.index(recent[1]) - ordered.index(recent[0])
            if step == -1 or (closed and step == len(ordered) - 1):
                ordered.reverse()
    strip = _strip(ordered, closed)
    if strip is None:
        return None
    if len(edges) == 1:
        return tuple(ordered)

    ends, boundary = strip
    side = 0 if up else 1
    if boundary[side]:
        return ()
    result = []
    source = {v for pair in ends.values() for v in pair}
    for edge in ordered:
        vertex = ends[edge][side]
        # The only edge outside the rung's incident faces continues straight through this vertex.
        adjacent = set(edge.link_faces)
        candidates = [e for e in vertex.link_edges if adjacent.isdisjoint(e.link_faces)]
        if len(candidates) != 1 or candidates[0].other_vert(vertex) in source:
            return None
        result.append(candidates[0])

    following = _strip(result, closed)
    if following is None:
        return None
    next_ends, _ = following
    if any(next_ends[new][1 - side] != ends[old][side] for old, new in zip(ordered, result)):
        return None
    return tuple(result)
