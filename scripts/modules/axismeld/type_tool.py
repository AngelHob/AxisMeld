# SPDX-License-Identifier: GPL-2.0-or-later
"""Whole-text layout on a single Blender font object."""

import math

import bpy
from bpy.props import BoolProperty, FloatProperty

from . import menubar_runtime
from .custom_axis import text


_FIELDS = (
    ('offset_x', 'Local X Offset', '本地 X 偏移', 0.0),
    ('offset_y', 'Local Y Offset', '本地 Y 偏移', 0.0),
    ('size', 'Font Size', '字号', 1.0),
    ('space_character', 'Character Spacing', '字距', 1.0),
    ('space_word', 'Word Spacing', '词距', 1.0),
    ('space_line', 'Line Spacing', '行距', 1.0),
)
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError)


def _allowed(context):
    try:
        obj = context.active_object
        return bool(context.mode == 'OBJECT' and obj and obj.type == 'FONT' and
                    context.area.type == 'VIEW_3D' and context.region.type == 'WINDOW' and
                    not context.screen.is_animation_playing and obj.mode == 'OBJECT' and
                    obj.data.users == 1 and not obj.data.is_editmode and
                    all(item.is_editable and not item.library and not item.override_library and
                        not item.animation_data for item in (obj, obj.data)) and
                    context.selected_objects == [obj] and obj in context.selectable_objects)
    except _ERRORS:
        return False


def _capture(context):
    if not _allowed(context):
        return None
    obj = context.active_object
    data = obj.data
    if len(obj.users_scene) != 1 or any(data.is_property_readonly(key) for key, *_ in _FIELDS):
        return None
    values = tuple(getattr(data, key) for key, *_ in _FIELDS)
    if not all(map(math.isfinite, values)):
        return None
    return context.workspace.as_pointer(), obj.session_uid, data.session_uid, obj.name, data.body, values


class OBJECT_OT_axismeld_type_layout(bpy.types.Operator):
    bl_idname = 'object.axismeld_type_layout'
    bl_label = 'Text Layout and Offset'
    bl_options = {'UNDO', 'INTERNAL'}

    offset_x: FloatProperty(subtype='DISTANCE', soft_min=-50, soft_max=50, precision=3)
    offset_y: FloatProperty(subtype='DISTANCE', soft_min=-50, soft_max=50, precision=3)
    size: FloatProperty(min=0.0001, max=10000, soft_min=0.01, soft_max=10, precision=3)
    space_character: FloatProperty(min=0, max=10, precision=3)
    space_word: FloatProperty(min=0, max=10, precision=3)
    space_line: FloatProperty(min=0, max=10, precision=3)
    reset: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        self._before = _capture(context)
        if not self._source or not self._before:
            self.report({'WARNING'}, text(context, 'Select one local unshared text object',
                                          '请仅选择一个本地且未共享的文字物体'))
            return {'CANCELLED'}
        for (key, *_), value in zip(_FIELDS, self._before[-1]):
            setattr(self, key, value)
        self.reset = False
        return context.window_manager.invoke_props_dialog(self, width=345)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._before[3], icon='FONT_DATA', translate=False)
        layout.label(text=text(context, 'Entire text block, object transform unchanged',
                               '作用于整段文字，物体变换不变'), translate=False)
        col = layout.column(align=True)
        col.enabled = not self.reset
        for key, en, zh, _ in _FIELDS:
            col.prop(self, key, text=text(context, en, zh), translate=False)
        layout.prop(self, 'reset', text=text(context, 'Reset all six values to defaults',
                                             '将这六项恢复为默认值'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        try:
            if source and getattr(self, '_before', None):
                with menubar_runtime._override(source):
                    if _capture(bpy.context) == self._before:
                        return self._apply(bpy.context)
        except _ERRORS:
            pass
        self.report({'WARNING'}, text(context, 'Text or source changed. Reopen the dialog',
                                      '文字或来源已变更，请重新打开对话框'))
        return {'CANCELLED'}

    def _apply(self, context):
        data = context.active_object.data
        changes = []
        for (key, _, _, default), old in zip(_FIELDS, self._before[-1]):
            value = default if self.reset else getattr(self, key)
            if not math.isfinite(value):
                return {'CANCELLED'}
            if old != value:
                changes.append((key, old, value))
        if not changes:
            return {'CANCELLED'}
        written = []
        try:
            for key, old, value in changes:
                setattr(data, key, value)
                written.append((key, old))
        except _ERRORS:
            incomplete = False
            for key, old in reversed(written):
                try:
                    setattr(data, key, old)
                except _ERRORS:
                    incomplete = True
            if incomplete:
                self.report({'ERROR'}, text(context, 'Could not restore all values. Undo this operation',
                                             '未能完整恢复原值，请撤销本次操作'))
                return {'FINISHED'}
            self.report({'WARNING'}, text(context, 'Could not update text layout', '无法更新文字排版'))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {'transform.type_layout': _allowed}
classes = (OBJECT_OT_axismeld_type_layout,)
