# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Topological correspondence across an axis edge. Mesh and UV seams are left intact."""
from collections import defaultdict, deque

from mathutils import Vector
from mathutils.geometry import intersect_point_line

from .geometry import groups


def _score(point, a, b):
    if (a - b).length_squared < 1e-20:
        return (a - point).length_squared
    nearest, position = intersect_point_line(point, a, b)
    return ((a if position <= 0 else b if position >= 1 else nearest) - point).length_squared


def _pairs(seed, visible):
    """Reflect a face walk on the two sides. Stop at holes or a valence mismatch."""
    todo = deque([(seed, seed.link_loop_radial_next)])
    seen, pairs = {}, {}
    while todo:
        a, b = todo.popleft()
        if a.face not in visible or b.face not in visible or len(a.face.loops) != len(b.face.loops):
            continue
        if a.face in seen or b.face in seen:
            continue
        seen[a.face], seen[b.face] = b.face, a.face
        # Start at matching ends of an oppositely wound half-edge.
        other = b.link_loop_next
        for _ in range(len(a.face.loops)):
            pairs[a] = other
            pairs[other] = a
            opposite = other.link_loop_prev
            if a.edge.is_contiguous and opposite.edge.is_contiguous:
                todo.append((a.link_loop_radial_next, opposite.link_loop_radial_next))
            a, other = a.link_loop_next, opposite
    return pairs


class Symmetry:
    def __init__(self, meshes, fields):
        self.fields = fields
        self.seeds = []
        self.chosen = []
        self.axis = int(fields.symmetry == 'V')
        self.position = fields.symmetry_position
        self.shells = {}
        self.pairs = {}
        for m in meshes:
            visible = set(m.faces)
            visited = set()
            for l in m.loops:
                if l.edge in visited or not l.edge.is_contiguous or l.link_loop_radial_next.face not in visible:
                    continue
                visited.add(l.edge)
                self.seeds.append((m, l))
                if m.mode == 'EDGE' and (m.edge(l) or m.edge(l.link_loop_radial_next)):
                    self.chosen.append((m, l))
        if self.chosen:
            self.bind(*self.chosen[0])

    def nearest(self, point, radius):
        if not self.seeds:
            return False
        score, index = min((_score(point, m.co(l), m.co(l.link_loop_next)), i)
                           for i, (m, l) in enumerate(self.seeds))
        if score > radius * radius:
            return False
        self.bind(*self.seeds[index])
        return bool(self.pairs)

    def bind(self, mesh, seed):
        a, b = mesh.co(seed), mesh.co(seed.link_loop_next)
        if self.fields.symmetry == 'OFF':
            self.axis = int(abs(a.x - b.x) > abs(a.y - b.y))
        if not self.fields.symmetry_manual:
            self.position = (a[self.axis] + b[self.axis]) * .5
        self.pairs.clear()
        self.shells.clear()
        origins = defaultdict(set)
        for left, right in _pairs(seed, set(mesh.faces)).items():
            origins[mesh.key(left)].add(mesh.key(right))
        for key, loops in groups(mesh, mesh.loops).items():
            matches = origins.get(key)
            if not matches or len(matches) != 1 or any(l[mesh.layer].pin_uv for l in loops):
                continue
            other = next(iter(matches))
            for loop in loops:
                self.pairs[loop] = Vector(other[1])
        for i, shell in enumerate(mesh.shells):
            for loop in shell:
                self.shells[loop] = i

    def target(self, loop, uv, *, both=False):
        co = self.pairs.get(loop)
        if co is None:
            return None
        d = self.axis
        signed = uv[d] - self.position
        if (abs(signed) <= self.fields.symmetry_tolerance and
                abs(co[d] - self.position) <= self.fields.symmetry_tolerance):
            aligned = uv.copy()
            aligned[d] = self.position
            return aligned
        if not both and (signed < 0.) != self.fields.symmetry_reverse:
            return None
        target = co.copy()
        target[d] = 2 * self.position - target[d]
        return target
