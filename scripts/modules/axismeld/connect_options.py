# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Selection-aware options for Edit Mesh > Connect and the component marking menu."""

import bmesh
import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty

from . import menubar_runtime
from .normal_options import selection_signature
from .translations import iface


def _available(context):
    if context.mode != 'EDIT_MESH' or sum(context.tool_settings.mesh_select_mode) != 1:
        return False
    if context.tool_settings.mesh_select_mode[0]:
        return any(obj.data.total_vert_sel >= 2 for obj in context.objects_in_mode_unique_data)
    return (context.edit_object is not None and context.edit_object.data.total_edge_sel >= 2
            and bpy.ops.mesh.axismeld_connect_components.poll())


def _snapshot(context):
    if not _available(context):
        return None
    stamp = selection_signature(context, 'connect')
    if not stamp:
        return None
    # Two identical selections can produce different paths after changing pick order.
    history = []
    for obj in context.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(obj.data)
        history.append((obj.session_uid, tuple(hash(elem) for elem in bm.select_history)))
    return stamp, tuple(sorted(history))


class MESH_OT_axismeld_connect_options(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_connect_options'
    bl_label = 'Connect Components Options'
    bl_options = {'INTERNAL', 'UNDO'}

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
        return context.window_manager.invoke_props_dialog(
            self, width=365, title=iface(self.bl_label), confirm_text=iface('Connect'), translate=False)

    def draw(self, context):
        if self._vertex:
            self.layout.prop(self, 'method', expand=True)
        else:
            from .connect_tool import draw_parameters
            draw_parameters(context, self.layout, self)
            self.layout.label(text='Use opposite edges or a strip of adjacent quads.', icon='INFO')

    def execute(self, context):
        from . import modeling_adapter
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not owner:
            return {'CANCELLED'}
        self._source = ''
        with menubar_runtime._override(owner):
            ctx = bpy.context
            if self._stamp != _snapshot(ctx):
                self.report({'WARNING'}, iface('Selection changed. Reopen the options.'))
                return {'CANCELLED'}
            if self._vertex:
                key = 'mesh.connect_path' if self.method == 'PATH' else 'mesh.connect_pairs'
                ok, reason = modeling_adapter.available(ctx, key)
                if not ok:
                    self.report({'INFO'}, iface(reason))
                    return {'CANCELLED'}
                op = modeling_adapter.operation(modeling_adapter.resolve(ctx, key))
                return op('EXEC_DEFAULT', False)
            return bpy.ops.mesh.axismeld_connect_components('EXEC_DEFAULT', False, cuts=self.cuts,
                                                            slide=self.slide, pinch=self.pinch if self.cuts > 1 else 0.0)


COMMAND_POLLS = {'mesh.connect_path.options': _available}
classes = (MESH_OT_axismeld_connect_options,)
