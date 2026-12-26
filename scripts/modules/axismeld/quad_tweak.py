# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Event-local Quad Draw tweaks. The caller owns source checks, refresh and undo."""

from collections import namedtuple
from math import isfinite

from mathutils import Vector

from . import quad_geometry as geometry, quad_soft


_Plan = namedtuple('_Plan', 'source moves face weld_index face_size', defaults=(None,))


def _exposed(v):
    return (not v.hide and not any(e.hide or e.other_vert(v).hide for e in v.link_edges) and
            not any(f.hide or any(p.hide for p in f.verts) for f in v.link_faces))


def _safe_weld(a, b):
    if a == b or not all(_exposed(v) and geometry.is_open(v) for v in (a, b)):
        return False
    # Joining unrelated face fans at a single vertex creates a bow tie. A loose
    # dot can attach to a border; two wire ends can join without merging edges.
    if any(v.link_faces and not v.is_manifold for v in (a, b)):
        return False
    if not a.link_edges or not b.link_edges:
        return True
    if not (a.is_wire and b.is_wire and len(a.link_edges) == len(b.link_edges) == 1):
        return False
    left = a.link_edges[0].other_vert(a)
    right = b.link_edges[0].other_vert(b)
    return left != b and left != right


def _pick(picker, start, radius, loop):
    if loop:
        edge, _ = picker.nearest_edge(start, radius)
        if not edge or not edge.is_manifold or not edge.is_contiguous:
            return None
        edges = geometry.edge_loop(edge)
        if any(not e.is_manifold or not e.is_contiguous or e.hide for e in edges):
            return None
        group = tuple(dict.fromkeys(v for e in edges for v in e.verts))
        return 'LOOP', group, (edge.verts[0].co + edge.verts[1].co) * 0.5

    hit = picker.element(start, radius)
    if hit is None:
        return None
    kind, item = hit
    if kind == 'VERT':
        return kind, (item,), item.co
    if kind == 'FACE' and len(item.verts) not in (3, 4):
        return None
    group = tuple(item.verts)
    return kind, group, sum((v.co for v in group), Vector()) / len(group)


def _valid_shape(coords):
    # Compare every touched face against its original winding, including each
    # corner of a quad. Reject the entire sample if one corner folds over.
    faces = set()
    for v, co in coords.items():
        for edge in v.link_edges:
            other = edge.other_vert(v)
            before = (v.co - other.co).length_squared
            after = (co - coords.get(other, other.co)).length_squared
            if not before > 0 or not after > before * 1e-10:
                return False
        faces.update(v.link_faces)
    for face in faces:
        if len(face.verts) not in (3, 4) or any(edge.hide for edge in face.edges):
            return False
        original = [v.co for v in face.verts]
        moved = [coords.get(v, v.co) for v in face.verts]
        normal = geometry.poly_normal(original)
        if not normal.dot(geometry.poly_normal(moved)) > 0:
            return False
        for i, a in enumerate(moved):
            b, c = moved[i - 1], moved[(i + 1) % len(moved)]
            u, v = c - a, b - a
            if not u.cross(v).dot(normal) > u.length * v.length * 1e-6:
                return False
    return True


def _translate(picker, group, anchor, delta):
    if picker.surface.has_live:
        return {v: picker.surface.hit(picker.co2d[v] + delta) for v in group}

    # Undo only the clip-space displacement at the anchor's W. A common
    # translation preserves the depth differences of all vertices in the loop.
    matrix = picker.rv3d.perspective_matrix @ picker.mw
    w = (matrix @ anchor.to_4d()).w
    if not w > 1e-6:
        return None
    offset = Vector((2.0 * w * delta.x / picker.region.width,
                     2.0 * w * delta.y / picker.region.height, 0.0, 0.0))
    try:
        shift = (matrix.inverted() @ offset).xyz
    except ValueError:
        return None
    return {v: v.co + shift for v in group}


def _screen(picker, co):
    if co is None or not all(map(isfinite, co)):
        return None
    world = picker.mw @ co
    q = picker.rv3d.perspective_matrix @ world.to_4d()
    if not all(map(isfinite, q)) or q.w <= 1e-6 or max(map(abs, q.xyz)) > q.w:
        return None
    region = picker.region
    xy = Vector(((1.0 + q.x / q.w) * region.width * 0.5,
                 (1.0 + q.y / q.w) * region.height * 0.5))
    return xy if picker.surface.is_visible(region, picker.rv3d, world, xy) else None


