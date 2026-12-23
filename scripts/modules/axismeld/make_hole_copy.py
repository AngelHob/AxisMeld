# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A separate perforated surface from two nested faces of one edit mesh."""

from collections import Counter
from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from bpy.types import Operator
from mathutils import Vector, geometry


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _source(context):
    obj = context.edit_object
    bm = bmesh.from_edit_mesh(obj.data)
    faces = [face for face in bm.faces if face.select]
    if (len(faces) != 2 or sum(len(face.verts) for face in faces) > 1024 or
            any(face.hide or any(edge.hide for edge in face.edges) or
                any(v.hide for v in face.verts) for face in faces) or
            set(faces[0].verts).intersection(faces[1].verts)):
        raise ValueError
    rings = tuple(tuple(tuple(v.co) for v in f.verts) for f in sorted(
        faces, key=lambda f: f.calc_area(), reverse=True))
    return (context.scene.session_uid, context.view_layer.as_pointer(), context.collection.session_uid,
            obj.session_uid, obj.data.session_uid, tuple(map(tuple, obj.matrix_world)), rings)


def _edges(ring):
    return zip(ring, ring[1:] + ring[:1])


def _project_parallel(points, split, plane):
    # Work relative to each ring's first point. The gap must not make a warped
    # or tilted contour appear flat merely by inflating the tolerance.
    def plane_normal(ring):
        local = [p - ring[0] for p in ring]
        size = max(p.length for p in local)
        if not isfinite(size) or size <= 0:
            raise ValueError
        unit = [p / size for p in local]
        normal = geometry.normal(unit)
        if (not all(isfinite(x) for x in normal) or normal.length_squared < 0.99 or
                any(abs(normal.dot(p)) > 1e-6 for p in unit)):
            raise ValueError
        return normal, size

    normal, outer_size = plane_normal(points[:split])
    other, inner_size = plane_normal(points[split:])
    if normal.cross(other).length > 1e-6:
        raise ValueError
    gap = normal.dot(points[split])
    if (not isfinite(gap) or abs(gap) > 16 * min(outer_size, inner_size) or
            any(abs(normal.dot(p) - gap) > inner_size * 2e-6 for p in points[split:])):
        raise ValueError
    # Project into the outer plane for CDT, then move the result origin only.
    projected = [p - normal * normal.dot(p) for p in points]
    if any(abs(normal.dot(p)) > outer_size * 1e-6 for p in projected):
        raise ValueError
    fraction = {'OUTER': 0.0, 'MIDDLE': 0.5, 'INNER': 1.0}[plane]
    return projected, normal * (gap * fraction)


def _surface(matrix, rings, plane=None):
    # Subtract the anchor before transforming to avoid world-translation cancellation.
    linear = matrix.to_3x3()
    det = linear.determinant()
    anchor = Vector(rings[0][0])
    points = [linear @ (Vector(v) - anchor) for ring in rings for v in ring]
    origin = matrix @ anchor
    if plane is not None:
        if not all(isfinite(x) for p in points for x in p):
            raise ValueError
        points, shift = _project_parallel(points, len(rings[0]), plane)
        origin += shift
    size = max(p.length for p in points)
    if (not isfinite(det) or det == 0 or not isfinite(size) or size <= 0 or
            not all(isfinite(c) for p in points for c in p)):
        raise ValueError
    count, split = len(points), len(rings[0])
    unit = [p / size for p in points]
    normal = geometry.normal(unit[:split])
    if normal.length_squared < 0.99 or any(abs(normal.dot(p)) > 1e-6 for p in unit):
        raise ValueError
    if det < 0:
        normal.negate()
    u = normal.orthogonal().normalized()
    v = normal.cross(u)
    xy = [Vector((p.dot(u), p.dot(v))) for p in unit]
    outer, inner = list(range(split)), list(range(split, count))

    def area2(indices):
        return sum(xy[a].cross(xy[b]) for a, b in _edges(indices))

    outside, inside = area2(outer), area2(inner)
    area = abs(outside) - abs(inside)
    if abs(inside) < 1e-10 or area < 1e-8:
        raise ValueError
    if outside < 0:
        outer.reverse()
    if inside > 0:
        inner.reverse()
    bounds = [*_edges(outer), *_edges(inner)]
    # BLI_delaunay_2d.hh: CDT_INSIDE_WITH_HOLES (even-odd). Pass both closed
    # polygons as face constraints. Bare edges can leave the center filled.
    verts, _, faces, origins, _, _ = geometry.delaunay_2d_cdt(xy, [], [outer, inner], 2, 1e-7)
    if (len(verts) != count or len(faces) != count or len(origins) != count or
            any(len(ids) != 1 for ids in origins)):
        raise ValueError
    indices = [ids[0] for ids in origins]
    if sorted(indices) != list(range(count)):
        raise ValueError
    triangles = []
    directed = Counter()
    total = 0.0
    for face in faces:
        if len(face) != 3:
            raise ValueError
        tri = [indices[i] for i in face]
        a = area2(tri)
        if abs(a) < 1e-12:
            raise ValueError
        if a < 0:
            tri.reverse()
        total += abs(a)
        directed.update(_edges(tri))
        triangles.append(tri)
    # Every input boundary once, every interior edge exactly twice, in opposite directions.
    if abs(total - area) > 1e-6 * area or any(n != 1 for n in directed.values()):
        raise ValueError
    if {(a, b) for a, b in directed if (b, a) not in directed} != set(bounds):
        raise ValueError
    return origin, normal, points, triangles


