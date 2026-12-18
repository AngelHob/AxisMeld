# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One local rational NURBS handle. All trial displacements stay outside the data block."""

from array import array
from math import fsum, isfinite

from mathutils import Vector

from .surface_seams import _Issue


def _inner(a, b):
    return fsum(x * y for x, y in zip(a, b))


def _span(rows, target):
    """Minimum norm coefficients with zero response in every other specified row."""
    def perpendicular(vector, normal):
        length2 = _inner(normal, normal)
        if length2 == 0:
            return vector
        ratio = _inner(vector, normal) / length2
        return tuple(a - ratio * b for a, b in zip(vector, normal))

    basis = []
    for i, row in enumerate(rows):
        if i == target:
            continue
        part = row
        for kept in basis:
            part = perpendicular(part, kept)
        if _inner(part, part) > max(1e-20, 1e-10 * _inner(row, row)):
            basis.append(part)
    values = rows[target]
    for kept in basis:
        values = perpendicular(values, kept)
    response = _inner(values, rows[target])
    if not response > max(1e-14, 1e-9 * _inner(rows[target], rows[target])):
        return None
    result = tuple(v / response for v in values)
    if (any(not isfinite(v) or abs(v) > 1e4 for v in result) or
            any(abs(_inner(result, row) - (i == target)) > 1e-5 for i, row in enumerate(rows))):
        return None
    return result


def _combine(points, row):
    return Vector(tuple(fsum(p[axis] * factor for p, factor in zip(points, row)) for axis in range(3)))


def _weights(spline, u, v):
    raw = spline.axismeld_surface_influence(u=u, v=v)
    if not raw or len(raw) % 4 or len(raw) > 144 or not all(map(isfinite, raw)):
        raise _Issue('Choose a regular point away from a tangent break',
                     '请选择远离切线断点的规则曲面点')
    return {int(raw[i]): raw[i + 1:i + 4] for i in range(0, len(raw), 4)}


def _section(spline, matrix, indices, u, v, fixed_u):
    # A piecewise linear patch has derivative breaks at internal knots. Evaluate
    # the position stencil slightly to either side if a guide sample hits one.
    result = []
    for i in range(33):
        t = i / 32
        a, b = (u, t) if fixed_u else (t, v)
        sample = spline.axismeld_parameter_samples(mode='POINT', u=a, v=b)
        if len(sample) != 5:
            raise _Issue('Cannot sample the surface guides', '无法采样曲面辅助线')
        try:
            data = _weights(spline, a, b)
        except _Issue:
            t = t + 1e-6 if t < 1 else t - 1e-6
            a, b = (u, t) if fixed_u else (t, v)
            data = _weights(spline, a, b)
        result.append((matrix @ Vector(sample[:3]), tuple(data.get(k, (0.0,))[0] for k in indices)))
    return tuple(result)


class Field:
    def __init__(self, obj, uv, locked):
        spline = obj.data.splines[0]
        self.matrix = obj.matrix_world.copy()
        self.inverse = self.matrix.to_3x3().inverted()
        u, v = uv
        data = _weights(spline, u, v)
        nu, nv = spline.point_count_u, spline.point_count_v
        self.indices = tuple(i for i in data if not locked or
                             (0 < i % nu < nu - 1 and 0 < i // nu < nv - 1))
        if not self.indices:
            raise _Issue('The locked boundary leaves no editable controls here',
                         '锁定边界后，此处没有可编辑的控制点')
        rows = tuple(tuple(data[k][i] for k in self.indices) for i in range(3))
        self.position = _span(rows[:1], 0)
        self.u = _span(rows, 1)
        self.v = _span(rows, 2)
        if not any((self.position, self.u, self.v)):
            raise _Issue('No stable handle here. Unlock boundaries or pick another point.',
                         '此处没有稳定的操作柄，请解锁边界或选择其他位置')
        points = spline.points
        self.stride = len(points[0].co)
        if self.stride not in (3, 4):
            raise _Issue('Unsupported control point layout', '不支持此控制点布局')
        self.buffer_size = self.stride * len(points)
        coords = tuple(Vector(points[i].co[:3]) for i in data)
        local_origin = coords[0]
        relative = tuple(p - local_origin for p in coords)
        origin = self.matrix @ (local_origin + _combine(relative, [r[0] for r in data.values()]))
        du, dv = (self.matrix.to_3x3() @ _combine(relative, [r[i] for r in data.values()])
                  for i in (1, 2))
        self.base = (origin, du, dv)
        self.rows = rows
        self.sections = tuple(_section(spline, self.matrix, self.indices, u, v, fixed)
                              for fixed in (True, False))
        self.zero = tuple(Vector((0.0, 0.0, 0.0)) for _ in self.indices)
        self.frame(self.zero)

    def frame(self, offsets):
        point, du, dv = (base + _combine(offsets, row) for base, row in zip(self.base, self.rows))
        normal = du.cross(dv)
        if (not all(isfinite(x) for p in (point, du, dv, normal) for x in p) or
                min(du.length, dv.length) < 1e-7 or normal.length < 1e-5 * du.length * dv.length):
            raise _Issue('Degenerate tangent frame', '曲面切线方向退化')
        return point, du, dv, normal.normalized()

    def guides(self, offsets):
        return tuple(tuple(p + _combine(offsets, row) for p, row in pairs) for pairs in self.sections)

    def directions(self):
        return {key for key, row in (('POSITION', self.position), ('U', self.u), ('V', self.v),
                                     ('NORMAL', self.u and self.v)) if row}

    def displace(self, mode, offsets, delta, size):
        if mode not in self.directions():
            raise _Issue('This direction is constrained. Unlock the boundary or change point.',
                         '此方向受限制，请解锁边界或更换曲面点')
        _p, u, v, normal = self.frame(offsets)
        if mode == 'NORMAL':
            direction = normal + delta / size
            if direction.length < 1e-5 or direction.normalized().dot(normal) < -0.99999:
                raise _Issue('Choose a distinct normal direction', '请选择确定的法线方向')
            rotation = normal.rotation_difference(direction.normalized())
            a, b = rotation @ u - u, rotation @ v - v
            result = tuple(old + a * x + b * y for old, x, y in zip(offsets, self.u, self.v))
        else:
            if mode == 'POSITION':
                factors = self.position
            else:
                factors, direction = (self.u, u) if mode == 'U' else (self.v, v)
                delta = delta * (direction.length / size)
            result = tuple(old + delta * factor for old, factor in zip(offsets, factors))
        self.frame(result)
        return result

    def coordinates(self, original, offsets):
        result = array('f')
        result.frombytes(original)
        if len(result) != self.buffer_size:
            raise _Issue('Control point layout changed', '控制点布局已改变')
        for index, offset in zip(self.indices, offsets):
            # A fourth component is the rational weight and must remain untouched.
            start = self.stride * index
            translation = self.inverse @ offset
            for axis in range(3):
                value = result[start + axis] + translation[axis]
                if not isfinite(value) or abs(value) > 1e12:
                    raise _Issue('Movement outside the supported coordinate range', '移动超出坐标支持范围')
                result[start + axis] = value
        return result
