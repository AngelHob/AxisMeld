# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Selection-aware options for Edit Mesh > Connect and the component marking menu."""

from math import isfinite

import bmesh
import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty
from mathutils import Vector

from . import component_options_preview as preview, component_pick_order as picks, edit_session
from .custom_axis import text
from .modeling_schema import NativeCall
from .translations import iface


_vertex = edit_session.Settings()
_strip = edit_session.Settings()


def vertex_command(context):
    if context.mode == 'EDIT_MESH' and tuple(context.tool_settings.mesh_select_mode) == (True, False, False):
        if _vertex.values == {'method': 'PAIRS'}:
            return 'mesh.connect_pairs'
    return 'mesh.connect_path'


def saved_call(context):
    if context.mode == 'EDIT_MESH' and tuple(context.tool_settings.mesh_select_mode) in {
            (False, True, False), (False, False, True)}:
        values = _strip.values
        if values is not None:
            return NativeCall('mesh.axismeld_connect_components', ('EDIT_MESH',), tuple(values.items()))
    return None


def _available(context):
    if context.mode != 'EDIT_MESH' or sum(context.tool_settings.mesh_select_mode) != 1:
        return False
    if context.tool_settings.mesh_select_mode[0]:
        return any(obj.data.total_vert_sel >= 2 for obj in context.objects_in_mode_unique_data)
    return (context.edit_object is not None and context.edit_object.data.total_edge_sel >= 2
            and bpy.ops.mesh.axismeld_connect_components.poll())


def _snapshot(context):
    result = preview.snapshot(context, 'connect') if _available(context) else None
    if not result or not context.tool_settings.mesh_select_mode[0]:
        return result
    # Identical selected coordinates can come from a new pick sequence or a batch gesture.
    orders = tuple(sorted((obj.session_uid, context.space_data.axismeld_pick_revision(obj))
                          for obj in context.objects_in_mode_unique_data))
    return (*result, orders)


def _strip_plan(context, cuts, slide, pinch):
    query = getattr(context.space_data, 'axismeld_connect_preview', None)
    mesh = context.edit_object.data
    selected = mesh.total_face_sel if context.tool_settings.mesh_select_mode[2] else mesh.total_edge_sel
    if not query or selected * cuts > preview.LIMIT:
        return preview.unavailable(context)
    raw = query(cuts, slide, pinch if cuts > 1 else 0.)
    if not raw:
        return preview.Preview(text(context, 'Check opposite edges, connected quads and spacing.',
                                    '请检查对边、连续四边面和间距。'))
    world = context.edit_object.matrix_world
    lines = tuple(world @ Vector(raw[i:i + 3]) for i in range(0, len(raw), 3))
    count = len(lines) // 2
    return preview.Preview(text(context, f'Strip faces {count // cuts}    Connecting edges {count}',
                                f'条带面数 {count // cuts}    连接边数 {count}'), lines)


def _vertex_plan(context, method):
    if not _vertex_op(context, method):
        return preview.Preview(text(context, 'Check vertices for this connection method.',
                                    '请选择适合当前连接方式的顶点。'))
    if sum(obj.data.total_vert_sel for obj in context.objects_in_mode_unique_data) > preview.LIMIT:
        return preview.unavailable(context)
    points, lines = [], []
    labels, revision = (), 0
    show_order = method == 'PATH' and len(context.objects_in_mode) == 1
    for obj in context.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(obj.data)
        current, ordered = picks.read_order(context, obj, bm) if show_order else (None, ())
        selected = ordered or [v for v in bm.verts if v.select and not v.hide]
        if len(selected) < 2:
            continue
        points.extend(obj.matrix_world @ v.co for v in selected)
        if ordered:
            labels, revision = preview.ranked_labels(points), current
        # A straight chord is misleading for a path over several faces.
        if len(selected) == 2 and not bm.edges.get(tuple(selected)):
            a, b = selected
            faces = [f for f in a.link_faces if not f.hide and b in f.verts]
            if (len(faces) == 1 and len(faces[0].verts) == 4 and faces[0].calc_area() > 0 and
                    all(loop.is_convex for loop in faces[0].loops)):
                lines.extend(points[-2:])
    n = len(points)
    if len(lines) == n and n:
        label = text(context, f'Input vertices {n}    Diagonals {n // 2}', f'输入顶点 {n}    对角线 {n // 2}')
    else:
        label = text(context, f'Input vertices {n}    Path solved on apply', f'输入顶点 {n}    执行时求解连接路径')
    return preview.Preview(label, tuple(lines), tuple(points), labels=labels, revision=revision)


