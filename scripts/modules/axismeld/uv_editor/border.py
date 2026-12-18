# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Boundary and guide operations sharing the rectangularizer's visible patch model."""
from itertools import accumulate
from math import cos, sin, tau

from mathutils import Vector

from . import translate as t
from .geometry import apply, bounds, maps, selected_shells
from .rect_surface import Patch, _relax, triangles_by_face


def _steps(measures, preserve):
    total = sum(measures)
    if total <= 1.e-12:
        preserve = 0.
    return [a / max(total, 1.e-12) * preserve + i / len(measures) * (1 - preserve)
            for i, a in enumerate(accumulate(measures, initial=0.))]


def _square_sides(context, patch, m, selected, automatic):
    outline = patch.outline
    if automatic and not selected:
        return patch.sides(context, m, False)
    if len(selected) == 4:
        indices = [i for i, p in enumerate(outline) if p in selected]
    else:
        cycle = outline + outline[:1]
        steps = _steps(patch.lengths(cycle), float(automatic))
        indices = [0]
        for i in range(1, 4):
            candidates = range(indices[-1] + 1, len(outline) - 3 + i)
            indices.append(min(candidates, key=lambda k: abs(steps[k] - .25 * i)))
    ring = outline + outline[:indices[0] + 1]
    return [ring[a:b + 1] for a, b in zip(indices, indices[1:] + [len(ring) - 1])]


def _map(context, patch, m, selected, f):
    outline = patch.outline
    anchors = selected & set(outline)
    if len(anchors) not in {1, 4} or len(anchors) == len(outline):
        anchors = set()
    if anchors:
        start = next(i for i, p in enumerate(outline) if p in anchors)
        outline = patch.outline = outline[start:] + outline[:start]
    points = {}
    if f.border_shape == 'CIRCLE':
        steps = _steps(patch.lengths(outline + outline[:1]), float(f.border_auto))
        for p, x in zip(outline, steps):
            angle = tau * (patch.winding * x - .25)
            points[p] = Vector((.5 + .5 * cos(angle), .5 + .5 * sin(angle)))
    elif len(outline) == 3:
        for i, p in enumerate(outline):
            points[p] = Vector(((0., 0.), (1., 0.), (.5, 1.))[i])
    else:
        sides = _square_sides(context, patch, m, anchors, f.border_auto)
        for i, side in enumerate(sides):
            steps = _steps(patch.lengths(side), float(f.border_auto))
            for p, x in zip(side[:-1], steps):
                points[p] = Vector(((x, 0.), (1., x), (1. - x, 1.), (0., 1. - x))[i])
    if patch.winding < 0 and f.border_shape != 'CIRCLE':
        points = {p: v.yx for p, v in points.items()}
    if f.border_keep:
        low, high = bounds(patch.uv)
        span = max(high - low)
        points = {p: v.lerp((patch.uv[p] - low) / span, f.border_keep) for p, v in points.items()}
    fixed = {p: patch.uv[p] for l, p in patch.nodes.items() if l[m.layer].pin_uv}
    points.update(fixed)
    if f.border_relax:
        points = _relax(context, patch, points)
    return {p: Vector(co) for p, co in points.items()}


def _border_runs(outline, selected, gap):
    """Return contiguous spans in boundary order, including across the wrap."""
    n = len(outline)
    chosen = [i for i, p in enumerate(outline) if p in selected]
    if len(chosen) < 2:
        return []
    allowed = set(chosen)
    # Bridge short gaps, but never close the entire perimeter through a gap
    # unless the user selected every point. Preserve one external arc.
    jumps = [(i, j) for i, j in zip(chosen, chosen[1:] + [chosen[0] + n]) if j > i + 1]
    if jumps:
        outside = max(jumps, key=lambda pair: pair[1] - pair[0])
        for i, j in jumps:
            if (i, j) != outside and j - i - 1 <= gap:
                allowed.update(k % n for k in range(i + 1, j))
    start = next((i for i in range(n) if i not in allowed), None)
    if start is None:
        return [outline]
    runs, run = [], []
    for k in range(start + 1, start + n + 1):
        if k % n in allowed:
            run.append(outline[k % n])
        else:
            if len(run) > 1:
                runs.append(run)
            run = []
    return runs


def _guide(context, patch, selected):
    # Use original polygon edges. A triangulation diagonal is not an edge loop.
    neighbors = {p: set() for p in selected}
    for loop, a in patch.nodes.items():
        b = patch.nodes[loop.link_loop_next]
        if a in selected and b in selected:
            neighbors[a].add(b)
            neighbors[b].add(a)
    ends = [p for p, linked in neighbors.items() if len(linked) == 1]
    error = t(context, 'Select one continuous internal UV line', '请选一条连续的内部 UV 线')
    if len(ends) != 2 or any(len(row) not in {1, 2} for row in neighbors.values()):
        raise ValueError(error)
    path = [min(ends)]
    visited = set(path)
    while pending := neighbors[path[-1]] - visited:
        path.append(pending.pop())
        visited.add(path[-1])
    if visited != selected:
        raise ValueError(error)
    return path


