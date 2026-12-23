# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Context-menu shortcuts for numeric UV fields. Values last only for this session."""
import bpy
from bpy.props import FloatProperty, StringProperty

from . import in_editor, translate as t


FIELDS = {'move_step', 'angle', 'scale', 'density'}


class UV_OT_axismeld_uv_preset(bpy.types.Operator):
    bl_idname = 'uv.axismeld_uv_preset'
    bl_label = 'UV Value Preset'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL'}

    field: StringProperty(options={'SKIP_SAVE'})
    operation: StringProperty(options={'SKIP_SAVE'})
    number: FloatProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return in_editor(context)

    def execute(self, context):
        if self.field not in FIELDS:
            return {'CANCELLED'}
        fields = context.window_manager.axismeld_uv_fields
        items = fields.value_presets
        index = next((i for i, item in enumerate(items)
                      if item.name == self.field and item.number == self.number), None)
        if self.operation == 'ADD' and index is None:
            row = items.add()
            row.name, row.number = self.field, self.number
        elif self.operation == 'USE' and index is not None:
            setattr(fields, self.field, self.number)
        elif self.operation == 'REMOVE' and index is not None:
            items.remove(index)
        else:
            return {'CANCELLED'}
        context.area.tag_redraw()
        return {'FINISHED'}


def menu(layout, context):
    prop = getattr(context, 'button_prop', None)
    if not prop or prop.identifier not in FIELDS:
        return
    fields = getattr(context.window_manager, 'axismeld_uv_fields', None)
    if not fields or getattr(context, 'button_pointer', None) != fields or not in_editor(context):
        return
    key = prop.identifier
    saved = sorted(row.number for row in fields.value_presets if row.name == key)
    current = getattr(fields, key)

    def entry(op, number, text, icon):
        button = layout.operator(UV_OT_axismeld_uv_preset.bl_idname, text=text, translate=False, icon=icon)
        button.field, button.operation, button.number = key, op, number

    layout.separator()
    if current in saved:
        entry('REMOVE', current, t(context, 'Remove Current Preset', '删除当前预设'), 'REMOVE')
    else:
        entry('ADD', current, t(context, 'Save Current Value as Preset', '将当前值保存为预设'), 'ADD')
    for number in saved:
        entry('USE', number, f'{number:.6g}', 'CHECKMARK' if number == current else 'BLANK1')
