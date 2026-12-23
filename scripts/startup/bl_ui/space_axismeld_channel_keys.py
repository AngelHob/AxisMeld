# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Key editing for highlighted transform rows. Only explicit actions read F-Curves."""

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from axismeld import channel_key_clipboard as keys
from axismeld.custom_axis import text
from .space_axismeld_channel_host import source_view


_ITEMS = {
    'CUT': ('Cut Keys (Active Item)', '剪切关键帧（活动项）', 'COPYDOWN'),
    'COPY': ('Copy Keys (Active Item)', '复制关键帧（活动项）', 'COPY_ID'),
    'PASTE': ('Insert Keys at Current Frame', '在当前帧插入关键帧', 'PASTEDOWN'),
    'DELETE': ('Delete Keys (Active Item)', '删除关键帧（活动项）', 'TRASH'),
}


def reset():
    keys.reset()


def _source(context, mask):
    from . import space_axismeld_dock as dock
    token = dock._channel_token(context)
    if not token or token in dock._scrub_preview or not mask:
        return ''
    view = dock._channel_view(context, token)
    if mask & ~view[1]:
        return ''
    with source_view(context) as area:
        if not area:
            return ''
        selection = dock._all_key_targets(context, dock._channel_targets(context))
        return repr((token, context.workspace.session_uid, view, mask, selection,
                     area.as_pointer(), area.spaces.active.as_pointer()))


def draw(layout, context, mask):
    row = layout.row()
    source = _source(context, mask)
    row.enabled = bool(source)
    row.context_string_set('axismeld_key_rows', str(mask))
    row.context_string_set('axismeld_key_origin', source)
    row.menu('VIEW3D_MT_axismeld_channel_keys', icon='KEYFRAME',
             text=text(context, 'Channel Keys', '通道关键帧'), translate=False)


class VIEW3D_MT_axismeld_channel_keys(bpy.types.Menu):
    bl_label = 'Channel Keys'

    def draw(self, context):
        raw = getattr(context, 'axismeld_key_rows', '')
        source = getattr(context, 'axismeld_key_origin', '')
        if not source or not raw.isdecimal() or len(raw) > 4 or _source(context, int(raw)) != source:
            return
        self.layout.operator_context = 'INVOKE_REGION_WIN'
        for action, (en, zh, icon) in _ITEMS.items():
            if action == 'DELETE':
                self.layout.separator()
            row = self.layout.row()
            row.enabled = action != 'PASTE' or keys.has_clip()
            operator = 'anim.axismeld_channel_key_copy' if action == 'COPY' else 'anim.axismeld_channel_key_edit'
            op = row.operator(operator, text=text(context, en, zh), icon=icon, translate=False)
            op.mask, op.source = int(raw), source
            if action != 'COPY':
                op.operation = action


def _get(operator, context, operation, *, connect=True):
    from . import space_axismeld_dock as dock
    try:
        if operator.source and operator.source == _source(context, operator.mask):
            target = dock._target(context)
            with source_view(context) as area:
                if area and target and target == dock._target(context):
                    return keys.plan(context, target, operator.mask, operation, connect=connect)
    except keys.Refused as error:
        operator.report({'WARNING'}, str(error))
        return None
    except (ReferenceError, AttributeError, TypeError, RuntimeError, ValueError, OverflowError):
        pass
    operator.report({'WARNING'}, text(context, 'Reopen the channel menu. The source has changed.',
                                      '来源已改变，请重新打开通道菜单。'))
    return None


class ANIM_OT_axismeld_channel_key_copy(bpy.types.Operator):
    bl_idname = 'anim.axismeld_channel_key_copy'
    bl_label = 'Copy Channel Keys'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    mask: IntProperty(min=0, max=1023, options={'SKIP_SAVE', 'HIDDEN'})

    def execute(self, context):
        plan = _get(self, context, 'COPY')
        if not plan:
            return {'CANCELLED'}
        keys.apply(plan)
        message = text(context, 'Copied {0} keys from {1} channels on {2}',
                       '已复制 {2} 的 {1} 条通道，共 {0} 个关键帧')
        self.report({'INFO'}, message.format(plan.count, len(plan.labels), plan.clip.source))
        return {'FINISHED'}


