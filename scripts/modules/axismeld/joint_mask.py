# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shift+Q entry to native Edit Bone picking, optionally showing armature axes."""

import bpy
from bpy.props import BoolProperty

from .commands import PRESET_NAME
from .custom_axis import text


_DISPLAY = {'OCTAHEDRAL', 'STICK'}
_ERRORS = (RuntimeError, ReferenceError, AttributeError, TypeError, ValueError)


def _supported(arm, bone):
    display = arm.display_type if bone.display_type == 'ARMATURE_DEFINED' else bone.display_type
    return display in _DISPLAY and not bone.hide and not bone.hide_select


def available(context, axes: bool):
    from bl_ui.space_axismeld_layout import is_maya_panel

    try:
        view = context.space_data
        if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
                getattr(context.region, 'type', '') != 'WINDOW' or context.area.spaces.active != view or
                not is_maya_panel(context) or context.window_manager.is_interface_locked or
                getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME):
            return False, 'Use Object Mode in a Maya viewport'
        obj = context.active_object
        layer = context.view_layer
        if (not obj or obj.type != 'ARMATURE' or obj.mode != 'OBJECT' or
                tuple(context.selected_objects) != (obj,) or obj.hide_select or
                obj not in context.selectable_objects or not obj.visible_get(view_layer=layer, viewport=view)):
            return False, 'Select one visible, selectable armature'
        arm = obj.data
        if (arm.is_editmode or arm.users - int(arm.use_fake_user) != 1 or
                any(item.library or item.override_library or not item.is_editable for item in (obj, arm)) or
                obj.users_scene != (context.scene,)):
            return False, 'Use a local editable single-user armature in one scene'
        if (not view.overlay.show_overlays or not view.overlay.show_bones or
                not view.show_object_select_armature or obj.display_type == 'BOUNDS'):
            return False, 'Enable bone overlays and selection, and leave Bounds display'
        if arm.display_type not in _DISPLAY or not any(
                _supported(arm, bone) and (not bone.collections or
                                          any(group.is_visible_effectively for group in bone.collections))
                for bone in arm.bones):
            return False, 'Use Octahedral or Stick display with a visible, selectable bone'
        if axes and not arm.show_axes:
            anim = arm.animation_data
            if (arm.is_property_readonly('show_axes') or
                    (anim and (anim.action or anim.drivers or anim.nla_tracks))):
                return False, 'Enable Axes manually on animated or read-only armature data'
        edit = context.preferences.edit
        if (not edit.use_global_undo or not edit.undo_steps or context.screen.is_animation_playing or
                not bpy.ops.object.mode_set.poll() or not bpy.ops.wm.tool_set_by_id.poll()):
            return False, 'Stop playback and enable undo and edit tools'
        if axes:
            return True, 'Edit bones and show axes on the entire armature. Blender default Ctrl+R adjusts bone roll'
        return True, 'Edit bones with Box Select. Click heads or tails. Connected joints share an endpoint'
    except _ERRORS:
        return False, 'Source window is unavailable'


class POSE_OT_axismeld_joint_mask(bpy.types.Operator):
    bl_idname = 'pose.axismeld_joint_mask'
    bl_label = 'Edit Bone Endpoints or Show Local Axes'
    bl_options = {'INTERNAL', 'UNDO'}

    axes: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context, False)[0]

    def execute(self, context):
        from .object_modeling_ops import _restore_tool, _tool

        if not available(context, self.axes)[0]:
            return {'CANCELLED'}
        obj = context.active_object
        arm = obj.data
        enable = self.axes and not arm.show_axes
        old_object = _tool(context, 'OBJECT')
        old_edit = _tool(context, 'EDIT_ARMATURE')
        try:
            if bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='EDIT') != {'FINISHED'}:
                raise RuntimeError
            if (context.mode != 'EDIT_ARMATURE' or context.edit_object != obj or obj.data != arm or
                    tuple(context.objects_in_mode) != (obj,) or
                    not any(_supported(arm, bone) for bone in context.visible_bones or ())):
                raise RuntimeError
            _restore_tool(context, 'builtin.select_box')
            if enable:
                arm.show_axes = True
                if not arm.show_axes:
                    raise RuntimeError
        except _ERRORS:
            failed = False
            try:
                if enable and arm.show_axes:
                    arm.show_axes = False
                    failed = arm.show_axes
            except _ERRORS:
                failed = True
            if context.mode == 'EDIT_ARMATURE' and context.edit_object == obj:
                try:
                    _restore_tool(context, old_edit)
                except _ERRORS:
                    failed = True
                try:
                    bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT')
                except _ERRORS:
                    failed = True
            try:
                if context.mode == 'OBJECT' and context.active_object == obj:
                    _restore_tool(context, old_object)
                else:
                    failed = True
            except _ERRORS:
                failed = True
            if failed:
                self.report({'ERROR'}, text(context, 'Incomplete recovery. Undo immediately.',
                                            '未能完整恢复，请立即撤销。'))
                return {'FINISHED'}
            self.report({'WARNING'}, text(context, 'Could not enter bone selection', '无法进入骨骼选择'))
            return {'CANCELLED'}

        if self.axes:
            self.report({'INFO'}, text(
                context, 'Bone roll: Ctrl+R by default. Hide axes in Armature Data > Viewport Display > Axes',
                '骨骼滚转默认按 Ctrl+R。在骨架数据属性 → 视图显示 → 轴 中关闭整副骨架的局部轴'))
        else:
            self.report({'INFO'}, text(
                context, 'Click bone heads or tails. Connected bones share an endpoint',
                '点击骨骼头尾选择端点，相连骨骼共用连接点'))
        return {'FINISHED'}


def run(context, axes: bool):
    if type(axes) is not bool or not available(context, axes)[0]:
        return {'CANCELLED'}
    return bpy.ops.pose.axismeld_joint_mask('EXEC_DEFAULT', True, axes=axes)


classes = (POSE_OT_axismeld_joint_mask,)
