# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Preview a chain of shortest UV edge paths without changing the live selection.

Blender's two-endpoint operator remains available as Select Shortest Path.
The interactive variant needs the actual edges of each segment before commit
so that undoing a waypoint or cancelling cannot disturb the original flags.
"""
from collections import defaultdict
from heapq import heappop, heappush
from itertools import count

from mathutils import Vector
from mathutils.kdtree import KDTree

from . import selection
from .drawing import draw, square
from .geometry import maps


class EdgePath:
    def __init__(self, context, meshes):
        self.hits = []
        self.nodes = []
        self.paths = []
        self.graph = defaultdict(dict)
        self.radius = 18. * context.preferences.system.ui_scale
        view = context.region.view2d
        zero = Vector(view.region_to_view(0, 0))
        self.step = Vector(view.region_to_view(1, 1)) - zero
        for m in meshes:
            self.hits.extend((m, loop) for loop in m.loops)
        self.tree = KDTree(len(self.hits))
        for i, (m, loop) in enumerate(self.hits):
            self.tree.insert(self._pixel(m.key(loop)), i)
        self.tree.balance()

    def _pixel(self, key):
        u, v = key[1]
        return Vector((u / self.step.x, v / self.step.y, 0.))

    def _begin(self, m, loop):
        self.mesh = m
        self.nodes = [m.key(loop)]
        # Restrict each chain to one shell. Touching coordinates on other
        # disconnected shells are not edges and cannot create shortcuts.
        self.graph.clear()
        shell = next(s for s in m.shells if loop in s)
        for side in shell:
            a, b = m.key(side), m.key(side.link_loop_next)
            self.graph[a][b] = self.graph[b][a] = (self._pixel(a) - self._pixel(b)).length

    def _path(self, end):
        start = self.nodes[-1]
        serial = count()
        queue = [(0., next(serial), start)]
        previous, best = {}, {start: 0.}
        while queue:
            dist, _, point = heappop(queue)
            if point == end:
                chain = [end]
                while chain[-1] != start:
                    chain.append(previous[chain[-1]])
                return chain[::-1]
            if dist > best[point]:
                continue
            for other, cost in self.graph[point].items():
                total = dist + cost
                if total < best.get(other, float('inf')):
                    best[other], previous[other] = total, point
                    heappush(queue, (total, next(serial), other))
        return []

    def pick(self, context, mouse):
        u, v = context.region.view2d.region_to_view(*mouse)
        choices = self.tree.find_range((u / self.step.x, v / self.step.y, 0.), self.radius)
        for _, i, _distance in sorted(choices, key=lambda item: (item[2], item[1])):
            m, loop = self.hits[i]
            if not self.nodes:
                self._begin(m, loop)
                return True
            point = m.key(loop)
            if m is not self.mesh or point not in self.graph:
                continue
            if point == self.nodes[-1]:
                return True
            path = self._path(point)
            if path:
                self.nodes.append(point)
                self.paths.append(path)
                return True
        return False

    def back(self):
        if self.nodes:
            self.nodes.pop()
        if self.paths:
            self.paths.pop()

    def preview(self, pixel, mouse):
        if not self.nodes:
            return
        for path in self.paths:
            draw('LINE_STRIP', [pixel(p[1]) for p in path], (1., .64, .18, 1.))
        draw('LINES', (pixel(self.nodes[-1][1]), mouse), (1., .95, .74, .6))
        draw('TRIS', [v for p in self.nodes for v in square(pixel(p[1]), 4.)], (.3, 1., .65, 1.))

    def finish(self, context):
        if not self.paths:
            return {'CANCELLED'}
        edges = {frozenset((a, b)) for path in self.paths for a, b in zip(path, path[1:])}
        uid = self.mesh.obj.data.session_uid
        indices = [i for i, l in enumerate(self.mesh.loops) if self.mesh.segment(l) in edges]
        selection.select_mask(context, 'edge', 0)
        for m in maps(context):
            m.select(edges=(m.loops[i] for i in indices) if m.obj.data.session_uid == uid else ())
        return {'FINISHED'}
