# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Selection-aware options for Edit Mesh > Connect and the component marking menu."""

from math import isfinite

import bmesh
import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty

from . import edit_session, menubar_runtime
from .custom_axis import text
from .modeling_schema import NativeCall
from .normal_options import selection_signature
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
    if (not _available(context) or not context.scene.is_editable or not context.preferences.edit.undo_steps or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing):
        return None
    stamp = selection_signature(context, 'connect')
    if not stamp:
        return None
    # A different order can change a path. Moving or rewiring the same
    # number of elements can change the strip without changing selection.
    meshes = []
    for obj in context.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(obj.data)
        geometry = hash(bm)
        for v in bm.verts:
            geometry = hash((geometry, hash(v), tuple(v.co)))
        for edge in bm.edges:
            geometry = hash((geometry, hash(edge), hash(edge.verts[0]), hash(edge.verts[1])))
        for face in bm.faces:
            geometry = hash((geometry, hash(face), tuple(map(hash, face.verts))))
        meshes.append((obj.session_uid, geometry, tuple(map(hash, bm.select_history))))
    return stamp, tuple(sorted(meshes))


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


class MESH_OT_axismeld_connect_options(bpy.types.Operator):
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
        self._source = menubar_runtime.source_token(context)
        self._stamp = _snapshot(context)
        if not self._source or not self._stamp:
            return {'CANCELLED'}
        self._vertex = context.tool_settings.mesh_select_mode[0]
        settings = _vertex if self._vertex else _strip
        settings.begin(self)
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=iface(self.bl_label), translate=False)

    def draw(self, context):
        if edit_session.draw_actions(context, self.layout, self):
            return
        if self._vertex:
            self.layout.prop(self, 'method', expand=True)
        else:
            from .connect_tool import draw_parameters
            draw_parameters(context, self.layout, self)
            self.layout.label(text='Use opposite edges or a strip of adjacent quads.', icon='INFO')

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not owner:
            return {'CANCELLED'}
        self._source = ''
        with menubar_runtime._override(owner):
            ctx = bpy.context
            settings = _vertex if self._vertex else _strip
            if not settings.current(self) or self._stamp != _snapshot(ctx):
                self.report({'WARNING'}, text(ctx, 'Selection or settings changed. Reopen the options.',
                                              '选区或设置已变化，请重新打开选项。'))
                return {'CANCELLED'}
            if self.operation == 'RESET':
                settings.reset()
                return {'FINISHED'}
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
