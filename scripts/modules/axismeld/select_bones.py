# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use native bone visibility and selection in the source viewport."""
import bpy

from .select_bones_entries import BONES, NAMES, TARGETS
from .translations import iface


def _view(context):
    return bool(context.view_layer and getattr(context.space_data, 'type', '') == 'VIEW_3D' and
                getattr(context.region, 'type', '') == 'WINDOW')


def _active(context):
    obj = context.active_object
    if (_view(context) and obj and obj.type == 'ARMATURE' and
            obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return obj
    return None


def _shown(view):
    return view.overlay.show_overlays and view.overlay.show_bones


class POSE_OT_axismeld_select_visible_bones(bpy.types.Operator):
    bl_idname = 'pose.axismeld_select_visible_bones'
    bl_label = 'Select Visible Bones'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        if context.mode not in {'EDIT_ARMATURE', 'POSE'}:
            return False
        obj = _active(context)
        view = context.space_data
        if not obj or not _shown(view) or not view.show_object_select_armature:
            return False
        if context.mode == 'POSE':
            return bpy.ops.pose.select_all.poll()
        return (not obj.hide_select and tuple(context.objects_in_mode) == (obj,) and
                bpy.ops.armature.select_all.poll())

    def execute(self, context):
        if context.mode == 'POSE':
            owners = {obj for obj in context.objects_in_mode
                      if obj.type == 'ARMATURE' and not obj.hide_select and obj.display_type != 'BOUNDS'
                      and obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)}
            bones = [pb for pb in context.visible_pose_bones or ()
                     if pb.id_data in owners and not pb.hide and not pb.bone.hide_select and not pb.select]
            if bones:
                with context.temp_override(visible_pose_bones=bones):
                    return bpy.ops.pose.select_all('EXEC_DEFAULT', False, action='SELECT')
        else:
            arm = context.edit_object.data
            bones = [bone for bone in context.visible_bones or ()
                     if bone.id_data == arm and not bone.hide and not bone.hide_select and
                     not (bone.select and bone.select_head and bone.select_tail)]
            if bones:
                with context.temp_override(visible_bones=bones):
                    return bpy.ops.armature.select_all('EXEC_DEFAULT', False, action='SELECT')
        self.report({'INFO'}, iface('No additional selectable bones in this view'))
        return {'CANCELLED'}


def ik_target_objects(layer):
    """Direct IK object references. Callers restrict these to eligible layer members."""
    controllers = set()
    for owner in layer.objects:
        if owner.type != 'ARMATURE' or not owner.pose:
            continue
        for bone in owner.pose.bones:
            for con in bone.constraints:
                if (con.type == 'IK' and con.is_valid and not con.mute and con.influence > 0 and
                        con.target and con.target != owner and not con.subtarget):
                    controllers.add(con.target)
    return controllers


class POSE_OT_axismeld_select_ik_targets(bpy.types.Operator):
    bl_idname = 'pose.axismeld_select_ik_targets'
    bl_label = 'Select IK Target Objects'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and _view(context)

    def execute(self, context):
        layer = context.view_layer
        controllers = ik_target_objects(layer)
        eligible = tuple(context.selectable_objects)
        targets = controllers.intersection(eligible)
        if not targets:
            self.report({'INFO'}, iface('No selectable IK target objects in this viewport'))
            return {'CANCELLED'}
        active = layer.objects.active
        next_active = active if active in targets else next(obj for obj in eligible if obj in targets)
        previous = set(context.selected_objects).intersection(eligible)
        changed = previous ^ targets
        if not changed and active == next_active:
            return {'CANCELLED'}
        try:
            for obj in changed:
                obj.select_set(obj in targets, view_layer=layer)
            layer.objects.active = next_active
            if (layer.objects.active != next_active or
                    any(obj.select_get(view_layer=layer) != (obj in targets) for obj in changed)):
                raise RuntimeError(iface('Unable to select IK target objects'))
        except RuntimeError as error:
            for obj in changed:
                obj.select_set(obj in previous, view_layer=layer)
            layer.objects.active = active
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


class POSE_OT_axismeld_toggle_bone_names(bpy.types.Operator):
    bl_idname = 'pose.axismeld_toggle_bone_names'
    bl_label = 'Toggle Active Armature Bone Names'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        # Edit-armature undo does not capture the armature's ARM_DRAWNAMES flag.
        edit = context.preferences.edit
        if context.mode not in {'OBJECT', 'POSE'} or not edit.use_global_undo or not edit.undo_steps:
            return False
        obj = _active(context)
        if not obj or not obj.select_get(view_layer=context.view_layer):
            return False
        arm = obj.data
        if (any(item.library or item.override_library or not item.is_editable for item in (obj, arm)) or
                arm.users - int(arm.use_fake_user) != 1 or arm.is_property_readonly('show_names')):
            return False
        animation = arm.animation_data
        if animation and (animation.action or animation.drivers or animation.nla_tracks):
            return False
        view = context.space_data
        return arm.show_names or (obj.display_type != 'BOUNDS' and _shown(view) and view.overlay.show_text)

    def execute(self, context):
        arm = context.active_object.data
        arm.show_names = not arm.show_names
        return {'FINISHED'}


def command_state(context, command):
    if command == NAMES:
        obj = _active(context)
        return 'checkbox', bool(obj and obj.data.show_names)
    return None


classes = (POSE_OT_axismeld_select_visible_bones, POSE_OT_axismeld_select_ik_targets, POSE_OT_axismeld_toggle_bone_names)
COMMAND_POLLS = {
    BONES: POSE_OT_axismeld_select_visible_bones.poll,
    TARGETS: POSE_OT_axismeld_select_ik_targets.poll,
    NAMES: POSE_OT_axismeld_toggle_bone_names.poll,
}
