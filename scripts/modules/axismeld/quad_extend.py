# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Quad Draw extension. Discard the plan and picker together after each event."""

from math import isfinite

import bpy
from mathutils import Vector
from mathutils.kdtree import KDTree

from . import quad_geometry as geometry
from .quad_picking import cross2


class _Point:
    __slots__ = ('xy', 'co', 'vert')

    def __init__(self, xy, co, vert=None):
        self.xy, self.co, self.vert = xy, co, vert


def _guard(ok):
    if not ok:
        raise ValueError('Unsafe Quad Draw extension')


def _pairs(items):
    return zip(items, items[1:] + items[:1])


def _perp(vec):
    _guard(vec.length > 1e-4)
    return Vector((-vec.y, vec.x)).normalized()


def _join(a, b):
    # Miter, limited to twice the radius at sharp corners.
    denom = 1.0 + a.dot(b)
    _guard(denom >= 0.5)
    return (a + b) / denom


def _open(v):
    return geometry.is_open(v) and (not v.link_faces or v.is_manifold)


def _boundary(picker, seed, mode):
    """Walk the two directions of an unbranched visible boundary."""
    edges = {seed: None}
    pending = [seed]
    while pending:
        edge = pending.pop()
        _guard(not edge.hide and (edge.is_boundary or (mode == 'EDGE' and edge.is_wire)))
        for v in edge.verts:
            _guard(_open(v) and picker.visible(v))
            if mode == 'EDGE':
                continue
            if mode == 'LOOP' and (len(v.link_edges) != 3 or len(v.link_faces) != 2 or
                                   any(len(f.verts) != 4 for f in v.link_faces)):
                continue
            following = [e for e in v.link_edges if e != edge and e.is_boundary]
            _guard(len(following) == 1)
            other = following[0]
            if other not in edges:
                edges[other] = None
                pending.append(other)
    return edges


def _outside(picker, edge, delta):
    a, b = geometry.border_winding(edge)
    xy = picker.co2d
    n = _perp(xy[b] - xy[a])
    if edge.is_wire:
        return n if n.dot(delta) > 0 else -n
    loop = next(iter(edge.link_loops))
    prev, following = loop.link_loop_prev.vert, loop.link_loop_next.link_loop_next.vert
    _guard(prev in xy and following in xy)
    side = (xy[prev] - xy[a]).dot(n)
    _guard(abs(side) > 1e-4 and side * (xy[following] - xy[b]).dot(n) > 0)
    return -n if side > 0 else n


