# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Face projections and quad grids without modifying mesh topology."""
from collections import defaultdict
from math import cos, sin, tau

from mathutils import Vector

from . import translate as t
from .geometry import apply, bounds, maps


def area_normal(faces):
    normal = sum((face.normal * face.calc_area() for face in faces), Vector())
    return normal if normal.length_squared else faces[0].normal.copy()


def planar_coords(context, points, first, automatic, fields):
    """Shared by the editable UV command and its detached options preview."""
    axis = fields.mapping_axis
    normal = automatic.copy() if axis == 'AUTO' else Vector((axis == 'X', axis == 'Y', axis == 'Z'))
    if normal.dot(first) < 0:
        normal.negate()
    return _fit(context, points, normal, fields.planar_keep_ratio)


def _plane(context, points, faces, key):
    fields = context.window_manager.axismeld_uv_fields
    if key == 'planar':
        automatic = area_normal(faces) if fields.mapping_axis == 'AUTO' else None
        return planar_coords(context, points, faces[0].normal, automatic, fields)
    fixed = key in {'planar_x', 'planar_y', 'planar_z'}
    if fixed:
        normal = Vector(tuple(axis == key[-1] for axis in 'xyz'))
    elif key == 'normal':
        # The normal tool projects the whole selection onto one plane. An
        # enclosed selection has no preferred direction, so use its first face.
        normal = sum((face.normal for face in faces), Vector())
        if normal.length_squared < (len(faces) * 1e-6) ** 2:
            normal = next((f.normal.copy() for f in faces if f.normal.length_squared), normal)
    elif key == 'best_plane':
        import numpy as np

        xyz = np.asarray([tuple(p) for p in points], dtype=np.float64)
        xyz -= xyz.mean(axis=0)
        values, axes = np.linalg.eigh(xyz.T @ xyz)
        if values[1] <= 1e-14 * values[2]:
            raise ValueError(t(context, 'Choose a surface, not a line', '请选择有面积的曲面'))
        normal = Vector(axes[:, 0])
    else:
        normal = area_normal(faces)
    if not fixed and key != 'normal' and normal.dot(faces[0].normal) < 0:
        normal.negate()
    keep_ratio = fields.project_keep_ratio if key == 'normal' else fields.planar_keep_ratio
    return _fit(context, points, normal, keep_ratio)


def _fit(context, points, normal, keep_ratio):
    normal.normalize()
    up = Vector((0, 1, 0)) if abs(normal.z) > .95 else Vector((0, 0, 1))
    u = up.cross(normal).normalized()
    v = normal.cross(u)
    result = [Vector((p.dot(u), p.dot(v))) for p in points]
    lo, hi = bounds(result)
    size = hi - lo
    if min(size) < 1e-10:
        raise ValueError(t(context, 'Projection has no area', '投影面积为零'))
    if keep_ratio:
        center = (lo + hi) * .5
        return [(co - center) / max(size) + Vector((.5, .5)) for co in result]
    factor = Vector((1 / size.x, 1 / size.y))
    return [(co - lo) * factor for co in result]


def _camera(context, obj, loops):
    from bpy_extras.object_utils import world_to_camera_view

    camera = context.scene.camera
    if camera is None or camera.type != 'CAMERA':
        raise ValueError(t(context, 'Set the scene camera first', '请先设置场景摄影机'))
    coords = [world_to_camera_view(context.scene, camera, obj.matrix_world @ l.vert.co) for l in loops]
    if any(p.z <= 0 for p in coords):
        raise ValueError(t(context, 'Some UVs are behind the camera', '部分 UV 位于摄影机后方'))
    return [p.to_2d() for p in coords]


def _unit_face(n):
    if n == 4:
        return [(0., 0.), (1., 0.), (1., 1.), (0., 1.)]
    if n == 3:
        return [(0., 0.), (1., 0.), (.5, 1.)]
    return [(.5 + .5 * cos(i * tau / n), .5 + .5 * sin(i * tau / n)) for i in range(n)]


def _square(t):
    if t < 1:
        return Vector((t, 0))
    if t < 2:
        return Vector((1, t - 1))
    if t < 3:
        return Vector((3 - t, 1))
    return Vector((0, 4 - t))


