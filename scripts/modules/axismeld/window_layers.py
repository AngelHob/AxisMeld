# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Display the existing collection controls in the originating viewport."""

import bpy

from .commands import PRESET_NAME

KEY = 'window.display_layers'
_PANEL = 'VIEW3D_PT_axismeld_display_layers'
_ANIMATION = 'window.animation_layers'
_TRACKS = 'VIEW3D_PT_axismeld_animation_layers'


def target(context, key):
    obj = context.active_object
    if key != _ANIMATION or not obj or not obj.select_get(view_layer=context.view_layer):
        return None
    return context.scene.session_uid, context.view_layer.as_pointer(), obj.session_uid


def available(context, key=KEY):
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
        if key == _ANIMATION and not target(context, key):
            return False, 'Select an object to view NLA tracks'
        panel = _TRACKS if key == _ANIMATION else _PANEL
        if key not in {KEY, _ANIMATION} or not hasattr(bpy.types, panel) or not bpy.ops.wm.call_panel.poll():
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
        from bl_ui.space_axismeld_layer_bar import draw_bar
        draw_bar(layout.column(align=True), context, popup=True)
        layout.separator()
        VIEW3D_PT_collections.draw(self, context)


class VIEW3D_PT_axismeld_animation_layers(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Animation Layers (Object NLA Tracks)'
    bl_ui_units_x = 24

    @classmethod
    def poll(cls, context):
        return available(context, _ANIMATION)[0]

    def draw(self, context):
        from bl_ui.space_axismeld_dock import _animation_layers
        from bl_ui.space_axismeld_track_bar import draw_bar
        self.layout.operator_context = 'INVOKE_REGION_WIN'
        draw_bar(self.layout, context, popup=True)
        _animation_layers(self.layout, context)


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    try:
        panel = _TRACKS if key == _ANIMATION else _PANEL
        result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False, name=panel, keep_open=True)
    except RuntimeError:
        return {'CANCELLED'}
    return {'FINISHED'} if 'INTERFACE' in result else result


classes = (VIEW3D_PT_axismeld_display_layers, VIEW3D_PT_axismeld_animation_layers)
