# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Detach whole, single-user object transform actions while retaining the action data."""

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import context_view, layer_cleanup as layer, menubar_runtime


SELECTED = 'edit.unlink_object_action'
OPTIONS = SELECTED + '.options'
LAYER = 'edit.unlink_layer_actions'
COMMANDS = frozenset((SELECTED, OPTIONS, LAYER))
_PAGE = 6
_TRANSFORMS = {
    'location': 3, 'scale': 3, 'rotation_euler': 3, 'rotation_quaternion': 4,
    'rotation_axis_angle': 4, 'delta_location': 3, 'delta_scale': 3,
    'delta_rotation_euler': 3, 'delta_rotation_quaternion': 4,
}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, KeyError, IndexError)
_STALE = ('来源或动作已变化，请重新打开', 'Source or actions changed. Reopen the command.')


def _scope(context, command):
    if command not in COMMANDS:
        return (), 'Unknown action cleanup command'
    reason = layer._reason(context, layer.PATHS)
    if reason:
        return (), reason
    if command == LAYER:
        objects = context.view_layer.objects
    else:
        objects = context.selected_objects
        if not objects:
            return (), 'Select objects with an active object action'
    return objects, ''


def _assigned(obj):
    return obj.animation_data and obj.animation_data.action


def available(context, command):
    try:
        objects, reason = _scope(context, command)
        if reason:
            return False, reason
        if command != LAYER and not any(_assigned(obj) for obj in objects):
            return False, 'No active object actions on selected objects'
        return True, ''
    except _ERRORS:
        return False, 'Source view layer is unavailable'


def _source(context, command):
    objects, reason = _scope(context, command)
    if reason:
        return None, ()
    candidates, records = [], []
    for obj in objects:
        action = _assigned(obj)
        if action:
            candidates.append(obj)
            data = obj.animation_data
            records.append((layer._id(obj), layer._id(action), data.as_pointer(),
                            data.action_slot_handle, data.last_slot_identifier, action.users,
                            action.use_fake_user, obj.rotation_mode))
    scene = context.scene
    source = (command, menubar_runtime.source_token(context), context.workspace.session_uid,
              context.space_data.as_pointer(), context.region_data.as_pointer(),
              scene.session_uid, scene.frame_current, scene.frame_subframe, context.view_layer.name,
              layer._id(context.view_layer.objects.active),
              () if command == LAYER else tuple(obj.session_uid for obj in objects),
              tuple(records))
    return source, candidates


def target(context, command):
    try:
        return _source(context, command)[0]
    except _ERRORS:
        return None


def _channels(obj):
    """Only detach an entire unambiguous transform action, never part of a mixed action."""
    data = obj.animation_data
    action = data.action
    if (obj.type == 'ARMATURE' or obj.pose or obj.constraints or obj.rigid_body or
            obj.rigid_body_constraint or obj.parent_type == 'BONE'):
        return (), ('骨架、约束或刚体', 'Rig, constraint or rigid body')
    if (data.nla_tracks or data.action_tweak_storage or data.action_blend_type != 'REPLACE' or
            data.action_influence != 1.0 or data.is_property_readonly('action')):
        return (), ('非线性动画、混合或只读', 'NLA, blending or read-only')
    if (action.library or action.override_library or action.asset_data or not action.is_editable or
            action.is_property_readonly('use_fake_user') or action.use_extra_user or
            action.users - int(action.use_fake_user) != 1):
        return (), ('共享、资产或只读动作', 'Shared, asset or read-only action')
    if (len(action.slots) != 1 or action.slots[0] != data.action_slot or len(action.layers) != 1 or
            len(action.layers[0].strips) != 1):
        return (), ('动作槽、层或条带不唯一', 'Ambiguous slot, layer or strip')
    strip = action.layers[0].strips[0]
    if (strip.type != 'KEYFRAME' or len(strip.channelbags) != 1 or
            strip.channelbags[0].slot_handle != data.action_slot_handle):
        return (), ('动作通道与槽不符', 'Channels do not match the slot')
    bag = strip.channelbags[0]
    if not bag.fcurves:
        return (), ('空动作', 'Empty action')
    curves = []
    for fc in bag.fcurves:
        if not 0 <= fc.array_index < _TRANSFORMS.get(fc.data_path, 0):
            return (), ('含非变换通道', 'Contains non-transform channels')
        if (fc.hide or fc.lock or fc.mute or not fc.is_valid or fc.driver or
                (fc.group and (fc.group.lock or fc.group.mute))):
            return (), ('隐藏、锁定、静音或异常通道', 'Hidden, locked, muted or invalid channel')
        curves.append((fc.as_pointer(), fc.data_path, fc.array_index, len(fc.keyframe_points),
                       len(fc.sampled_points), len(fc.modifiers)))
    return (data.action_slot.as_pointer(), data.action_slot.identifier,
            strip.as_pointer(), bag.as_pointer(), tuple(curves)), ()