def _contour(context, m, loops):
    """Map a single open patch by arc length, then relax its interior."""
    boundary = {}
    graph = defaultdict(set)
    patch = {l.face for l in loops}
    error = t(context, 'Choose one open patch without holes', '请选择一块无孔的开放曲面')
    world = m.obj.matrix_world.to_3x3()
    for l in loops:
        a, b = l.vert, l.link_loop_next.vert
        graph[a].add(b)
        graph[b].add(a)
        if sum(f in patch for f in l.edge.link_faces) == 1:
            if a in boundary:
                raise ValueError(error)
            boundary[a] = b
    if not boundary:
        raise ValueError(error)
    lengths = {}
    total = 0
    start = point = next(iter(boundary))
    while point in boundary and point not in lengths:
        lengths[point] = total
        other = boundary[point]
        total += (world @ (other.co - point.co)).length
        point = other
    if point != start or len(lengths) != len(boundary) or total <= 1e-12:
        raise ValueError(error)
    coords = {}
    if len(lengths) >= 4:
        points = list(lengths)

        def corner(i):
            co = points[i].co
            incoming = world @ (co - points[i - 1].co)
            outgoing = world @ (boundary[points[i]].co - co)
            return incoming.normalized().dot(outgoing.normalized())

        corners = sorted(sorted(range(len(points)), key=corner)[:4])
        for side, a in enumerate(corners):
            b = corners[side + 1] if side < 3 else corners[0] + len(points)
            arc = [points[i % len(points)] for i in range(a, b + 1)]
            distances = [lengths[p] + (total if lengths[p] < lengths[arc[0]] else 0) for p in arc]
            span = distances[-1] - distances[0]
            if span <= 1e-12:
                raise ValueError(error)
            for p, d in zip(arc, distances):
                coords[p] = _square(side + (d - distances[0]) / span)
    else:
        coords = {p: _square(4 * d / total) for p, d in lengths.items()}
    interior = [p for p in graph if p not in boundary]
    reachable = set(boundary)
    visit = list(reachable)
    for p in visit:
        for q in graph[p]:
            if q not in reachable:
                reachable.add(q)
                visit.append(q)
    if len(reachable) != len(graph):
        raise ValueError(error)
    for p in interior:
        coords[p] = Vector((.5, .5))
    for _ in range(100):
        change = 0.
        for p in interior:
            co = sum((coords[q] for q in graph[p]), Vector((0, 0))) / len(graph[p])
            change = max(change, (coords[p] - co).length_squared)
            coords[p] = co
        if change < 1e-12:
            break
    return [coords[l.vert] for l in loops]


def orient(coords, turn, clip):
    if turn:
        coords = [Vector((1 - p.y, p.x)) for p in coords]
    if clip:
        coords = [Vector(min(1., max(0., x)) for x in p) for p in coords]
    return coords


def project(context, key, value, *, clip=False, turn=False):
    if context.area.ui_type == 'UV':
        fields = context.window_manager.axismeld_uv_fields
        clip, turn = fields.project_clip, fields.project_turn
    changes = []
    for m in maps(context):
        faces = [f for f in m.faces if m.face(f)]
        if not faces:
            continue
        loops = [l for f in faces for l in f.loops]
        if key == 'camera':
            coords = _camera(context, m.obj, loops)
        elif key == 'unitize':
            coords = [co for f in faces for co in _unit_face(len(f.loops))]
        elif key == 'contour':
            coords = _contour(context, m, loops)
        else:
            coords = _plane(context, [l.vert.co for l in loops], faces, key)
        coords = orient(coords, turn, clip)
        changes.extend((m, l, p) for l, p in zip(loops, coords))
    if not changes:
        raise ValueError(t(context, 'Select complete UV faces', '请选择完整的 UV 面'))
    return apply(context, changes)


def grid_coords(context, m, loops):
    """Propagate the two shared corners across a strip or sheet of quads."""
    faces = {l.face for l in loops}
    if any(len(f.loops) != 4 for f in faces):
        raise ValueError(t(context, 'Choose quad faces for a grid', '栅格需要四边面'))
    error = t(context, 'Use a connected quad grid with no folds or poles', '需要相连且无折叠或极点的四边面网格')
    first = loops[0].face
    todo = [first]
    seen = {first}
    coords = {l: Vector(p) for l, p in zip(first.loops, _unit_face(4))}
    for f in todo:
        for l in f.loops:
            others = l.edge.link_loops
            for opposite in others:
                if opposite.face == f or opposite.face not in faces:
                    continue
                if l.vert != opposite.link_loop_next.vert:
                    raise ValueError(error)
                a, b = coords[l.link_loop_next], coords[l]
                x, y = b - a
                step = Vector((-y, x))
                side = opposite
                for p in (a, b, b + step, a + step):
                    if side in coords and coords[side] != p:
                        raise ValueError(error)
                    coords[side] = p
                    side = side.link_loop_next
                if opposite.face not in seen:
                    todo.append(opposite.face)
                    seen.add(opposite.face)
    if len(seen) != len(faces):
        raise ValueError(error)
    low, high = bounds(coords.values())
    start, end = Vector((0, 0)), Vector((1, 1))
    size = high - low
    factor = (end - start) * Vector((1 / size.x, 1 / size.y))
    return [(m, l, start + (coords[l] - low) * factor) for l in loops]


def grid(context, key, value):
    changes = []
    meshes = maps(context)
    for m in meshes:
        faces = {f for f in m.faces if m.face(f)}
        loops = [l for l in m.loops if l.face in faces]
        if not loops:
            continue
        planned = {l: point for _, l, point in grid_coords(context, m, loops)}
        # A grid touching an unchanged neighbour at exactly the same UV
        # edge would immediately weld again. Keep the result inside 0..1.
        if any(all(any(p.vert == q.vert and tuple(planned[p]) == tuple(m.co(q))
                       for q in (side, side.link_loop_next)) for p in (l, l.link_loop_next))
               for l in loops for side in l.edge.link_loops if side.face not in faces):
            gap = context.window_manager.axismeld_uv_fields.cut_gap
            planned = {l: point * (1. - 2 * gap) + Vector((gap, gap)) for l, point in planned.items()}
        changes.extend((m, l, point) for l, point in planned.items())
    return apply(context, changes)


COMMANDS = {
    **dict.fromkeys(('normal', 'planar', 'camera', 'best_plane', 'contour', 'unitize'), project),
    'grid_shell': grid,
}