class MESH_OT_axismeld_m3_make_hole_copy(Operator):
    bl_idname = 'mesh.axismeld_m3_make_hole_copy'
    bl_label = 'Make Hole Copy from Two Faces'
    bl_options = {'INTERNAL', 'UNDO'}

    offset: FloatProperty(name='Normal Offset', subtype='DISTANCE', unit='LENGTH',
                          options={'SKIP_SAVE'})
    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    plane: EnumProperty(items=(('OUTER', 'Outer', ''), ('MIDDLE', 'Middle', ''), ('INNER', 'Inner', '')),
                        default='OUTER', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        obj = context.edit_object
        view = context.space_data
        return bool(context.mode == 'EDIT_MESH' and obj and obj == context.active_object and
                    view and view.type == 'VIEW_3D' and not view.local_view and
                    context.collection and context.collection.is_editable and
                    context.scene.is_editable and obj.is_editable and obj.data.is_editable and
                    not obj.modifiers and not obj.data.shape_keys and
                    len(context.objects_in_mode) == 1 and obj.data.total_face_sel == 2 and
                    tuple(context.tool_settings.mesh_select_mode) == (False, False, True) and
                    obj.visible_get(view_layer=context.view_layer, viewport=view) and
                    hasattr(geometry, 'delaunay_2d_cdt'))

    def invoke(self, context, _event):
        try:
            self._start = _source(context)
        except ValueError:
            self.report({'WARNING'}, _text(context, 'Select two separate visible faces (up to 1024 corners)',
                                          '请选择两张不共点的可见面，合计最多 1024 个角'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(self, width=410)

    def draw(self, context):
        self.layout.label(text=_text(context, 'New triangulated surface only. Rendering disabled.',
                                     '仅生成开孔三角网格片，默认不渲染。'), translate=False)
        if self.show_options:
            self.layout.label(text=_text(context, 'Project parallel contours onto',
                                         '将平行轮廓正投影到'), translate=False)
            row = self.layout.row(align=True)
            for key, en, zh in (('OUTER', 'Outer Plane', '外轮廓面'), ('MIDDLE', 'Midplane', '中间面'),
                                ('INNER', 'Inner Plane', '内轮廓面')):
                row.prop_enum(self, 'plane', key, text=_text(context, en, zh), translate=False)
        self.layout.prop(self, 'offset', text=_text(context, 'Normal Offset', '法向偏移'), translate=False)
        if self.show_options:
            self.layout.label(text=_text(context, 'Offset from the chosen plane. Check for overlap.',
                                         '从所选平面偏移，注意与原件重叠。'), translate=False, icon='INFO')
        elif self.offset == 0:
            self.layout.label(text=_text(context, 'Zero offset overlaps the original surface.',
                                         '偏移为零时与原面重叠。'), translate=False, icon='INFO')

    def execute(self, context):
        if not self.poll(context) or not isfinite(self.offset):
            return {'CANCELLED'}
        mesh = result = None
        try:
            source = _source(context)
            if source != getattr(self, '_start', None):
                raise ValueError
            origin, normal, points, triangles = _surface(context.edit_object.matrix_world, source[-1],
                                                         self.plane if self.show_options else None)
            location = origin + normal * self.offset
            if not all(isfinite(c) for c in location):
                raise ValueError
            name = _text(context, 'Hole Copy', '开孔副本')
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(points, [], triangles)
            mesh.update()
            result = bpy.data.objects.new(name, mesh)
            result.location = location
            result.hide_render = True
            context.collection.objects.link(result)
            context.view_layer.update()
            if (tuple(result.users_scene) != (context.scene,) or
                    not result.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
                raise ValueError
        except Exception:
            if result is not None:
                bpy.data.objects.remove(result, do_unlink=True)
            if mesh is not None and not mesh.users:
                bpy.data.meshes.remove(mesh)
            if self.show_options:
                self.report({'WARNING'}, _text(context, 'Use parallel planes, strictly nested projections '
                                              'and a visible local collection',
                                              '请使用投影严格内含的两张平行平面多边形和可见本地集合'))
            else:
                self.report({'WARNING'}, _text(context, 'Use two nested coplanar faces and a visible local collection',
                                              '请使用严格内含的两张共面多边形和可见本地集合'))
            return {'CANCELLED'}
        return {'FINISHED'}
