# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Plan a Quad Draw relax stroke without writing coordinates to the edit mesh."""

from math import isfinite

from mathutils import Vector

from . import quad_geometry


def _eligible(v):
    return (not v.hide and v.is_manifold and bool(v.link_faces) and
            not any(e.hide or e.other_vert(v).hide or e.is_wire for e in v.link_edges) and
            not any(f.hide for f in v.link_faces))


def _border(seed):
    """Keep only the continuous boundary reached from the stroke's first border hit."""
    stack = [seed]
    seen = set()
    while stack:
        v = stack.pop()
        if v.index in seen or not _eligible(v):
            continue
        edges = [e for e in v.link_edges if e.is_boundary]
        if len(edges) != 2:
            continue
        seen.add(v.index)
        stack.extend(e.other_vert(v) for e in edges)
    return frozenset(seen)


def _project(picker, co, pos=None, radius_sq=0.0):
    world = picker.mw @ co
    q = picker.rv3d.perspective_matrix @ world.to_4d()
    if not all(map(isfinite, q)) or q.w <= 1e-6 or max(map(abs, q.xyz)) > q.w:
        return None
    region = picker.region
    xy = Vector(((1.0 + q.x / q.w) * region.width * 0.5,
                 (1.0 + q.y / q.w) * region.height * 0.5))
    if pos is not None and (xy - pos).length_squared >= radius_sq:
        return None
    if picker.surface.is_visible(region, picker.rv3d, world, xy):
        return xy
    return None


def _near(picker, pos, radius, pending, selected_only, mode, border):
    # Picker.co2d is the per-event projection. Replace only moved coordinates here;
    # never change its visibility cache to mean the projected preview instead.
    radius_sq = radius * radius
    for v, xy in picker.co2d.items():
        if selected_only and not v.select:
            continue
        moved = pending.get(v.index)
        if moved is not None:
            xy = _project(picker, Vector(moved), pos, radius_sq)
            if xy is None:
                continue
        d2 = (xy - pos).length_squared
        if not d2 < radius_sq:
            continue
        if mode == 'BORDER' and (not v.is_boundary or (border is not None and v.index not in border)):
            continue
        if mode == 'INTERIOR' and v.is_boundary:
            continue
        if _eligible(v) and (moved is not None or picker.visible(v)):
            yield d2, v


def step(picker, pos, radius, strength, mode, selected_only, pending, lock):
    """Return local-coordinate tuples and a value-only lock for the next stroke sample."""
    if (mode not in {'AUTO', 'BORDER', 'INTERIOR', 'ALL'} or not isfinite(radius) or
            radius <= 0 or not 0 < strength <= 1 or
            not (0 <= pos.x < picker.region.width and 0 <= pos.y < picker.region.height)):
        return pending, lock

    kind, border = lock if lock is not None else (mode, None)
    hits = list(_near(picker, pos, radius, pending, selected_only, kind, border))
    if not hits:
        return pending, lock
    if lock is None:
        seed = min(hits, key=lambda hit: (hit[0], hit[1].index))[1]
        if kind == 'AUTO':
            kind = 'BORDER' if seed.is_boundary else 'INTERIOR'
        if kind == 'BORDER':
            border = _border(seed)
            if not border:
                return pending, None
        lock = kind, border

    weights = {}
    positions = {}
    for dist_sq, v in hits:
        if kind == 'BORDER' and v.index not in border:
            continue
        if kind == 'INTERIOR' and v.is_boundary:
            continue
        t = 1.0 - dist_sq ** 0.5 / radius
        weights[v] = t * t * (3.0 - 2.0 * t)
        if pending:
            # Include fixed neighbours moved on earlier samples, even outside this dab.
            if v.index in pending:
                positions[v] = Vector(pending[v.index])
            for edge in v.link_edges:
                other = edge.other_vert(v)
                if other.index in pending:
                    positions[other] = Vector(pending[other.index])

    result = pending.copy()
    for v, co in quad_geometry.relax_targets(weights, strength, positions).items():
        if not all(map(isfinite, co)) or co == positions.get(v, v.co):
            continue
        if picker.surface.has_live:
            co = picker.surface.project_local(co)
        if co is None or not all(map(isfinite, co)) or _project(picker, co) is None:
            continue
        if co == v.co:
            result.pop(v.index, None)
        else:
            result[v.index] = tuple(co)
    return result, lock


def preview(picker, pending):
    """Return visible world coordinates for pending vertices and their one-ring edges."""
    active, lines = [], []
    if not pending:
        return {'active': active, 'lines': lines}
    verts = picker.bm.verts
    verts.ensure_lookup_table()
    points = {}
    seen = set()

    def point(v):
        if v not in points:
            moved = pending.get(v.index)
            if moved is None:
                points[v] = picker.mw @ v.co if not v.hide and picker.visible(v) else None
            else:
                co = Vector(moved)
                points[v] = picker.mw @ co if _eligible(v) and _project(picker, co) is not None else None
        return points[v]

    for index in pending:
        if not 0 <= index < len(verts):
            continue
        v = verts[index]
        a = point(v)
        if a is None:
            continue
        active.append(a)
        for edge in v.link_edges:
            if edge.hide or edge in seen:
                continue
            seen.add(edge)
            b = point(edge.other_vert(v))
            if b is not None:
                lines.append((a, b))
    return {'active': active, 'lines': lines}
