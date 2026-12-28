# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Geometry in pick order. All indices are positions in the supplied sequence."""

from math import dist, fsum, hypot, isfinite
from struct import Struct


_CO = Struct('=3f')


def pairs(count, pairing, reverse, *, limit=None):
    if count < 2 or count % 2:
        raise ValueError('pairs')
    if pairing == 'HALVES':
        step = count // 2
        starts = range(step)
    elif pairing == 'ALTERNATE':
        step = 1
        starts = range(0, count, 2)
    else:
        raise ValueError('pairs')
    return tuple((i + step, i) if reverse else (i, i + step) for i in starts[:limit])


def _length(a, b, linear):
    # Subtract before transforming. A large world translation must not erase a short segment.
    delta = tuple(x - y for x, y in zip(a, b))
    return hypot(*(fsum(x * y for x, y in zip(row, delta)) for row in linear))


def arrange(points, linear, spacing):
    from .line_spacing import fractions

    if len(points) < 3 or spacing not in {'EVEN', 'WORLD'}:
        raise ValueError('count')
    a, b = points[0], points[-1]
    if not _length(a, b, linear) > 0:
        raise ValueError('endpoints')
    lengths = None
    if spacing == 'WORLD':
        lengths = tuple(_length(p, q, linear) for p, q in zip(points, points[1:]))
    try:
        factors = fractions(len(points), lengths)
    except ValueError as error:
        raise ValueError('length') from error
    result = [a]
    for t in factors[1:-1]:
        # Round exactly once to BMesh vertex precision before validating or previewing.
        point = tuple(x + (y - x) * t for x, y in zip(a, b))
        result.append(_CO.unpack(_CO.pack(*point)))
    result.append(b)
    if len(set(result)) != len(points):
        raise ValueError('precision')
    return tuple(result)


def face_valid(points):
    """Reject repeated corners and zero or float-roundoff-only oriented polygon area."""
    if len(points) < 3 or len(set(points)) != len(points):
        return False
    origin = points[0]
    size = max(dist(p, origin) for p in points)
    if not isfinite(size) or not size:
        return False
    nx = ny = nz = 0.
    ax = ay = az = 0.
    for p in points[1:]:
        bx, by, bz = (v - c for v, c in zip(p, origin))
        nx += ay * bz - az * by
        ny += az * bx - ax * bz
        nz += ax * by - ay * bx
        ax, ay, az = bx, by, bz
    return hypot(nx, ny, nz) > 1e-7 * size * size
