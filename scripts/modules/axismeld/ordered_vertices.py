# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Move edit vertices in a verified pick order. Neither action changes mesh connectivity."""

from math import isfinite
from typing import NamedTuple

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty
from mathutils import Vector

from . import component_options_preview as preview, component_pick_order as picks, edit_session
from . import ordered_vertex_math as geometry
from .custom_axis import text


_SETTINGS = edit_session.Settings()  # Dialog lifecycle only. No persistent settings or session writes.
_ISSUES = {
    'count': ('Pick at least three vertices.', '请依次点选至少三个顶点。'),
    'pairs': ('Pick an even number of vertices.', '请依次点选偶数个顶点。'),
    'order': ('Pick each vertex again in order.', '请按顺序重新逐个点选顶点。'),
    'matrix': ('Check mesh coordinates and transform.', '请检查网格坐标和物体变换。'),
    'endpoints': ('First and last vertices coincide.', '首末两个顶点的位置重合。'),
    'length': ('Zero-length segment. Try Even spacing.', '存在零长段，请改用等距排列。'),
    'precision': ('Spacing below mesh precision.', '目标间距低于网格坐标精度。'),
    'hidden': ('Reveal adjacent hidden geometry first.', '请先显示相邻的隐藏边面。'),
    'edge': ('This would collapse an edge.', '此次移动会使边塌陷。'),
    'face': ('This would collapse a face.', '此次移动会使面塌陷或面角重合。'),
    'same': ('Vertices already in place.', '顶点已位于目标位置。'),
}


def _available(context, match):
    obj = context.edit_object
    view = context.space_data
    if (context.mode != 'EDIT_MESH' or not obj or obj != context.active_object or
            getattr(view, 'type', '') != 'VIEW_3D' or tuple(context.objects_in_mode) != (obj,) or
            tuple(context.tool_settings.mesh_select_mode) != (True, False, False) or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            not context.scene.is_editable or getattr(view, 'axismeld_isolate_session', 0)):
        return False
    mesh = obj.data
    count = mesh.total_vert_sel
    return (count <= preview.LIMIT and (count >= 2 and count % 2 == 0 if match else count >= 3)
            and mesh.users == 1 and not mesh.shape_keys and not obj.hide_select
            and obj.visible_get(view_layer=context.view_layer, viewport=view)
            and all(item.is_editable and not item.library and not item.override_library for item in (obj, mesh)))


class _OrderStamp(NamedTuple):
    revision: int | None
    members: tuple


def _order(context, obj, bm):
    revision, ordered = picks.read_order(context, obj, bm)
    return _OrderStamp(revision, tuple(map(hash, ordered))), ordered


def _validate(changes, straight=()):
    """Check every touched element against the simultaneous result, including unselected neighbors."""
    if not changes:
        raise ValueError('same')
    edges = {e for v in changes for e in v.link_edges}
    faces = {f for v in changes for f in v.link_faces}
    if any(e.hide for e in edges) or any(f.hide for f in faces):
        raise ValueError('hidden')

    def point(vertex):
        return changes[vertex] if vertex in changes else tuple(vertex.co)

    if any(point(e.verts[0]) == point(e.verts[1]) for e in edges):
        raise ValueError('edge')
    for face in faces:
        if (straight and all(v in straight for v in face.verts)) or not geometry.face_valid(
                tuple(point(v) for v in face.verts)):
            raise ValueError('face')


def _candidate(context, op):
    obj = context.edit_object
    bm = bmesh.from_edit_mesh(obj.data)
    stamp, ordered = _order(context, obj, bm)
    if not ordered or stamp != op._stamp[-1]:
        raise ValueError('order')
    world = obj.matrix_world
    linear = world.to_3x3()
    determinant = linear.determinant()
    points = tuple(tuple(v.co) for v in ordered)
    if (not isfinite(determinant) or not determinant or not all(isfinite(x) for row in world for x in row)
            or not all(isfinite(x) for point in points for x in point)):
        raise ValueError('matrix')
    if op.match:
        pairs = geometry.pairs(len(points), op.pairing, op.reverse)
        moves = [(src, points[dst]) for src, dst in pairs]
    else:
        dest = geometry.arrange(points, linear, op.spacing)
        moves = [(i, dest[i]) for i in range(1, len(points) - 1)]
    changes = {ordered[i]: co for i, co in moves if points[i] != co}
    _validate(changes, () if op.match else set(ordered))
    return bm, changes, points, moves


def _issue(context, error):
    return text(context, *_ISSUES.get(str(error), _ISSUES['matrix']))


def _commit(mesh, bm, changes):
    old = {v: v.co.copy() for v in changes}

    def write(values):
        for vertex, point in values.items():
            vertex.co = point
        bm.normal_update()
        bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=False)

    try:
        write(changes)
    except Exception:
        write(old)
        raise


