# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Geometry comparisons in texture space. No operators or selection side effects."""
from collections import defaultdict
from math import ceil, isfinite


def coincident(points):
    """IDs that share a position. The caller collapses split copies of a single UV first."""
    first, hits = {}, set()
    for key, point in points:
        if point in first:
            hits.add(first[point])
            hits.add(key)
        else:
            first[point] = key
    return hits


def overlapping_edges(segments):
    """Positive-length intersections along a common line, excluding mere contacts.

    Bucket by the dominant axis, slope and intercept before scanning sorted
    intervals. An arbitrary stack of identical edges needs one linear scan.
    """
    lines = defaultdict(list)
    for key, a, b in segments:
        axis = int(abs(b[0] - a[0]) < abs(b[1] - a[1]))
        extent = b[axis] - a[axis]
        if abs(extent) <= 1.e-10:
            continue
        slope = (b[1 - axis] - a[1 - axis]) / extent
        intercept = a[1 - axis] - a[axis] * slope
        token = axis, round(slope, 6), round(intercept, 6)
        low, high = sorted((a[axis], b[axis]))
        lines[token].append((low, high, key))
    hits = set()
    for intervals in lines.values():
        if len(intervals) < 2:
            continue
        right = float('-inf')
        owner = None
        for low, high, key in sorted(intervals, key=lambda entry: entry[0]):
            if low < right - 1.e-8:
                hits.add(owner)
                hits.add(key)
            if high > right:
                right, owner = high, key
    return hits


def coverage(triangles, u, v, resolution=1024):
    """Estimate occupied UV percentage by scan conversion to a 1-bit mask.

    Each row unions spans with integer OR. Overlapping and reversed triangles
    cover the same texel only once. Clip before rasterizing even for far UDIMs.
    """
    u0, u1 = sorted(u)
    v0, v1 = sorted(v)
    if u1 == u0 or v1 == v0:
        return 0.
    sx, sy = resolution / (u1 - u0), resolution / (v1 - v0)
    rows = [0] * resolution

    def limit(x):
        return min(resolution, max(0, ceil(x - .5)))

    for triangle in triangles:
        if any(not isfinite(x) for p in triangle for x in p):
            continue
        a, b, c = sorted((((x - u0) * sx, (y - v0) * sy) for x, y in triangle), key=lambda p: p[1])
        if limit(c[1]) <= limit(a[1]):
            continue
        full = (c[0] - a[0]) / (c[1] - a[1])
        for p, q in ((a, b), (b, c)):
            start, stop = limit(p[1]), limit(q[1])
            if start == stop:
                continue
            short = (q[0] - p[0]) / (q[1] - p[1])
            for y in range(start, stop):
                left = limit(a[0] + (y + .5 - a[1]) * full)
                right = limit(p[0] + (y + .5 - p[1]) * short)
                rows[y] |= ((1 << right) - 1) ^ ((1 << left) - 1)
    return 100 * sum(row.bit_count() for row in rows) / resolution ** 2