def _eligible(picker, v):
    return (v.index >= 0 and _exposed(v) and picker.visible(v) and
            (not v.link_faces or v.is_manifold))


def freeze(context, picker, start, radius, loop=False):
    if not context.tool_settings.use_proportional_edit:
        return None
    return quad_soft.freeze(context, picker, _pick(picker, start, radius, loop),
                            lambda v: _eligible(picker, v))


def plan(picker, start, end, pick_radius, weld, loop=False, *, soft=None):
    """Hard tweaks re-pick. A soft drag resolves only the frozen press."""
    if (not all(map(isfinite, (*start, *end, pick_radius, weld))) or pick_radius < 0 or weld < 0 or
            any(not (0 <= p.x < picker.region.width and 0 <= p.y < picker.region.height)
                for p in (start, end)) or start == end):
        return None
    face_size = None
    if soft is not None:
        if not soft:
            return None
        kind = soft.kind
        weld = 0
        face_size = len(soft.group)
        coords = quad_soft.coordinates(picker, soft, _translate, end - start, lambda v: _eligible(picker, v))
    else:
        hit = _pick(picker, start, pick_radius, loop)
        if not hit:
            return None
        kind, group, anchor = hit
        if not all(_eligible(picker, v) for v in group):
            return None
        coords = _translate(picker, group, anchor, end - start)
    if not coords:
        return None
    screen = {v: _screen(picker, co) for v, co in coords.items()}
    if any(p is None for p in screen.values()):
        return None
    target = None
    if kind == 'VERT' and weld > 0:
        v = group[0]
        other = picker.nearest_vert(screen[v], weld, pred=lambda candidate: candidate != v)
        if other and other.index >= 0 and _safe_weld(v, other):
            target = other.index
            coords[v] = other.co.copy()
    if target is None and all(co == v.co for v, co in coords.items()):
        return None
    if not _valid_shape(coords):
        return None
    moves = tuple((v.index, tuple(v.co), tuple(co)) for v, co in coords.items())
    return _Plan(picker.surface.identity, moves, kind == 'FACE', target, face_size)


def _resolve(picker, plan):
    if plan is None or plan.source != picker.surface.identity:
        return None
    verts = picker.bm.verts
    verts.ensure_lookup_table()
    coords = {}
    for index, old, new in plan.moves:
        if not 0 <= index < len(verts):
            return None
        v = verts[index]
        if v.index != index or tuple(v.co) != old or not _exposed(v) or not picker.visible(v):
            return None
        coords[v] = Vector(new)
    return coords


def preview(picker, plan):
    """Show the moved geometry and neighbouring edges once per edge."""
    coords = _resolve(picker, plan)
    if not coords:
        return {}
    world = {v: picker.mw @ co for v, co in coords.items()}
    lines = []
    seen = set()
    for v, point in world.items():
        for edge in v.link_edges:
            if edge in seen or edge.hide:
                continue
            seen.add(edge)
            other = edge.other_vert(v)
            if other in world:
                lines.append((point, world[other]))
            elif picker.visible(other):
                lines.append((point, picker.mw @ other.co))
    points = list(world.values())
    return dict(active=points, lines=lines, faces=[points[:plan.face_size]] if plan.face else [])


def commit(picker, plan):
    """Apply only the newly computed release plan. The caller updates the edit mesh."""
    coords = _resolve(picker, plan)
    if not coords or not _valid_shape(coords):
        return False
    if plan.weld_index is not None:
        verts = picker.bm.verts
        if len(coords) != 1 or not 0 <= plan.weld_index < len(verts):
            return False
        source = next(iter(coords))
        target = verts[plan.weld_index]
        if (target.index != plan.weld_index or tuple(target.co) != tuple(coords[source]) or
                not picker.visible(target) or not _safe_weld(source, target)):
            return False
        geometry.weld(picker.bm, {source: target})
        return True

    original = {v: v.co.copy() for v in coords}
    try:
        for v, co in coords.items():
            v.co = co
    except (ReferenceError, RuntimeError, TypeError, ValueError):
        for v, co in original.items():
            if v.is_valid:
                v.co = co
        return False
    return True
