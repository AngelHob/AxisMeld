# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only normalized parameters for one native open NURBS in one 3D view."""

from math import isfinite

from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform


def _clamp(t):
    return min(1.0, max(0.0, t))


class _View:
    def __init__(self, context, xy):
        self.matrix = context.region_data.perspective_matrix.copy()
        self.width, self.height = context.region.width, context.region.height
        self.x, self.y = xy
        self.nx = 2 * self.x / self.width - 1
        self.ny = 2 * self.y / self.height - 1

    def clip(self, sample):
        return self.matrix @ sample[2].to_4d()

    def score(self, sample):
        x, y, z, w = self.clip(sample)
        if not (w > 0 and max(abs(x), abs(y), abs(z)) <= w):
            return None
        dx = (x / w - self.nx) * self.width * 0.5
        dy = (y / w - self.ny) * self.height * 0.5
        return dx * dx + dy * dy, z / w

    def segment(self, a, b):
        # Clip before division, including segments whose two endpoints are off screen.
        p, q = self.clip(a), self.clip(b)
        lo, hi = 0.0, 1.0
        for axis in range(3):
            for sign in (-1, 1):
                s, t = p.w + sign * p[axis], q.w + sign * q[axis]
                if s < 0 and t < 0:
                    return None
                if s < 0:
                    lo = max(lo, s / (s - t))
                elif t < 0:
                    hi = min(hi, s / (s - t))
        if lo > hi:
            return None
        c, d = p.lerp(q, lo), p.lerp(q, hi)
        if c.w <= 0 or d.w <= 0:
            return None
        x = (c.x / c.w - self.nx) * self.width * 0.5
        y = (c.y / c.w - self.ny) * self.height * 0.5
        dx = (d.x / d.w - c.x / c.w) * self.width * 0.5
        dy = (d.y / d.w - c.y / c.w) * self.height * 0.5
        denom = dx * dx + dy * dy
        s = (_clamp(-(x * dx + y * dy) / denom) if denom else
             float(d.z / d.w < c.z / c.w))
        # Screen fraction s is not affine in the unclipped 3D segment.
        t = lo + (hi - lo) * (s * c.w) / ((1 - s) * d.w + s * c.w)
        u = a[0] + (b[0] - a[0]) * t
        return (x + s * dx) ** 2 + (y + s * dy) ** 2, (1 - s) * c.z / c.w + s * d.z / d.w, u

    def ray(self):
        inv = self.matrix.inverted()
        a = inv @ Vector((self.nx, self.ny, -1, 1))
        b = inv @ Vector((self.nx, self.ny, 0, 1))
        if a.w <= 0 or b.w <= 0:
            raise ValueError('Invalid view projection')
        start = a.xyz / a.w
        direction = b.xyz / b.w - start
        if not direction.length_squared:
            raise ValueError('Degenerate view ray')
        return start, direction.normalized()

    def residual(self, sample):
        x, y, _, w = self.clip(sample)
        if w <= 0:
            raise ValueError('Outside the view')
        return Vector(((x / w - self.nx) * self.width * 0.5, (y / w - self.ny) * self.height * 0.5))