class _Build:
    def __init__(self, picker, weld):
        self.picker = picker
        self.existing = {}
        self.weld = weld
        self.tree = None
        self.faces = []
        self.projection = picker.rv3d.perspective_matrix @ picker.mw
        self.inverse = self.projection.inverted()

    def old(self, v):
        if v not in self.existing:
            self.existing[v] = _Point(self.picker.co2d[v], v.co.copy(), v)
        return self.existing[v]

    def _snap(self, xy, skip):
        picker = self.picker
        if self.tree is None:
            self.tree = KDTree(len(picker.co2d))
            for v, c in picker.co2d.items():
                if _open(v):
                    self.tree.insert(c.to_3d(), v.index)
            self.tree.balance()
        hits = self.tree.find_range(xy.to_3d(), self.weld)
        for _, index, _ in sorted(hits, key=lambda h: (h[2], h[1])):
            v = picker.bm.verts[index]
            if v not in skip and picker.visible(v):
                return self.old(v)
        return None

    def point(self, xy, origin=None, skip=()):
        region = self.picker.region
        _guard(0 <= xy.x < region.width and 0 <= xy.y < region.height)
        if origin is None or self.picker.surface.has_live:
            co = self.picker.surface.hit(xy)
        else:
            # Keep the individual depth of each existing endpoint, also in perspective.
            clip = self.projection @ origin.co.to_4d()
            clip.x = (2 * xy.x / region.width - 1) * clip.w
            clip.y = (2 * xy.y / region.height - 1) * clip.w
            local = self.inverse @ clip
            _guard(local.w > 0)
            co = local.xyz / local.w
        _guard(co is not None and all(map(isfinite, co)))
        if self.weld and self.picker.co2d:
            snap = self._snap(xy, skip)
            if snap is not None:
                return snap
        return _Point(xy, co)

    def extend(self, seed, delta, mode):
        edges = _boundary(self.picker, seed, mode)
        normals = {}
        for e in edges:
            n = _outside(self.picker, e, delta)
            if e == seed:
                distance = n.dot(delta)
                _guard(distance > 0.5)
            for v in e.verts:
                normals.setdefault(v, []).append(n)
        closed = all(len(ns) == 2 for ns in normals.values())
        _guard(mode != 'BORDER' or closed)
        rim = {}
        for v, ns in normals.items():
            offset = _join(*ns) * distance if closed else delta
            _guard(all(offset.dot(n) > 0.5 for n in ns))
            rim[v] = self.point(self.picker.co2d[v] + offset, v, normals)
        _guard(len(set(rim.values())) == len(rim))
        for e in edges:
            x, y = geometry.border_winding(e)
            self.faces.append((self.old(y), self.old(x), rim[x], rim[y]))

    def strip(self, centers, width):
        _guard(len(centers) >= 2)
        normals = [_perp(b - a) for a, b in zip(centers, centers[1:])]
        previous = None
        used = set()
        for i, center in enumerate(centers):
            if self.picker.surface.has_live:
                _guard(self.picker.surface.hit(center) is not None)
            n = normals[0] if i == 0 else normals[-1] if i == len(normals) else _join(
                normals[i - 1], normals[i])
            offset = n * (width * 0.5)
            a, b = self.point(center + offset), self.point(center - offset)
            _guard(a != b and a not in used and b not in used)
            used.update((a, b))
            if previous:
                self.faces.append((*previous, b, a))
            previous = a, b


def _check_shape(picker, face):
    # All projected corners must turn the same way. Test local orientation too:
    # depth discontinuities can fold a visually plausible face back onto itself.
    normal = geometry.poly_normal([p.co for p in face])
    _guard(normal.length_squared > 0.5)
    turns = []
    for i, p in enumerate(face):
        a, b = face[i - 1], face[(i + 1) % 4]
        turns.append(cross2(p.xy - a.xy, b.xy - p.xy))
        _guard((p.co - a.co).cross(b.co - p.co).dot(normal) > 0)
    _guard(min(turns) > 0.01 or max(turns) < -0.01)
    if picker.surface.has_live:
        for a, b in _pairs(face):
            mid = picker.surface.hit((a.xy + b.xy) * 0.5)
            _guard(mid is not None)
            # Reject jumps between separated sheets and misses over a silhouette.
            chord = picker.mw.to_3x3() @ (b.co - a.co)
            offset = picker.mw.to_3x3() @ (mid - a.co)
            _guard((offset - chord * 0.5).length <= chord.length * 0.45)
        _guard(picker.surface.hit(sum((p.xy for p in face), Vector((0, 0))) / 4) is not None)
    return normal


def _separate(face, other):
    # A common side or a common corner is allowed, overlapping interiors are not.
    for a, b in _pairs(face):
        n = _perp(b.xy - a.xy)
        inner = [(p.xy - a.xy).dot(n) for p in face]
        outer = [(p.xy - a.xy).dot(n) for p in other]
        if max(inner) <= min(outer) + 1e-4 or max(outer) <= min(inner) + 1e-4:
            return True
    return False


def _no_overlap(faces):
    bounds = [(min(p.xy.x for p in f), max(p.xy.x for p in f),
               min(p.xy.y for p in f), max(p.xy.y for p in f), f) for f in faces]
    if ((max(b[3] for b in bounds) - min(b[2] for b in bounds)) >
            (max(b[1] for b in bounds) - min(b[0] for b in bounds))):
        bounds = [(y0, y1, x0, x1, f) for x0, x1, y0, y1, f in bounds]
    active = []
    for item in sorted(bounds, key=lambda b: b[0]):
        left, _, low, high, f = item
        active = [b for b in active if b[1] > left]
        for _, _, y0, y1, g in active:
            if y0 < high and y1 > low:
                _guard(_separate(f, g) or _separate(g, f))
        active.append(item)


