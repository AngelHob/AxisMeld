# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Conditional mode exit and control-point selection in Maya viewports."""

import bpy
from bpy.props import StringProperty

from .commands import PRESET_NAME
from .keymap import (BONE_INVERT, CONTROL_CLEAR, CONTROL_DESELECT, CONTROL_MAPS, CONTROL_SELECT, CONTROL_SELECTION,
                     MASK_MAPS, MASK_RETURN, MASK_TOGGLE, _map_modes, command_operator)
from .keymap import MESH_ENTRY_KEYS, OBJECT_MESH_ENTRY
from .profiles import KEY_TYPES, MODIFIERS


def _overlap(item, event):
    return item.type == event.type and (item.any or all(
        getattr(item, mod) in (-1, int(getattr(event, mod))) for mod in (*MODIFIERS, 'hyper')))


def _free(configs, mode, event, command=MASK_TOGGLE):
    operator = command_operator(command, mode)
    original_clear = (command == 'selection.select_all' and event.type == 'A' and
                      event.ctrl and event.shift and not (event.alt or event.oskey or event.hyper))
    # Respect the merged keymap, including shortcuts added after the preset was built.
    for km in getattr(configs.addon, 'keymaps', ()):
        if mode in _map_modes(km) and any(k.active and _overlap(k, event) for k in km.keymap_items):
            return False
    owners = set()
    direct_edit = False
    for km in configs.user.keymaps:
        scopes = _map_modes(km)
        if not scopes:
            continue
        if km.name in {'Object Mode', 'Mesh'}:
            # A native edit or disable of either primary item must not leave a stale shortcut.
            for k in km.keymap_items:
                if (k.active and k.idname == 'wm.axismeld_command' and
                        getattr(k.properties, 'command', '') == command and _overlap(k, event)):
                    owners.add(km.name)
            continue
        if mode not in scopes:
            continue
        for k in km.keymap_items:
            if (original_clear and km.name == mode and k.idname == CONTROL_DESELECT.get(mode) and
                    getattr(k.properties, 'action', '') == 'DESELECT' and
                    k.type == 'A' and k.ctrl == 1 and k.shift == 1 and not (k.alt or k.oskey or k.hyper) and
                    k.value == 'PRESS' and k.key_modifier == 'NONE' and not k.any and not k.repeat):
                if not k.active or k.is_user_modified or k.is_user_defined or k.id <= 0:
                    return False
                original_clear = False
                continue
            if not k.active or not _overlap(k, event):
                continue
            if (km.name != mode or k.idname != operator or k.value != 'PRESS' or k.any or
                    k.key_modifier != 'NONE' or getattr(k.properties, 'command', '') != command or
                    mode in owners):
                return False
            owners.add(mode)
            direct_edit = k.is_user_modified or k.is_user_defined
    return mode in owners and (direct_edit or {'Object Mode', 'Mesh'} <= owners)


def _invert_bones(context):
    from .select_bones import POSE_OT_axismeld_select_visible_bones

    if not POSE_OT_axismeld_select_visible_bones.poll(context):
        return {'PASS_THROUGH'}
    if context.mode == 'POSE':
        owners = {obj for obj in context.objects_in_mode
                  if obj.type == 'ARMATURE' and not obj.hide_select and obj.display_type != 'BOUNDS'
                  and obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)}
        bones = [pb for pb in context.visible_pose_bones or ()
                 if pb.id_data in owners and not pb.hide and not pb.bone.hide_select]
        if bones:
            with context.temp_override(visible_pose_bones=bones):
                return bpy.ops.pose.select_all('EXEC_DEFAULT', True, action='INVERT')
    else:
        arm = context.edit_object.data
        bones = [bone for bone in context.visible_bones or ()
                 if bone.id_data == arm and not bone.hide and not bone.hide_select]
        scope = set(bones)
        # Native invert selects the parent tip when adding a connected child.
        if bones and not any(b.use_connect and b.parent and not b.select and b.parent not in scope
                             for b in bones):
            with context.temp_override(visible_bones=bones):
                return bpy.ops.armature.select_all('EXEC_DEFAULT', True, action='INVERT')
    return {'PASS_THROUGH'}



