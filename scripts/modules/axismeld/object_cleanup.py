# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Inspect a single base mesh before entering Edit Mode to select issues."""
from array import array
from hashlib import blake2b
from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, StringProperty
from bpy.types import Operator

from . import menubar_runtime, set_management
from .cleanup_selection import _CHECKS, _subject, _text
from .object_modeling_hotbox import object_modeling_targets, snapshot_targets


_DOMAINS = ('VERT', 'EDGE', 'FACE')
_EXTRA = {
    'VERT': (),
    'EDGE': (
        ('boundary', 'Open boundary edges', '开口边界边', lambda e, op: e.is_boundary),
        ('winding', 'Inconsistent winding', '相邻两面绕序不一致',
         lambda e, op: e.is_manifold and not e.is_contiguous),
        ('short_edge', 'Short or zero-length edges', '短边或零长度边',
         lambda e, op: e.calc_length() <= op.edge_limit),
    ),
    'FACE': (
        ('quad', 'Four-sided faces', '四边面', lambda f, op: len(f.verts) == 4),
        ('concave', 'Faces with concave corners', '含凹角的面',
         lambda f, op: f.normal.length_squared > 0 and any(not l.is_convex for l in f.loops)),
        ('nonplanar', 'Non-planar faces', '非平面面片',
         lambda f, op: _nonplanar(f, op.plane_limit)),
        ('small_face', 'Small or zero-area faces', '小面或零面积面',
         lambda f, op: f.calc_area() <= op.area_limit),
    ),
}
_LIMITS = {
    'short_edge': ('edge_limit', 'Length ≤ (local)', '长度上限（本地单位）'),
    'nonplanar': ('plane_limit', 'Plane deviation > (local)', '偏离中心平面的距离大于（本地单位）'),
    'small_face': ('area_limit', 'Area ≤ (local²)', '面积上限（本地单位²）'),
}


def _nonplanar(face, limit):
    if len(face.verts) < 4 or not face.normal.length_squared:
        return False
    center = face.calc_center_median()
    return any(abs((v.co - center).dot(face.normal)) > limit for v in face.verts)


def allowed(context, obj):
    view = context.space_data
    if (bpy.app.background or context.mode != 'OBJECT' or context.window_manager.is_interface_locked or
            getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or view.use_local_collections or
            not view.show_object_viewport_mesh or not view.show_object_select_mesh or
            not set_management.writable(context.scene) or not obj or obj.type != 'MESH' or
            obj.mode != 'OBJECT' or obj.is_evaluated or obj.hide_select or obj.modifiers or
            not set_management.writable(obj) or not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return False
    mesh = obj.data
    return bool(mesh and mesh.users == 1 and not mesh.is_editmode and not mesh.shape_keys and
                set_management.writable(mesh) and 0 < len(mesh.vertices) <= 1000000 and
                len(mesh.edges) <= 2000000 and len(mesh.polygons) <= 1000000 and len(mesh.loops) <= 4000000)


def can_start(context, *, cache=None):
    if context.mode == 'EDIT_MESH':
        return _subject(context) is not None
    targets = snapshot_targets(context, cache)
    return len(targets) == 1 and allowed(context, targets[0])


def _capture(context, uid):
    from .object_modeling_ops import _component_flags

    targets = object_modeling_targets(context, uid)
    if len(targets) != 1 or not allowed(context, targets[0]):
        raise ValueError(_text(context, 'Use one local single-user mesh without modifiers or shape keys',
                               '请选择一个本地独占网格，不含修改器或形态键'))
    obj = targets[0]
    mesh = obj.data
    active = context.view_layer.objects.active
    digest = blake2b(digest_size=24)
    for elements, name, width in ((mesh.vertices, 'co', 3), (mesh.edges, 'vertices', 2),
                                  (mesh.loops, 'vertex_index', 1), (mesh.polygons, 'loop_start', 1)):
        values = array('f' if name == 'co' else 'i', [0]) * (width * len(elements))
        if values:
            elements.foreach_get(name, values)
            digest.update(values)
    groups = (mesh.vertices, mesh.edges, mesh.polygons)
    flags = tuple(_component_flags(items) for items in groups)
    for selection, hidden in flags:
        if any(hidden):
            raise ValueError(_text(context, 'Reveal all components first', '请先显示全部隐藏组件'))
        digest.update(selection)
    stamp = (uid, obj.session_uid, obj.name, mesh.session_uid, active.session_uid if active else 0,
             tuple(map(len, groups)), len(mesh.loops), digest.digest(), tuple(context.tool_settings.mesh_select_mode))
    return obj, stamp, flags


def _checks(op):
    checks = [test for key, (_, _, test) in _CHECKS[op.domain].items() if getattr(op, key.lower())]
    for prop, _, _, predicate in (_EXTRA[op.domain] if op.show_options else ()):
        if getattr(op, prop):
            if prop in _LIMITS and not isfinite(getattr(op, _LIMITS[prop][0])):
                raise ValueError('Invalid tolerance')
            checks.append(lambda item, fn=predicate: fn(item, op))
    return checks


def _matches(bm, domain, checks):
    sequence = (bm.verts, bm.edges, bm.faces)[_DOMAINS.index(domain)]
    return bytes(any(test(item) for test in checks) for item in sequence)


def _inspect(mesh, domain, checks):
    bm = bmesh.new(use_operators=False)
    try:
        bm.from_mesh(mesh)
        if ((len(bm.verts), len(bm.edges), len(bm.faces)) !=
                (len(mesh.vertices), len(mesh.edges), len(mesh.polygons)) or
                any(not all(map(isfinite, vert.co)) for vert in bm.verts)):
            raise ValueError('Cannot inspect invalid mesh data')
        if domain == 'FACE':
            bm.normal_update()
        return _matches(bm, domain, checks)
    finally:
        bm.free()


def _replace(mesh, bm, domain, plan):
    seq = (bm.verts, bm.edges, bm.faces)[_DOMAINS.index(domain)]
    bm.select_history.clear()
    bm.faces.active = None
    for elements in (bm.faces, bm.edges, bm.verts):
        for element in elements:
            if element.select:
                element.select = False
    first = None
    for element, match in zip(seq, plan):
        if match:
            element.select_set(True)
            if first is None:
                first = element
    bm.select_flush_mode()
    if bytes(e.select for e in seq) != plan:
        raise RuntimeError('The selected components do not match the cleanup check')
    bm.select_history.add(first)
    if domain == 'FACE':
        bm.faces.active = first
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)


