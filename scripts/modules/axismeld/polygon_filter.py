# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-shot predicates on visible edit-mesh faces or edges."""

import math

import bmesh
from bpy.props import EnumProperty, FloatProperty
from bpy.types import Operator

from .cleanup_selection import _text


_FACE = (('TRI', 'Triangles', '三角面'), ('QUAD', 'Quads', '四边面'),
         ('NGON', '5+ Sides', '五边及以上'), ('AREA', 'Area', '面积'))
_EDGE = (('BOUNDARY', 'Mesh Boundary', '网格边界'), ('WIRE', 'Loose', '松散边'),
         ('SHARP', 'Marked Sharp', '标记锐边'), ('LENGTH', 'Length', '长度'))
_HOW = (('FILTER', 'Keep Matches', '选中项筛选'), ('SET', 'Replace', '替换'),
        ('ADD', 'Add', '添加'), ('REMOVE', 'Subtract', '减选'))
_COMPARE = (('LE', 'At Most', '不大于'), ('GE', 'At Least', '不小于'))
_TESTS = {
    'TRI': lambda face: len(face.verts) == 3,
    'QUAD': lambda face: len(face.verts) == 4,
    'NGON': lambda face: len(face.verts) > 4,
    'BOUNDARY': lambda edge: edge.is_boundary,
    'WIRE': lambda edge: edge.is_wire,
    'SHARP': lambda edge: not edge.smooth,
}


def _choice(items, default):
    return EnumProperty(items=tuple((key, label, '') for key, label, _ in items),
                        default=default, options={'SKIP_SAVE'})


