# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed mesh-local offsets, rotations and scales with independent component pivots."""

from math import isfinite, tau

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from mathutils import Matrix, Vector

from .cleanup_selection import _text

_LAST = {}
_DEFAULTS = dict(x=0.0, y=0.0, z=0.0, angle=0.0, factor=1.0, axis='Z', pivot='CENTER')


def _eligible(context):
    obj = context.edit_object
    view = context.space_data
    ts = context.tool_settings
    if (context.mode != 'EDIT_MESH' or not obj or obj != context.active_object or
            getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            tuple(context.objects_in_mode) != (obj,) or not obj.is_editable or
            obj.library or obj.override_library or obj.modifiers or
            sum(ts.mesh_select_mode) != 1 or ts.use_mesh_automerge or ts.use_proportional_edit):
        return False
    mesh = obj.data
    return (mesh.users == 1 and mesh.is_editable and not mesh.library and not mesh.override_library and
            not mesh.shape_keys and not (mesh.use_mirror_x or mesh.use_mirror_y or mesh.use_mirror_z)
            and 0 < mesh.total_vert_sel <= 65536)


def _unit(v):
    if not (1e-20 < v.length_squared < float('inf')):
        raise ValueError
    return v.normalized()


def _frame(domain, item, verts):
    if domain == 0:
        if not item.link_faces:
            raise ValueError
        z = _unit(item.normal)
        tangent = z.orthogonal()
        center = item.co
    elif domain == 1:
        a, b = verts
        if not item.link_faces:
            raise ValueError
        tangent = _unit(b.co - a.co)
        # BM_editselection_normal projects the sum of endpoint normals off the edge.
        z = _unit(tangent.cross((a.normal + b.normal).cross(tangent)))
        center = (a.co + b.co) * 0.5
    else:
        z = _unit(item.normal)
        tangent = item.calc_tangent_edge_pair() if len(verts) == 4 else item.calc_tangent_edge()
        center = item.calc_center_median()
    y = _unit(z.cross(tangent))
    return tuple(center), (tuple(y.cross(z)), tuple(y), tuple(z))


def _capture(context):
    if not _eligible(context):
        raise ValueError
    obj = context.edit_object
    mesh = obj.data
    bm = bmesh.from_edit_mesh(mesh)
    domain = tuple(context.tool_settings.mesh_select_mode).index(True)
    rows, seen = [], set()
    for item in (bm.verts, bm.edges, bm.faces)[domain]:
        if not item.select:
            continue
        verts = (item,) if domain == 0 else tuple(item.verts)
        if item.hide or any(v in seen or v.hide or not v.select or
                            any(e.hide for e in v.link_edges) or any(f.hide for f in v.link_faces)
                            for v in verts):
            raise ValueError
        seen.update(verts)
        rows.append((item, verts, tuple(tuple(v.co) for v in verts), *_frame(domain, item, verts)))
    if not rows or len(seen) != mesh.total_vert_sel:
        raise ValueError
    identity = (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
                context.space_data.as_pointer(), context.view_layer.as_pointer(), context.scene.session_uid,
                obj.session_uid, mesh.session_uid, len(bm.verts), len(bm.edges), len(bm.faces))
    return identity, domain, tuple(rows)


def _apply(mesh, domain, rows, op):
    offset = (op.x, op.y, op.z)
    angle, factor = (op.angle, op.factor) if domain else (0.0, 1.0)
    if not all(isfinite(value) for value in (*offset, angle, factor)):
        raise ValueError
    changes = []
    for _, verts, coords, center, axes in rows:
        if domain == 1 and op.pivot != 'CENTER':
            center = coords[0 if op.pivot == 'START' else 1]
        origin = Vector(center)
        delta = Matrix(axes).transposed() @ Vector(offset)
        rotation = Matrix.Rotation(angle, 3, Vector(axes['XYZ'.index(op.axis)]))
        for vertex, co in zip(verts, coords):
            point = Vector(co)
            if angle or factor != 1.0:
                point = origin + rotation @ ((point - origin) * factor)
            point += delta
            if not all(map(isfinite, point)):
                raise ValueError
            if tuple(point) != co:
                changes.append((vertex, co, point))
    if not changes:
        return False
    bm = bmesh.from_edit_mesh(mesh)
    try:
        for vertex, _, point in changes:
            vertex.co = point
        bm.normal_update()
        bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=False)
    except Exception:
        for vertex, co, _ in changes:
            vertex.co = co
        bm.normal_update()
        bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=False)
        raise
    return True