def _edit_subject(context, uid):
    from .normal_options import selection_signature
    source = _subject(context)
    if uid or source is None:
        raise ValueError('Use one complete edit mesh in Vertex, Edge or Face mode')
    bm = bmesh.from_edit_mesh(context.edit_object.data)
    if (bm.select_mode != {source[2]} or len(bm.verts) > 1000000 or len(bm.edges) > 2000000 or
            len(bm.faces) > 1000000 or any(e.hide for items in (bm.verts, bm.edges, bm.faces) for e in items)):
        raise ValueError('Reveal all components and use one selection mode')
    return source, selection_signature(context, 'cleanup')


def _clean_edit(context, op):
    from .object_modeling_ops import _selection, _restore_selection
    source = _edit_subject(context, op.target_uid)
    if source != op._stamp or source[0][2] != op.domain:
        raise ValueError(_text(context, 'Target changed. Open Cleanup again.', '目标已变化，请重新打开清理。'))
    checks = _checks(op)
    if not checks:
        raise ValueError(_text(context, 'Choose at least one check', '请至少勾选一项检查'))
    mesh = context.edit_object.data
    bm = bmesh.from_edit_mesh(mesh)
    if op.domain == 'FACE':
        bm.normal_update()
    plan = _matches(bm, op.domain, checks)
    if not any(plan):
        op.report({'INFO'}, _text(context, 'No matches. Selection unchanged.', '无匹配项，选择未变。'))
        return {'CANCELLED'}
    old = _selection(mesh)
    if old[0][_DOMAINS.index(op.domain)] == plan:
        return {'CANCELLED'}
    try:
        _replace(mesh, bm, op.domain, plan)
    except Exception:
        _restore_selection(mesh, old)
        raise
    op.report({'INFO'}, _text(context, 'Selected components', '已选组件') + f' · {sum(plan)}')
    return {'FINISHED'}


def _apply(context, obj, domain, checks, plan, flags, hovered):
    from .object_modeling_ops import _selection, _restore_selection

    layer = context.view_layer
    active = layer.objects.active
    old_mode = tuple(context.tool_settings.mesh_select_mode)
    old_edit = None
    mesh = obj.data
    try:
        if hovered:
            obj.select_set(True, view_layer=layer)
            layer.objects.active = obj
        if (bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='EDIT') != {'FINISHED'} or
                context.edit_object != obj or tuple(context.objects_in_mode) != (obj,)):
            raise RuntimeError('Could not enter single-object Mesh Edit Mode')
        old_edit = _selection(mesh)
        if old_mode != tuple(key == domain for key in _DOMAINS):
            bpy.ops.mesh.select_mode('EXEC_DEFAULT', False, type=domain, use_extend=False, use_expand=False)
        bm = bmesh.from_edit_mesh(mesh)
        if (bm.select_mode != {domain} or _matches(bm, domain, checks) != plan or
                any(e.hide for seq in (bm.verts, bm.edges, bm.faces) for e in seq)):
            raise RuntimeError('Edit mesh differs from the inspected mesh')
        _replace(mesh, bm, domain, plan)
    except Exception:
        try:
            if context.mode == 'EDIT_MESH' and context.edit_object == obj:
                context.tool_settings.mesh_select_mode = old_mode
                if old_edit is not None:
                    _restore_selection(mesh, old_edit)
        finally:
            try:
                if context.mode == 'EDIT_MESH' and context.edit_object == obj:
                    if bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT') != {'FINISHED'}:
                        raise RuntimeError('Could not restore Object Mode')
                if context.mode == 'OBJECT':
                    for seq, (selected, hidden) in zip((mesh.vertices, mesh.edges, mesh.polygons), flags):
                        if len(seq) != len(selected):
                            raise RuntimeError('Unexpected topology change during mode switch')
                        for e, select, hide in zip(seq, selected, hidden):
                            if e.select != select:
                                e.select = bool(select)
                            if e.hide != hide:
                                e.hide = bool(hide)
            finally:
                if hovered and context.mode == 'OBJECT':
                    obj.select_set(False, view_layer=layer)
                    layer.objects.active = active
        raise


