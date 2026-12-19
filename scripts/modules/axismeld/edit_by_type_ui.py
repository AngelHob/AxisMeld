# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One confirmation and one undo step for a pinned selection."""

import bpy
from bpy.props import StringProperty

from . import edit_by_type, menubar_runtime
from .translations import iface


def _targets(context, command):
    selected, _reason = edit_by_type._selection(context, command)
    if not selected:
        return None, ()
    records = []
    affected = []
    for obj in selected:
        if command == edit_by_type.CONSTRAINTS:
            data = tuple((item.as_pointer(), item.name, item.type) for item in obj.constraints)
        else:
            path = obj.motion_path
            data = (path.as_pointer(), path.frame_start, path.frame_end) if path else ()
        records.append((obj.session_uid, obj.name, data))
        if data:
            affected.append(obj)
    signature = (command, context.workspace.session_uid, context.screen.session_uid,
                 context.scene.session_uid, context.active_object.session_uid, frozenset(records))
    return signature, affected


class AXISMELD_OT_edit_by_type(bpy.types.Operator):
    bl_idname = 'axismeld.edit_by_type'
    bl_label = 'Clear Selected Object Data'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        if not menubar_runtime._from_token(context, self._source, True):
            return {'CANCELLED'}
        signature, affected = _targets(context, self.command)
        if not affected:
            return {'CANCELLED'}
        self._signature = signature
        self._count = len(affected)
        title = ('Clear Object Constraints' if self.command == edit_by_type.CONSTRAINTS else
                 'Clear Object Motion Path Caches')
        return context.window_manager.invoke_props_dialog(
            self, width=470, title=iface(title), confirm_text=iface('Clear'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=iface('Affected selected objects: {count}').format(count=self._count),
                     translate=False, icon='ERROR')
        if self.command == edit_by_type.CONSTRAINTS:
            layout.label(text='All object constraints, including Follow Path, will be removed.')
            layout.label(text='No baking. Poses may change and animation paths may break.')
            layout.label(text='Bone constraints and keyframes will remain.')
        else:
            layout.label(text='Only cached object motion paths will be cleared.')
            layout.label(text='Animation, Follow Path and bone paths will remain.')
        layout.label(text='Changes apply wherever these objects are used.')

    def execute(self, context):
        signature = getattr(self, '_signature', None)
        if signature is None:
            return {'CANCELLED'}
        self._signature = None
        source = menubar_runtime._from_token(context, self._source, True)
        if source:
            with menubar_runtime._override(source):
                current, affected = _targets(bpy.context, self.command)
                if affected and current == signature:
                    # Narrow only the native operator's input, never the actual selection.
                    with bpy.context.temp_override(selected_editable_objects=affected):
                        if self.command == edit_by_type.CONSTRAINTS:
                            return bpy.ops.object.constraints_clear('EXEC_DEFAULT', False)
                        return bpy.ops.object.paths_clear('EXEC_DEFAULT', False, only_selected=True)
        self.report({'WARNING'}, iface('Source or selection changed. Reopen the command.'))
        return {'CANCELLED'}


classes = (AXISMELD_OT_edit_by_type,)
