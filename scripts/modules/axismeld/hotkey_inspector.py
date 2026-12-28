# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""A short-lived, read-only list for the visual keyboard and assignment preview."""

import bpy
from bpy.props import CollectionProperty, IntProperty, StringProperty

from . import hotkey_assign, hotkey_diagnostics as diagnostics, hotkey_keyboard as keys, keymap
from . import hotkey_probe
from .custom_axis import text
from .translations import iface


_GROUPS = {
    'RUNNING': ('Running modal', '运行中模态'),
    'VIEW': ('3D candidate', '3D 候选'),
    'UV': ('UV / Image', 'UV / 图像'),
    'TOOL': ('Tool only', '工具专用'),
    'MODE': ('Other mode', '其他模式'),
    'OTHER': ('Other context', '其他环境'),
    'MODAL': ('Modal', '模态工具'),
    'OFF': ('Disabled', '已停用'),
}


def button(context, layout):
    slot = layout.row(align=True)
    slot.operator_context = 'INVOKE_REGION_WIN'
    slot.operator('wm.axismeld_hotkey_diagnose', icon='VIEWZOOM',
                  text=text(context, 'Diagnose Key', '按键诊断'), translate=False)
    hotkey_probe.button(context, slot)


def _query(context):
    draft = hotkey_assign.current(context)
    if draft:
        return draft.key, draft.modifiers, True
    return *keys.selected(context.space_data), False


class AXISMELD_PG_key_match(bpy.types.PropertyGroup):
    group: StringProperty()
    keymap: StringProperty()
    icon: StringProperty()


class AXISMELD_UL_key_matches(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        head = layout.split(factor=.26, align=True)
        head.label(text=text(context, *_GROUPS[item.group]), icon=item.icon, translate=False)
        row = head.split(factor=.46, align=True)
        row.label(text=item.keymap, translate=False)
        row.label(text=item.name, translate=False)


class WM_OT_axismeld_hotkey_diagnose(bpy.types.Operator):
    bl_idname = 'wm.axismeld_hotkey_diagnose'
    bl_label = 'Diagnose Key'
    bl_options = {'INTERNAL'}

    entries: CollectionProperty(type=AXISMELD_PG_key_match, options={'SKIP_SAVE', 'HIDDEN'})
    index: IntProperty(default=0, min=0, options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return (keys.WM_OT_axismeld_hotkey_lookup.poll(context) and
                context.preferences.active_section == 'KEYMAP')

    @classmethod
    def description(cls, context, properties):
        return text(context, 'Inspect this key across all editors, tools and disabled bindings. No changes.',
                    '查看所有编辑器、工具与停用行中的同键操作。不修改快捷键。')

    def invoke(self, context, event):
        self._query = _query(context)
        key, modifiers, preview = self._query
        prefs = keys._active(context)
        if not key or modifiers is None or not prefs or not context.window_manager.keyconfigs.user:
            return {'CANCELLED'}
        self._origin = keys._source(context.window, context.area, prefs)
        self._rows = diagnostics.inspect(context, key, modifiers)
        self._chord = keys._query(key, modifiers)[1:]
        self._can_jump = bool(self._rows and not preview)
        for row in self._rows:
            entry = self.entries.add()
            entry.name = row.title
            entry.group = row.group
            entry.keymap = iface(row.map_name, 'WindowManager')
            entry.icon = ('ERROR' if row.overlap else 'CHECKBOX_DEHLT' if row.group == 'OFF' else
                          'TIME' if row.group == 'RUNNING' else 'KEYINGSET')
        observed = None if preview else hotkey_probe.matching_index(context, self._rows)
        self._unmatched = not preview and observed is None and hotkey_probe.has_dispatch(context)
        self.index = (observed if observed is not None else
                      next((i for i, row in enumerate(self._rows) if row.overlap), 0))
        confirm = (text(context, 'Show Native Row', '定位原生行') if self._can_jump else
                   text(context, 'Close', '关闭'))
        return context.window_manager.invoke_props_dialog(
            self, width=615, title=text(context, 'Diagnose Key', '按键诊断') + ' · ' + self._chord,
            confirm_text=confirm, translate=False)

    def draw(self, context):
        layout = self.layout
        if not self._query[2]:
            hotkey_probe.draw_result(context, layout)
        if not self._rows:
            layout.label(text=text(context, 'No matching keymap rows. Tool gestures may still handle this key.',
                                   '没有匹配的键表行。工具内部仍可处理此按键。'), icon='INFO', translate=False)
            return
        if self._unmatched:
            layout.label(text=text(context, 'No unique row for this test. The rows below are candidates.',
                                   '本次试按没有唯一对应行。下方仅列候选。'), translate=False, icon='INFO')
        mode = keymap.interaction_mode(context.mode) or context.mode
        layout.label(text=text(context, 'Reference mode · ', '参考模式 · ') + iface(mode, 'WindowManager') +
                     text(context, '    All keymaps · ', '    全部键表 · ') + str(len(self._rows)), translate=False)
        layout.template_list('AXISMELD_UL_key_matches', '', self, 'entries', self, 'index',
                             rows=6, maxrows=6, sort_lock=True)
        if not 0 <= self.index < len(self._rows):
            return
        row = self._rows[self.index]
        box = layout.box()
        box.label(text=f'{row.map_name}  #{row.order}   ·   {row.title}', translate=False)
        box.label(text=row.event + '    ·    ' + row.source, translate=False)
        if row.uv_reserved:
            box.label(text=text(context, 'UV yields to a user or add-on binding. Check the highlighted rows.',
                                'UV 会让位给个人或插件绑定。请查看标有警告的行。'), icon='ERROR', translate=False)
        elif row.overlap:
            box.label(text=text(context, 'Possible overlap in a shared 3D mode. Check user and add-on rows.',
                                '同一 3D 模式可能冲突。检查个人修改和插件绑定。'), icon='ERROR', translate=False)
        box.label(text=row.reason, translate=False, icon='INFO')
        layout.label(text=text(context, 'Numbers show order within a map. The event may pass to another handler.',
                               '序号仅表示表内顺序。事件可继续传递，候选不代表已执行。'), translate=False)
        if self._can_jump:
            layout.label(text=text(context, 'Inspect a native row to restore an edit or remove a custom binding.',
                                   '定位原生行后可恢复被修改的绑定，或移除自建绑定。'), translate=False)

    def execute(self, context):
        if not getattr(self, '_rows', None) or not self._can_jump:
            return {'CANCELLED'}
        prefs = keys._active(context)
        if (not prefs or self._origin != keys._source(context.window, context.area, prefs) or
                self._query != _query(context) or not 0 <= self.index < len(self._rows)):
            return {'CANCELLED'}
        token = self._rows[self.index].token
        if not diagnostics.exists(context.window_manager.keyconfigs, token):
            self.report({'WARNING'}, text(context, 'Binding changed. Diagnose the key again.',
                                          '绑定已变化，请重新诊断按键。'))
            return {'CANCELLED'}
        keys._navigate(context.window, context.area, prefs, (None, token))
        return {'FINISHED'}


classes = (AXISMELD_PG_key_match, AXISMELD_UL_key_matches, WM_OT_axismeld_hotkey_diagnose,
           hotkey_probe.WM_OT_axismeld_hotkey_probe)
