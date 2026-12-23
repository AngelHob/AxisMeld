# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Invert each selected mesh's Displace viewport switches independently."""

from . import context_history as history, context_view

KEY = 'display.displacement_preview'
_VIEW = 'Use a Maya 3D View in Object Mode with playback stopped and Global Undo enabled'
_EMPTY = 'Select a visible mesh with a Displace modifier'
_UNSAFE = 'Use local editable meshes in one scene without animated Displace visibility or NLA tracks'


def _targets(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    from .cache_view import _animated
    from .commands import PRESET_NAME

    window = context.window
    if (not window or context.mode != 'OBJECT' or context.area.type != 'VIEW_3D' or
            context.region.type != 'WINDOW' or context.space_data != context.area.spaces.active or
            window.screen != context.screen or window.scene != context.scene or
            window.view_layer != context.view_layer or not context.scene.is_editable or
            context.screen.is_animation_playing or context.window_manager.is_interface_locked or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps or
            context.window_manager.keyconfigs.active.name != PRESET_NAME or not is_maya_panel(context)):
        return (), _VIEW

    selectable = None
    targets = []
    for obj in context.selected_objects:
        if obj.type != 'MESH' or obj.hide_select:
            continue
        mods = tuple(m for m in obj.modifiers if m.type == 'DISPLACE')
        if not mods:
            continue
        if selectable is None:
            selectable = context_view.selectable(context)
        if (obj not in selectable or not obj.select_get(view_layer=context.view_layer) or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            continue
        if (obj.mode != 'OBJECT' or obj.is_evaluated or obj.data.is_editmode or
                any(item.library or item.override_library or not item.is_editable
                    for item in (obj, obj.data)) or tuple(obj.users_scene) != (context.scene,) or
                any(m.is_property_readonly('show_viewport') for m in mods) or _animated(obj, mods)):
            return (), _UNSAFE
        targets.extend(mods)
    return targets, '' if targets else _EMPTY


def available(context, key):
    if key != KEY:
        return False, _VIEW
    try:
        targets, reason = _targets(context)
        return bool(targets), reason
    except history._ERRORS:
        return False, _UNSAFE


def run(context, key):
    if key != KEY:
        return {'CANCELLED'}
    import bpy
    return bpy.ops.object.axismeld_displacement_preview('EXEC_DEFAULT', True)


def _operators():
    try:
        from bpy.types import Operator
    except ImportError:
        return ()

    class OBJECT_OT_axismeld_displacement_preview(Operator):
        bl_idname = 'object.axismeld_displacement_preview'
        bl_label = 'Toggle Displace Modifiers in Viewports'
        bl_options = {'INTERNAL', 'UNDO'}

        def execute(self, context):
            try:
                targets, reason = _targets(context)
                if targets:
                    return history._apply_changes(self, context, targets, select=False)
                if reason != _UNSAFE:
                    return {'PASS_THROUGH'}
                from . import translations
                self.report({'INFO'}, translations.tip(reason))
            except history._ERRORS:
                self.report({'WARNING'}, history._text(context, 'Unable to toggle Displace modifiers',
                                                       '无法切换位移修改器的视口显示'))
            return {'CANCELLED'}

    return (OBJECT_OT_axismeld_displacement_preview,)


classes = _operators()
