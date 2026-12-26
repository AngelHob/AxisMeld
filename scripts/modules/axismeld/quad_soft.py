# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Freeze Quad Draw proportional influence at press. No retained RNA or BMesh elements."""

from heapq import heappop, heappush
from math import isfinite, sqrt
from random import Random
from typing import NamedTuple

from mathutils import Vector
from mathutils.kdtree import KDTree


class Influence(NamedTuple):
    index: int
    origin: tuple
    weight: float
    mirror: tuple
    center: tuple
    driver: int


class Frozen(NamedTuple):
    source: tuple
    kind: str
    group: tuple
    anchor: tuple
    world: bool
    influences: tuple


def _falloff(mode, t, curve, rng):
    # Same normalized curve input and native presets as transform_generics.cc.
    if curve is not None:
        value = curve.evaluate(curve.curves[0], t)
        return min(1., max(0., value)) if isfinite(value) else 0.
    x = 1. - t
    if mode == 'SMOOTH':
        return x*x*(3. - 2.*x)
    if mode == 'LINEAR':
        return x
    if mode == 'SPHERE':
        return sqrt(x*(2. - x))
    if mode == 'ROOT':
        return sqrt(x)
    if mode == 'SHARP':
        return x*x
    if mode == 'INVERSE_SQUARE':
        return x*(2. - x)
    if mode == 'CONSTANT':
        return 1.
    if mode == 'RANDOM':
        return rng.random()*x
    raise ValueError('Unknown proportional falloff')


def _distances(picker, group, settings, radius):
    verts = picker.bm.verts
    if settings.use_proportional_connected:
        # Multi-source shortest paths, measured on the editable cage in world units.
        linear = picker.mw.to_3x3()
        dist = {v.index: 0. for v in group}
        queue = sorted((0., i) for i in dist)
        while queue:
            d, i = heappop(queue)
            if d != dist[i]:
                continue
            v = verts[i]
            for edge in v.link_edges:
                other = edge.other_vert(v)
                if edge.hide or other.hide:
                    continue
                nd = d + (linear @ (other.co - v.co)).length
                if nd <= radius and nd < dist.get(other.index, float('inf')):
                    dist[other.index] = nd
                    heappush(queue, (nd, other.index))
        return dist

    matrix = picker.mw.to_3x3()
    projected = settings.use_proportional_projected
    if projected:
        matrix = picker.rv3d.view_matrix.to_3x3() @ matrix

    def point(v):
        co = matrix @ v.co
        if projected:
            co.z = 0.
        return co

    tree = KDTree(len(group))
    for v in group:
        tree.insert(point(v), v.index)
    tree.balance()
    return {v.index: d for v in picker.co2d if (d := tree.find(point(v))[2]) <= radius}


def _axes(context):
    axis = getattr(context.space_data, 'axismeld_world_mirror_axis', 'LOCAL')
    if axis in {'X', 'Y', 'Z'}:
        return True, ('XYZ'.index(axis),)
    mesh = context.edit_object.data
    return False, tuple(i for i, name in enumerate('xyz') if getattr(mesh, 'use_mirror_' + name))


def _reflections(axes):
    for bits in range(1, 1 << len(axes)):
        yield tuple(axis for j, axis in enumerate(axes) if bits & (1 << j))


