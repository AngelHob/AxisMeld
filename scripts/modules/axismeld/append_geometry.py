# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only ordered contour planning and one-face Append to Polygon commits."""

from dataclasses import dataclass
from math import isfinite, sqrt

from mathutils import Vector
from mathutils.geometry import tessellate_polygon


@dataclass(frozen=True)
class _Plan:
    corners: tuple
    divisions: int
    planar: bool
    coords: tuple
    triangles: tuple
    indices: tuple
    shared: tuple
    normalized: tuple


_INVALID = 'Use a simple polygon without repeated points, crossings or collapsed edges'
_BOUNDARY = 'Use visible boundary vertices and start on an open edge'
_WINDING = 'Follow each shared edge opposite to its existing face'
_CHANGED = 'The append boundary changed'
_LIMIT = 'Use 3 to 256 corners, 1 to 64 divisions and at most 2048 final corners'
_EPS = 1e-7  # In a local frame scaled to the polygon extent.


def _vertex(bm, index):
    if not 0 <= index < len(bm.verts):
        raise ValueError(_BOUNDARY)
    v = bm.verts[index]
    if (v.index != index or v.hide or not v.is_boundary or not v.is_manifold or
            any(e.hide for e in v.link_edges) or any(f.hide for f in v.link_faces)):
        raise ValueError(_BOUNDARY)
    return v


def _boundary(bm, corners):
    verts = [_vertex(bm, item) if type(item) is int else None for item in corners]
    if verts[0] is None or verts[1] is None:
        raise ValueError(_BOUNDARY)
    known = [v for v in verts if v is not None]
    if len(set(known)) != len(known):
        raise ValueError(_INVALID)
    if len(known) == len(verts) and bm.faces.get(known) is not None:
        raise ValueError('This face already exists')
    shared = []
    for i, a in enumerate(verts):
        b = verts[(i + 1) % len(verts)]
        edge = bm.edges.get((a, b)) if a is not None and b is not None else None
        if edge is None:
            if i == 0:
                raise ValueError(_BOUNDARY)
            shared.append(False)
            continue
        if edge.hide or not edge.is_boundary:
            raise ValueError(_BOUNDARY)
        loop = next(iter(edge.link_loops))
        if loop.vert != b or loop.link_loop_next.vert != a:
            raise ValueError(_WINDING)
        shared.append(True)
    return verts, tuple(shared)


def _point(item):
    if (not isinstance(item, tuple) or len(item) != 3 or
            any(type(n) not in (int, float) for n in item)):
        raise ValueError(_INVALID)
    return Vector(item)


