# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cross-section fitting for a single existing quad strip. No topology changes."""
from math import isfinite

import bmesh
import bpy
from bpy.props import FloatProperty

from .translations import iface


_STRIP = 'Select one continuous edge loop in a visible regular quad strip'
_SUPPORT = 'Edge Flow needs an unambiguous continuation on at least one side of every cross-section'
_INVALID = 'Edge Flow would fold or collapse a face, or the source strip is degenerate'


def _regular(vertex):
    edges = tuple(vertex.link_edges)
    faces = tuple(vertex.link_faces)
    if (vertex.hide or not vertex.is_manifold or
            (len(edges), len(faces)) != ((3, 2) if vertex.is_boundary else (4, 4)) or
            any(e.hide or not (e.is_boundary or e.is_contiguous) for e in edges) or
            any(f.hide or len(f.verts) != 4 or any(v.hide for v in f.verts) for f in faces)):
        raise ValueError(_STRIP)
    return edges


def _continuation(edge, center, selected):
    """The unique outgoing edge which does not share a quad with the incoming one."""
    side = edge.other_vert(center)
    if side in selected:
        raise ValueError(_STRIP)
    if (not side.hide and edge.is_boundary and side.is_boundary and side.is_manifold and
            len(side.link_edges) == 2 and len(side.link_faces) == 1):
        return side, None
    links = _regular(side)
    incoming = set(edge.link_faces)
    onward = [e for e in links if e != edge and incoming.isdisjoint(e.link_faces)]
    if not onward and side.is_boundary and not edge.is_boundary:
        return side, None
    if len(onward) != 1:
        raise ValueError(_SUPPORT)
    outer = onward[0].other_vert(side)
    if outer.hide or outer in selected:
        raise ValueError(_SUPPORT)
    return side, outer


def _handles(center, incident, selected):
    links = _regular(center)
    if len(incident) not in {1, 2}:
        raise ValueError(_STRIP)
    # The two quads on either side of each incident edge must agree, even at open ends.
    cross = None
    for edge in incident:
        if not edge.is_manifold or not edge.is_contiguous:
            raise ValueError(_STRIP)
        pair = {e for face in edge.link_faces for e in face.edges if e != edge and center in e.verts}
        if len(pair) != 2 or (cross is not None and cross != pair):
            raise ValueError(_STRIP)
        cross = pair
    a, b = (_continuation(edge, center, selected) for edge in links if edge in cross)
    if (a[1] is None and b[1] is None) or not set(a).isdisjoint(b):
        raise ValueError(_SUPPORT)
    return a, b


def _fit(center, left, right, strength):
    a, prev = left
    b, following = right
    chord = b.co - a.co
    length = chord.length
    if not isfinite(length) or length <= 0:
        raise ValueError(_INVALID)
    axis = chord / length
    t = (center.co - a.co).dot(axis) / length
    if not 1e-5 < t < 1.0 - 1e-5:
        raise ValueError(_INVALID)

    def handle(side, outer, direction):
        tangent = side.co - outer.co if outer is not None else direction
        projected = tangent.dot(direction)
        # Keep projected tangents monotone and reject nearly perpendicular supports.
        if not isfinite(projected) or not projected > tangent.length * 0.35:
            raise ValueError(_SUPPORT)
        return side.co + tangent * (length / (3.0 * projected))

    p = handle(a, prev, axis)
    q = handle(b, following, -axis)
    # De Casteljau at the original projected fraction, not necessarily the midpoint.
    middle = p.lerp(q, t)
    first = a.co.lerp(p, t).lerp(middle, t)
    last = middle.lerp(q.lerp(b.co, t), t)
    result = center.co.lerp(first.lerp(last, t), strength)
    if not all(isfinite(x) for x in result):
        raise ValueError(_INVALID)
    return result if (result - center.co).length > length * 1e-6 else center.co.copy()


