# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Drag one UV shell without sweeping it through its visible neighbours."""
from math import inf

from mathutils import Vector
from mathutils.geometry import intersect_point_tri_2d

from .geometry import bounds


def _interval(tri, axis):
    values = [p.dot(axis) for p in tri]
    return min(values), max(values)


def _impact(moving, fixed, delta, gap):
    # Continuous separating-axis test. Project the two triangles onto the
    # normal of every side, then intersect the six time intervals.
    enter, leave = -inf, inf
    for tri in (moving, fixed):
        for a, b in zip(tri, (*tri[1:], tri[0])):
            edge = b - a
            if edge.length_squared <= 1e-18:
                continue
            normal = edge.orthogonal().normalized()
            p, q = _interval(moving, normal)
            low, high = _interval(fixed, normal)
            speed = normal.dot(delta)
            if abs(speed) < 1e-10:
                if q <= low - gap + 1e-8 or p >= high + gap - 1e-8:
                    return 1.
                continue
            t0, t1 = (low - gap - q) / speed, (high + gap - p) / speed
            enter, leave = max(enter, min(t0, t1)), min(leave, max(t0, t1))
            if leave <= max(0., enter) + 1e-8 or enter >= 1.:
                return 1.
    # A shell already stacked on another must be allowed to move out.
    if enter < -1e-6:
        return 1. if leave < 1. else 0.
    return max(0., enter - 1e-6)


class _Tree:
    """Short-lived bounds hierarchy for one stroke, using only UV coordinates."""
    def __init__(self, items):
        self.box = bounds(p for _, box in items for p in box)
        self.children = ()
        self.tris = ()
        if len(items) < 10:
            self.tris = [tri for tri, _ in items]
        else:
            w, h = self.box[1] - self.box[0]
            d = int(w < h)
            items.sort(key=lambda item: item[1][0][d] + item[1][1][d])
            i = len(items) // 2
            self.children = _Tree(items[:i]), _Tree(items[i:])

    def nearby(self, low, high):
        a, b = self.box
        if a.x > high.x or a.y > high.y or b.x < low.x or b.y < low.y:
            return
        yield from self.tris
        for child in self.children:
            yield from child.nearby(low, high)


class MoveShell:
    def __init__(self, meshes):
        self.triangles = []
        self.origin = None
        self.indices = []
        for m in meshes:
            shell_id = {l: i for i, shell in enumerate(m.shells) for l in shell}
            for loops in m.bm.calc_loop_triangles():
                if loops[0] not in shell_id:
                    continue
                a, b, c = (m.co(l) for l in loops)
                if abs((b - a).cross(c - a)) > 1e-14:
                    self.triangles.append((m, shell_id[loops[0]], (a, b, c)))

    def pick(self, point, points, radius):
        choices = [(m, index) for m, index, tri in self.triangles if intersect_point_tri_2d(point, *tri)]
        if not choices:
            best = radius ** 2
            for m, index, tri in self.triangles:
                d = min((co - point).length_squared for co in tri)
                if d <= best:
                    choices, best = [(m, index)], d
        if not choices:
            return False
        obj, index = max(choices, key=lambda item: any(item[0].vertex(l) for l in item[0].shells[item[1]]))
        loops = set(obj.shells[index])
        if any(l[obj.layer].pin_uv for l in loops):
            return False
        self.indices = [i for i, (_, l, _) in enumerate(points) if l in loops]
        self.origin = point
        self.moving, fixed = [], []
        for m, number, tri in self.triangles:
            if m == obj and number == index:
                self.moving.append((tri, bounds(tri)))
            else:
                fixed.append((tri, bounds(tri)))
        self.obstacles = _Tree(fixed) if fixed else None
        return True

    def offset(self, point, fields):
        delta = point - self.origin
        if fields.axis != 'OFF':
            delta[int(fields.axis == 'U')] = 0.
        if not self.obstacles or not fields.shell_collision or delta.length_squared < 1e-16:
            return delta
        reach = 1.
        gap = fields.shell_gap
        pad = Vector((gap, gap))
        for tri, (lo, hi) in self.moving:
            low, high = bounds((lo, hi, lo + delta * reach, hi + delta * reach))
            for obstacle in self.obstacles.nearby(low - pad, high + pad):
                reach = min(reach, _impact(tri, obstacle, delta, gap))
                if not reach:
                    return Vector((0, 0))
        return delta * reach
