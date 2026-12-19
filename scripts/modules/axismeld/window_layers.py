# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Display the existing collection controls in the originating viewport."""

import bpy

from .commands import PRESET_NAME

KEY = 'window.display_layers'
_PANEL = 'VIEW3D_PT_axismeld_display_layers'


def available(context):
    from bl_ui import space_axismeld_dock as dock
    try:
        window = context.window
        if (not window or window.screen != context.screen or window.scene != context.scene or
                window.view_layer != context.view_layer or not context.area or
                context.area.type != 'VIEW_3D' or context.area.spaces.active != context.space_data or
                not context.region or context.region.type != 'WINDOW' or
                context.region.width <= 1 or context.region.height <= 1):
            return False, 'Source window is unavailable'
        if context.window_manager.keyconfigs.active.name != PRESET_NAME or not dock.is_maya(context):
            return False, 'Requires a Maya workspace sidebar'
        if not hasattr(bpy.types, _PANEL) or not bpy.ops.wm.call_panel.poll():
            return False, 'Native operation is unavailable'
        return True, ''
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return False, 'Source window is unavailable'


class VIEW3D_PT_axismeld_display_layers(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Display Layer Editor'
    bl_ui_units_x = 24

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def _draw_collection(self, *args):
        # The native recursive walk calls self._draw_collection for each branch.
        from bl_ui.space_axismeld_dock import VIEW3D_PT_axismeld_layers
        return VIEW3D_PT_axismeld_layers._draw_collection(self, *args)

    def draw(self, context):
        from bl_ui.space_view3d import VIEW3D_PT_collections

        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        row = layout.row(align=True)
        row.label(text=context.view_layer.name, icon='RENDERLAYERS', translate=False)
        row.operator('axismeld.layer_create', text='', icon='COLLECTION_NEW')
        layout.separator()
        VIEW3D_PT_collections.draw(self, context)


def run(context):
    if not available(context)[0]:
        return {'CANCELLED'}
    try:
        result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False, name=_PANEL, keep_open=True)
    except RuntimeError:
        return {'CANCELLED'}
    return {'FINISHED'} if 'INTERFACE' in result else result


classes = (VIEW3D_PT_axismeld_display_layers,)
