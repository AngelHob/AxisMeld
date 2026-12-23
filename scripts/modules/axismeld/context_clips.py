# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirm source-matched NLA strip selection from the object context menu."""

from typing import NamedTuple

import bpy
from bpy.props import IntProperty, StringProperty

from . import context_view
from .context_attributes import _target
from .context_history import _identity, _text


_MATCH = {'exact': ('Exact', '完全匹配'), 'all': ('All', '包含全部'),
          'any': ('Any', '包含任一'), 'none': ('None', '无交集')}
_OPTIONS = {
    f'context.object.time_editor.select_clip.{parent}.{match}': (match, parent == 'include_parent')
    for parent in ('include_parent', 'exclude_parent') for match in _MATCH
}
COMMANDS = frozenset(_OPTIONS)
_PAGE = 6
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError, KeyError)


def available(context, command, *, cache=None):
    try:
        if (command in COMMANDS and context.region.type == 'WINDOW' and _target(context) and
                context.window.screen == context.screen and context.area.spaces.active == context.space_data):
            if (context.screen.is_animation_playing or context.scene.is_nla_tweakmode or
                    context.window_manager.is_interface_locked):
                return False, 'Stop playback and leave NLA Tweak Mode first'
            return True, ''
    except _ERRORS:
        pass
    return False, 'Right-click the selected active object in Object Mode.'


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.nla.axismeld_select_nla_clips('INVOKE_DEFAULT', command=command)


class _Row(NamedTuple):
    identity: tuple
    owner: str
    track: str
    strip: str
    action: str
    start: float
    end: float
    selected: bool
    desired: bool


def _row(obj, track, strip, desired):
    data = obj.animation_data
    if (not data or data.use_tweak_mode or not data.use_nla or track.lock or
            not obj.is_editable or obj.library or obj.override_library or obj.is_evaluated or
            strip.is_property_readonly('select')):
        raise ValueError
    action = strip.action
    identity = (obj.session_uid, data.as_pointer(), track.as_pointer(), strip.as_pointer(),
                strip.type, action.session_uid if action else 0, strip.action_slot_handle)
    return _Row(identity, obj.name_full, track.name, strip.name, action.name_full if action else strip.type,
                strip.frame_start, strip.frame_end, strip.select, desired)


def _capture(context, command):
    from .nla_match import plan

    if not available(context, command)[0]:
        raise ValueError
    objects = tuple(obj for obj in context.selected_objects
                    if obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) and
                    not context_view.camera_hidden(context, obj))
    if context.active_object not in objects:
        raise ValueError
    source = (command, context.window.as_pointer(), context.workspace.session_uid,
              context.screen.session_uid, context.area.as_pointer(), context.space_data.as_pointer(),
              context.scene.session_uid, context.view_layer.as_pointer(), context.active_object.session_uid,
              tuple(sorted(_identity(obj) for obj in objects)))
    entries = plan(context, objects, *_OPTIONS[command])
    rows = tuple(_row(*entry) for entry in entries)
    changes = [(strip, row.selected, row.desired)
               for row, (_, _, strip, _) in zip(rows, entries) if row.selected != row.desired]
    return source, rows, changes


class NLA_OT_axismeld_select_nla_clips(bpy.types.Operator):
    bl_idname = 'nla.axismeld_select_nla_clips'
    bl_label = 'Select NLA Strips by Action Source'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        try:
            self._source, self._rows, changes = _capture(context, self.command)
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'Cannot read an editable NLA selection',
                                            '无法读取可编辑的 NLA 片段选择'))
            return {'CANCELLED'}
        if not any(row.desired for row in self._rows):
            self.report({'INFO'}, _text(context, 'No matching NLA strips. Selection unchanged',
                                         '没有匹配的 NLA 片段，保留原选择'))
            return {'CANCELLED'}
        if not changes:
            self.report({'INFO'}, _text(context, 'Matching NLA strips already selected', '已选中所有匹配片段'))
            return {'CANCELLED'}
        self._add = sum(want for _, _, want in changes)
        self._remove = len(changes) - self._add
        match, parents = _OPTIONS[self.command]
        title = _text(context, 'Select NLA Strips by Action Source', '按动作来源选择 NLA 片段')
        title += ' · ' + _text(context, *_MATCH[match])
        title += ' · ' + (_text(context, 'Include META', '包含 META 容器') if parents else
                          _text(context, 'Keep META selection', '保留 META 选择'))
        return context.window_manager.invoke_props_dialog(
            self, width=600, title=title, confirm_text=_text(context, 'Apply Selection', '应用选择'),
            translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=_text(context, 'Visible, selectable local objects in this scene only · Unlocked NLA tracks',
                                '限本场景独有、可见可选的本地物体和可写的未锁 NLA 轨道'), translate=False)
        layout.label(text=_text(context, 'Includes muted and non-solo sources, even on unselected objects',
                                '包括静音和非独奏来源，可能涉及未选物体的片段'), icon='INFO', translate=False)
        count = len(self._rows)
        selected = len(self._source[-1])
        keep = count - self._add - self._remove
        layout.label(text=_text(context,
                                f'{selected} selected objects    Select {self._add}    Keep {keep}    Deselect {self._remove}',
                                f'已选物体 {selected}    新选片段 {self._add}    保持 {keep}    取消选择 {self._remove}'),
                     translate=False)
        pages = (count + _PAGE - 1) // _PAGE
        if pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页码') + f' (1–{pages})', translate=False)
        start = (min(pages, self.page) - 1) * _PAGE
        col = layout.column(align=True)
        for i, row in enumerate(self._rows[start:start + _PAGE], start + 1):
            if row.selected == row.desired:
                verb = _text(context, 'Keep', '保持')
            else:
                verb = _text(context, 'Select', '新选') if row.desired else _text(context, 'Deselect', '取消选择')
            col.label(text=f'{i}. {verb}    {row.owner} / {row.track}', translate=False,
                      icon='CHECKBOX_HLT' if row.desired else 'CHECKBOX_DEHLT')
            col.label(text=f'      [{row.start:g} – {row.end:g}]    {row.strip}  ·  {row.action}', translate=False)

    def execute(self, context):
        try:
            source, rows, changes = _capture(context, self.command)
            if source != self._source or rows != self._rows or not changes:
                raise ValueError
        except _ERRORS:
            self.report({'WARNING'}, _text(context, 'Selection or NLA strips changed. Reopen the menu',
                                            '选择或 NLA 片段已变化，请重新打开菜单'))
            return {'CANCELLED'}
        try:
            for strip, _, desired in changes:
                strip.select = desired
            if any(strip.select != desired for strip, _, desired in changes):
                raise RuntimeError
        except _ERRORS:
            failed = False
            for strip, old, _ in reversed(changes):
                try:
                    if strip.select != old:
                        strip.select = old
                    failed |= strip.select != old
                except _ERRORS:
                    failed = True
            if failed:
                self.report({'ERROR'}, _text(context, 'Could not restore all strips. Undo this operation',
                                              '未能恢复所有片段的选择，请撤销本次操作'))
                return {'FINISHED'}
            self.report({'WARNING'}, _text(context, 'NLA selection cancelled', '已取消 NLA 片段选择'))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (NLA_OT_axismeld_select_nla_clips,)
