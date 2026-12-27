# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Small, event-local screen tests for Quad Draw. Coordinates are region pixels."""

from itertools import combinations
from math import atan2, dist

_EPS = 1e-4


def _turn(a, b, point):
    return (b[0] - a[0]) * (point[1] - a[1]) - (b[1] - a[1]) * (point[0] - a[0])


def _sides(items):
    return zip(items, items[1:] + items[:1])


def proposals(xy, mouse, near, borders):
    """Return convex rings ordered by size, then proximity. IDs break exact ties.

    near and borders are already distance-ordered. Each border proposes a
    small fan of combinations, including pairs of long opposing edges.
    """
    groups = set()
    for size in (4, 3):
        groups.update(combinations(sorted(near[:8]), size))
    for i, (a, b, dots) in enumerate(borders[:6]):
        for c, d, _ in borders[:i]:
            if len({a, b, c, d}) == 4:
                groups.add(tuple(sorted((a, b, c, d))))
        for c, d in combinations(dots[:4], 2):
            groups.add(tuple(sorted((a, b, c, d))))
        if len(dots) == 1:
            groups.add(tuple(sorted((a, b, dots[0]))))

    ranked = []
    for group in groups:
        # The cursor must be strictly internal, so polar order around it is
        # also perimeter order. Collinear and reflex turns cannot qualify.
        ring = tuple(sorted(group, key=lambda v: atan2(xy[v][1]-mouse[1], xy[v][0]-mouse[0])))
        if any(_turn(xy[a], xy[b], mouse) <= _EPS or
               _turn(xy[a], xy[b], xy[ring[(i+2) % len(ring)]]) <= .25
               for i, (a, b) in enumerate(_sides(ring))):
            continue
        ranked.append((-len(group), sum(dist(xy[v], mouse) for v in group), group, ring))
    return [item[-1] for item in sorted(ranked)]


def _bounds(points):
    xs, ys = zip(*points)
    return min(xs)-_EPS, max(xs)+_EPS, min(ys)-_EPS, max(ys)+_EPS


def _within(box, p):
    return box[0] <= p[0] <= box[1] and box[2] <= p[1] <= box[3]


def _outside(box, p, q):
    return (max(p[0], q[0]) < box[0] or min(p[0], q[0]) > box[1] or
            max(p[1], q[1]) < box[2] or min(p[1], q[1]) > box[3])


class Obstacles:
    """Broad phase shared by all candidates; expensive visibility tests stay lazy."""

    def __init__(self, rings, xy, edges, visible):
        self.xy = xy
        self.visible = visible
        box = _bounds([xy[v] for v in {v for ring in rings for v in ring}])
        self.points = [v for v in xy if _within(box, xy[v])]
        self.edges = [(a, b) for a, b in edges if a in xy and b in xy and not _outside(box, xy[a], xy[b])]

    def clear(self, ring):
        xy = self.xy
        box = _bounds([xy[v] for v in ring])
        # Rings have positive signed area. Each side supplies an inward
        # half plane. Use normalized distances so tolerance stays in pixels.
        planes = []
        for u, v in _sides(ring):
            a, b = xy[u], xy[v]
            length = dist(a, b)
            planes.append(((a[1]-b[1])/length, (b[0]-a[0])/length, a))

        def distances(p):
            return [nx*(p[0]-origin[0]) + ny*(p[1]-origin[1]) for nx, ny, origin in planes]

        for v in self.points:
            if (v not in ring and _within(box, xy[v]) and min(distances(xy[v])) >= -_EPS
                    and self.visible(v)):
                return False
        sides = {frozenset(pair) for pair in _sides(ring)}
        for u, v in self.edges:
            a, b = xy[u], xy[v]
            if _outside(box, a, b) or frozenset((u, v)) in sides:
                continue
            # Intersect the segment's parameter interval with each half
            # plane. Contact only at a shared endpoint is permitted.
            lo, hi = 0., 1.
            for da, db in zip(distances(a), distances(b)):
                da = 0. if abs(da) <= _EPS else da
                db = 0. if abs(db) <= _EPS else db
                if da < 0 and db < 0:
                    break
                if da < 0:
                    lo = max(lo, da/(da-db))
                elif db < 0:
                    hi = min(hi, da/(da-db))
                if lo > hi:
                    break
            else:
                if (hi == 0 and u in ring) or (lo == 1 and v in ring):
                    continue
                if self.visible(u) and self.visible(v):
                    return False
        return True