class _Ordered(preview.Dialog):
    bl_options = {'INTERNAL', 'UNDO'}
    operation = 'APPLY'

    @classmethod
    def poll(cls, context):
        return _available(context, cls.match)

    def _settings(self):
        return _SETTINGS

    def _snapshot(self, context):
        if not self.poll(context):
            return None
        stamp = preview.snapshot(context, self.bl_idname)
        obj = context.edit_object
        bm = bmesh.from_edit_mesh(obj.data)
        if not stamp or bm.select_mode != {'VERT'} or bm.verts.layers.shape:
            return None
        return (*stamp, _order(context, obj, bm)[0])

    def invoke(self, context, _event):
        title = text(context, self.bl_label, '按顺序配对顶点' if self.match else '按点选顺序排列顶点')
        return self.open_preview(context, width=440, title=title, translate=False)

    def _plan(self, context):
        try:
            bm, changes, points, moves = _candidate(context, self)
        except ValueError as exc:
            message = _issue(context, exc)
            if str(exc) in {'order', 'matrix'}:
                return preview.Preview(message)
            obj = context.edit_object
            bm = bmesh.from_edit_mesh(obj.data)
            ordered = picks.ordered_elements(context, obj, bm)
            source = tuple(tuple(obj.matrix_world @ v.co) for v in ordered)
            return preview.Preview(message, points=source, labels=preview.ranked_labels(source),
                                   revision=self._stamp[-1].revision)
        matrix = context.edit_object.matrix_world
        source = tuple(tuple(matrix @ Vector(p)) for p in points)
        targets = tuple(tuple(matrix @ Vector(p)) for _, p in moves)
        lines = [] if self.match else [source[0], source[-1]]
        for (i, _), target in zip(moves, targets):
            if source[i] != target:
                lines.extend((source[i], target))
        labels = preview.ranked_labels(source)
        count = len(changes)
        note = text(context, f'Picked {len(points)}    Moving {count}', f'已点选 {len(points)} 个顶点    移动 {count} 个')
        return preview.Preview(note, tuple(lines), source, targets, labels=labels,
                               revision=self._stamp[-1].revision)

    def _submit(self, ctx, settings):
        try:
            bm, changes, _, _ = _candidate(ctx, self)
            _commit(ctx.edit_object.data, bm, changes)
        except ValueError as exc:
            self.report({'WARNING'}, _issue(ctx, exc))
            return {'CANCELLED'}
        except (ArithmeticError, RuntimeError, ReferenceError, TypeError) as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class MESH_OT_axismeld_arrange_vertices(_Ordered, bpy.types.Operator):
    bl_idname = 'mesh.axismeld_arrange_vertices'
    bl_label = 'Arrange Vertices by Pick Order'
    match = False

    spacing: EnumProperty(name='Spacing', items=(('EVEN', 'Even', ''), ('WORLD', 'World Length', '')),
                          default='EVEN', options={'SKIP_SAVE'})

    def draw(self, context):
        row = self.layout.row(align=True)
        row.prop_enum(self, 'spacing', 'EVEN', text=text(context, 'Even', '等距'), translate=False)
        row.prop_enum(self, 'spacing', 'WORLD', text=text(context, 'Original World Lengths', '原世界段长比例'),
                      translate=False)
        self.layout.label(text=text(context, 'First and last picks stay fixed.', '保持首末两个点的位置不变。'),
                          translate=False)
        self.draw_summary()


class MESH_OT_axismeld_match_vertex_pairs(_Ordered, bpy.types.Operator):
    bl_idname = 'mesh.axismeld_match_vertex_pairs'
    bl_label = 'Match Vertex Pairs'
    match = True

    pairing: EnumProperty(name='Pairing', items=(('HALVES', 'First Half to Second', ''),
                                                ('ALTERNATE', 'Consecutive Pairs', '')),
                          default='HALVES', options={'SKIP_SAVE'})
    reverse: BoolProperty(name='Reverse', options={'SKIP_SAVE'})

    def draw(self, context):
        row = self.layout.row(align=True)
        row.prop_enum(self, 'pairing', 'HALVES', text=text(context, 'Two Halves', '前后两组'), translate=False)
        row.prop_enum(self, 'pairing', 'ALTERNATE', text=text(context, 'Consecutive Pairs', '逐对'), translate=False)
        self.layout.prop(self, 'reverse', text=text(context, 'Swap Source and Target', '反向（交换源和目标）'),
                         translate=False)
        count = len(self._stamp[-1].members)
        if count >= 2 and count % 2 == 0:
            pairs = geometry.pairs(count, self.pairing, self.reverse, limit=3)
            example = '    '.join(f'{a + 1} → {b + 1}' for a, b in pairs) + (' …' if count > 6 else '')
            self.layout.label(text=text(context, 'Move only, no weld    ', '仅移动，不焊接    ') + example,
                              translate=False)
        self.draw_summary()


classes = (MESH_OT_axismeld_arrange_vertices, MESH_OT_axismeld_match_vertex_pairs)