def _axis_name(context, field):
    path, axis = field
    names = {'location': ('Translate', '平移'), 'rotation_euler': ('Rotate', '旋转'), 'scale': ('Scale', '缩放')}
    return text(context, *names[path]) + ' ' + 'XYZ'[axis]


class ANIM_OT_axismeld_channel_key_edit(bpy.types.Operator):
    bl_idname = 'anim.axismeld_channel_key_edit'
    bl_label = 'Edit Channel Keys'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    mask: IntProperty(min=0, max=1023, options={'SKIP_SAVE', 'HIDDEN'})
    operation: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    connect: BoolProperty(name='Match Target Values', default=True, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        if self.operation not in {'CUT', 'PASTE', 'DELETE'}:
            return {'CANCELLED'}
        # Preview timing and source identity before the user chooses the value offset.
        plan = _get(self, context, self.operation, connect=False)
        if not plan:
            return {'CANCELLED'}
        self._signature = plan.signature
        self._details = (plan.labels, plan.clip.span, plan.clip.source, plan.count, plan.objects,
                         plan.frame, plan.shifted, plan.new_actions)
        return context.window_manager.invoke_props_dialog(
            self, width=450, title=text(context, *_ITEMS[self.operation][:2]), translate=False)

    def draw(self, context):
        fields, span, source, count, targets, frame, shifted, new_actions = self._details
        column = self.layout.column(align=True)
        label = text(context, '{0} · {1} keys · frames {2:g} to {3:g}', '{0} · {1} 个关键帧 · 第 {2:g} 至 {3:g} 帧')
        column.label(text=label.format(source, count, *span), translate=False)
        names = [_axis_name(context, f) for f in fields]
        for start in range(0, len(names), 3):
            column.label(text='  ·  '.join(names[start:start + 3]), translate=False)
        column.separator()
        if self.operation == 'PASTE':
            label = text(context, 'Insert at {0:g} on {1} selected item(s).', '在第 {0:g} 帧插入，影响 {1} 个选中项。')
            column.label(text=label.format(frame, targets), translate=False)
            column.prop(self, 'connect', text=text(context, 'Match Target Values', '衔接目标当前值'),
                        translate=False)
            hint = (text(context, 'Match the first key in each row to its target at the current frame.',
                         '各行首键对齐对应目标在当前帧的值。') if self.connect else
                    text(context, 'Keep copied key and handle values. Only shift time.',
                         '保留源关键帧和手柄的数值，仅移动时间。'))
            column.label(text=hint, translate=False)
            if shifted:
                label = text(context, '{0} existing keys will move forward by {1:g} frames.',
                             '将把 {0} 个已有关键帧向后移动 {1:g} 帧。')
                column.label(text=label.format(shifted, span[1] - span[0]), icon='ERROR', translate=False)
            if new_actions:
                label = text(context, 'Create {0} local action(s).', '将新建 {0} 个本地动作。')
                column.label(text=label.format(new_actions), translate=False)
        else:
            column.label(text=text(context, 'Remove all keys on these rows of the active item.',
                                   '将移除活动项以上各行的全部关键帧。'), icon='ERROR', translate=False)
            if self.operation == 'CUT':
                column.label(text=text(context, 'Also replace the Channel Keys clipboard.',
                                       '同时替换通道关键帧剪贴板。'), translate=False)

    def execute(self, context):
        signature = getattr(self, '_signature', None)
        self._signature = None
        if not signature:
            return {'CANCELLED'}
        plan = _get(self, context, self.operation, connect=self.connect)
        if not plan:
            return {'CANCELLED'}
        if plan.signature != signature:
            self.report({'WARNING'}, text(context, 'Animation changed. Reopen the channel menu.',
                                          '动画已改变，请重新打开通道菜单。'))
            return {'CANCELLED'}
        try:
            keys.apply(plan)
        except keys.PartialRestore:
            self.report({'ERROR'}, text(context, 'Channel restore incomplete. Use Undo.',
                                        '通道还原不完整，请立即撤销。'))
            return {'FINISHED'}
        except Exception:
            self.report({'ERROR'}, text(context, 'Could not store the keyframes. No changes kept.',
                                        '关键帧无法写入，未保留更改。'))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (ANIM_OT_axismeld_channel_key_copy, ANIM_OT_axismeld_channel_key_edit, VIEW3D_MT_axismeld_channel_keys)
