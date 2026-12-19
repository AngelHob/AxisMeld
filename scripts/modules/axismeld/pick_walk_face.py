# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only face-loop pick walk over one regular open or closed quad strip."""

from collections import deque

from . import pick_walk_ring


def _shared(a, b):
    edges = [edge for edge in a.edges if b in edge.link_faces]
    if len(edges) == 1 and edges[0].is_contiguous and not edges[0].hide:
        return edges[0]
    return None


def _strip(first, second):
    """Return (face, left rail, right rail) rows oriented from first toward second."""
    seed = _shared(first, second)
    if seed is None:
        return None
    walk = pick_walk_ring._order(seed)
    if walk is None:
        return None
    rungs, closed = walk
    if pick_walk_ring._strip(rungs, closed) is None:
        return None

    # On an oriented quad the next edge after the entry rung is on the right.
    rows = []
    for i in range(len(rungs) if closed else len(rungs) - 1):
        exit_edge = rungs[(i + 1) % len(rungs)]
        loop = next(loop for loop in rungs[i].link_loops
                    if loop.link_loop_next.link_loop_next.edge == exit_edge)
        rows.append((loop.face, loop.link_loop_prev.edge, loop.link_loop_next.edge))

    positions = {row[0]: i for i, row in enumerate(rows)}
    if first not in positions or second not in positions:
        return None
    start = positions[first]
    if positions[second] != (start + 1) % len(rows) or (not closed and start == len(rows) - 1):
        rows = [(face, right, left) for face, left, right in reversed(rows)]
        start = len(rows) - 1 - start
    if closed:
        rows = rows[start:] + rows[:start]
        start = 0
    if start + 1 >= len(rows) or rows[start + 1][0] != second:
        return None
    return rows, closed


def target(bm, faces, right):
    """Use BM face order as fallback. Record result[:2] in history, in that order."""
    faces = tuple(faces)
    if len(faces) < 2 or any(face.hide or len(face.verts) != 4 for face in faces):
        return None
    selected = set(faces)
    if len(selected) != len(faces):
        return None
    recent = deque(bm.select_history, maxlen=2)
    if (len(recent) == 2 and all(face in selected for face in recent) and
            _shared(*recent) is not None):
        first, second = recent
    else:
        first = faces[0]
        neighbors = {other for edge in first.edges for other in edge.link_faces if other != first}
        second = next((face for face in faces if face in neighbors), None)
        if second is None:
            return None

    strip = _strip(first, second)
    if strip is None:
        return None
    rows, closed = strip
    if len(faces) == 2 and len(rows) > 2:
        return tuple(row[0] for row in rows)
    if len(rows) != len(faces) or any(row[0] not in selected for row in rows):
        return None

    side = 2 if right else 1
    if rows[0][side].is_boundary:
        # _strip has already established a uniform boundary along the entire rail.
        return ()
    result = []
    for row in rows:
        edge = row[side]
        other = next((face for face in edge.link_faces if face != row[0]), None)
        if other is None or other in selected or other.hide or len(other.verts) != 4:
            return None
        result.append(other)
    if len(set(result)) != len(rows):
        return None
    following = _strip(result[0], result[1])
    if following is None or following[1] != closed or len(following[0]) != len(rows):
        return None
    # Reject a wrapped, shifted or twisted neighbor that cannot return over the very same rail.
    for old, new, face in zip(rows, following[0], result):
        if new[0] != face or old[side] != new[3 - side]:
            return None
    return tuple(result)
