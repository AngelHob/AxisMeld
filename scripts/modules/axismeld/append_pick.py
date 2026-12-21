# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-event boundary picking and placement for Append to Polygon."""

from math import ceil, isfinite

from mathutils import Quaternion, Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import intersect_line_plane

from .context_view import camera_hidden


def _finite(point):
    return all(map(isfinite, point))


def _boundary(edge):
    if edge is None or edge.hide or not edge.is_boundary:
        return None
    loop = edge.link_loops[0]
    a, b = loop.link_loop_next.vert, loop.vert
    if loop.face.hide or a.hide or b.hide or not (a.co - b.co).length_squared:
        return None
    return a, b


def _clip(a, b):
    """Interval of the segment inside the homogeneous view volume."""
    lo, hi = 0.0, 1.0
    for i in range(3):
        for sign in (-1, 1):
            u, v = a.w + sign * a[i], b.w + sign * b[i]
            if u < 0:
                if v < 0:
                    return None
                lo = max(lo, u / (u - v))
            elif v < 0:
                hi = min(hi, u / (u - v))
            if lo >= hi:
                return None
    return lo, hi


def _at(a, b, wa, wb, t):
    # Convert a screen-space parameter to an affine parameter before interpolation.
    return a.lerp(b, t * wa / ((1.0 - t) * wb + t * wa))