class AXISMELD_OT_transform_components(bpy.types.Operator):
    bl_idname = 'axismeld.transform_components'
    bl_label = 'Transform Component'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    x: FloatProperty(name='X', subtype='DISTANCE', precision=4)
    y: FloatProperty(name='Y', subtype='DISTANCE', precision=4)
    z: FloatProperty(name='Z', subtype='DISTANCE', precision=4)
    angle: FloatProperty(subtype='ANGLE', min=-tau, max=tau)
    axis: EnumProperty(items=[(key, key, '') for key in 'XYZ'], default='Z')
    factor: FloatProperty(default=1.0, min=0.0001, soft_max=10, max=1000, precision=4)
    pivot: EnumProperty(items=[('START', 'Start', ''), ('CENTER', 'Middle', ''), ('END', 'End', '')],
                        default='CENTER')

    @classmethod
    def poll(cls, context):
        return _eligible(context)

    def invoke(self, context, event):
        try:
            self._source = _capture(context)
        except (ValueError, ReferenceError, RuntimeError):
            self.report({'WARNING'}, _text(context, 'Select surface vertices or separate visible edges or faces',
                                          '请选择表面顶点，或不共点的可见边或面'))
            return {'CANCELLED'}
        for name, value in _LAST.get(self._source[1], _DEFAULTS).items():
            setattr(self, name, value)
        title = (_text(context, 'Transform Component Options', '变换组件选项') if self.show_options else
                 _text(context, 'Transform Component', '变换组件'))
        return context.window_manager.invoke_props_dialog(
            self, width=390, title=title, confirm_text=_text(context, 'Apply', '应用'), translate=False)

    def draw(self, context):
        _, domain, rows = self._source
        ui = self.layout
        label = (_text(context, 'Vertices', '顶点'), _text(context, 'Edges', '边'),
                 _text(context, 'Faces', '面'))[domain]
        ui.label(text=f"{label} × {len(rows)}   " + _text(
            context, 'Local offset · Z normal', '局部偏移 · Z 为法线'), translate=False)
        if self.show_options:
            ui.label(text=(_text(context, 'X perpendicular to normal', 'X 取法线的正交向量'),
                           _text(context, 'X from stored start to end', 'X 沿边的存储顺序从起点到终点'),
                           _text(context, 'X along face tangent · Mean center', 'X 沿面切线 · 顶点平均中心'))[domain],
                     translate=False)
            ui.label(text=_text(context, 'Mesh space · Y = Z × X', '网格空间 · Y = Z × X'), translate=False)
        for key in 'xyz':
            ui.prop(self, key)
        if domain == 1:
            row = ui.row(align=True)
            row.label(text=_text(context, 'Pivot', '枢轴'), translate=False)
            for key, en, zh in (('START', 'Start', '起点'), ('CENTER', 'Middle', '中点'), ('END', 'End', '终点')):
                row.prop_enum(self, 'pivot', key, text=_text(context, en, zh), translate=False)
        if domain:
            row = ui.row(align=True)
            row.prop(self, 'angle', text=_text(context, 'Rotate', '旋转'), translate=False)
            for key in ('YZ' if domain == 1 else 'XYZ'):
                row.prop_enum(self, 'axis', key, text=key, translate=False)
            ui.prop(self, 'factor', text=_text(context, 'Uniform Scale', '等比缩放'), translate=False)

    def execute(self, context):
        try:
            source = getattr(self, '_source', None)
            if not source or source != _capture(context):
                raise ValueError
            _, domain, rows = source
            if domain == 1 and self.axis == 'X' and self.angle:
                self.report({'WARNING'}, _text(context, 'Rotate edges about Y or Z', '边仅可绕 Y 或 Z 旋转'))
                return {'CANCELLED'}
            if not _apply(context.edit_object.data, domain, rows, self):
                self.report({'WARNING'}, _text(context, 'No coordinate change', '坐标未发生变化'))
                return {'CANCELLED'}
        except (ReferenceError, RuntimeError, ValueError, ArithmeticError, TypeError):
            self.report({'WARNING'}, _text(context, 'Check selection and local axes', '请检查选择与局部轴方向'))
            return {'CANCELLED'}
        _LAST[domain] = {name: getattr(self, name) for name in _DEFAULTS}
        return {'FINISHED'}


classes = (AXISMELD_OT_transform_components,)
