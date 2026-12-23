# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Stage mixed transform lock changes for the active object only."""
from typing import NamedTuple

import bpy
from bpy.props import BoolVectorProperty

from . import channel_actions, lock_camera
from .custom_axis import text
from .translations import iface


KEY = 'window.channel_control'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)
_SOURCE = 'Source window is unavailable'
_OBJECT = 'Select an editable local object in Object Mode'
_UNDO = 'Stop playback and enable global undo'
_PROTECTED = 'Transform locks or rotation mode are animated, driven or read-only'


class _State(NamedTuple):
    workspace: int
    view: int
    token: str
    name: str
    shown: int
    fields: tuple
    rotation_editable: bool
    locks: tuple


def available(context):
    from bl_ui import space_axismeld_dock as dock
    try:
        window = context.window
        if (not window or window.screen != context.screen or window.scene != context.scene or
                window.workspace != context.workspace or window.view_layer != context.view_layer or
                not context.area or context.area.type != 'VIEW_3D' or context.area.spaces.active != context.space_data or
                not context.region or context.region.type != 'WINDOW' or not dock.is_maya(context)):
            return False, _SOURCE
        obj = context.active_object
        if (context.mode != 'OBJECT' or not obj or obj.mode != 'OBJECT' or not obj.is_editable or
                obj.library or obj.override_library or not context.scene.is_editable or
                not obj.select_get(view_layer=context.view_layer) or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            return False, _OBJECT
        edit = context.preferences.edit
        if (context.screen.is_animation_playing or context.window_manager.is_interface_locked or
                not edit.use_global_undo or not edit.undo_steps):
            return False, _UNDO
        return True, ''
    except _ERRORS:
        return False, _SOURCE


def run(context):
    if not available(context)[0]:
        return {'CANCELLED'}
    return bpy.ops.screen.axismeld_window_channel_control('INVOKE_DEFAULT', True)


def _values(obj, fields):
    values = []
    for path, index in fields:
        name, axis = channel_actions.lock_field(path, index)
        lock = getattr(obj, name)
        values.append(lock if axis is None else lock[axis])
    return tuple(values)


def _capture(context):
    from bl_ui import space_axismeld_dock as dock
    if not available(context)[0]:
        return None
    token = dock._channel_token(context)
    obj = context.active_object
    # This guard covers lock flags and rotation mode only, not animated values.
    if not token or lock_camera._controlled(obj) or any(
            obj.is_property_readonly(key) for key in lock_camera._locks(obj)):
        return None
    fields = channel_actions.rows(obj)
    shown = dock._channel_view(context, token)[1]
    return _State(context.workspace.session_uid, context.space_data.as_pointer(), token, obj.name_full,
                  shown, fields, len(fields) == 9 or obj.lock_rotations_4d, _values(obj, fields))


def _write(obj, fields, desired):
    before = _values(obj, fields)
    for flag, operation in ((True, 'LOCK'), (False, 'UNLOCK')):
        changes = [field for field, old, new in zip(fields, before, desired) if new == flag and old != new]
        if changes:
            channel_actions.apply((obj,), operation, changes)
    return _values(obj, fields) == desired


class SCREEN_OT_axismeld_window_channel_control(bpy.types.Operator):
    bl_idname = 'screen.axismeld_window_channel_control'
    bl_label = 'Channel Control'
    bl_options = {'INTERNAL', 'UNDO'}

    locks: BoolVectorProperty(size=10, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        try:
            self._state = _capture(context)
        except _ERRORS:
            self._state = None
        if not self._source or not self._state:
            self.report({'WARNING'}, iface(_PROTECTED))
            return {'CANCELLED'}
        self.locks = self._state.locks + (False,) * (10 - len(self._state.fields))
        return context.window_manager.invoke_props_dialog(
            self, width=390, title=iface('Channel Control'), translate=False)

    def draw(self, context):
        state = self._state
        layout = self.layout
        layout.label(text=text(context, 'Active object only', '仅活动物体') + '  ' + state.name, translate=False)
        layout.label(text=text(context, 'Eye: current Channel Box filter   Check: lock',
                               '眼睛显示当前通道盒筛选结果，勾选表示锁定'), translate=False)
        labels = {'location': text(context, 'Translate', '平移'), 'scale': text(context, 'Scale', '缩放')}
        rotation = text(context, 'Rotate', '旋转')
        for i, (path, index) in enumerate(state.fields):
            if index == 0:
                column = layout.column(align=True)
            axes = {'rotation_quaternion': 'WXYZ', 'rotation_axis_angle': 'AXYZ'}.get(path, 'XYZ')
            row = column.row(align=True)
            row.label(text='', icon='HIDE_OFF' if state.shown & (1 << i) else 'HIDE_ON')
            cell = row.row()
            cell.enabled = state.rotation_editable or path in labels
            cell.prop(self, 'locks', index=i, text=labels.get(path, rotation) + ' ' + axes[index], translate=False)
        if not state.rotation_editable:
            layout.label(text=text(context, 'Enable 4D locks to edit rotation components.',
                                   '启用四维锁定后才能编辑旋转分量。'), icon='INFO', translate=False)
        layout.label(text=text(context, 'Locks apply across scenes. Animation still plays.',
                               '锁定跨场景生效，不阻止动画播放。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not owner:
            return {'CANCELLED'}
        with menubar_runtime._override(owner):
            ctx = bpy.context
            state = self._state
            try:
                if _capture(ctx) != state:
                    self.report({'WARNING'}, text(ctx, 'Channels changed. Reopen Channel Control.',
                                                 '通道已变化，请重新打开通道控制。'))
                    return {'CANCELLED'}
            except _ERRORS:
                return {'CANCELLED'}
            desired = tuple(self.locks)[:len(state.fields)]
            if desired == state.locks or (not state.rotation_editable and desired[3:7] != state.locks[3:7]):
                return {'CANCELLED'}
            obj = ctx.active_object
            try:
                if _write(obj, state.fields, desired):
                    return {'FINISHED'}
            except _ERRORS:
                pass
            try:
                if _write(obj, state.fields, state.locks):
                    self.report({'WARNING'}, text(ctx, 'Channel locks were not applied.', '未能应用通道锁定。'))
                    return {'CANCELLED'}
            except _ERRORS:
                pass
            self.report({'ERROR'}, text(ctx, 'Could not restore every lock. Use Undo.', '未能恢复全部锁，请撤销。'))
            return {'FINISHED'}


classes = (SCREEN_OT_axismeld_window_channel_control,)
