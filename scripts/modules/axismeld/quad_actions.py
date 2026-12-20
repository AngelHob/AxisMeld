# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Plan a Quad Draw click once per event. Nothing here survives an event."""

from itertools import combinations

from mathutils import Vector

from . import quad_geometry as geo
from .quad_picking import cross2, point_in_poly


def _cycle(items):
    return tuple(zip(items, items[1:] + items[:1]))


def _closed_edges(verts, matrix):
    return [(matrix @ a.co, matrix @ b.co) for a, b in _cycle(verts)]


def _touches_hidden(element):
    return (element.hide or any(e.hide for e in element.link_edges) or
            any(f.hide for f in element.link_faces))


def _fillable(picker, verts, pos):
    if not geo.can_make_face(picker.bm, verts):
        return False
    points = [picker.co2d[v] for v in verts]
    if not point_in_poly(pos, points):
        return False
    # Require a consistent turn in screen space. Two triangles with opposing
    # normals must not pass because the aggregate normal happened to be valid.
    sides = [b - a for a, b in _cycle(points)]
    turns = [cross2(a, b) for a, b in _cycle(sides)]
    if not (min(turns) > 0.25 or max(turns) < -0.25):
        return False
    axis = geo.poly_normal([v.co for v in verts])
    edges = [b.co - a.co for a, b in _cycle(verts)]
    if any(a.cross(b).dot(axis) <= 1e-12 for a, b in _cycle(edges)):
        return False
    if len(verts) == 4:
        # Do not draw across an existing diagonal or on top of a triangle.
        for i in range(2):
            if picker.bm.edges.get((verts[i], verts[i + 2])) is not None:
                return False
    return True


def _face(picker, pos, radius):
    if picker.face_under(pos, any_hit=True) is not None:
        return None
    candidate = picker.fill_candidate(pos, radius)
    if candidate:
        picks, edge = candidate
        if edge:
            verts = geo.order_from_edge(edge, picks)
            if _fillable(picker, verts, pos):
                return verts
    # A closer unrelated dot may form an invalid face. Limit alternate
    # combinations so dense meshes don't turn hover into an exhaustive search.
    nearest = []
    for _, vert in picker._sorted_candidates(pos, radius, geo.is_open):
        if picker.visible(vert):
            nearest.append(vert)
            if len(nearest) == 6:
                break
    if len(nearest) < 3:
        return None
    normal = picker.surface.normal_local(nearest[0].co, Vector((0, 0, 1)))
    for size in (4, 3):
        for group in combinations(nearest, size):
            if size == 3 and len(nearest) > 3:
                if sum(bool(picker.bm.edges.get(pair)) for pair in _cycle(group)) < 2:
                    continue
            verts = geo.order_by_normal(group, normal)
            verts = geo.fix_winding(picker.bm, geo.orient(verts, normal))
            if _fillable(picker, verts, pos):
                return verts
    return None


def _loop(picker, pos, radius, midpoint):
    edge, t = picker.nearest_edge(pos, radius)
    if edge is None:
        return None
    a, b = edge.verts
    if midpoint:
        t = 0.5
    else:
        # Screen interpolation is not affine in local space under perspective.
        matrix = picker.rv3d.perspective_matrix @ picker.mw
        wa, wb = (matrix @ a.co.to_4d()).w, (matrix @ b.co.to_4d()).w
        if not (wa > 0 and wb > 0 and 0 < t < 1):
            return None
        t = wa * t / (wa * t + wb * (1.0 - t))
        if not 0.001 < t < 0.999:
            return None
    ring, closed = geo.edge_ring(edge, a)
    if len(ring) < 2 or len({e for e, _ in ring}) != len(ring):
        return None
    positions = []
    for item, start in ring:
        other = item.other_vert(start)
        if (_touches_hidden(start) or _touches_hidden(other) or item.hide or
                len(item.link_faces) > 2 or not item.link_faces):
            return None
        point = start.co.lerp(other.co, t)
        if picker.surface.has_live:
            point = picker.surface.project_local(point)
        if point is None:
            return None
        positions.append(point)
    excluded = geo.loop_exclusions(ring, positions, closed)
    if excluded is None:
        return None
    points = [picker.mw @ co for co in positions]
    lines = _cycle(points)
    return ('LOOP', (ring, t, positions, excluded),
            dict(active=points, lines=lines if closed else lines[:-1]))


def _erase(picker, pos, radius):
    element = picker.element(pos, radius)
    if not element:
        return None
    kind, item = element
    matrix = picker.mw
    if kind == 'VERT':
        verts = [item]
        faces = list(item.link_faces)
        edges = list(item.link_edges)
    elif kind == 'EDGE':
        if len(item.link_faces) > 2:
            return None
        edges = geo.edge_loop(item) if len(item.link_faces) == 2 else [item]
        verts = list({v for edge in edges for v in edge.verts})
        faces = [] if len(item.link_faces) == 2 else list(item.link_faces)
    else:
        verts = list(item.verts)
        edges = list(item.edges)
        faces = [item]
    if any(_touches_hidden(v) for v in verts) or any(f.hide for f in faces):
        return None
    lines = [(matrix @ e.verts[0].co, matrix @ e.verts[1].co) for e in edges]
    shapes = [tuple(matrix @ v.co for v in face.verts) for face in faces if len(face.verts) <= 4]
    return 'ERASE', (kind, item), dict(active=[matrix @ v.co for v in verts],
                                        lines=lines, faces=shapes, erase=True)


def plan(picker, pos, kind, radius, fill_radius):
    matrix = picker.mw
    if kind == 'FILL':
        verts = _face(picker, pos, fill_radius)
        if not verts:
            return None
        points = [matrix @ v.co for v in verts]
        return 'FILL', verts, dict(faces=[points], active=points, lines=_cycle(points))
    if kind in {'LOOP', 'MIDPOINT'}:
        return _loop(picker, pos, radius, kind == 'MIDPOINT')
    if kind == 'ERASE':
        return _erase(picker, pos, radius)
    element = picker.element(pos, radius)
    if element:
        category, item = element
        if category == 'VERT':
            return 'HOVER', None, dict(active=[matrix @ item.co])
        verts = list(item.verts)
        points = [matrix @ v.co for v in verts]
        return 'HOVER', None, dict(active=points, lines=_closed_edges(verts, matrix))
    if kind != 'DOT':
        return None
    point = picker.surface.hit(pos)
    if point is None:
        return None
    return 'DOT', point, dict(active=[matrix @ point])


def commit(picker, action, material):
    kind, value, _visual = action
    bm = picker.bm
    if kind == 'DOT':
        return True, bm.verts.new(value)
    if kind == 'FILL':
        face = geo.make_face(bm, value)
        if not face:
            return False, None
        face.material_index = material
    elif kind == 'LOOP':
        if not geo.insert_loop(bm, *value):
            return False, None
    elif kind == 'ERASE':
        geo.delete_element(bm, *value)
    else:
        return False, None
    return True, None
