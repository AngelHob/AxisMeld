# SPDX-FileCopyrightText: Brandon Gutowski
# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Adapted from https://github.com/Brandon-Gutowski/blender-quad-draw
# geometry.py at dca4ec418992e936b93fe20c68bc6f6d670054ca.
# AxisMeld changes, 2026-12-20: skip hidden geometry and separate planning from edits.
# See release/license/spdx/GPL-3.0-or-later.txt.

"""bmesh operations for Quad Draw. All coordinates are in the retopo object's local space.

`project` arguments are callables mapping a local Vector onto the live surface.
"""

import math

import bmesh
from mathutils import Vector

CORNER_ANGLE = math.radians(135.0)  # border verts sharper than this are pinned while relaxing


def is_open(v):
    """A vert a new face may use: a loose dot, wire vert, or on the mesh border."""
    return (not v.hide and (not v.link_faces or v.is_boundary) and
            not any(edge.hide for edge in v.link_edges) and not any(face.hide for face in v.link_faces))


def poly_normal(cos):
    n = Vector()
    for i, a in enumerate(cos):
        b = cos[(i + 1) % len(cos)]
        n.x += (a.y - b.y) * (a.z + b.z)
        n.y += (a.z - b.z) * (a.x + b.x)
        n.z += (a.x - b.x) * (a.y + b.y)
    return n.normalized() if n.length > 1e-12 else n


# --- face filling ------------------------------------------------------------

def order_by_normal(verts, normal):
    """Sort verts counter-clockwise around `normal` so the face points along it."""
    c = sum((v.co for v in verts), Vector()) / len(verts)
    n = normal.normalized()
    u = verts[0].co - c
    u -= n * u.dot(n)
    if u.length < 1e-12:
        return list(verts)
    u.normalize()
    w = n.cross(u)
    return sorted(verts, key=lambda v: math.atan2((v.co - c).dot(w), (v.co - c).dot(u)))


def fix_winding(bm, verts):
    """Reverse `verts` if that agrees better with the winding of adjacent faces."""
    keep = rev = 0
    n = len(verts)
    for i in range(n):
        a, b = verts[i], verts[(i + 1) % n]
        e = bm.edges.get((a, b))
        if e is None:
            continue
        for f in e.link_faces:
            for l in f.loops:
                if l.edge == e:
                    if l.vert == a:
                        rev += 1
                    else:
                        keep += 1
    return list(reversed(verts)) if rev > keep else list(verts)


def orient(verts, normal):
    """Reverse `verts` if their polygon faces away from `normal`."""
    if poly_normal([v.co for v in verts]).dot(normal) < 0:
        return list(reversed(verts))
    return list(verts)


def border_winding(edge):
    """(x, y) such that the existing face on `edge` runs x->y (new faces must run y->x)."""
    x, y = edge.verts
    if edge.link_faces:
        l = next(l for l in edge.link_faces[0].loops if l.edge == edge)
        x, y = l.vert, l.link_loop_next.vert
    return x, y


def order_from_edge(edge, picks):
    """Face verts for filling off a border edge with 1 or 2 picked verts."""
    x, y = border_winding(edge)
    if len(picks) == 1:
        return [y, x, picks[0]]
    p, q = picks
    if (x.co - p.co).length + (y.co - q.co).length > (x.co - q.co).length + (y.co - p.co).length:
        p, q = q, p
    return [y, x, p, q]


def can_make_face(bm, verts):
    if len(verts) not in {3, 4} or len(set(verts)) != len(verts) or not all(map(is_open, verts)):
        return False
    if bm.faces.get(verts) is not None:
        return False
    n = len(verts)
    for i in range(n):
        e = bm.edges.get((verts[i], verts[(i + 1) % n]))
        if e is not None and (e.hide or len(e.link_faces) >= 2 or
                              any(loop.vert == verts[i] for loop in e.link_loops)):
            return False
    return True


def make_face(bm, verts):
    if not can_make_face(bm, verts):
        return None
    f = bm.faces.new(verts)
    f.normal_update()
    return f


# --- extend ------------------------------------------------------------------

def weld(bm, targetmap):
    """Merge each key vert into its value vert."""
    targetmap = {a: b for a, b in targetmap.items() if a.is_valid and b.is_valid and a != b}
    if targetmap:
        bmesh.ops.weld_verts(bm, targetmap=targetmap)