def _plan(context, command):
    source, candidates = _source(context, command)
    if not source or not candidates:
        return None, (), ()
    selectable = context_view.selectable(context)
    members = set(candidates)
    shared = layer._shared(context, members)
    owners = bpy.data.user_map(subset=members)
    active = context.view_layer.objects.active
    rows, targets, details = [], [], []
    for obj in candidates:
        # Reuse the path checks: unlike constraint cleanup an active action is expected.
        skip = layer._skip(context, obj, layer.PATHS, selectable, shared, owners[obj])
        action = obj.animation_data.action
        channels = ()
        if not skip:
            channels, skip = _channels(obj)
        details.append((obj.session_uid, channels, skip))
        rows.append((obj == active, obj.name_full, action.name_full, skip))
        if not skip:
            targets.append(obj)
    rows.sort(key=lambda row: (bool(row[3]), row[1].casefold(), row[1]))
    return (source, tuple(details), tuple(rows)), targets, tuple(rows)


def _unlink(operator, context, objects):
    # Keep these handles only for the synchronous commit and possible rollback.
    entries = []
    for obj in objects:
        data = obj.animation_data
        action = data.action
        entries.append((data, action, data.action_slot, data.last_slot_identifier,
                        action.use_fake_user))
    try:
        # Match the protection used for the old action in key_bake. No stash strips.
        for _data, action, _slot, _last, fake in entries:
            if not fake:
                action.use_fake_user = True
            if not action.use_fake_user or action.users != 2:
                raise ValueError
        for data, action, slot, _last, _fake in entries:
            if data.action != action or data.action_slot != slot:
                raise ValueError
            data.action = None
            if data.action or not action.use_fake_user or action.users != 1:
                raise ValueError
        return {'FINISHED'}
    except _ERRORS:
        complete = True
        for data, action, slot, last, fake in reversed(entries):
            try:
                if data.action is None:
                    data.action = action
                if data.action != action:
                    complete = False
                    continue
                if data.action_slot != slot:
                    data.action_slot = slot
                if data.last_slot_identifier != last:
                    data.last_slot_identifier = last
                if data.action_slot != slot or data.last_slot_identifier != last:
                    complete = False
                    continue
                if not fake and action.use_fake_user:
                    action.use_fake_user = False
                if action.use_fake_user != fake or action.users != 1 + int(fake):
                    complete = False
            except _ERRORS:
                complete = False
        if complete:
            operator.report({'WARNING'}, layer._text(context, '未解除动作，已恢复原分配',
                                                      'No action detached. Assignments restored.'))
            return {'CANCELLED'}
        operator.report({'WARNING'}, layer._text(context, '恢复不完整，请撤销本次操作',
                                                  'Incomplete restoration. Undo this operation.'))
        return {'FINISHED'}


def _reset_scope(self, _context):
    self.confirmed = False
    self.page = 1


