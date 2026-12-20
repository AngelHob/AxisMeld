# SPDX-FileCopyrightText: Brandon Gutowski
# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
#
# Adapted from https://github.com/Brandon-Gutowski/blender-quad-draw
# picking.py at dca4ec418992e936b93fe20c68bc6f6d670054ca.
# AxisMeld changes, 2026-12-20: homogeneous clipping, local surface queries and screen culling.
# See release/license/spdx/GPL-3.0-or-later.txt.

"""Screen-space hit testing of the retopo mesh, with occlusion against the live surface."""

from mathutils import Vector

from . import quad_geometry as geometry


# Stop collecting horizontal crossings in pathological overlapping projections.
_FACE_LIMIT = 4096


def _pick_box(pos, radius):
    # A loose rejection only. Final distances still use mathutils float vectors.
    extent = radius + 1.0
    return pos.x - extent, pos.x + extent, pos.y - extent, pos.y + extent


def seg_param(p, a, b):
    """(t, distance) of point p against segment a-b; t is unclamped."""
    ab = b - a
    l2 = ab.length_squared
    if l2 < 1e-12:
        return 0.0, (p - a).length
    t = (p - a).dot(ab) / l2
    tc = min(max(t, 0.0), 1.0)
    return t, (p - (a + ab * tc)).length


def cross2(a, b):
    return a.x * b.y - a.y * b.x


def point_in_poly(p, pts):
    inside = False
    j = len(pts) - 1
    for i in range(len(pts)):
        a, b = pts[i], pts[j]
        if (a.y > p.y) != (b.y > p.y) and p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x:
            inside = not inside
        j = i
    return inside