# --- edge rings & loops --------------------------------------------------------

def edge_ring(edge, start):
    """Edges crossed by a loop cut through `edge`, as ordered (edge, side_vert) pairs.

    side_vert is the end of each ring edge on the same side as `start`.
    Returns (ring, closed).
    """
    faces = list(edge.link_faces)
    if (edge.hide or any(f.hide for f in faces) or not faces or len(faces) > 2 or
            any(v.hide for v in edge.verts)):
        return [], False

    def walk(face):
        out = []
        e, s = edge, start
        seen = {edge}
        while face is not None and len(face.verts) == 4 and not face.hide:
            l = next((l for l in face.loops if l.edge == e), None)
            if l is None:
                break
            o = l.link_loop_next.link_loop_next
            ns = o.link_loop_next.vert if l.vert == s else o.vert
            ne = o.edge
            if ne == edge:
                return out, True
            if (ne in seen or ne.hide or len(ne.link_faces) > 2 or
                    any(f.hide for f in ne.link_faces) or any(v.hide for v in ne.verts)):
                break
            seen.add(ne)
            out.append((ne, ns))
            others = [f for f in ne.link_faces if f != face]
            face = others[0] if len(others) == 1 else None
            e, s = ne, ns
        return out, False

    fwd, closed = walk(faces[0])
    if closed:
        return [(edge, start)] + fwd, True
    back = walk(faces[1])[0] if len(faces) == 2 else []
    return list(reversed(back)) + [(edge, start)] + fwd, False


def _cut_quad(points, axis):
    """Both children must turn consistently around the original face normal."""
    sides = tuple(points[i] - points[i - 1] for i in range(4))
    for i, side in enumerate(sides):
        before = sides[i - 1]
        if not before.cross(side).dot(axis) > 1e-7 * before.length * side.length:
            return False
    return True


def loop_exclusions(ring, coordinates, closed):
    """None rejects the whole cut. End caps can be split once, but never connected."""
    count = len(ring)
    if (count < (3 if closed else 2) or len(coordinates) != count or
            len({edge for edge, _ in ring}) != count):
        return None
    crossed = {}
    for i, ((edge, start), co) in enumerate(zip(ring, coordinates)):
        if (not edge.is_valid or edge.hide or start not in edge.verts or
                not (edge.is_boundary or (edge.is_manifold and edge.is_contiguous)) or
                co is None or not all(map(math.isfinite, co))):
            return None
        a, b = edge.verts
        if any(v.hide or any(e.hide for e in v.link_edges) or any(f.hide for f in v.link_faces)
               for v in (a, b)):
            return None
        delta = b.co - a.co
        # Projection onto another sheet can land back on or past an existing endpoint.
        if (not 0.0 < (co - a.co).dot(delta) < delta.length_squared or
                min((co - a.co).length_squared, (co - b.co).length_squared) <= 1e-16):
            return None
        for face in edge.link_faces:
            crossed.setdefault(face, []).append(i)

    pending = {(i, i + 1) for i in range(count - 1)}
    if closed:
        pending.add((0, count - 1))
    excluded = set()
    for face, cuts in crossed.items():
        if face.hide or any(v.hide for v in face.verts) or any(e.hide for e in face.edges):
            return None
        if len(cuts) == 1:
            # A hidden or non-manifold continuation must not truncate the preview.
            if closed or cuts[0] not in (0, count - 1) or len(face.verts) == 4:
                return None
            i = cuts[0]
            loop = next(l for l in face.loops if l.edge == ring[i][0])
            a, b = loop.vert.co, loop.link_loop_next.vert.co
            left = a - loop.link_loop_prev.vert.co
            right = loop.link_loop_next.link_loop_next.vert.co - b
            p = coordinates[i]
            if (not left.cross(b - a).dot(left.cross(p - a)) > 0 or
                    not (b - a).cross(right).dot((b - p).cross(right)) > 0):
                return None
            excluded.add(face)
            continue
        pair = tuple(cuts)
        if len(face.verts) != 4 or pair not in pending:
            return None
        pending.remove(pair)
        i, j = pair
        edge, start = ring[i]
        other, opposite = ring[j]
        loop = next(l for l in face.loops if l.edge == edge)
        across = loop.link_loop_next.link_loop_next
        if across.edge != other or (loop.vert == start) == (across.vert == opposite):
            return None
        a, b = loop.vert.co, loop.link_loop_next.vert.co
        c, d = across.vert.co, across.link_loop_next.vert.co
        p, q = coordinates[i], coordinates[j]
        axis = (c - a).cross(d - b).normalized()
        if (not _cut_quad((a, b, c, d), axis) or not _cut_quad((a, p, q, d), axis) or
                not _cut_quad((p, b, c, q), axis)):
            return None
    return None if pending else excluded


