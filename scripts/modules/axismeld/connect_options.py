# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Selection-aware options for Edit Mesh > Connect and the component marking menu."""

import bmesh
import bpy
from bpy.props import EnumProperty, IntProperty

from . import menubar_runtime
from .normal_options import selection_signature
from .translations import iface


def _available(context):
    if context.mode != 'EDIT_MESH' or sum(context.tool_settings.mesh_select_mode) != 1:
        return False
    if context.tool_settings.mesh_select_mode[0]:
        return any(obj.data.total_vert_sel >= 2 for obj in context.objects_in_mode_unique_data)
    return bpy.ops.mesh.axismeld_connect_components.poll()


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


class AXISMELD_OT_connect_options(bpy.types.Operator):
    bl_idname = 'axismeld.connect_options'
    bl_label = 'Connect Components Options'
    bl_options = {'INTERNAL', 'UNDO'}

    method: EnumProperty(name='Connect Vertices', items=(
        ('PATH', 'Vertex Path', 'Connect vertices in selection history order'),
        ('PAIRS', 'Within Faces', 'Connect selected vertices sharing a face')),
        options={'SKIP_SAVE'})
    cuts: IntProperty(name='Equal Cuts', min=1, max=32, default=1, options={'SKIP_SAVE'})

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
            self.layout.prop(self, 'cuts')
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
            return bpy.ops.mesh.axismeld_connect_components('EXEC_DEFAULT', False, cuts=self.cuts)


COMMAND_POLLS = {'mesh.connect_path.options': _available}
classes = (AXISMELD_OT_connect_options,)
