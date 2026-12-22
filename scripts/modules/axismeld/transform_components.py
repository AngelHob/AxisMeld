# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed local offsets, rotations and scales with independent component pivots."""

import logging
from math import isfinite, tau

import bmesh
import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from mathutils import Matrix, Vector

from .cleanup_selection import _text

_NORMAL_OVERLAY_FACE_LIMIT = 4096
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


def _frame(domain, item, verts, normals):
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
        # Match the native Normal gizmo (createSpaceNormalTangent).
        z = _unit(normals @ item.normal)
        center = item.calc_center_median()
        if len(verts) == 3:
            # BMesh exposes the median from the native unique edge, not that edge itself.
            median = item.calc_tangent_edge_pair()
            tip = max(range(3), key=lambda i: (verts[i].co - center).normalized().dot(median))
            plane = verts[tip - 2].co - verts[tip - 1].co
        else:
            plane = item.calc_tangent_edge_pair() if len(verts) == 4 else item.calc_tangent_edge()
        tangent = z.cross(-(normals @ plane))
    y = _unit(z.cross(tangent))
    return tuple(center), (tuple(y.cross(z)), tuple(y), tuple(z))


def _capture(context):
    if not _eligible(context):
        raise ValueError
    obj = context.edit_object
    mesh = obj.data
    bm = bmesh.from_edit_mesh(mesh)
    domain = tuple(context.tool_settings.mesh_select_mode).index(True)
    linear = obj.matrix_world.to_3x3() if domain == 2 else Matrix.Identity(3)
    normals = linear.inverted().transposed()
    rows, seen = [], set()
    for item in (bm.verts, bm.edges, bm.faces)[domain]:
        if not item.select:
            continue
        verts = (item,) if domain == 0 else tuple(item.verts)
        if item.hide:
            raise ValueError
        for v in verts:
            if v in seen:
                if domain != 2:
                    raise ValueError
                continue
            if (v.hide or not v.select or any(e.hide for e in v.link_edges) or
                    any(f.hide for f in v.link_faces)):
                raise ValueError
            seen.add(v)
        rows.append((item, verts, tuple(tuple(v.co) for v in verts), *_frame(domain, item, verts, normals)))
    if not rows or len(seen) != mesh.total_vert_sel:
        raise ValueError
    identity = (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
                context.space_data.as_pointer(), context.view_layer.as_pointer(), context.scene.session_uid,
                obj.session_uid, mesh.session_uid, len(bm.verts), len(bm.edges), len(bm.faces))
    return identity, domain, tuple(rows), tuple(map(tuple, linear))


def _apply(mesh, domain, rows, linear, op):
    offset = (op.x, op.y, op.z)
    angle, factor = (op.angle, op.factor) if domain else (0.0, 1.0)
    if not all(isfinite(value) for value in (*offset, angle, factor)):
        raise ValueError
    linear = Matrix(linear)
    inverse = linear.inverted()
    offsets = {}
    for _, verts, coords, center, axes in rows:
        if domain == 1 and op.pivot != 'CENTER':
            center = coords[0 if op.pivot == 'START' else 1]
        origin = Vector(center)
        delta = inverse @ (Matrix(axes).transposed() @ Vector(offset))
        transform = None
        if angle or factor != 1.0:
            rotation = Matrix.Rotation(angle, 3, Vector(axes['XYZ'.index(op.axis)]))
            transform = inverse @ rotation @ linear
        for vertex, co in zip(verts, coords):
            change = delta
            if transform is not None:
                relative = Vector(co) - origin
                change = delta + (transform @ (relative * factor) - relative)
            # Every incident selected face contributes once, even at a fixed pivot.
            if vertex in offsets:
                _, total, count = offsets[vertex]
                offsets[vertex] = co, total + change, count + 1
            else:
                offsets[vertex] = co, change, 1
    changes = []
    for vertex, (co, total, count) in offsets.items():
        point = Vector(co) + total / count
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


_overrides = []
_cleanup_handlers = (bpy.app.handlers.load_pre, bpy.app.handlers.undo_pre,
                     bpy.app.handlers.redo_pre, bpy.app.handlers.save_pre)


def _temporary(target, prop, value):
    old = getattr(target, prop)
    if old != value:
        setattr(target, prop, value)
        _overrides.append((target, prop, old, value))


@persistent
def _restore(_unused=None):
    while _overrides:
        target, prop, old, temporary = _overrides.pop()
        try:
            if getattr(target, prop) == temporary:
                setattr(target, prop, old)
        except (ReferenceError, RuntimeError, TypeError) as exc:
            # An expired window or orientation must not prevent restoring the rest.
            logging.getLogger(__name__).warning('Could not restore %s after Transform Component: %s', prop, exc)