def insert_loop(bm, ring, t, coordinates, excluded):
    """Use the exact preflighted ring, direction and projected positions."""
    if len(ring) < 2 or not 0.0 < t < 1.0 or any(not edge.is_valid for edge, _ in ring):
        return []
    closed = len(ring) > 2 and bool(set(ring[0][0].link_faces).intersection(ring[-1][0].link_faces))
    if loop_exclusions(ring, coordinates, closed) != set(excluded):
        return []
    # Single cuts interpolate from BMEdge.v1, including each side's distinct loop data.
    ends = [(edge, *edge.verts) for edge, _ in ring]
    factors = {edge: t if edge.verts[0] == start else 1.0 - t for edge, start in ring}
    result = bmesh.ops.subdivide_edges(bm, edges=list(factors), cuts=1, edge_percents=factors,
                                       use_single_edge=False, use_grid_fill=False)
    # BM_edge_split retains the v2 half. BMO output order is unrelated to the walk.
    created = {v for v in result['geom_split'] if isinstance(v, bmesh.types.BMVert)}
    new = [edge.other_vert(b) for edge, _, b in ends]
    if (len(created) != len(ring) or set(new) != created or
            any(bm.edges.get((a, v)) is None for (_, a, _), v in zip(ends, new)) or
            any(bm.edges.get((new[i - 1], new[i])) is None
                for i in range(0 if closed else 1, len(new)))):
        raise RuntimeError('Quad Draw could not complete the edge ring')
    for vert, target in zip(new, coordinates):
        vert.co = target
    return new


def edge_loop(edge):
    """The edge loop running through an interior edge (stops at poles and borders)."""
    if len(edge.link_faces) != 2:
        return [edge]
    edges = [edge]
    seen = {edge}
    for l in edge.link_loops:
        while True:
            v = l.link_loop_next.vert
            if (v.is_boundary or v.hide or len(v.link_edges) != 4 or
                    any(f.hide or len(f.verts) != 4 for f in v.link_faces)):
                break
            l = l.link_loop_next.link_loop_radial_next.link_loop_next
            e = l.edge
            if e in seen or e.hide or len(e.link_faces) != 2:
                break
            seen.add(e)
            edges.append(e)
    return edges


# --- delete / relax ----------------------------------------------------------

def delete_element(bm, kind, elem):
    if kind == 'VERT':
        bmesh.ops.delete(bm, geom=[elem], context='VERTS')
    elif kind == 'EDGE':
        if len(elem.link_faces) == 2:
            bmesh.ops.dissolve_edges(bm, edges=edge_loop(elem), use_verts=True, use_face_split=False)
        else:
            bmesh.ops.delete(bm, geom=[elem], context='EDGES')
    elif kind == 'FACE':
        bmesh.ops.delete(bm, geom=[elem], context='FACES')


def relax_targets(weights, strength, positions=None):
    """Laplacian smoothing of verts in `weights` ({vert: 0..1}); border verts slide along the border."""
    new = {}
    positions = positions or {}
    for v, w in weights.items():
        if (not v.link_edges or v.hide or any(e.hide for e in v.link_edges) or
                any(f.hide for f in v.link_faces)):
            continue
        if v.is_boundary or v.is_wire:
            nbrs = [e.other_vert(v) for e in v.link_edges if e.is_boundary or e.is_wire]
            if len(nbrs) != 2:
                continue
            a, b = nbrs[0].co - v.co, nbrs[1].co - v.co
            if a.length < 1e-12 or b.length < 1e-12 or a.angle(b) < CORNER_ANGLE:
                continue
        else:
            nbrs = [e.other_vert(v) for e in v.link_edges]
        avg = sum((positions.get(n, n.co) for n in nbrs), Vector()) / len(nbrs)
        new[v] = positions.get(v, v.co).lerp(avg, min(1.0, w * strength))
    return new
