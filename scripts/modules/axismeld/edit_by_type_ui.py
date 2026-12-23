# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One confirmation and one undo step for a pinned selection."""

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import edit_by_type, menubar_runtime, static_channel_options, static_channels
from .translations import iface


def _targets(context, command):
    selected, _reason = edit_by_type._selection(context, command)
    if not selected:
        return None, ()
    if command in edit_by_type.STATIC_COMMANDS:
        signature, affected = static_channels.targets(context, selected)
        if command == edit_by_type.STATIC_OPTIONS:
            signature = (command, static_channel_options.source(context), signature)
        return signature, affected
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


class OBJECT_OT_axismeld_edit_by_type(bpy.types.Operator):
    bl_idname = 'object.axismeld_edit_by_type'
    bl_label = 'Clear Selected Object Data'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    confirm_static: BoolProperty(name='Remove the listed static channels', options={'SKIP_SAVE'})

    use_channel_box: BoolProperty(name='Only highlighted Channel Box rows on selected objects',
                                  options={'SKIP_SAVE'}, update=static_channel_options.scope_changed)
    preview_page: IntProperty(default=1, min=1, max=4, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        if not menubar_runtime._from_token(context, self._source, True):
            return {'CANCELLED'}
        signature, affected = _targets(context, self.command)
        if not affected:
            if self.command in edit_by_type.STATIC_COMMANDS:
                self.report({'WARNING'}, iface(static_channels.EMPTY))
            return {'CANCELLED'}
        self._signature = signature
        self._count = len(affected)
        if self.command in edit_by_type.STATIC_COMMANDS:
            self.confirm_static = False
            if self.command == edit_by_type.STATIC_OPTIONS:
                self.use_channel_box = False
                self.preview_page = 1
                subset = static_channel_options.filtered(affected, signature[1][2])
                self._previews = (static_channel_options.preview(context, affected),
                                  static_channel_options.preview(context, subset))
            self._channels = sum(len(curves) for _, curves, _ in affected)
            self._groups = sum(groups for _, _, groups in affected)
            return context.window_manager.invoke_props_dialog(
                self, width=510, title=iface('Clear Static Transform Channels'),
                confirm_text=iface('Clear'), translate=False)
        title = ('Clear Object Constraints' if self.command == edit_by_type.CONSTRAINTS else
                 'Clear Object Motion Path Caches')
        return context.window_manager.invoke_props_dialog(
            self, width=470, title=iface(title), confirm_text=iface('Clear'), translate=False)

    def draw(self, context):
        layout = self.layout
        if self.command == edit_by_type.STATIC_OPTIONS:
            static_channel_options.draw(self, layout)
            return
        layout.label(text=iface('Affected selected objects: {count}').format(count=self._count),
                     translate=False, icon='ERROR')
        if self.command == edit_by_type.STATIC:
            layout.label(text=iface('Channels: {count}   Groups removed: {groups}').format(
                count=self._channels, groups=self._groups), translate=False)
            layout.label(text='Only constant location, Euler rotation and scale axes are removed.')
            layout.label(text='Current values stay. The automatic action range may shrink.')
            layout.prop(self, 'confirm_static')
            return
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
                    if self.command in edit_by_type.STATIC_COMMANDS:
                        if self.command == edit_by_type.STATIC_OPTIONS:
                            affected = static_channel_options.confirmed(self, bpy.context, affected, current[1][2])
                            if not affected:
                                return {'CANCELLED'}
                        if not self.confirm_static:
                            self.report({'WARNING'}, iface('Static channel removal was not confirmed'))
                            return {'CANCELLED'}
                        return static_channels.clear(self, affected)
                    # Narrow only the native operator's input, never the actual selection.
                    with bpy.context.temp_override(selected_editable_objects=affected):
                        if self.command == edit_by_type.CONSTRAINTS:
                            return bpy.ops.object.constraints_clear('EXEC_DEFAULT', False)
                        return bpy.ops.object.paths_clear('EXEC_DEFAULT', False, only_selected=True)
        self.report({'WARNING'}, iface('Source or selection changed. Reopen the command.'))
        return {'CANCELLED'}


classes = (OBJECT_OT_axismeld_edit_by_type,)