def _line(context, patch, path, f, shell):
    a, b = patch.uv[path[0]].copy(), patch.uv[path[-1]].copy()
    if shell:
        axis = f.guide_axis
        if axis == 'AUTO':
            axis = 'U' if abs(a.x - b.x) >= abs(a.y - b.y) else 'V'
        if axis in {'U', 'V'}:
            fixed = int(axis == 'U')
            a[fixed] = b[fixed] = (a[fixed] + b[fixed]) * .5
    d = b - a
    if d.length < 1.e-10:
        raise ValueError(t(context, 'Use distinct endpoints or a different guide axis', '请使用不同的端点或更换引导轴'))
    normal = Vector((-d.y, d.x)).normalized()
    lengths = [(patch.uv[j] - patch.uv[i]).length for i, j in zip(path, path[1:])]
    ratio = f.border_ratio
    result = {}
    for p, x in zip(path, _steps(lengths, ratio)):
        target = a + x * d
        if not shell:
            target += .04 * f.border_curve * x * (1 - x) * normal
            target = target.lerp(patch.uv[p], f.straight_keep)
        result[p] = target
    return result


def _straight(context, patch, m, selected, f, *, shell):
    boundary = set(patch.outline)
    on_border = selected & boundary
    complete = boundary <= selected
    if complete:
        if len(boundary) < 4:
            raise ValueError(t(context, 'Select a span of the border first', '请先选择一段边界'))
        runs = patch.sides(context, m, False)
    elif shell and on_border and on_border != selected:
        raise ValueError(t(context, 'Use border UVs or an interior line separately', '请单独选边界点或内部线'))
    elif shell and not on_border:
        runs = [_guide(context, patch, selected)]
    else:
        runs = _border_runs(patch.outline, on_border, f.border_gap if f.border_fill else 0)
    if not runs:
        raise ValueError(t(context, 'Select connected boundary UVs', '请选连续的边界 UV'))
    fixed = {p for loop, p in patch.nodes.items() if loop[m.layer].pin_uv}
    points = {}
    if complete:
        lo, hi = bounds(patch.uv)
        # Fit all four sides in the existing UV box without cutting the shell.
        from .rectangle import _orient
        swap, su, sv = _orient(patch, runs, 1., 1., 1., 'AUTO')
        for i, run in enumerate(runs):
            lengths = [(patch.uv[b] - patch.uv[a]).length for a, b in zip(run, run[1:])]
            for p, x in zip(run[:-1], _steps(lengths, f.border_ratio)):
                u, v = ((x, 0.), (1., x), (1. - x, 1.), (0., 1. - x))[i]
                if not shell:
                    bow = .04 * f.border_curve * x * (1 - x)
                    du, dv = ((0., bow), (-bow, 0.), (0., -bow), (bow, 0.))[i]
                else:
                    du = dv = 0.
                if swap:
                    u, v, du, dv = v, u, dv, du
                x, y = (u if su > 0 else 1 - u), (v if sv > 0 else 1 - v)
                co = lo + (hi - lo) * Vector((x, y)) + Vector((su * du, sv * dv))
                points[p] = co if shell else co.lerp(patch.uv[p], f.straight_keep)
    else:
        for run in runs:
            points.update(_line(context, patch, run, f, shell))
    points.update((p, patch.uv[p]) for p in fixed)
    if not shell:
        return points
    if complete:
        result = _relax(context, patch, points)
        return {p: Vector(co) for p, co in result.items()}
    # Relax displacement, not absolute position. This keeps an untouched
    # boundary stable while straightening an interior guide.
    deltas = {p: (0., 0.) for p in boundary}
    deltas.update((p, value - patch.uv[p]) for p, value in points.items())
    delta = _relax(context, patch, deltas)
    return {p: patch.uv[p] + Vector(d) for p, d in delta.items()}


def reshape(context, key, value):
    f = context.window_manager.axismeld_uv_fields
    shells = selected_shells(context, maps(context))
    triangles = {m: triangles_by_face(m) for m in {s.mesh for s in shells}}
    changes = []
    for shell in shells:
        m = shell.mesh
        patch = Patch(context, shell, triangles[m], min_border=3)
        selected = {p for loop, p in patch.nodes.items() if m.vertex(loop)}
        if m.mode == 'FACE':
            selected = set(patch.outline)
        if key == 'map_border':
            result = _map(context, patch, m, selected, f)
        else:
            result = _straight(context, patch, m, selected, f, shell=key == 'straight_shell')
        if key == 'straight_shell' or (key == 'map_border' and f.border_relax):
            for a, b, c in patch.triangles:
                area = (result[b] - result[a]).cross(result[c] - result[a])
                if patch.winding * area <= 0:
                    raise ValueError(t(context, 'This guide would fold a face. Adjust pins or choose another line',
                                       '引导线会导致面折叠，请调整固定点或重选引导线'))
        changes.extend((m, loop, result[p]) for loop, p in patch.nodes.items() if p in result)
    return apply(context, changes)


COMMANDS = dict.fromkeys(('map_border', 'straight_border', 'straight_shell'), reshape)