def _turn(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _simple(points):
    # Include endpoint contact and overlapping collinear segments. Adjacent edges
    # may be collinear only if the chain continues forward.
    n = len(points)
    for i, a in enumerate(points):
        b, prev = points[(i + 1) % n], points[i - 1]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = sqrt(dx * dx + dy * dy)
        if length <= _EPS or (abs(_turn(a, b, prev)) <= _EPS * length and
                              dx * (prev[0] - a[0]) + dy * (prev[1] - a[1]) >= 0):
            raise ValueError(_INVALID)
        x0, x1 = min(a[0], b[0]) - _EPS, max(a[0], b[0]) + _EPS
        y0, y1 = min(a[1], b[1]) - _EPS, max(a[1], b[1]) + _EPS
        for j in range(i + 2, n - (i == 0)):
            c, d = points[j], points[(j + 1) % n]
            if (max(c[0], d[0]) < x0 or min(c[0], d[0]) > x1 or
                    max(c[1], d[1]) < y0 or min(c[1], d[1]) > y1):
                continue
            u, v = _turn(a, b, c), _turn(a, b, d)
            if min(u, v) > _EPS * length or max(u, v) < -_EPS * length:
                continue
            u, v = _turn(c, d, a), _turn(c, d, b)
            tol = _EPS * sqrt((d[0] - c[0]) ** 2 + (d[1] - c[1]) ** 2)
            if min(u, v) <= tol and max(u, v) >= -tol:
                raise ValueError(_INVALID)


def can_constrain(positions):
    """Match the commit tolerance before enabling a planar constraint mid-stroke."""
    if len(positions) <= 3:
        return True
    try:
        _plane([Vector(point) for point in positions], True)
        return True
    except ValueError:
        return False


def _plane(points, planar):
    if not all(isfinite(c) for p in points for c in p):
        raise ValueError(_INVALID)
    offsets = [p - points[0] for p in points]
    extent = max(p.length for p in offsets)
    if not isfinite(extent) or extent <= 0:
        raise ValueError(_INVALID)
    local = [p / extent for p in offsets]
    axis = sum((local[i - 1].cross(p) for i, p in enumerate(local)), Vector())
    if not axis.length > _EPS:
        raise ValueError(_INVALID)
    axis.normalize()
    if planar and any(abs(p.dot(axis)) > 1e-5 for p in local):
        raise ValueError('Keep the corners coplanar or disable Keep New Faces Planar')
    return axis, local, extent


def _project(points, planar):
    axis, local, extent = _plane(points, planar)
    y = axis.cross(local[1]).normalized()
    x = y.cross(axis)
    flat = [(p.dot(x), p.dot(y)) for p in local]
    _simple(flat)
    return flat, extent


def _preview(points, flat):
    triangles = []
    area = 0.0
    for i, j, k in tessellate_polygon([flat]):
        if not all(0 <= index < len(points) for index in (i, j, k)):
            raise ValueError(_INVALID)
        signed = _turn(flat[i], flat[j], flat[k])
        if signed == 0:
            continue
        if signed < 0:
            j, k = k, j
        triangles.append(tuple(tuple(points[index]) for index in (i, j, k)))
        area += abs(signed)
    polygon_area = sum(_turn((0, 0), flat[i - 1], p) for i, p in enumerate(flat))
    if not triangles or abs(area - polygon_area) > max(1e-10, polygon_area * 1e-5):
        raise ValueError(_INVALID)
    return tuple(triangles)

def prepare(bm, corners, *, divisions=1, planar=True):
    """Plan using the caller's current vertex indices, without changing Edit Mode data."""
    if (not isinstance(corners, (tuple, list)) or not 3 <= len(corners) <= 256 or
            type(divisions) is not int or not 1 <= divisions <= 64):
        raise ValueError(_LIMIT)
    corners = tuple(corners)
    try:
        verts, shared = _boundary(bm, corners)
        if sum(1 if old else divisions for old in shared) > 2048:
            raise ValueError(_LIMIT)
        points = [v.co.copy() if v is not None else _point(c) for v, c in zip(verts, corners)]
        flat, extent = _project(points, planar)
        triangles = _preview(points, flat)
        # Reject a duplicate of the adjoining face even if some corners were
        # supplied as new positions instead of snapping to their existing IDs.
        original = next(iter(bm.edges.get(verts[:2]).link_faces))
        if len(original.verts) == len(points) and {tuple(v.co) for v in original.verts} == {
                tuple(p) for p in points}:
            raise ValueError('This face already exists')

        u0, v0 = map(min, zip(*flat))
        size = max(max(p[0] for p in flat) - u0, max(p[1] for p in flat) - v0)
        coords, indices, normalized = [], [], []
        for i, p in enumerate(points):
            j = (i + 1) % len(points)
            count = 1 if shared[i] else divisions
            for step in range(count):
                t = step / count
                co = p if not step else p.lerp(points[j], t)
                if not all(map(isfinite, co)):
                    raise ValueError(_INVALID)
                coords.append(tuple(co))
                indices.append(corners[i] if not step and verts[i] is not None else None)
                u, v = flat[i]
                normalized.append(((u - u0 + (flat[j][0] - u) * t) / size,
                                   (v - v0 + (flat[j][1] - v) * t) / size))
        if (len(set(coords)) != len(coords) or
                any((Vector(p) - Vector(coords[i - 1])).length <= extent * _EPS
                    for i, p in enumerate(coords))):
            raise ValueError(_INVALID)
        return _Plan(corners, divisions, bool(planar), tuple(coords), triangles, tuple(indices),
                     shared, tuple(normalized))
    except (IndexError, ReferenceError, RuntimeError, TypeError, ArithmeticError) as exc:
        raise ValueError(_INVALID) from exc


def _unitize(n):
    if n == 3:
        return ((0.0, 0.0), (1.0, 0.0), (0.5, sqrt(3.0) * 0.5))
    border = ((0, 0), (1, 0), (1, 1), (0, 1))
    result = []
    for i, (u, v) in enumerate(border):
        a, b = border[(i + 1) % 4]
        count = (i + 1) * n // 4 - i * n // 4
        result.extend((u + (a - u) * j / count, v + (b - v) * j / count) for j in range(count))
    return tuple(result)


def commit(bm, plan, material_index, uv_mode):
    """Use only the requested material slot and existing active UV layer of the new face."""
    if type(material_index) is not int or not 0 <= material_index <= 32766:
        raise ValueError('Invalid append material slot')
    if uv_mode not in ('NONE', 'NORMALIZE', 'UNITIZE'):
        raise ValueError('Unknown append UV mode')
    if prepare(bm, plan.corners, divisions=plan.divisions, planar=plan.planar) != plan:
        raise ValueError(_CHANGED)
    uv = bm.loops.layers.uv.active if uv_mode != 'NONE' else None
    values = _unitize(len(plan.coords)) if uv is not None and uv_mode == 'UNITIZE' else plan.normalized

    # Resolve every old index before verts.new invalidates the lookup table.
    verts = [bm.verts[i] if i is not None else None for i in plan.indices]
    added = []
    face = None
    missing = []
    try:
        for i, v in enumerate(verts):
            if v is None:
                verts[i] = bm.verts.new(plan.coords[i])
                added.append(verts[i])
        missing = [(verts[i - 1], v) for i, v in enumerate(verts)
                   if bm.edges.get((verts[i - 1], v)) is None]
        face = bm.faces.new(verts)
        face.normal_update()
        face.material_index = material_index
        if uv is not None:
            mapping = dict(zip(verts, values))
            for loop in face.loops:
                loop[uv].uv = mapping[loop.vert]
        return face
    except Exception as exc:
        if face is not None and face.is_valid:
            bm.faces.remove(face)
        for a, b in missing:
            if not a.is_valid or not b.is_valid:
                continue
            edge = bm.edges.get((a, b))
            if edge is not None and edge.is_wire:
                bm.edges.remove(edge)
        for v in reversed(added):
            if v.is_valid and not v.link_edges and not v.link_faces:
                bm.verts.remove(v)
        raise ValueError('Could not append the polygon') from exc
