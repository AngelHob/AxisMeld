# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Short-lived UV selection and connectivity for a single operator execution."""
from collections import defaultdict
from functools import cached_property
from math import isfinite

import bmesh
from mathutils import Vector

from . import translate as t


class UVMap:
    """Read edit-mode data without changing active objects, UV maps or mesh modes."""

    def __init__(self, obj, settings):
        self.obj = obj
        self.bm = bmesh.from_edit_mesh(obj.data)
        self.layer = self.bm.loops.layers.uv.active
        self.sync = settings.use_uv_select_sync
        self.sticky = settings.uv_sticky_select_mode
        self.mesh_selection = self.sync and (not self.bm.uv_select_sync_valid or self.sticky == 'SHARED_VERTEX')
        if self.sync:
            v, e, _ = settings.mesh_select_mode
            self.mode = 'VERTEX' if v else 'EDGE' if e else 'FACE'
        else:
            self.mode = settings.uv_select_mode
        self.faces = tuple(f for f in self.bm.faces if not f.hide and (self.sync or f.select))

    def co(self, loop):
        return loop[self.layer].uv.copy()

    def vertex(self, loop):
        if self.mesh_selection:
            if self.mode == 'FACE':
                return loop.face.select
            if self.mode == 'EDGE':
                return loop.edge.select or loop.link_loop_prev.edge.select
            return loop.vert.select
        if self.mode == 'FACE':
            return loop.face.uv_select
        if self.mode == 'EDGE':
            return loop.uv_select_edge or loop.link_loop_prev.uv_select_edge
        return loop.uv_select_vert

    def edge(self, loop):
        if self.mode == 'EDGE':
            return loop.edge.select if self.mesh_selection else loop.uv_select_edge
        return self.vertex(loop) and self.vertex(loop.link_loop_next)

    def face(self, face):
        return all(self.edge(l) for l in face.loops)

    def key(self, loop):
        # Coincident UVs on unrelated mesh vertices must never become a shell.
        return loop.vert, tuple(loop[self.layer].uv)

    def segment(self, loop):
        return frozenset((self.key(loop), self.key(loop.link_loop_next)))

    @cached_property
    def loops(self):
        return tuple(l for f in self.faces for l in f.loops)

    @cached_property
    def selected(self):
        return tuple(l for l in self.loops if self.vertex(l))

    @cached_property
    def edges(self):
        edges = defaultdict(list)
        for loop in self.loops:
            edges[self.segment(loop)].append(loop)
        return edges

    @cached_property
    def borders(self):
        return tuple(side[0] for side in self.edges.values() if len(side) == 1)

    @cached_property
    def shells(self):
        """Group by entire shared UV edges, independently of mesh seam marks."""
        pending = set(self.faces)
        shells = []
        for start in self.faces:
            if start not in pending:
                continue
            pending.remove(start)
            faces = [start]
            for f in faces:
                for loop in f.loops:
                    for other in self.edges[self.segment(loop)]:
                        if other.face in pending:
                            pending.remove(other.face)
                            faces.append(other.face)
            shells.append(tuple(l for f in faces for l in f.loops))
        return shells

    def selected_shells(self):
        return (shell for shell in self.shells if any(self.vertex(l) for l in shell))

    def select(self, *, vertices=(), edges=(), faces=()):
        """Replace visible flags on the requested corners, leaving hidden faces alone."""
        faces, edges, vertices = set(faces), set(edges), set(vertices)
        edges.update(l for f in faces for l in f.loops)
        if self.sticky == 'SHARED_VERTEX' and self.mode != 'FACE':
            mesh_edges = {l.edge for l in edges}
            edges.update(l for l in self.loops if l.edge in mesh_edges)
        elif self.sticky == 'SHARED_LOCATION' and self.mode != 'FACE':
            edges.update(side for l in tuple(edges) for side in self.edges[self.segment(l)])
        vertices.update(edges)
        vertices.update(l.link_loop_next for l in edges)
        if self.sticky != 'DISABLED' and self.mode == 'VERTEX':
            key = self.key if self.sticky == 'SHARED_LOCATION' else lambda l: l.vert
            points = {key(l) for l in vertices}
            vertices.update(l for l in self.loops if key(l) in points)
        if self.sync and not self.bm.uv_select_sync_valid:
            self.bm.uv_select_sync_from_mesh(sticky_select_mode=self.sticky)
        for face in self.faces:
            for loop in face.loops:
                loop.uv_select_vert = loop in vertices
                if self.mode == 'VERTEX':
                    loop.uv_select_edge = loop in vertices and loop.link_loop_next in vertices
                else:
                    loop.uv_select_edge = loop in edges
            face.uv_select = all(l.uv_select_edge for l in face.loops)
        if self.sync:
            self.bm.uv_select_sync_to_mesh()
        else:
            self.bm.uv_select_sync_valid = False
        self.update()

    def update(self):
        bmesh.update_edit_mesh(self.obj.data, loop_triangles=False, destructive=False)


def maps(context):
    return [UVMap(obj, context.tool_settings) for obj in context.objects_in_mode_unique_data]


class Shell:
    def __init__(self, m, loops):
        self.mesh = m
        self.loops = loops
        self.box = bounds(m.co(l) for l in loops)
        self.center = anchor(self.box)

    def offset(self, delta):
        return [(self.mesh, l, self.mesh.co(l) + delta) for l in self.loops]

    def chosen(self):
        m = self.mesh
        return anchor(bounds(m.co(l) for l in self.loops if m.vertex(l)))


def selected_shells(context, meshes):
    shells = []
    active = None
    for m in meshes:
        for loops in m.selected_shells():
            shell = Shell(m, loops)
            shells.append(shell)
            if m.obj == context.edit_object and any(l.face == m.bm.faces.active for l in loops):
                active = shell
    if active is not None:
        shells.remove(active)
        shells.append(active)
    if not shells:
        raise ValueError(t(context, 'Select a UV shell', '请选择 UV 壳'))
    return shells


def groups(m, loops):
    result = defaultdict(list)
    for l in loops:
        result[m.key(l)].append(l)
    return result


def bounds(coords):
    it = iter(coords)
    first = next(it)
    lo, hi = Vector(first), Vector(first)
    for u, v in it:
        lo.x, lo.y = min(lo.x, u), min(lo.y, v)
        hi.x, hi.y = max(hi.x, u), max(hi.y, v)
    return lo, hi


def anchor(box, index=4):
    lo, hi = box
    return lo + (hi - lo) * Vector((index % 3 * .5, index // 3 * .5))


def apply(context, changes):
    """Plan and validate the entire operation before writing to any mesh."""
    pending = list(changes)
    if not pending:
        raise ValueError(t(context, 'Select UVs first', '请先选择 UV'))
    if any(not isfinite(x) or abs(x) > 3.4e38 for _, _, co in pending for x in co):
        raise ValueError(t(context, 'Invalid UV coordinate', 'UV 坐标无效'))
    for m, loop, co in pending:
        loop[m.layer].uv = co
    for m in {m for m, _, _ in pending}:
        m.update()
    return {'FINISHED'}