class OBJECT_OT_axismeld_object_cleanup(Operator):
    bl_idname = 'object.axismeld_object_cleanup'
    bl_label = 'Cleanup — Select Problem Components'
    bl_options = {'UNDO', 'INTERNAL'}

    target_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    show_options: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})
    domain: EnumProperty(items=(('VERT', 'Vertices', ''), ('EDGE', 'Edges', ''), ('FACE', 'Faces', '')),
                         default='EDGE', options={'SKIP_SAVE'})
    non_manifold: BoolProperty(default=True, options={'SKIP_SAVE'})
    loose: BoolProperty(options={'SKIP_SAVE'})
    ngon: BoolProperty(default=True, options={'SKIP_SAVE'})
    boundary: BoolProperty(options={'SKIP_SAVE'})
    winding: BoolProperty(options={'SKIP_SAVE'})
    short_edge: BoolProperty(options={'SKIP_SAVE'})
    quad: BoolProperty(options={'SKIP_SAVE'})
    concave: BoolProperty(options={'SKIP_SAVE'})
    nonplanar: BoolProperty(options={'SKIP_SAVE'})
    small_face: BoolProperty(options={'SKIP_SAVE'})
    edge_limit: FloatProperty(default=0.00001, min=0.0, precision=6, options={'SKIP_SAVE'})
    plane_limit: FloatProperty(default=0.00001, min=0.0, precision=6, options={'SKIP_SAVE'})
    area_limit: FloatProperty(default=0.000001, min=0.0, precision=6, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (not bpy.app.background and context.mode in {'OBJECT', 'EDIT_MESH'} and
                getattr(context.space_data, 'type', '') == 'VIEW_3D')

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._editing = context.mode == 'EDIT_MESH'
            if self._editing:
                self._stamp = _edit_subject(context, self.target_uid)
                self.domain = self._stamp[0][2]
                obj = context.edit_object
            else:
                obj, self._stamp, _ = _capture(context, self.target_uid)
            self._target_name = obj.name
        except (AttributeError, ValueError, RuntimeError, ReferenceError, TypeError, MemoryError) as exc:
            self.report({'WARNING'}, str(exc) or 'Cannot inspect the mesh')
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=415, title=_text(context, 'Cleanup — Select Problem Components', '清理 · 选择问题组件'),
            confirm_text=_text(context, 'Select Matches', '选择匹配项'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._target_name, icon='MESH_DATA', translate=False)
        row = layout.row(align=True)
        row.enabled = not self._editing
        for key, en, zh in (('VERT', 'Vertices', '点'), ('EDGE', 'Edges', '边'), ('FACE', 'Faces', '面')):
            row.prop_enum(self, 'domain', key, text=_text(context, en, zh), translate=False)
        for key, (en, zh, _) in _CHECKS[self.domain].items():
            layout.prop(self, key.lower(), text=_text(context, en, zh), translate=False)
        for prop, en, zh, _ in (_EXTRA[self.domain] if self.show_options else ()):
            layout.prop(self, prop, text=_text(context, en, zh), translate=False)
            if prop in _LIMITS and getattr(self, prop):
                attr, en, zh = _LIMITS[prop]
                layout.prop(self, attr, text=_text(context, en, zh), translate=False)
        layout.label(text=_text(context, 'Match any checked condition on this tab.',
                                '仅检查当前页，符合任一勾选条件即选中。'), translate=False)
        if not self._editing:
            layout.label(text=_text(context, 'Matches enter Edit Mode. No geometry is deleted.',
                                    '有匹配项才进入编辑模式，不删除几何。'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source or not getattr(self, '_stamp', None):
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                if self._editing:
                    return _clean_edit(ctx, self)
                obj, stamp, flags = _capture(ctx, self.target_uid)
                if stamp != self._stamp:
                    raise ValueError(_text(ctx, 'Target changed. Open Cleanup again.', '目标已变化，请重新打开清理。'))
                checks = _checks(self)
                if not checks:
                    raise ValueError(_text(ctx, 'Choose at least one check', '请至少勾选一项检查'))
                plan = _inspect(obj.data, self.domain, checks)
                count = sum(plan)
                if not count:
                    self.report({'INFO'}, _text(ctx, 'No matches. Selection unchanged.', '无匹配项，选择未变。'))
                    return {'CANCELLED'}
                _apply(ctx, obj, self.domain, checks, plan, flags, bool(self.target_uid))
        except (AttributeError, ValueError, RuntimeError, ReferenceError, TypeError,
                IndexError, ArithmeticError, MemoryError) as exc:
            self.report({'WARNING'}, str(exc) or 'Cannot select problem components')
            return {'CANCELLED'}
        self.report({'INFO'}, _text(context, 'Selected components', '已选组件') + f' · {count}')
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_object_cleanup,)