class Picker:
    """Snapshot of the mesh's 2D layout for one event."""

    def __init__(self, region, rv3d, mw, bm, surface):
        self.region, self.rv3d, self.mw, self.bm, self.surface = region, rv3d, mw, bm, surface
        persp = rv3d.perspective_matrix @ mw
        hw, hh = region.width * 0.5, region.height * 0.5
        co2d = {}
        for v in bm.verts:
            if v.hide:
                continue
            q = persp @ v.co.to_4d()
            if q.w <= 1e-6 or abs(q.z) > q.w:
                continue
            co2d[v] = Vector((hw + hw * q.x / q.w, hh + hh * q.y / q.w))
        self.co2d = co2d
        self._vis = {}

    def visible(self, v):
        r = self._vis.get(v)
        if r is None:
            c = self.co2d.get(v)
            r = c is not None and self.surface.is_visible(self.region, self.rv3d, self.mw @ v.co, c)
            self._vis[v] = r
        return r

    def verts_near(self, pos, radius, pred=None):
        """Visible verts within radius, nearest first, as (dist, vert)."""
        return [(d, v) for d, v in self._sorted_candidates(pos, radius, pred) if self.visible(v)]

    def nearest_vert(self, pos, radius, pred=None):
        for _d, v in self._sorted_candidates(pos, radius, pred):
            if self.visible(v):
                return v
        return None

    def _sorted_candidates(self, pos, radius, pred):
        out = []
        left, right, bottom, top = _pick_box(pos, radius)
        for v, c in self.co2d.items():
            if not (left <= c.x <= right and bottom <= c.y <= top):
                continue
            d = (c - pos).length
            if d <= radius and (pred is None or pred(v)):
                out.append((d, v))
        out.sort(key=lambda x: x[0])
        return out

    def nearest_edge(self, pos, radius, pred=None):
        """(edge, t) of the closest visible edge beside the cursor; t runs from edge.verts[0]."""
        return self._nearest_edge(pos, radius, pred, None)

    def _nearest_edge(self, pos, radius, pred, crossings):
        co2d = self.co2d
        left, right, bottom, top = _pick_box(pos, radius)
        y = pos.y
        best = []
        for e in self.bm.edges:
            a, b = e.verts
            pa, pb = co2d.get(a), co2d.get(b)
            if pa is None or pb is None:
                continue
            ay, by = pa.y, pb.y
            # Only these edges can toggle point_in_poly. Face testing does not
            # depend on edge visibility, the search radius or the edge predicate.
            if crossings is not None and (ay > y) != (by > y):
                crossings.update(e.link_faces)
                if len(crossings) > _FACE_LIMIT:
                    crossings = None
            if ((ay < bottom and by < bottom) or (ay > top and by > top) or
                    (pa.x < left and pb.x < left) or (pa.x > right and pb.x > right) or e.hide):
                continue
            t, d = seg_param(pos, pa, pb)
            if d <= radius and 0.0 <= t <= 1.0 and (pred is None or pred(e)):
                best.append((d, t, e))
        best.sort(key=lambda x: x[0])
        for _d, t, e in best:
            if self.visible(e.verts[0]) and self.visible(e.verts[1]):
                return e, t
        return None, 0.0

    def face_under(self, pos, *, any_hit=False):
        return self._face_under(pos, self.bm.faces, any_hit)

    def _face_under(self, pos, faces, any_hit):
        co2d = self.co2d
        view_origin = None if any_hit else self.rv3d.view_matrix.inverted().translation
        best = None
        for f in faces:
            if f.hide:
                continue
            pts = [co2d.get(v) for v in f.verts]
            if any(p is None for p in pts) or not point_in_poly(pos, pts):
                continue
            if not all(self.visible(v) for v in f.verts):
                continue
            if any_hit:
                return f
            depth = (self.mw @ f.calc_center_median() - view_origin).length
            if best is None or depth < best[0]:
                best = (depth, f)
        return best[1] if best else None

    def element(self, pos, radius):
        """Most specific element under the cursor: ('VERT'|'EDGE'|'FACE', elem) or None."""
        v = self.nearest_vert(pos, radius)
        if v is not None:
            return 'VERT', v
        crossings = set()
        e, _t = self._nearest_edge(pos, radius, None, crossings)
        if e is not None:
            return 'EDGE', e
        if not crossings:
            return None
        # picker_for updates face indices in BMesh iteration order. Keep depth ties stable.
        faces = (self.bm.faces if len(crossings) > _FACE_LIMIT else
                 sorted(crossings, key=lambda face: face.index))
        f = self._face_under(pos, faces, False)
        if f is not None:
            return 'FACE', f
        return None

    def fill_candidate(self, pos, radius):
        """Verts for a Shift-click fill: (picks, border_edge) or (verts, None), or None."""
        co2d = self.co2d
        left, right, bottom, top = _pick_box(pos, radius)
        best = None
        for e in self.bm.edges:
            if e.hide or not e.is_boundary:
                continue
            a, b = e.verts
            pa, pb = co2d.get(a), co2d.get(b)
            if (pa is None or pb is None or
                    (pa.y < bottom and pb.y < bottom) or (pa.y > top and pb.y > top) or
                    (pa.x < left and pb.x < left) or (pa.x > right and pb.x > right)):
                continue
            face = e.link_faces[0]
            if face.hide:
                continue
            t, d = seg_param(pos, pa, pb)
            if d > radius or t < -0.2 or t > 1.2:
                continue
            pts = [co2d.get(x) for x in face.verts]
            if any(p is None for p in pts):
                continue
            fc = sum(pts, Vector((0.0, 0.0))) / len(pts)
            sm, sf = cross2(pb - pa, pos - pa), cross2(pb - pa, fc - pa)
            if sm * sf >= 0:
                continue  # cursor is on the side that already has a face
            if not (self.visible(a) and self.visible(b)):
                continue
            if best is None or d < best[0]:
                best = (d, e, sm)

        if best is not None:
            _d, e, sm = best
            a, b = e.verts
            pa, pb = co2d[a], co2d[b]
            ab = (pb - pa)
            ab_len = max(ab.length, 1e-6)
            picks = []
            for _dist, v in self._sorted_candidates(
                    pos, radius * 1.5, lambda v: v != a and v != b and geometry.is_open(v)):
                if not self.visible(v):
                    continue
                side = cross2(ab, co2d[v] - pa)
                if side * sm > 0 and abs(side) / ab_len > 4.0:
                    picks.append(v)
                    if len(picks) == 2:
                        break
            return (picks, e) if picks else None

        # Dot combinations are ranked by the caller after boundary candidates.
        return None
