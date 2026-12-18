# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV selection conversions on visible corners. No keymap or selection watcher."""
from collections import defaultdict

import bpy
from mathutils import Vector

from . import translate as t
from .geometry import maps


def _face_area(m, face):
    return sum(m.co(l).cross(m.co(l.link_loop_next)) for l in face.loops) * .5


def _using_image(obj, image):
    return {i for i, slot in enumerate(obj.material_slots)
            if slot.material and slot.material.node_tree and any(
                getattr(node, 'image', None) == image for node in slot.material.node_tree.nodes)}


def _grow(m, key, *, seeds=None):
    """Continue through opposite quad edges (ring) or collinear neighbours (loop)."""
    graph = m.edges
    if seeds is None:
        seeds = (l for l in m.loops if m.edge(l))
    selected = {m.segment(l) for l in seeds}
    adjacent = defaultdict(set)
    for side in graph:
        for point in side:
            adjacent[point].add(side)

    def onward(side):
        if key == 'to_ring':
            for l in graph[side]:
                if len(l.face.loops) == 4:
                    yield m.segment(l.link_loop_next.link_loop_next)
            return
        faces = {l.face for l in graph[side]}
        for point in side:
            options = [s for s in adjacent[point] if not any(l.face in faces for l in graph[s])]
            if len(options) == 1:
                yield options[0]
            elif options:
                def direction(s):
                    other, = s - {point}
                    return (Vector(other[1]) - Vector(point[1])).normalized()

                incoming = -direction(side)
                best = max(options, key=lambda s: incoming.dot(direction(s)))
                if incoming.dot(direction(best)) > .5:
                    yield best

    if key == 'loop_shrink':
        selected = {s for s in selected if len(selected.intersection(onward(s))) >= 2}
    elif selected:
        pending = list(selected)
        for side in pending:
            for nxt in onward(side):
                if nxt not in selected:
                    selected.add(nxt)
                    if key in {'to_loop', 'to_ring'}:
                        pending.append(nxt)
    elif key == 'loop_grow':
        selected = {s for l in m.selected for s in adjacent[m.key(l)]}
    return [l for s in selected for l in graph[s]]


def _perimeter(m):
    inside = {f for f in m.faces if m.face(f)}
    return [l for side in m.edges.values() for l in side if l.face in inside and
            (len(side) == 1 or any(other.face not in inside for other in side))]


def _face_path(context, m):
    """Shortest path by shared UV edges. Never bridge a seam or a hidden face."""
    if not m.selected:
        return []
    ends = [f for f in m.faces if m.face(f)]
    if len(ends) != 2:
        raise ValueError(t(context, 'Select two complete faces', '请选择两个完整面'))
    start, goal = ends
    queue = [start]
    previous = {start: None}
    for face in queue:
        if face == goal:
            path = []
            while face is not None:
                path.append(face)
                face = previous[face]
            return path
        for loop in face.loops:
            for side in m.edges[m.segment(loop)]:
                if side.face not in previous:
                    previous[side.face] = face
                    queue.append(side.face)
    raise ValueError(t(context, 'Faces must belong to one UV shell', '两个面必须位于同一个 UV 壳'))


def _symmetric(context, m, *, include_source=True):
    from mathutils.kdtree import KDTree

    fields = context.window_manager.axismeld_uv_fields
    if fields.symmetry == 'OFF':
        raise ValueError(t(context, 'Choose U or V for symmetry', '请先选择 U 或 V 对称轴'))
    if not m.selected:
        return []
    axis = 0 if fields.symmetry == 'U' else 1
    mid = sum(fields.region_u if axis == 0 else fields.region_v) * .5
    if fields.custom_pivot and context.space_data.pivot_point == 'CURSOR':
        mid = context.space_data.cursor_location[axis]
    points = KDTree(len(m.loops))
    for i, loop in enumerate(m.loops):
        points.insert(m.co(loop).to_3d(), i)
    points.balance()
    result = set(m.selected) if include_source else set()
    for loop in m.selected:
        co = m.co(loop).to_3d()
        co[axis] = 2 * mid - co[axis]
        _, index, distance = points.find(co)
        if distance <= fields.match_distance:
            result.add(m.loops[index])
    return result