def _check_faces(targets):
    for face in {f for vertex in targets for f in vertex.link_faces}:
        before = [v.co for v in face.verts]
        after = [targets.get(v, v.co) for v in face.verts]
        normal = (before[2] - before[0]).cross(before[3] - before[1])
        normal.normalize()
        for points in (before, after):
            for i, co in enumerate(points):
                a, b = points[(i + 1) % 4] - co, points[i - 1] - co
                area = a.cross(b).dot(normal)
                if not isfinite(area) or not area > 1e-6 * a.length * b.length:
                    raise ValueError(_INVALID)


def fit_points(bm, edges, strength=1.0):
    """Plan without mutating bm. Supply live edges belonging to bm and consume before topology edits."""
    selected = {}
    edges = set(edges)
    if len(edges) < 2 or not 0.0 <= strength <= 1.0 or not bm.is_valid:
        raise ValueError(_STRIP)
    for edge in edges:
        if not edge.is_valid or edge.hide:
            raise ValueError(_STRIP)
        for v in edge.verts:
            selected.setdefault(v, []).append(edge)
    pending = [next(iter(selected))]
    visited = set()
    while pending:
        v = pending.pop()
        if v not in visited:
            visited.add(v)
            pending.extend(e.other_vert(v) for e in selected[v])
    if len(visited) != len(selected):
        raise ValueError(_STRIP)
    targets = {}
    for v, incident in selected.items():
        a, b = _handles(v, incident, selected)
        targets[v] = _fit(v, a, b, strength)
    _check_faces(targets)
    return targets


def source_stamp(context):
    """Augment the options dialog's selection signature with both rows of supports."""
    stamps = []
    for obj in context.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(obj.data)
        edges = tuple(edge for edge in bm.edges if edge.select)
        vertices = {v for edge in edges for v in edge.verts}
        near = vertices | {e.other_vert(v) for v in vertices for e in v.link_edges}
        around = near | {e.other_vert(v) for v in near for e in v.link_edges}
        faces = {face for pt in near for face in pt.link_faces}
        stamps.append((obj.data.session_uid, tuple(hash(edge) for edge in edges),
                       frozenset((hash(v), tuple(v.co)) for v in around),
                       frozenset(tuple(hash(v) for v in face.verts) for face in faces)))
    return tuple(stamps)


class MESH_OT_axismeld_edge_flow(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_edge_flow'
    bl_label = 'Edit Edge Flow'
    bl_description = 'Fit selected edges to the curvature across a regular quad strip'
    bl_options = {'UNDO', 'INTERNAL'}

    flow_strength: FloatProperty(name='Flow Strength', subtype='FACTOR', default=1.0,
                                 min=0.0, max=1.0, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        obj = context.edit_object
        view = context.space_data
        return bool(context.mode == 'EDIT_MESH' and getattr(view, 'type', '') == 'VIEW_3D'
                    and obj and obj == context.active_object and tuple(context.objects_in_mode) == (obj,)
                    and context.scene.is_editable and obj.data.users == 1 and not obj.data.shape_keys
                    and all(x.is_editable and not x.library and not x.override_library for x in (obj, obj.data))
                    and tuple(context.tool_settings.mesh_select_mode) == (False, True, False)
                    and obj.data.total_edge_sel >= 2 and not obj.data.total_face_sel
                    and not (view.local_view is not None and view.axismeld_isolate_counts()))

    def execute(self, context):
        mesh = context.edit_object.data
        bm = bmesh.from_edit_mesh(mesh)
        try:
            targets = fit_points(bm, (e for e in bm.edges if e.select), self.flow_strength)
        except ValueError as exc:
            self.report({'WARNING'}, iface(str(exc)))
            return {'CANCELLED'}
        original = {v: v.co.copy() for v in targets}
        if all(original[v] == co for v, co in targets.items()):
            self.report({'INFO'}, iface('No edge flow adjustment needed'))
            return {'CANCELLED'}

        def apply(points):
            for v, co in points.items():
                v.co = co
            bm.normal_update()
            bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=False)

        try:
            apply(targets)
        except (RuntimeError, ValueError, ReferenceError) as exc:
            apply(original)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}