def _face_gizmo(context, count):
    view = context.space_data
    if count == 1:
        tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
        name = tool.idname if tool else ''
        index = {'builtin.rotate': 2, 'builtin.scale': 3}.get(name, 1)
        slots = context.scene.transform_orientation_slots
        slot = slots[index] if slots[index].use else slots[0]
        _temporary(slot, 'type', 'NORMAL')
        _temporary(view, 'show_gizmo', True)
        _temporary(view, 'show_gizmo_tool', True)
        _temporary(view, 'show_gizmo_context', True)
        if name not in {'builtin.move', 'builtin.rotate', 'builtin.scale', 'builtin.transform'}:
            _temporary(view, 'show_gizmo_object_translate', True)
    else:
        # A single averaged handle cannot indicate two opposing normals.
        _temporary(view, 'show_gizmo_tool', False)
        _temporary(view, 'show_gizmo_context', False)
        if view.overlay.show_overlays and len(bmesh.from_edit_mesh(context.edit_object.data).faces) <= _NORMAL_OVERLAY_FACE_LIMIT:
            _temporary(view.overlay, 'show_face_normals', True)
            _temporary(view.overlay, 'use_normals_constant_screen_size', True)
            _temporary(view.overlay, 'normals_constant_screen_size', 24.0)
    context.area.tag_redraw()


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
        if _overrides:
            return {'CANCELLED'}
        try:
            self._source = _capture(context)
        except (ValueError, ReferenceError, RuntimeError):
            self.report({'WARNING'}, _text(context, 'Select surface vertices, separate edges or visible faces',
                                          '请选择表面顶点、不共点的可见边或可见面'))
            return {'CANCELLED'}
        for name, value in _LAST.get(self._source[1], _DEFAULTS).items():
            setattr(self, name, value)
        title = (_text(context, 'Transform Component Options', '变换组件选项') if self.show_options else
                 _text(context, 'Transform Component', '变换组件'))
        try:
            if self._source[1] == 2:
                _face_gizmo(context, len(self._source[2]))
            result = context.window_manager.invoke_props_dialog(
                self, width=390, title=title, confirm_text=_text(context, 'Apply', '应用'), translate=False)
            if 'RUNNING_MODAL' not in result:
                _restore()
            return result
        except Exception:
            _restore()
            raise

    def cancel(self, context):
        _restore()

    @classmethod
    def register(cls):
        for handlers in _cleanup_handlers:
            if _restore not in handlers:
                handlers.append(_restore)

    @classmethod
    def unregister(cls):
        _restore()
        for handlers in _cleanup_handlers:
            if _restore in handlers:
                handlers.remove(_restore)

    def draw(self, context):
        _, domain, rows, _ = self._source
        ui = self.layout
        label = (_text(context, 'Vertices', '顶点'), _text(context, 'Edges', '边'),
                 _text(context, 'Faces', '面'))[domain]
        ui.label(text=f"{label} × {len(rows)}   " + _text(
            context, 'Local offset · Z normal', '局部偏移 · Z 为法线'), translate=False)
        if domain == 2 and len(rows) > 1:
            ui.label(text=_text(context, 'Each face uses its own normal · Shared vertices average offsets',
                                '逐面使用自身法线 · 共用顶点取平均位移'), translate=False)
        if self.show_options:
            ui.label(text=(_text(context, 'X perpendicular to normal', 'X 取法线的正交向量'),
                           _text(context, 'X from stored start to end', 'X 沿边的存储顺序从起点到终点'),
                           _text(context, 'Y along face tangent · Mean center', 'Y 沿面切线 · 顶点平均中心'))[domain],
                     translate=False)
            space = (_text(context, 'World units', '世界单位') if domain == 2 else
                     _text(context, 'Mesh space', '网格空间'))
            ui.label(text=space + ' · Y = Z × X', translate=False)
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
        _restore()
        try:
            source = getattr(self, '_source', None)
            if not source or source != _capture(context):
                raise ValueError
            _, domain, rows, linear = source
            if domain == 1 and self.axis == 'X' and self.angle:
                self.report({'WARNING'}, _text(context, 'Rotate edges about Y or Z', '边仅可绕 Y 或 Z 旋转'))
                return {'CANCELLED'}
            if not _apply(context.edit_object.data, domain, rows, linear, self):
                self.report({'WARNING'}, _text(context, 'No coordinate change', '坐标未发生变化'))
                return {'CANCELLED'}
        except (ReferenceError, RuntimeError, ValueError, ArithmeticError, TypeError):
            self.report({'WARNING'}, _text(context, 'Check selection and local axes', '请检查选择与局部轴方向'))
            return {'CANCELLED'}
        _LAST[domain] = {name: getattr(self, name) for name in _DEFAULTS}
        return {'FINISHED'}


classes = (AXISMELD_OT_transform_components,)