class Picker:
    """Use only during this event. The caller owns edit indices and lookup tables."""

    def __init__(self, context, obj, bm):
        self._context, self._obj, self._bm = context, obj, bm
        self._view = context.space_data
        rv, region = context.region_data, context.region
        self._hw, self._hh = region.width * 0.5, region.height * 0.5
        self._scale = context.preferences.system.ui_scale
        shading = self._view.shading
        self._xray = (shading.show_xray_wireframe and shading.xray_alpha_wireframe < 1.0
                      if shading.type == 'WIREFRAME' else
                      shading.type == 'SOLID' and shading.show_xray and shading.xray_alpha < 1.0)
        self._graph = None
        self._segments = None
        self._borders = None
        self._mw = obj.matrix_world.copy()
        self._project = rv.perspective_matrix @ self._mw
        self._depth = (rv.view_matrix @ self._mw)[2].copy()
        self._up = rv.view_matrix[2].xyz
        self._ready = False
        if not rv.use_clip_planes and self._hw > 0 and self._hh > 0:
            try:
                self._local = self._mw.inverted()
                self._inverse = rv.perspective_matrix.inverted()
                self._ready = True
            except ValueError:
                pass

    def _pixel(self, q):
        return Vector((self._hw * (1.0 + q.x / q.w), self._hh * (1.0 + q.y / q.w)))

    def screen(self, co):
        if not self._ready:
            return None
        q = self._project @ Vector(co).to_4d()
        if not _finite(q) or q.w <= 0 or max(map(abs, q.xyz)) > q.w:
            return None
        return self._pixel(q)

    def _inside(self, mouse):
        return self._ready and 0 <= mouse.x < 2 * self._hw and 0 <= mouse.y < 2 * self._hh

    def _unproject(self, pixel, z):
        q = self._inverse @ Vector((pixel.x / self._hw - 1, pixel.y / self._hh - 1, z, 1))
        if q.w > 0 and _finite(q):
            return q.xyz / q.w
        return None

    def _edges(self):
        if self._segments is not None:
            return self._segments
        self._segments = []
        if not self._ready:
            return self._segments
        for edge in self._bm.edges:
            pair = _boundary(edge)
            if pair is None:
                continue
            a, b = pair
            u, v = self._project @ a.co.to_4d(), self._project @ b.co.to_4d()
            if not _finite(u) or not _finite(v):
                continue
            span = _clip(u, v)
            if span is None:
                continue
            lo, hi = span
            p, q = u.lerp(v, lo), u.lerp(v, hi)
            if min(p.w, q.w) <= 0:
                continue
            self._segments.append(((a.index, b.index), a.co.lerp(b.co, lo), a.co.lerp(b.co, hi),
                                   self._pixel(p), self._pixel(q), p.w, q.w))
        return self._segments

    def _prepare_depth(self):
        if self._graph is None:
            self._graph = self._context.evaluated_depsgraph_get()
            # An evaluated Edit Mode wrapper can report faces without owning a
            # polygon offset array. Pick the cage we drew, using its own face IDs.
            self._tree = BVHTree.FromBMesh(self._bm)
            self._others = not self._obj.show_in_front and any(
                ob != self._obj and (ob.is_instancer or ob.type in {'MESH', 'CURVE', 'SURFACE', 'FONT', 'META'})
                and ob.display_type not in {'BOUNDS', 'WIRE'} and not camera_hidden(self._context, ob)
                for ob in self._context.visible_objects)

    def _visible(self, point, pixel):
        if self._xray:
            return True
        near = self._unproject(pixel, -1.0)
        if near is None:
            return False
        try:
            self._prepare_depth()
            # Cast toward the eye to avoid cancellation at large orthographic clip distances.
            end = self._local @ near
            if not self._clear(point, end, False):
                return False
            return not self._others or self._clear(self._mw @ point, near, True)
        except (ArithmeticError, RuntimeError, ValueError, ReferenceError):
            return False

    def _clear(self, point, end, scene):
        delta = end - point
        if not _finite(delta):
            return False
        direction = delta.normalized()
        eps = max(1e-7, max(map(abs, point)) * 1e-6)
        start = point + direction * eps
        # Scene rays can encounter a locally excluded object or an edit face already
        # checked above. Continue only past known non-blockers, with a bounded retry.
        for _ in range(32):
            distance = (end - start).dot(direction)
            if distance <= eps:
                return True
            if scene:
                hit, pos, _, _, ob, _ = self._context.scene.ray_cast(
                    self._graph, start, direction, distance=distance)
                if not hit:
                    return True
                if ob != self._obj and ob and ob.display_type not in {'BOUNDS', 'WIRE'} and (
                        ob.visible_get(view_layer=self._context.view_layer, viewport=self._view)
                        and not camera_hidden(self._context, ob)):
                    return False
            else:
                pos, _, index, _ = self._tree.ray_cast(start, direction, distance)
                if pos is None:
                    return True
                if not (0 <= index < len(self._bm.faces) and self._bm.faces[index].hide):
                    return False
            start = pos + direction * eps
        return False

    @property
    def borders(self):
        if self._borders is None:
            self._borders = list(self._visible_segments())
        return self._borders

    def _visible_segments(self):
        for _, a, b, p, q, wa, wb in self._edges():
            if self._xray:
                yield tuple(a), tuple(b)
                continue
            count = max(1, ceil((q - p).length / (32 * self._scale)))
            start = None
            for i in range(count):
                t = (i + 0.5) / count
                if self._visible(_at(a, b, wa, wb, t), p.lerp(q, t)):
                    if start is None:
                        start = _at(a, b, wa, wb, i / count)
                elif start is not None:
                    yield tuple(start), tuple(_at(a, b, wa, wb, i / count))
                    start = None
            if start is not None:
                yield tuple(start), tuple(b)

    def _nearest(self, hits):
        for _, _, key, co, pixel in sorted(hits, key=lambda h: h[:3]):
            if self._visible(co, pixel):
                return key
        return None

    def edge(self, mouse):
        if not self._inside(mouse):
            return None
        hits = []
        radius = 10 * self._scale
        for pair, a, b, p, q, wa, wb in self._edges():
            axis = q - p
            if axis.length_squared < 1e-8:
                continue
            t = min(1.0, max(0.0, (mouse - p).dot(axis) / axis.length_squared))
            pixel = p.lerp(q, t)
            distance = (mouse - pixel).length
            if distance <= radius:
                co = _at(a, b, wa, wb, t)
                hits.append((distance, -self._depth.dot(co.to_4d()), pair, co, pixel))
        return self._nearest(hits)

    def vertex(self, mouse):
        if not self._inside(mouse):
            return None
        hits = []
        for index in {i for pair, *_ in self._edges() for i in pair}:
            co = self._bm.verts[index].co
            pixel = self.screen(co)
            if pixel is not None:
                distance = (mouse - pixel).length
                if distance <= 12 * self._scale:
                    hits.append((distance, -self._depth.dot(co.to_4d()), index, co, pixel))
        return self._nearest(hits)

    def _on_plane(self, pixel, anchor, normal):
        near = self._unproject(pixel, -1.0)
        mid = self._unproject(pixel, 0.0)
        if near is None or mid is None:
            return None
        direction = (mid - near).normalized()
        if not _finite(direction) or abs(normal.dot(direction)) < 1e-6:
            return None
        world = intersect_line_plane(near, mid, anchor, normal)
        return world if world is not None and _finite(world) else None

    def project(self, mouse, seed, *, planar=True, angle=0.0, depth=None, target='OFF'):
        if not self._inside(mouse) or not isfinite(angle) or not seed or len(seed) != 2:
            return None
        if seed[0] == seed[1] or any(i < 0 or i >= len(self._bm.verts) for i in seed):
            return None
        verts = tuple(self._bm.verts[i] for i in seed)
        edge = self._bm.edges.get(verts)
        if _boundary(edge) != verts:
            return None
        a, b = (self._mw @ v.co for v in verts)
        anchor = (a + b) * 0.5
        if planar:
            axis = b - a
            normal = self._local.to_3x3().transposed() @ edge.link_faces[0].normal
            if not axis.length_squared or not normal.length_squared:
                return None
            axis.normalize()
            normal -= axis * normal.dot(axis)
            if not normal.length_squared:
                return None
            normal.normalize()
            if angle:
                normal = Quaternion(axis, angle) @ normal
        else:
            normal = self._up
            if depth is not None:
                anchor = self._mw @ Vector(depth)
        world = self._on_plane(mouse, anchor, normal)
        if world is None:
            return None
        point = self._local @ world
        free = tuple(point) if self.screen(point) is not None else None
        if free is None or target not in {'GRID', 'CURVE', 'VERTEX'}:
            return free
        snap = getattr(self._context.region_data, 'axismeld_snap_draw_point', None)
        if snap is None:
            return free
        result = snap(target, tuple(mouse), tuple(world))
        if result[3] != 1.0 or not _finite(result):
            return free
        point = self._local @ Vector(result[:3])
        pixel = self.screen(point)
        if pixel is None:
            return free
        if planar:
            # Keep the projected target under the pointer, including in perspective.
            hit = self._on_plane(pixel, anchor, normal)
            if hit is None:
                return free
            point = self._local @ hit
            if self.screen(point) is None:
                return free
        return tuple(point)
