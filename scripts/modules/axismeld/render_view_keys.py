# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Browse the displayed Render Result through Blender's native render slots."""

import bpy

from .commands import PRESET_NAME
from .editor_keys import NEXT, PREVIOUS, owns_event


def _result(context):
    from bl_ui.space_axismeld_layout import is_maya_panel

    area, space = context.area, context.space_data
    if (not area or area.type != 'IMAGE_EDITOR' or area.ui_type != 'IMAGE_EDITOR' or
            area.spaces.active != space or space.mode != 'VIEW' or not space.show_render or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME or
            not is_maya_panel(context)):
        return None
    image = space.image
    if not image or image.type != 'RENDER_RESULT' or image.source != 'VIEWER':
        return None
    # image_from_context prefers a UI template's edit_image over the editor's image.
    override = getattr(context, 'edit_image', None)
    return image if override is None or override == image else None


class _RenderSlot:
    @classmethod
    def poll(cls, context):
        return bool(context.region and context.region.type == 'WINDOW' and
                    _result(context) and bpy.ops.image.cycle_render_slot.poll())

    def invoke(self, context, event):
        if not owns_event(context, self.binding, event):
            return {'PASS_THROUGH'}
        return self.execute(context)

    def execute(self, context):
        image = _result(context)
        if not image or not bpy.ops.image.cycle_render_slot.poll():
            return {'CANCELLED'}
        previous = image.render_slots.active_index
        # Native browsing can return CANCELLED even after changing the slot to avoid
        # pushing undo. Never dispatch twice or pass the handled shortcut through.
        bpy.ops.image.cycle_render_slot('EXEC_DEFAULT', False, reverse=self.binding == PREVIOUS)
        return {'FINISHED'} if image.render_slots.active_index != previous else {'CANCELLED'}


class RENDER_OT_axismeld_previous_render_slot(_RenderSlot, bpy.types.Operator):
    bl_idname = binding = PREVIOUS
    bl_label = 'Render Slot Cycle Previous'
    bl_description = 'Cycle through all non-void render slots'
    bl_options = {'INTERNAL'}


class RENDER_OT_axismeld_next_render_slot(_RenderSlot, bpy.types.Operator):
    bl_idname = binding = NEXT
    bl_label = 'Render Slot Cycle Next'
    bl_description = 'Cycle through all non-void render slots'
    bl_options = {'INTERNAL'}


def draw(layout, context):
    """Return True only when replacing both original Image View menu items in place."""
    if not _result(context):
        return False
    previous = layout.operator_context
    try:
        layout.operator_context = 'EXEC_REGION_WIN'
        layout.operator(NEXT, text='Render Slot Cycle Next')
        layout.operator(PREVIOUS, text='Render Slot Cycle Previous')
    finally:
        layout.operator_context = previous
    return True


classes = (RENDER_OT_axismeld_previous_render_slot, RENDER_OT_axismeld_next_render_slot)