def _finish(build):
    picker, faces = build.picker, build.faces
    _guard(faces)
    attached = set()
    directions = set()
    arcs = set()
    for face in faces:
        _guard(len(set(face)) == 4)
        normal = _check_shape(picker, face)
        if all(p.vert is not None for p in face):
            _guard(picker.bm.faces.get(tuple(p.vert for p in face)) is None)
        for i, (a, b) in enumerate(_pairs(face)):
            _guard((a, b) not in arcs)
            arcs.add((a, b))
            if a.vert is None or b.vert is None:
                continue
            edge = picker.bm.edges.get((a.vert, b.vert))
            if edge is None:
                continue
            _guard(not edge.hide and (edge.is_wire or edge.is_boundary))
            if edge.is_boundary:
                # A welded boundary must border the new quad on its free side.
                n = _outside(picker, edge, None)
                _guard((face[i - 1].xy - a.xy).dot(n) > 0)
                directions.add(geometry.border_winding(edge)[0] == a.vert)
                attached.update((a, b))
    # Reusing an isolated border point would create disconnected face fans.
    _guard(all(not p.vert.link_faces or p in attached for p in build.existing.values()))
    _guard(len(directions) <= 1)
    _no_overlap(faces)
    if directions:
        reverse = directions.pop()
    else:
        co = faces[-1][0].co
        reverse = normal.dot(picker.surface.normal_local(co, normal)) < 0
    return tuple(f[::-1] if reverse else f for f in faces)


def _clear_corner(picker, face):
    """Clip visible mesh segments against the convex projected quad."""
    xy = picker.co2d
    corners = {p.vert for p in face if p.vert is not None}
    sides = {frozenset((a.vert, b.vert)) for a, b in _pairs(face)}
    center = sum((p.xy for p in face), Vector((0, 0))) * 0.25
    planes = []
    for a, b in _pairs(face):
        n = _perp(b.xy - a.xy)
        planes.append((a.xy, n if n.dot(center - a.xy) > 0 else -n))
    left, right = min(p.xy.x for p in face), max(p.xy.x for p in face)
    bottom, top = min(p.xy.y for p in face), max(p.xy.y for p in face)
    for v, p in xy.items():
        if (v not in corners and left <= p.x <= right and bottom <= p.y <= top and
                all((p - a).dot(n) >= -1e-4 for a, n in planes)):
            _guard(not picker.visible(v))
    for edge in picker.bm.edges:
        u, v = edge.verts
        a, b = xy.get(u), xy.get(v)
        if (a is None or b is None or edge.hide or
                (a.x < left and b.x < left) or (a.x > right and b.x > right) or
                (a.y < bottom and b.y < bottom) or (a.y > top and b.y > top)):
            continue
        if u in corners and v in corners and frozenset((u, v)) in sides:
            continue
        lo, hi = 0.0, 1.0
        for origin, n in planes:
            da, db = (a - origin).dot(n), (b - origin).dot(n)
            # Exact end contacts at an existing corner are allowed.
            if abs(da) <= 1e-4:
                da = 0.0
            if abs(db) <= 1e-4:
                db = 0.0
            if da < 0 and db < 0:
                break
            if da < 0:
                lo = max(lo, da / (da - db))
            elif db < 0:
                hi = min(hi, da / (da - db))
            if lo > hi:
                break
        else:
            if (hi == 0 and u in corners) or (lo == 1 and v in corners):
                continue
            _guard(not (picker.visible(u) and picker.visible(v)))