def _subject(context):
    obj, view = context.edit_object, context.space_data
    if (context.mode != 'EDIT_MESH' or getattr(view, 'type', '') != 'VIEW_3D' or
            not obj or obj != context.active_object or tuple(context.objects_in_mode) != (obj,) or
            not context.scene.is_editable or obj.data.users != 1 or
            any(not item.is_editable or item.library or item.override_library for item in (obj, obj.data)) or
            not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return None
    domain = {(False, False, True): 'FACE', (False, True, False): 'EDGE'}.get(
        tuple(context.tool_settings.mesh_select_mode))
    if not domain or (view.local_view is not None and not getattr(view, 'axismeld_isolate_session', 0)):
        return None
    return (domain, context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            view.as_pointer(), context.scene.session_uid, context.view_layer.as_pointer(),
            obj.session_uid, obj.data.session_uid, getattr(view, 'axismeld_isolate_session', 0))


def _scope(context):
    if context.space_data.local_view is None:
        return None
    # Empty or stale local masks never authorize a whole-mesh operation.
    return tuple(context.space_data.axismeld_isolate_faces() or ())


def _candidates(bm, domain, scope):
    if domain == 'FACE':
        if scope is None:
            return (face for face in bm.faces if not face.hide)
        bm.faces.ensure_lookup_table()
        return (bm.faces[i] for i in scope if not bm.faces[i].hide)
    if scope is None:
        return (edge for edge in bm.edges if not edge.hide)
    bm.faces.ensure_lookup_table()
    return {edge for i in scope if not bm.faces[i].hide for edge in bm.faces[i].edges if not edge.hide}


def _changes_protected_face(bm, scope, plan):
    # Mirror BM_mesh_select_mode_flush's edge-to-face step before changing any shared edge.
    visible = None if scope is None else set(scope)
    for i, face in enumerate(bm.faces):
        if not face.hide and (visible is None or i in visible):
            continue
        after = not face.hide and all(plan.get(edge, edge.select) for edge in face.edges)
        if face.select != after:
            return True
    return False


class VIEW3D_OT_axismeld_polygon_filter(Operator):
    bl_idname = 'view3d.axismeld_polygon_filter'
    bl_label = 'Filter Polygon Components Once'
    bl_options = {'INTERNAL', 'UNDO'}

    face_test: _choice(_FACE, 'TRI')
    edge_test: _choice(_EDGE, 'BOUNDARY')
    combine: _choice(_HOW, 'SET')
    compare: _choice(_COMPARE, 'LE')
    limit: FloatProperty(default=1.0, min=0.0, precision=5, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _subject(context) is not None

    def invoke(self, context, event):
        self._source = _subject(context)
        if not self._source:
            return {'CANCELLED'}
        self._scope = _scope(context)
        if self._scope == ():
            self.report({'WARNING'}, _text(context, 'No valid isolated faces', '没有有效的独显面范围'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=430, title=_text(context, 'Filter Polygon Components Once', '多边形组件筛选（单次）'),
            confirm_text=_text(context, 'Apply', '应用'), translate=False)

    def draw(self, context):
        layout = self.layout

        def choices(prop, options):
            row = layout.row(align=True)
            for key, en, zh in options:
                cell = row.row(align=True)
                cell.enabled = key != 'WIRE' or self._scope is None
                cell.prop_enum(self, prop, key, text=_text(context, en, zh), translate=False)

        face = self._source[0] == 'FACE'
        if face:
            choices('face_test', _FACE)
        else:
            choices('edge_test', _EDGE)
        test = self.face_test if face else self.edge_test
        if test in {'AREA', 'LENGTH'}:
            choices('compare', _COMPARE)
            unit = _text(context, 'Local Area (BU²)', '本地面积 (BU²)') if face else _text(
                context, 'Local Length (BU)', '本地长度 (BU)')
            layout.prop(self, 'limit', text=unit, translate=False)
        choices('combine', _HOW)
        layout.label(text=_text(context, 'Visible scope only, including occluded components',
                                '仅在当前显示范围内筛选，包含被遮挡的组件'), translate=False)
        if self.combine in {'SET', 'FILTER'}:
            layout.label(text=_text(context, 'No matches clears selection within this scope',
                                    '无匹配时清空范围内的选择'), icon='INFO', translate=False)

    def execute(self, context):
        source = _subject(context)
        if (not source or source != getattr(self, '_source', None) or _scope(context) != self._scope):
            self.report({'WARNING'}, _text(context, 'Mesh, mode or scope changed', '网格、模式或范围已变化'))
            return {'CANCELLED'}
        mesh = context.edit_object.data
        bm = bmesh.from_edit_mesh(mesh)
        domain = source[0]
        if domain == 'EDGE' and self._scope is not None and self.edge_test == 'WIRE':
            return {'CANCELLED'}
        if (bm.select_mode != {domain} or not math.isfinite(self.limit) or
                (self._scope is not None and any(i < 0 or i >= len(bm.faces) for i in self._scope))):
            return {'CANCELLED'}
        predicate = _TESTS.get(self.face_test if domain == 'FACE' else self.edge_test)
        combine, limit, upper = self.combine, self.limit, self.compare == 'LE'
        plan = {}
        for item in _candidates(bm, domain, self._scope):
            before = item.select
            if ((combine in {'FILTER', 'REMOVE'} and not before) or
                    (combine == 'ADD' and before)):
                continue
            if predicate is None:
                value = item.calc_area() if domain == 'FACE' else item.calc_length()
                if not math.isfinite(value):
                    self.report({'WARNING'}, _text(context, 'Invalid geometry measurement', '几何测量结果无效'))
                    return {'CANCELLED'}
                match = value <= limit if upper else value >= limit
            else:
                match = predicate(item)
            after = not match if combine == 'REMOVE' else match
            if before != after:
                plan[item] = after
        if not plan:
            self.report({'INFO'}, _text(context, 'Selection unchanged', '选择未变'))
            return {'CANCELLED'}
        if domain == 'EDGE' and _changes_protected_face(bm, self._scope, plan):
            self.report({'WARNING'}, _text(context, 'Shared edges would change a hidden or excluded face selection',
                                           '边选择同步会改变隐藏或范围外的面选择，已取消'))
            return {'CANCELLED'}
        for item, selected in plan.items():
            item.select_set(selected)
        bm.select_flush_mode()
        bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        return {'FINISHED'}


classes = (VIEW3D_OT_axismeld_polygon_filter,)