def freeze(context, picker, hit, eligible):
    """Return False for a missed/unsafe soft press. Never fall back to a hard drag."""
    if not hit:
        return False
    kind, group, anchor = hit
    settings = context.tool_settings
    radius = settings.proportional_size
    if not isfinite(radius) or radius <= 0 or not all(eligible(v) for v in group):
        return False
    view = context.space_data
    curve = view.axismeld_soft_curve if getattr(view, 'axismeld_soft_curve_enabled', False) else None
    if curve is not None:
        curve.initialize()
    verts = picker.bm.verts
    verts.ensure_lookup_table()
    indices = tuple(v.index for v in group)
    world, axes = _axes(context)
    distances = _distances(picker, group, settings, radius)
    rng = Random() if settings.proportional_edit_falloff == 'RANDOM' else None
    weights = dict.fromkeys(indices, 1.)
    for i, d in distances.items():
        if i not in weights and isfinite(d):
            w = _falloff(settings.proportional_edit_falloff, d/radius, curve, rng)
            if w > 0 and eligible(verts[i]):
                weights[i] = w

    def point(v):
        return picker.mw @ v.co if world else v.co.copy()

    if axes:
        tree = KDTree(len(verts))
        for v in verts:
            tree.insert(point(v), v.index)
        tree.balance()

    # Strongest (picked first) wins overlaps. A reflected vertex never moves twice.
    influences = {}
    order = weights
    if axes:
        selected = set(indices)
        order = sorted(weights, key=lambda n: (n not in selected, -weights[n], distances.get(n, 0.), n))
    for i in order:
        if i in influences:
            continue
        v = verts[i]
        pos = point(v)
        center = tuple(a for a in axes if abs(pos[a]) <= 1e-6)
        influences[i] = Influence(i, tuple(v.co), weights[i], (), center, i)
        for flip in _reflections(tuple(a for a in axes if a not in center)):
            mirror = pos.copy()
            for axis in flip:
                mirror[axis] *= -1
            hits = tree.find_range(mirror, 1e-6)
            if len(hits) > 1:
                return False
            if not hits:
                continue
            j = hits[0][1]
            if j in influences or not eligible(verts[j]):
                return False
            influences[j] = Influence(j, tuple(verts[j].co), weights[i], flip, center, i)
    return Frozen(picker.surface.identity, kind, indices, tuple(anchor), world, tuple(influences.values()))


def coordinates(picker, frozen, translate, delta, eligible):
    if not frozen or picker.surface.identity != frozen.source:
        return None
    verts = picker.bm.verts
    verts.ensure_lookup_table()
    for entry in frozen.influences:
        i = entry.index
        if (not 0 <= i < len(verts) or verts[i].index != i or tuple(verts[i].co) != entry.origin or
                not eligible(verts[i])):
            return None
    group = tuple(verts[i] for i in frozen.group)
    direct = translate(picker, group, Vector(frozen.anchor), delta)
    if not direct or any(p is None for p in direct.values()):
        return None
    surface = picker.surface
    if frozen.world:
        linear = picker.mw.to_3x3()
        inverse = linear.inverted()

    def constrained(entry, shift):
        if not entry.mirror and not entry.center:
            return shift
        result = linear @ shift if frozen.world else shift.copy()
        for axis in entry.mirror:
            result[axis] *= -1
        for axis in entry.center:
            result[axis] = 0.
        return inverse @ result if frozen.world else result

    def place(entry, shift):
        v = verts[entry.index]
        co = v.co + constrained(entry, shift)
        if surface.has_live:
            co = surface.project_visible(co)
            if co is None:
                return None
            if entry.center:
                offset = co - v.co
                locked = constrained(entry._replace(mirror=()), offset)
                if (offset-locked).length > 1e-6:
                    return None
                co = v.co + locked
        return co

    # Resolve the picked group first, including picked mirror partners.
    entries = {e.index: e for e in frozen.influences}
    coords = {}
    for v in group:
        entry = entries[v.index]
        if entry.center or entry.mirror:
            driver = verts[entry.driver]
            co = place(entry, direct[driver] - driver.co)
            if co is None:
                return None
            coords[v] = co
        else:
            coords[v] = direct[v]
    average = sum((coords[v] - v.co for v in group), Vector()) / len(group)
    for entry in frozen.influences:
        v = verts[entry.index]
        if v in coords:
            continue
        driver = verts[entry.driver]
        shift = (coords[driver] - driver.co if driver in direct else average * entry.weight)
        co = place(entry, shift)
        if co is None:
            return None
        coords[v] = co
    return coords