class UI_OT_axismeld_channel_cleanup(bpy.types.Operator):
    bl_idname = 'ui.axismeld_channel_cleanup'
    bl_label = 'Detach Object Transform Actions'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    active_only: BoolProperty(default=False, options={'SKIP_SAVE'}, update=_reset_scope)
    confirmed: BoolProperty(default=False, options={'SKIP_SAVE'})
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._source = menubar_runtime.source_token(context)
            if not menubar_runtime._from_token(context, self._source, True):
                return {'CANCELLED'}
            self._signature, _objects, self._rows = _plan(context, self.command)
            if not self._rows:
                self.report({'INFO'}, layer._text(context, '没有可列出的活动物体动作',
                                                 'No active object actions in this scope'))
                return {'CANCELLED'}
            self._active_rows = tuple(row for row in self._rows if row[0])
            self._layer_name = context.view_layer.name
            self.active_only = False
            self.confirmed = False
            self.page = 1
            return context.window_manager.invoke_props_dialog(
                self, width=600, title=layer._text(context, '解除物体变换动作', self.bl_label),
                confirm_text=layer._text(context, '解除分配', 'Detach'), translate=False)
        except _ERRORS:
            self.report({'WARNING'}, layer._text(context, *_STALE))
            return {'CANCELLED'}

    def draw(self, context):
        layout = self.layout
        text = layer._text
        rows = self._rows
        if self.command == OPTIONS:
            control = layout.row()
            control.enabled = bool(self._active_rows)
            control.prop(self, 'active_only', text=text(context, '仅所选中的活动物体',
                                                       'Active selected object only'), translate=False)
            if self.active_only:
                rows = self._active_rows
        if self.command == LAYER:
            label = text(context, '当前视图层（包括未选物体）', 'View layer including unselected objects')
        else:
            label = text(context, '仅活动物体', 'Active only') if self.active_only else text(
                context, '所选物体', 'Selected objects')
        layout.label(text=f'{label} · {self._layer_name}', icon='RENDERLAYERS', translate=False)
        layout.label(text=text(context, '保留关键帧并启用动作的伪用户，可重新分配。不会烘焙姿态。',
                               'Keep keys and enable Fake User for reassignment. No pose baking.'),
                     translate=False)
        layout.label(text=text(context, '整个动作将停止驱动物体，可能影响同场景其它视图层',
                               'Detaching the whole action affects other layers in this scene.'),
                     translate=False, icon='ERROR')
        count = sum(not row[3] for row in rows)
        skipped = len(rows) - count
        pages = (len(rows) + _PAGE - 1) // _PAGE
        page = min(self.page, pages)
        header = layout.row(align=True)
        header.label(text=text(context, f'解除 {count} 个，跳过 {skipped} 个',
                               f'Detach {count}, skip {skipped}'), translate=False)
        if pages > 1:
            header.prop(self, 'page', text=text(context, f'页（共 {pages} 页）', f'Page of {pages}'),
                        translate=False)
        box = layout.box()
        for _active, name, action, skip in rows[(page - 1) * _PAGE:page * _PAGE]:
            line = box.split(factor=0.51)
            line.label(text=name, icon='CANCEL' if skip else 'CHECKMARK', translate=False)
            line.label(text=action, icon='ACTION', translate=False)
            if skip:
                box.label(text=text(context, *skip), icon='INFO', translate=False)
        if count:
            layout.prop(self, 'confirmed', text=text(context, '确认解除所有页中勾选的完整动作',
                                                     'Detach checked actions on all pages'), translate=False)

    def execute(self, context):
        signature = getattr(self, '_signature', None)
        self._signature = None
        if not signature or (self.active_only and self.command != OPTIONS):
            return {'CANCELLED'}
        if not self.confirmed:
            self.report({'WARNING'}, layer._text(context, '未确认解除分配', 'Detachment not confirmed'))
            return {'CANCELLED'}
        try:
            source = menubar_runtime._from_token(context, self._source, True)
            if source:
                with menubar_runtime._override(source):
                    current, objects, _rows = _plan(bpy.context, self.command)
                    if current == signature:
                        if self.active_only:
                            active = bpy.context.view_layer.objects.active
                            objects = [obj for obj in objects if obj == active]
                        if objects:
                            return _unlink(self, bpy.context, objects)
        except _ERRORS:
            pass
        self.report({'WARNING'}, layer._text(context, *_STALE))
        return {'CANCELLED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.ui.axismeld_channel_cleanup('INVOKE_DEFAULT', True, command=command)


classes = (UI_OT_axismeld_channel_cleanup,)
