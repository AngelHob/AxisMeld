# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Local UV brush targets evaluated on a frozen, visible edit mesh."""
from array import array
from collections import defaultdict

from mathutils import Vector


def snapshot(mesh):
    # Compact baseline of the visible corners. No UV layer item survives a layer change.
    coordinates = array('f')
    flags = bytearray()
    layer = mesh.bm.loops.layers.uv.active
    for loop in mesh.loops:
        value = loop[layer]
        coordinates.extend(value.uv)
        flags.append(value.pin_uv | (mesh.vertex(loop) << 1))
    return coordinates, flags


def unchanged(mesh, baseline):
    if any(not f.is_valid or f.hide or not (mesh.sync or f.select) for f in mesh.faces):
        return False
    if any(not loop.is_valid for loop in mesh.loops):
        return False
    return snapshot(mesh) == baseline


def shell_scope(meshes, points, center, scale):
    """Pick the nearest visible shell before dropping pins or applying falloff."""
    nearest = None
    distance = float('inf')
    for mesh in meshes:
        for loop in mesh.loops:
            d = ((mesh.co(loop) - center) * scale).length_squared
            if d < distance:
                nearest, distance = (mesh, loop), d
    if nearest is None:
        return set()
    mesh, seed = nearest
    shell = set(next(loops for loops in mesh.shells if seed in loops))
    return {i for i, (m, loop, _) in enumerate(points) if m is mesh and loop in shell}


def editable(meshes, key, fields):
    """Protect pins and preserve the welded corners of a UV vertex."""
    from .geometry import groups

    paint_all = key in {'pin_tool', 'smudge', 'move_shell', 'symmetry_brush', 'symmetrize', 'unfold_tool'}
    for m in meshes:
        locked = set()
        if fields.brush_pin_border and key in {'smooth', 'smudge', 'unfold_tool', 'smear'}:
            locked = {m.key(p) for l in m.borders for p in (l, l.link_loop_next)}
        editable = None if paint_all else {m.key(l) for l in m.selected}
        for k, loops in groups(m, m.loops).items():
            if k in locked or (editable is not None and k not in editable):
                continue
            if key not in {'pin_tool', 'move_shell'} and any(l[m.layer].pin_uv for l in loops):
                continue
            for l in loops:
                yield m, l, m.co(l)


def lattice_handles(box, fields):
    lo, hi = box
    return [lo + (hi - lo) * Vector((u / (fields.lattice_u - 1), v / (fields.lattice_v - 1)))
            for v in range(fields.lattice_v) for u in range(fields.lattice_u)]


class Smooth:
    """Relax towards neighbour means, or redistribute stretch by 3D edge length."""
    def __init__(self, meshes, points):
        self.neighbours = defaultdict(dict)
        self.keys = [(m, m.key(l)) for m, l, _ in points]
        self.original = {}
        self.active = {key: i for i, key in enumerate(self.keys)}
        for m in meshes:
            world = m.obj.matrix_world.to_3x3()
            for loops in m.shells:
                # Each shell has its own scale. The targets never compare
                # unrelated shells just because they overlap on screen.
                sizes = {}
                uv_length = world_length = 0.
                for l in loops:
                    other = l.link_loop_next
                    a, b = (m, m.key(l)), (m, m.key(other))
                    p, q = m.co(l), m.co(other)
                    self.original[a] = p
                    distance = (world @ (l.vert.co - other.vert.co)).length
                    if distance > 1e-9:
                        uv_length += (p - q).length
                        world_length += distance
                        sizes[a, b] = distance
                if world_length > 0:
                    factor = uv_length / world_length
                    for (a, b), length in sizes.items():
                        self.neighbours[a][b] = self.neighbours[b][a] = length * factor

    def target(self, i, changes, unfold):
        key = self.keys[i]
        origin = changes.get(i, self.original[key])
        neighbours = self.neighbours[key]
        if not neighbours:
            return origin
        target = Vector((0., 0.))
        for other, size in neighbours.items():
            q = changes.get(self.active.get(other), self.original[other])
            if unfold:
                # One damped Jacobi step on the spring-length constraints.
                target += q + (origin - q).normalized() * size
            else:
                target += q
        return target / len(neighbours)

    def dab(self, points, changes, hits, strength, unfold):
        pending = {}
        for i, influence in hits:
            original = changes.get(i, points[i][2])
            target = self.target(i, changes, unfold)
            pending[i] = original.lerp(target, min(.48, strength * influence))
        changes.update(pending)


def smear(m, loop, delta):
    # Follow a nearby surface tangent, retaining the projected stroke length.
    edges = [(m.co(other) - m.co(loop)).normalized() for other in (loop.link_loop_prev, loop.link_loop_next)]
    direction = max(edges, key=lambda edge: abs(edge.dot(delta)))
    return direction * delta.dot(direction)
