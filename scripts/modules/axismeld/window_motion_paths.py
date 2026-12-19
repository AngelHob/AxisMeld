# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Expose the native object's motion path without the all-object operators."""

import bpy

from .commands import PRESET_NAME


KEY = 'window.motion_trail'


def target(context, key):
    obj = context.active_object
    if (key != KEY or context.mode != 'OBJECT' or not obj or
            obj != context.view_layer.objects.active or not obj.is_editable or
            obj.library or obj.override_library or not obj.select_get(view_layer=context.view_layer)):
        return None
    # The native calculate/update operators iterate selected_editable_objects.
    selected = context.selected_objects
    if len(selected) != 1 or selected[0] != obj:
        return None
    return context.scene.session_uid, context.view_layer.as_pointer(), obj.session_uid


def available(context, key):
    from bl_ui.space_axismeld_layout import is_maya_panel
    try:
        win = context.window
        wm = context.window_manager
        if (not win or win.screen != context.screen or win.workspace != context.workspace or
                win.scene != context.scene or win.view_layer != context.view_layer or
                context.area.type != 'VIEW_3D' or context.area.spaces.active != context.space_data or
                context.region.type != 'WINDOW' or wm.is_interface_locked or
                wm.keyconfigs.active.name != PRESET_NAME or not is_maya_panel(context)):
            return False, 'Source window is unavailable'
        if not target(context, key):
            return False, 'Select one editable local object in Object Mode'
        # Blender recalculates cached bone paths together with the object path.
        pose = context.active_object.pose
        if pose and pose.animation_visualization.motion_path.has_motion_paths:
            return False, 'Use native Properties for armatures with cached bone paths'
        if not bpy.ops.wm.call_panel.poll():
            return False, 'Native operation is unavailable'
        return True, ''
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        return False, 'Source window is unavailable'


class VIEW3D_PT_axismeld_object_paths(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Motion Paths (Object)'
    bl_ui_units_x = 23

    @classmethod
    def poll(cls, context):
        return available(context, KEY)[0]

    def draw(self, context):
        from bl_ui.properties_animviz import MotionPathButtonsPanel_display

        obj = context.active_object
        layout = self.layout
        layout.label(text=obj.name, icon='OBJECT_DATA', translate=False)
        overlay = context.space_data.overlay
        if not overlay.show_overlays or not overlay.show_motion_paths:
            layout.label(text='Motion paths are hidden in this viewport', icon='INFO')
        avs = obj.animation_visualization
        settings = avs.motion_path
        path = obj.motion_path
        col = layout.column(align=True)
        col.use_property_split = True
        col.use_property_decorate = False
        col.prop(settings, 'type')
        col.prop(settings, 'range', text='Calculation Range')
        if settings.range == 'MANUAL':
            col.prop(settings, 'frame_start')
            col.prop(settings, 'frame_end')
        if settings.type == 'CURRENT_FRAME':
            col.prop(settings, 'frame_before')
            col.prop(settings, 'frame_after')
        col.prop(settings, 'frame_step')
        col.prop(settings, 'use_camera_space_bake', text='Bake to Active Camera')

        # The range and display type are already offered above. Run only on
        # the explicit button press and use the native operator's undo step.
        row = layout.row()
        row.operator_context = 'EXEC_REGION_WIN'
        if path:
            row.operator('object.paths_update', text='Update Path', icon='FILE_REFRESH')
        else:
            op = row.operator('object.paths_calculate', text='Calculate Motion Path', icon='CURVE_PATH')
            op.display_type = settings.type
            op.range = settings.range
        layout.separator()
        MotionPathButtonsPanel_display.draw_settings(self, context, avs, path)


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False, name=VIEW3D_PT_axismeld_object_paths.__name__,
                                   keep_open=True)
    return {'FINISHED'} if 'INTERFACE' in result else result


classes = (VIEW3D_PT_axismeld_object_paths,)