def _corner(picker, vertex, delta, weld):
    _guard(_open(vertex) and vertex.is_boundary)
    edges = [e for e in vertex.link_edges if e.is_boundary]
    _guard(len(edges) == 2)
    a, b = (e.other_vert(vertex) for e in edges)
    _guard(_open(a) and _open(b) and picker.visible(a) and picker.visible(b))
    _guard(picker.bm.edges.get((a, b)) is None)
    _guard(all(_outside(picker, e, delta).dot(delta) > 0.5 for e in edges))
    build = _Build(picker, weld)
    tip = build.point(picker.co2d[vertex] + delta, vertex, (a, vertex, b))
    _guard(tip.vert is None or picker.bm.edges.get((vertex, tip.vert)) is None)
    build.faces.append((build.old(a), build.old(vertex), build.old(b), tip))
    result = _finish(build)
    _clear_corner(picker, result[0])
    return result


def plan(picker, start, path, mode, width, weld):
    """Return an event-local tuple of quads, or None without editing the mesh."""
    try:
        _guard(mode in {'EDGE', 'LOOP', 'BORDER'} and path and
               isfinite(width) and width > 0 and isfinite(weld) and weld >= 0)
        radius = 12.0 * bpy.context.preferences.system.ui_scale
        edge, _ = picker.nearest_edge(start, radius)
        if mode == 'EDGE':
            vertex = picker.nearest_vert(start, radius)
            if vertex is not None and (edge is None or vertex in edge.verts):
                try:
                    return _corner(picker, vertex, path[-1] - start, weld)
                except (ArithmeticError, IndexError, ReferenceError, RuntimeError, ValueError):
                    # No mesh writes yet. Retry the original drag with a fresh build.
                    if edge is None:
                        return None
        build = _Build(picker, weld)
        if edge is not None:
            build.extend(edge, path[-1] - start, mode)
        else:
            _guard(picker.nearest_vert(start, radius) is None and picker.face_under(start) is None)
            centers = [start]
            for p in path:
                if (p - centers[-1]).length > 0.5:
                    centers.append(p)
            if len(centers) > 2 and (centers[-1] - centers[-2]).length < width * 0.25:
                centers.pop(-2)
            build.strip(centers, width)
        return _finish(build)
    except (ArithmeticError, IndexError, ReferenceError, RuntimeError, ValueError):
        return None


def preview(picker, plan):
    """Arguments for quad_preview.show, expressed in world space."""
    if not plan:
        return {}
    world = {}
    lines = {}
    for face in plan:
        for p, q in _pairs(face):
            if p not in world:
                world[p] = picker.mw @ p.co
            if (q, p) not in lines:
                lines[p, q] = None
    return dict(dots=tuple(world.values()),
                lines=tuple((world[a], world[b]) for a, b in lines),
                faces=tuple(tuple(world[p] for p in face) for face in plan))


def commit(picker, plan, material_index):
    """Only add topology. The caller owns edit-mesh refresh and operator undo."""
    if not plan:
        return False
    bm = picker.bm
    points = dict.fromkeys(p for face in plan for p in face)
    old_active = bm.faces.active
    added_verts, added_edges, added_faces = [], [], []
    try:
        for p in points:
            if p.vert is not None:
                _guard(p.vert.is_valid and p.vert.co == p.co and _open(p.vert))
                points[p] = p.vert
            else:
                v = bm.verts.new(p.co)
                added_verts.append(v)
                points[p] = v
        for quad in plan:
            verts = tuple(points[p] for p in quad)
            for pair in _pairs(verts):
                if bm.edges.get(pair) is None:
                    added_edges.append(bm.edges.new(pair))
            _guard(geometry.can_make_face(bm, verts))
            face = bm.faces.new(verts)
            added_faces.append(face)
            face.normal_update()
            face.material_index = material_index
        _guard(all(not v.link_faces or v.is_manifold for v in points.values()))
    except (ArithmeticError, IndexError, ReferenceError, RuntimeError, TypeError, ValueError):
        for face in reversed(added_faces):
            bm.faces.remove(face)
        for edge in reversed(added_edges):
            bm.edges.remove(edge)
        for v in reversed(added_verts):
            bm.verts.remove(v)
        bm.faces.active = old_active
        return False
    return True