def _vertices(context, m, key):
    if key == 'symmetry_select':
        return _symmetric(context, m)
    if key in {'to_vertices', 'to_uv'}:
        points = m.selected
    else:
        edges = _grow(m, 'to_loop') if key == 'uv_loop' else _perimeter(m)
        points = [corner for l in edges for corner in (l, l.link_loop_next)]
    if key in {'to_vertices', 'vertex_perimeter'}:
        verts = {l.vert for l in points}
        return [l for l in m.loops if l.vert in verts]
    return points


def _edges(m, key, constraint):
    if key == 'uv_seams':
        from .boundaries import split_edge
        return [l for l in m.borders if split_edge(l.edge, m.layer)]
    if key in {'to_ring', 'to_loop', 'loop_grow', 'loop_shrink'}:
        return _grow(m, key)
    if key == 'to_perimeter':
        return _perimeter(m)
    if key in {'to_edges', 'contained_edges'}:
        if m.mode == 'FACE':
            include = any if key == 'to_edges' else all
            return [l for side in m.edges.values() if include(m.face(s.face) for s in side) for l in side]
        points = {m.key(l) for l in m.selected}
        if key == 'contained_edges':
            return [l for side, loops in m.edges.items() if side <= points for l in loops]
        return [l for side, loops in m.edges.items() if side & points for l in loops]
    if key == 'to_border':
        shells = {l for shell in m.selected_shells() for l in shell}
        return [l for l in m.borders if l in shells]
    borders = m.borders if key != 'geometry' else [l for l in m.loops if l.edge.is_boundary]
    return [l for l in borders if not constraint or m.edge(l)]


def enable_sync(context):
    # Blender keeps corner selection distinct from mesh selection in sync mode.
    # Enabling sync uses the existing 3D selection, including partial faces.
    ts = context.tool_settings
    if not ts.use_uv_select_sync:
        ts.use_uv_select_sync = True


def select_mask(context, key, value):
    ts = context.tool_settings
    enable_sync(context)
    if ts.use_uv_select_island != (key == 'island'):
        ts.use_uv_select_island = key == 'island'
    # Only geometric vertex mode combines all copies of a split UV. UV
    # corners and edges can still be picked independently on either side.
    sticky = 'SHARED_VERTEX' if key == 'vertex' else 'SHARED_LOCATION'
    if ts.uv_sticky_select_mode != sticky:
        ts.uv_sticky_select_mode = sticky
    modes = (key in {'vertex', 'uv'}, key == 'edge', key in {'face', 'island'})
    if tuple(ts.mesh_select_mode) != modes:
        ts.mesh_select_mode = modes
    return {'FINISHED'}


def pin(context, key, value):
    scope = context.window_manager.axismeld_uv_fields.pin_scope
    if scope == 'SELECTED':
        return bpy.ops.uv.pin('EXEC_REGION_WIN', False, clear=key == 'unpin', invert=False)
    meshes = maps(context)
    changed = False
    for m in meshes:
        loops = [l for shell in m.selected_shells() for l in shell]
        if scope == 'BORDER':
            boundary = {p for l in m.borders for p in m.segment(l)}
            loops = [l for l in loops if m.key(l) in boundary]
        if loops:
            for loop in loops:
                loop[m.layer].pin_uv = key == 'pin'
            m.update()
            changed = True
    return {'FINISHED'} if changed else {'CANCELLED'}


def overlap(context, key, value):
    from .metrics import coincident, overlapping_edges

    meshes = maps(context)
    if not meshes:
        return {'CANCELLED'}
    inverse = key == 'nonoverlap'
    if meshes[0].mode in {'FACE', 'ISLAND'} or context.tool_settings.use_uv_select_island:
        # Blender's BVH handles triangle intersections and expands shell mode
        # natively. Complement faces, not shared corner flags.
        result = bpy.ops.uv.select_overlap('EXEC_REGION_WIN', False, extend=False)
        if inverse and result == {'FINISHED'}:
            for m in maps(context):
                m.select(faces=[f for f in m.faces if not m.face(f)])
        return result

    if meshes[0].mode == 'EDGE':
        segments = (((m, edge), tuple(m.co(side[0])), tuple(m.co(side[0].link_loop_next)))
                    for m in meshes for edge, side in m.edges.items())
        hits = overlapping_edges(segments)
        for m in meshes:
            m.select(edges=[l for l in m.loops if ((m, m.segment(l)) in hits) != inverse])
    else:
        keys = {m: {m.key(l) for l in m.loops} for m in meshes}
        hits = coincident(((m, point), point[1]) for m in meshes for point in keys[m])
        for m in meshes:
            if m.sticky == 'SHARED_VERTEX':
                verts = {p[0] for p in keys[m] if (m, p) in hits}
                m.select(vertices=[l for l in m.loops if (l.vert in verts) != inverse])
            else:
                m.select(vertices=[l for l in m.loops if ((m, m.key(l)) in hits) != inverse])
    return {'FINISHED'}


