# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later

import bpy
from bpy.props import StringProperty

from . import edit_keys, menubar_runtime
from .translations import iface


class AXISMELD_OT_edit_keys(bpy.types.Operator):
    bl_idname = 'axismeld.edit_keys'
    bl_label = 'Edit Selected Keyframes'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        if self.command not in {edit_keys.CUT, edit_keys.DELETE}:
            return {'CANCELLED'}
        self._source = menubar_runtime.source_token(context)
        target, _reason = edit_keys.targets(context, self.command)
        if not target or not menubar_runtime._from_token(context, self._source, True):
            return {'CANCELLED'}
        self._signature = target[0]
        title = 'Cut Keys' if self.command == edit_keys.CUT else 'Delete Keys'
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=iface(title), confirm_text=iface(title), translate=False)

    def draw(self, context):
        obj, action, rows = self._signature[-3:]
        self.layout.label(text=obj, icon='OBJECT_DATA', translate=False)
        self.layout.label(text=action, icon='ACTION', translate=False)
        for path, index, _pointer, _size, points in rows:
            times = ', '.join(str(p[1][0]) for p in points[:5])
            if len(points) > 5:
                times += ', …'
            self.layout.label(text=f'{path}[{index}]  × {len(points)}  ({times})', translate=False)
        if self.command == edit_keys.CUT:
            self.layout.label(text='Undo restores keys but not the previous keyframe clipboard.')

    def execute(self, context):
        expected = getattr(self, '_signature', None)
        if not expected:
            return {'CANCELLED'}
        self._signature = None
        source = menubar_runtime._from_token(context, self._source, True)
        if source:
            with menubar_runtime._override(source):
                target, _reason = edit_keys.targets(bpy.context, self.command)
                if target and target[0] == expected:
                    with bpy.context.temp_override(area=target[1], region=target[2]):
                        if self.command == edit_keys.CUT:
                            if 'FINISHED' not in bpy.ops.graph.copy('EXEC_DEFAULT', False):
                                return {'CANCELLED'}
                        return bpy.ops.graph.delete('EXEC_DEFAULT', False, confirm=False)
        self.report({'WARNING'}, iface('Source or selection changed. Reopen the command.'))
        return {'CANCELLED'}


classes = (AXISMELD_OT_edit_keys,)