def _edge_count(context):
    return sum(len(bmesh.from_edit_mesh(obj.data).edges) for obj in context.objects_in_mode_unique_data)


def _vertex_op(context, method):
    # Do not route an explicit PATH through the ordinary command. That
    # command may still resolve to the previous PAIRS setting.
    from . import modeling_mesh_ops

    if method == 'PATH':
        op = bpy.ops.mesh.vert_connect_path
        predicate = modeling_mesh_ops._connect_path
    else:
        op = bpy.ops.mesh.vert_connect
        predicate = modeling_mesh_ops._connect_pairs
    return op if op.poll() and predicate(context) else None


class MESH_OT_axismeld_connect_options(preview.Dialog, bpy.types.Operator):
    bl_idname = 'mesh.axismeld_connect_options'
    bl_label = 'Connect Components Options'
    bl_options = {'INTERNAL'}

    operation: edit_session.operation_property()
    method: EnumProperty(name='Connect Vertices', items=(
        ('PATH', 'Vertex Path', 'Connect vertices in selection history order'),
        ('PAIRS', 'Within Faces', 'Connect selected vertices sharing a face')),
        options={'SKIP_SAVE'})
    cuts: IntProperty(name='Segments', min=1, max=50, soft_max=12, default=1, options={'SKIP_SAVE'})
    slide: FloatProperty(name='Slide', min=0.01, max=0.99, default=0.5, precision=3, options={'SKIP_SAVE'})
    pinch: FloatProperty(name='Pinch', min=-0.99, max=10, soft_max=1, default=0, precision=3,
                         options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _available(context)

    def invoke(self, context, _event):
        self._vertex = context.tool_settings.mesh_select_mode[0]
        return self.open_preview(context, width=460, title=iface(self.bl_label), translate=False)

    def _settings(self):
        return _vertex if self._vertex else _strip

    def _snapshot(self, context):
        return _snapshot(context)

    def _plan(self, context):
        if reason := edit_session.protection(context):
            return preview.Preview(reason)
        return (_vertex_plan(context, self.method) if self._vertex else
                _strip_plan(context, self.cuts, self.slide, self.pinch))

    def draw(self, context):
        if edit_session.draw_actions(context, self.layout, self):
            return
        if self._vertex:
            self.layout.prop(self, 'method', expand=True)
        else:
            from .connect_tool import draw_parameters
            draw_parameters(context, self.layout, self)
        self.draw_summary()

    def _submit(self, ctx, settings):
        if self._vertex:
            values = {'method': self.method}
            op = _vertex_op(ctx, self.method)
            if op is None:
                self.report({'WARNING'}, text(ctx, 'Select vertices compatible with this connection method.',
                                              '请选择适合当前连接方式的顶点。'))
                return {'CANCELLED'}
        else:
            values = dict(cuts=self.cuts, slide=self.slide, pinch=self.pinch if self.cuts > 1 else 0.0)
            if not all(map(isfinite, values.values())):
                self.report({'WARNING'}, text(ctx, 'Check the connection spacing.', '请检查连接间距。'))
                return {'CANCELLED'}
            op = bpy.ops.mesh.axismeld_connect_components
        if self.operation == 'SAVE':
            settings.remember(**values)
            return {'FINISHED'}
        if not edit_session.safe_indices(ctx):
            if reason := edit_session.protection(ctx):
                self.report({'WARNING'}, reason)
            return {'CANCELLED'}
        before = _edge_count(ctx)
        try:
            result = op('EXEC_DEFAULT', True, **({} if self._vertex else values))
        except RuntimeError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        if result == {'FINISHED'}:
            if _edge_count(ctx) <= before:
                self.report({'WARNING'}, text(ctx, 'No new connections. Settings unchanged.',
                                              '未生成新连接，保留原设置。'))
                return {'CANCELLED'}
            if settings.current(self):
                settings.remember(**values)
        return result


COMMAND_POLLS = {'mesh.connect_path.options': _available}
classes = (MESH_OT_axismeld_connect_options,)
