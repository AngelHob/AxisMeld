# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Choose the two Snap Together settings before entering the existing viewport tool."""

import bpy
from bpy.props import BoolProperty, EnumProperty

from . import menubar_runtime
from .translations import iface


class TRANSFORM_OT_axismeld_snap_together_options(bpy.types.Operator):
    bl_idname = 'transform.axismeld_snap_together_options'
    bl_label = 'Snap Together Tool Options'
    bl_options = {'INTERNAL'}

    motion: EnumProperty(
        name='Snap Motion',
        items=(('ORIENT', 'Move and Rotate', 'Rotate the source to oppose the target normal'),
               ('MOVE', 'Move Only', 'Keep the source orientation')),
        default='ORIENT', options={'SKIP_SAVE'})
    face_center: BoolProperty(name='Snap to Polygon Face Center', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bpy.ops.view3d.axismeld_snap_together.poll()

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        self._workspace = context.workspace.session_uid
        return context.window_manager.invoke_props_dialog(
            self, width=416, title=iface(self.bl_label), confirm_text=iface('Start Picking'), translate=False)

    def draw(self, context):
        self.layout.row(align=True).prop(self, 'motion', expand=True)
        self.layout.prop(self, 'face_center')
        self.layout.label(text='Drag either marker before confirming.', icon='INFO')

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source or context.workspace.session_uid != self._workspace:
            return {'CANCELLED'}
        self._source = ''
        with menubar_runtime._override(source):
            operation = bpy.ops.view3d.axismeld_snap_together
            if not operation.poll():
                return {'CANCELLED'}
            result = operation('INVOKE_DEFAULT', True, face_center=self.face_center,
                               move_only=self.motion == 'MOVE')
            return {'FINISHED'} if 'RUNNING_MODAL' in result else {'CANCELLED'}


classes = (TRANSFORM_OT_axismeld_snap_together_options,)