class _ConditionalKey:
    def invoke(self, context, event):
        from bl_ui.space_axismeld_layout import is_maya_panel

        try:
            invert_bones = self.command == 'selection.invert'
            mode = ('Pose' if invert_bones and context.mode == 'POSE' else MASK_MAPS.get(context.mode))
            configs = context.window_manager.keyconfigs
            obj = context.active_object
            if (not mode or self.command not in self.expected or not configs.user or
                    configs.active.name != PRESET_NAME or not is_maya_panel(context) or
                    context.area.type != 'VIEW_3D' or context.region.type != 'WINDOW' or
                    context.area.spaces.active != context.space_data or context.window.modal_operators or
                    event.value != 'PRESS' or event.is_repeat or event.hyper or
                    event.type not in KEY_TYPES or event.type.endswith('MOUSE') or
                    not obj or obj != context.view_layer.objects.active):
                return {'PASS_THROUGH'}
            if invert_bones:
                if (obj.type != 'ARMATURE' or
                        not ((mode == 'Pose' and obj.mode == 'POSE') or
                             (mode == 'Armature' and obj.mode == 'EDIT' and context.edit_object == obj))):
                    return {'PASS_THROUGH'}
            elif context.mode in CONTROL_MAPS:
                if self.command not in {MASK_TOGGLE, 'selection.clear', *CONTROL_SELECTION[mode]}:
                    return {'PASS_THROUGH'}
                if (obj.type != context.mode.removeprefix('EDIT_') or
                        obj.mode != 'EDIT' or context.edit_object != obj):
                    return {'PASS_THROUGH'}
            elif self.command != MASK_TOGGLE:
                return {'PASS_THROUGH'}
            elif mode == 'Armature':
                if obj.type != 'ARMATURE' or obj.mode != 'EDIT' or context.edit_object != obj:
                    return {'PASS_THROUGH'}
            elif obj.mode != 'PARTICLE_EDIT':
                return {'PASS_THROUGH'}
            if not _free(configs, mode, event, self.command):
                return {'PASS_THROUGH'}
            if invert_bones:
                return _invert_bones(context)
            if self.command == MASK_TOGGLE:
                if not bpy.ops.object.mode_set.poll():
                    return {'PASS_THROUGH'}
            else:
                from . import adapter
                if not adapter.available(context, self.command)[0]:
                    return {'PASS_THROUGH'}
        except (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError):
            return {'PASS_THROUGH'}
        if self.command == MASK_TOGGLE:
            return bpy.ops.object.mode_set('EXEC_DEFAULT', True, mode='OBJECT', toggle=False)
        return adapter.run(context, self.command, invoke=False)


class VIEW3D_OT_axismeld_mask_return(_ConditionalKey, bpy.types.Operator):
    bl_idname = MASK_RETURN
    bl_label = 'Object / Component'
    bl_options = {'INTERNAL'}
    expected = (MASK_TOGGLE,)
    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})


class VIEW3D_OT_axismeld_control_clear(_ConditionalKey, bpy.types.Operator):
    bl_idname = CONTROL_CLEAR
    bl_label = 'Clear Selection'
    bl_options = {'INTERNAL'}
    expected = ('selection.clear',)
    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})


class VIEW3D_OT_axismeld_control_select(_ConditionalKey, bpy.types.Operator):
    bl_idname = CONTROL_SELECT
    bl_label = 'Control Point Selection'
    bl_options = {'INTERNAL'}
    expected = CONTROL_SELECTION['Curve']
    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})


class POSE_OT_axismeld_bone_invert(_ConditionalKey, bpy.types.Operator):
    bl_idname = BONE_INVERT
    bl_label = 'Invert Selection'
    bl_options = {'INTERNAL'}
    expected = ('selection.invert',)
    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})


def _mesh_entry_free(configs, command, event):
    """A native edit or disable of the original must not leave a stale object shortcut."""
    owners = set()
    for km in getattr(configs.addon, 'keymaps', ()):
        if 'Object Mode' in _map_modes(km) and any(k.active and _overlap(k, event) for k in km.keymap_items):
            return False
    for km in configs.user.keymaps:
        scope = _map_modes(km)
        if 'Object Mode' not in scope and not (km.name == 'Mesh' and 'Mesh' in scope):
            continue
        for item in km.keymap_items:
            if not item.active or not _overlap(item, event):
                continue
            if (km.name not in {'Mesh', 'Object Mode'} or km.name in owners or
                    item.idname != command_operator(command, km.name) or
                    getattr(item.properties, 'command', '') != command or
                    item.value != 'PRESS' or item.any or item.key_modifier != 'NONE' or
                    any(getattr(item, mod) == -1 for mod in (*MODIFIERS, 'hyper'))):
                return False
            owners.add(km.name)
    return owners == {'Object Mode', 'Mesh'}


class OBJECT_OT_axismeld_object_mesh_entry(bpy.types.Operator):
    bl_idname = OBJECT_MESH_ENTRY
    bl_label = 'Start Mesh Tool from Object Mode'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        from bl_ui.space_axismeld_layout import is_maya_panel
        from . import adapter, modeling_tool_entries

        configs = context.window_manager.keyconfigs
        if (self.command not in MESH_ENTRY_KEYS or context.mode != 'OBJECT' or
                not context.area or context.area.type != 'VIEW_3D' or not context.region or
                context.region.type != 'WINDOW' or not context.region_data or
                context.area.spaces.active != context.space_data or not is_maya_panel(context) or
                not configs.user or configs.active.name != PRESET_NAME or context.window.modal_operators or
                event.value != 'PRESS' or event.is_repeat or event.hyper or
                event.type not in KEY_TYPES or event.type.endswith('MOUSE') or
                not _mesh_entry_free(configs, self.command, event)):
            return {'PASS_THROUGH'}
        command = modeling_tool_entries.ENTRIES[self.command].object_command
        if not context.selected_objects:
            if self.command != 'tool.mesh_poly_build':
                return {'PASS_THROUGH'}
            command = 'tool.empty_poly_build'
        try:
            return adapter.run(context, command)
        except ValueError:
            # The adapter refuses hidden selections, mixed types and unsafe empty creation.
            return {'PASS_THROUGH'}
        except RuntimeError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}


classes = (VIEW3D_OT_axismeld_mask_return, VIEW3D_OT_axismeld_control_clear, VIEW3D_OT_axismeld_control_select,
           POSE_OT_axismeld_bone_invert, OBJECT_OT_axismeld_object_mesh_entry)