class ParameterProjector:
    """Rebuild after geometry or object transform changes. Navigation only needs pick()."""

    def __init__(self, context, obj, mode):
        self.mode = mode
        self._curve = mode in {'CURVE', 'KNOT', 'CURVE_ALL'}
        if (mode not in {'CURVE', 'KNOT', 'CURVE_ALL', 'SURFACE', 'ISO_U', 'ISO_V'} or
                obj.type != ('CURVE' if self._curve else 'SURFACE') or obj.modifiers or
                len(obj.data.splines) != 1):
            raise ValueError('Expected a single unmodified NURBS spline')
        self._data = obj.data
        spline = self._data.splines[0]
        if (spline.type != 'NURBS' or spline.hide or spline.use_cyclic_u or
                (not self._curve and (spline.point_count_v < 2 or spline.use_cyclic_v)) or
                not hasattr(spline, 'axismeld_parameter_samples')):
            raise ValueError('Expected an open NURBS with native parameter sampling')
        self._pointer = spline.as_pointer()
        self._world = obj.matrix_world.copy()
        if not self._world.to_3x3().determinant():
            raise ValueError('Singular object matrix')
        self._steps = 128 if self._curve else 64
        self._grid = self._samples('KNOTS' if mode == 'KNOT' else 'GRID')
        if mode == 'CURVE_ALL':
            self.knot_records = tuple(self._samples('KNOTS'))
        else:
            self.knot_records = tuple(self._grid) if mode == 'KNOT' else ()
        self.knots = tuple(p.copy() for _, _, p in self.knot_records)
        if self._curve:
            if (mode != 'KNOT' and len(self._grid) != self._steps + 1) or not any(
                    (row[2] - self._grid[0][2]).length_squared for row in self._grid[1:]):
                raise ValueError('Degenerate curve')
            return
        side = self._steps + 1
        if len(self._grid) != side * side:
            raise ValueError('Unexpected surface grid')
        xyz = [row[2] for row in self._grid]
        triangles = []
        for j in range(self._steps):
            for i in range(self._steps):
                k = j * side + i  # U varies fastest.
                for a, b, c in ((k, k + 1, k + side + 1), (k, k + side + 1, k + side)):
                    if (xyz[b] - xyz[a]).cross(xyz[c] - xyz[a]).length_squared > 0:
                        triangles.append((a, b, c))
        if not triangles:
            raise ValueError('Degenerate surface')
        self._triangles = triangles
        self._bvh = BVHTree.FromPolygons(xyz, triangles, all_triangles=True)

    def _samples(self, mode, u=0.5, v=0.5):
        if not (0 <= u <= 1 and 0 <= v <= 1):
            raise ValueError('Parameters must be in [0, 1]')
        try:
            splines = self._data.splines
            if len(splines) != 1 or splines[0].as_pointer() != self._pointer:
                raise ValueError('Spline changed')
            values = splines[0].axismeld_parameter_samples(mode=mode, steps=self._steps, u=u, v=v)
        except (ReferenceError, AttributeError, RuntimeError, TypeError) as error:
            raise ValueError('Cannot sample NURBS') from error
        if not values or len(values) % 5:
            raise ValueError('Missing NURBS samples')
        rows = []
        for i in range(0, len(values), 5):
            point = self._world @ Vector(values[i:i + 3])
            a, b = values[i + 3], values[i + 4]
            if not (0 <= a <= 1 and 0 <= b <= 1 and all(map(isfinite, point))):
                raise ValueError('Invalid NURBS sample')
            rows.append((a, b, point))
        return rows

    def at(self, u, v):
        return self._samples('POINT', u, v)[0]

    def guide(self, u, v, direction=None):
        direction = direction or self.mode
        if direction not in {'ISO_U', 'ISO_V'}:
            return ()
        mode = 'FIXED_U' if direction == 'ISO_U' else 'FIXED_V'
        return tuple(p for _, _, p in self._samples(mode, u, v))

    def _curve_candidates(self, view):
        if self.mode == 'KNOT':
            yield from self._grid
            return
        seeds = []
        for i, (a, b) in enumerate(zip(self._grid, self._grid[1:])):
            score = view.segment(a, b)
            if score is not None:
                seeds.append((score, i))
        for score, i in sorted(seeds)[:3]:
            a, b = self._grid[i:i + 2]
            yield a
            yield b
            yield self.at(score[2], 0.0)
            for _ in range(10):
                mid = self.at((a[0] + b[0]) * 0.5, 0.0)
                yield mid
                left, right = view.segment(a, mid), view.segment(mid, b)
                if left is None and right is None:
                    break
                if right is None or (left is not None and left <= right):
                    b, score = mid, left
                else:
                    a, score = mid, right
            yield self.at(score[2], 0.0)

    def _surface_candidates(self, view):
        hit, _, index, _ = self._bvh.ray_cast(*view.ray())
        if hit is None:
            return
        tri = [self._grid[i] for i in self._triangles[index]]
        # Barycentric coordinates in world space already account for perspective.
        u0, v0, _ = barycentric_transform(
            hit, *(p for _, _, p in tri), *(Vector((u, v, 0)) for u, v, _ in tri))
        if not (isfinite(u0) and isfinite(v0)):
            return
        point = self.at(_clamp(u0), _clamp(v0))
        error = view.residual(point)
        yield point
        # Remain near the front triangle when a patch folds across the ray.
        h = 0.01 / self._steps
        for _ in range(7):
            if error.length_squared < 0.0001:
                break
            u, v, _ = point
            du, dv = (h if u + h <= 1 else -h), (h if v + h <= 1 else -h)
            a = (view.residual(self.at(u + du, v)) - error) / du
            b = (view.residual(self.at(u, v + dv)) - error) / dv
            det = a.x * b.y - a.y * b.x
            if not isfinite(det) or abs(det) <= 1e-8 * a.length * b.length:
                break
            step_u = (b.x * error.y - b.y * error.x) / det
            step_v = (a.y * error.x - a.x * error.y) / det
            for factor in (1.0, 0.5, 0.25, 0.125):
                x, y = _clamp(u + factor * step_u), _clamp(v + factor * step_v)
                if max(abs(x - u0), abs(y - v0)) > 1.5 / self._steps:
                    continue
                trial = self.at(x, y)
                delta = view.residual(trial)
                if delta.length_squared < error.length_squared:
                    point, error = trial, delta
                    yield point
                    break
            else:
                break

    @staticmethod
    def marker(context, xy, radius, rows):
        """Return the original record, never a reprojected neighbor of a selected point."""
        view = _View(context, xy)
        best = result = None
        for row in rows:
            score = view.score(row[1:])
            if score is not None and score[0] <= radius * radius and (best is None or score < best):
                best, result = score, row
        return result

    def pick(self, context, xy, radius):
        region, rv = context.region, context.region_data
        if (not rv or not region or rv.use_clip_planes or not isfinite(radius) or radius < 0 or
                not (0 <= xy[0] < region.width and 0 <= xy[1] < region.height)):
            return None
        view = _View(context, xy)
        limit = radius if self._curve else min(radius, 0.5)
        best = result = None
        try:
            candidates = self._curve_candidates(view) if self._curve else self._surface_candidates(view)
            for sample in candidates:
                score = view.score(sample)
                if score is not None and score[0] <= limit * limit and (best is None or score < best):
                    best = score
                    result = (sample[0], sample[1], sample[2].copy())
        except (ArithmeticError, ValueError):
            return None
        return result
