# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Narrow, reversible accelerators for the bundled sketch snap queries."""
from contextvars import ContextVar


def _chain(data, np):
    # Only a simple chain can have exactly two ends and two neighbours per
    # interior face. Reuse the kernel's loop -> face and edge -> loops maps.
    count = len(data.ls)
    _, _, _, polygon, order, offsets, _ = data._fg
    lengths = np.diff(offsets)
    if lengths.max(initial=0) > 2:
        return None
    pairs = offsets[:-1][lengths == 2]
    if len(pairs) != count - 1:
        return None
    a, b = polygon[order[pairs]], polygon[order[pairs + 1]]
    if (a == b).any():
        return None
    src, dst = np.concatenate((a, b)), np.concatenate((b, a))
    degree = np.bincount(src, minlength=count)
    if degree.min() != 1 or degree.max() != 2 or np.count_nonzero(degree == 1) != 2:
        return None
    low = np.full(count, count, dtype=np.int32)
    high = np.full(count, -1, dtype=np.int32)
    np.minimum.at(low, src, dst)
    np.maximum.at(high, src, dst)
    if np.any((low == high) & (degree == 2)):
        return None
    high[degree == 1] = -1
    return low, high


def _strip(data, seed, tol, flat_cos, np):
    count = len(data.ls)
    if not 512 <= count <= 200_000 or not 0 <= seed < count or not 0 < tol < float('inf'):
        return None
    # MeshData is an immutable evaluated geometry snapshot. Cache topology
    # rejections too, so separate hovers on a dense grid have constant cost.
    if not hasattr(data, '_axismeld_chain'):
        data._axismeld_chain = _chain(data, np)
    if data._axismeld_chain is None:
        return None
    normals, areas, centers = data._fg[:3]
    normal = normals[seed]
    delta = centers - centers[seed]
    # A conservative guard band avoids changing a decision at a rounding
    # boundary when comparing all faces together instead of one wave at a time.
    if not (np.isfinite(areas).all() and np.isfinite(delta).all() and np.isfinite(normals).all() and
            np.all(np.abs(normals @ normal) > flat_cos + 1e-10) and
            np.max(np.abs(delta)) * 1e-12 < tol and np.all(np.abs(delta @ normal) < tol * .5)):
        return None
    low, high = (v.tolist() for v in data._axismeld_chain)
    values = areas.tolist()
    previous_a = previous_b = int(seed)
    a, b = low[seed], high[seed]
    total, reached = values[seed], 1
    # Each BFS wave has at most two members. Preserve the original order
    # of additions across waves rather than reducing all areas at once.
    while a != -1 or b != -1:
        subtotal = 0.
        if a != -1:
            subtotal = values[a]
            previous_a, a = a, high[a] if low[a] == previous_a else low[a]
            reached += 1
        if b != -1:
            subtotal += values[b]
            previous_b, b = b, high[b] if low[b] == previous_b else low[b]
            reached += 1
        total += subtotal
        if reached >= count:
            break
    # Degree checks alone also accept a chain plus disjoint cycles.
    if reached != count or a != -1 or b != -1:
        return None
    return np.ones(count, dtype=bool), total


def _bounds(target, view, indices, np, wire):
    if not wire:
        points, _, visible = view.project(target.world(indices))
        valid = visible & np.isfinite(points).all(axis=1)
        minimum = points.copy()
        minimum[~valid] = -np.inf
        points[~valid] = np.inf
        return minimum, points
    a, b = target.edges(indices)
    left, _, ok_a = view.project(a)
    right, _, ok_b = view.project(b)
    mid, _, ok_m = view.project(.5 * (a + b))
    minimum = np.minimum(np.minimum(left, right), mid)
    maximum = np.maximum(np.maximum(left, right), mid)
    # Extremely oblique segments can lose pixels in a + s * (b - a).
    # Keep them for the native test even when their endpoints look far away.
    valid = ok_a & ok_b & ok_m & (np.abs(minimum) < 1e12).all(axis=1) & (np.abs(maximum) < 1e12).all(axis=1)
    minimum[~valid] = -np.inf
    maximum[~valid] = np.inf
    return minimum, maximum


def register(snapping, stack):
    import numpy as np

    mesh = snapping.MeshData
    target_cls = snapping.MeshTarget
    targets = snapping.Targets
    original_grow = mesh._grow
    original_near = targets._mesh_near
    query = ContextVar('axismeld_mesh_snap_query', default=None)

    def grow(data, seed, tol, stop_area=None, cap=200_000):
        if stop_area is None and cap == 200_000:
            result = _strip(data, seed, tol, snapping.FLAT_COS, np)
            if result is not None:
                return result
        return original_grow(data, seed, tol, stop_area, cap)

    def candidates(target, original, wire):
        indices = original.__get__(target, target_cls)
        current = query.get()
        if current is None or len(indices) < 512:
            return indices
        view, mouse, seen = current
        item = target, wire
        if item in seen:
            return seen[item]
        key = view.PM.tobytes(), view.half.tobytes()
        attr = '_axismeld_wire' if wire else '_axismeld_points'
        cached = getattr(target, attr, None)
        if cached is None or cached[0] != key:
            cached = key, _bounds(target, view, indices, np, wire)
            setattr(target, attr, cached)
        lo, hi = cached[1]
        # Reject only segments strictly outside the mouse square. Preserve
        # source order, uncertain projections and all ties for native ranking.
        x, y = mouse
        radius = snapping.SNAP_PX + 1.
        mask = ((lo[:, 0] <= x + radius) & (hi[:, 0] >= x - radius) &
                (lo[:, 1] <= y + radius) & (hi[:, 1] >= y - radius))
        # A lone row can switch numpy's matrix kernel and change the last bit.
        if np.count_nonzero(mask) == 1:
            mask[:2] = True
        seen[item] = indices[mask]
        return seen[item]

    def subset(original, wire):
        return property(lambda target: candidates(target, original, wire))

    def mesh_near(collection, view, mouse):
        token = query.set((view, mouse, {}))
        try:
            return original_near(collection, view, mouse)
        finally:
            query.reset(token)

    for cls, name, replacement in (
            (mesh, '_grow', grow),
            (target_cls, 'loose_e', subset(target_cls.loose_e, True)),
            (target_cls, 'loose_v', subset(target_cls.loose_v, False)),
            (targets, '_mesh_near', mesh_near)):
        stack.callback(setattr, cls, name, getattr(cls, name))
        setattr(cls, name, replacement)