def select(context, key, value):
    if key == 'unpin_all':
        for m in maps(context):
            for l in m.loops:
                l[m.layer].pin_uv = False
            m.update()
        return {'FINISHED'}
    if key == 'nonoverlap':
        return overlap(context, key, value)

    constraint = key == 'constraint'
    if constraint:
        key = context.window_manager.axismeld_uv_fields.limit.lower()
        if key == 'off':
            raise ValueError(t(context, 'Choose a selection constraint', '请先选择约束类型'))
    from .image_view import source_image
    image = source_image(context.space_data) if context.space_data.type == 'IMAGE_EDITOR' else None
    if key == 'by_image' and not image:
        raise ValueError(t(context, 'Select an image', '请先选择图像'))
    meshes = maps(context)
    if key not in {'by_image', 'boundary', 'uv_seams', 'unmapped'} and not any(m.selected for m in meshes):
        raise ValueError(t(context, 'Select UVs first', '请先选择 UV'))
    # Shell conversion works identically in the 3D view and the UV editor.
    face_mode = key in {'to_faces', 'direct_faces', 'contained', 'by_image', 'unmapped', 'shell', 'front',
                        'back', 'face_path', 'face_perimeter'}
    vertex_mode = key in {'to_vertices', 'vertex_perimeter', 'to_uv', 'uv_perimeter', 'uv_loop', 'symmetry_select'}
    targets = {}
    for m in meshes:
        if vertex_mode:
            result = _vertices(context, m, key)
        elif key == 'face_path':
            result = _face_path(context, m)
        elif key == 'face_perimeter':
            result = {l.face for l in _perimeter(m)}
        elif key == 'direct_faces' and m.mode == 'EDGE':
            result = {l.face for side in m.edges.values() if any(m.edge(s) for s in side) for l in side}
        elif key == 'direct_faces' and m.mode == 'FACE':
            result = [f for f in m.faces if m.face(f)]
        elif key in {'to_faces', 'direct_faces'}:
            points = {m.key(l) for l in m.selected}
            result = [f for f in m.faces if any(m.key(l) in points for l in f.loops)]
        elif key == 'contained':
            result = [f for f in m.faces if m.face(f)]
        elif key == 'by_image':
            slots = _using_image(m.obj, image)
            result = [f for f in m.faces if f.material_index in slots]
        elif key == 'unmapped':
            result = [f for f in m.faces if abs(_face_area(m, f)) < 1e-12]
        elif key == 'shell':
            result = {l.face for shell in m.selected_shells() for l in shell}
        elif key in {'front', 'back'}:
            sign = 1 if key == 'front' else -1
            result = [f for f in m.faces if any(m.vertex(l) for l in f.loops) and sign * _face_area(m, f) > 0]
        else:
            result = _edges(m, key, constraint)
        targets[m.obj.data.session_uid] = result
    # A mode change can clear flags. Compute targets first, then read the new mode.
    if vertex_mode:
        mask = 'vertex' if key in {'to_vertices', 'vertex_perimeter'} else 'uv'
    else:
        mask = 'face' if face_mode else 'edge'
    select_mask(context, mask, 0)
    for m in maps(context):
        result = targets[m.obj.data.session_uid]
        if vertex_mode:
            m.select(vertices=result)
        elif face_mode:
            m.select(faces=result)
        else:
            m.select(edges=result)
    return {'FINISHED'}


COMMANDS = dict.fromkeys(('unpin_all', 'nonoverlap', 'boundary', 'uv_seams', 'unmapped', 'constraint', 'to_faces',
                          'contained', 'by_image', 'to_loop', 'to_ring', 'to_perimeter', 'to_border',
                          'to_vertices', 'vertex_perimeter', 'to_edges', 'contained_edges', 'direct_faces',
                          'face_path', 'face_perimeter', 'to_uv', 'uv_perimeter', 'uv_loop', 'symmetry_select',
                          'loop_grow', 'loop_shrink'), select)
