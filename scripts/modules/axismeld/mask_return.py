# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Conditional mode exit and control-point selection in Maya viewports."""

import bpy
from bpy.props import StringProperty

from .commands import PRESET_NAME
from .keymap import (CONTROL_CLEAR, CONTROL_DESELECT, CONTROL_MAPS, CONTROL_SELECT, CONTROL_SELECTION,
                     MASK_MAPS, MASK_RETURN, MASK_TOGGLE, _map_modes, command_operator)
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
                if (k.active and k.idname == 'axismeld.command' and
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


class _ConditionalKey:
    def invoke(self, context, event):
        from bl_ui.space_axismeld_layout import is_maya_panel

        try:
            mode = MASK_MAPS.get(context.mode)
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
            if context.mode in CONTROL_MAPS:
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


class AXISMELD_OT_mask_return(_ConditionalKey, bpy.types.Operator):
    bl_idname = MASK_RETURN
    bl_label = 'Object / Component'
    bl_options = {'INTERNAL'}
    expected = (MASK_TOGGLE,)
    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})


class AXISMELD_OT_control_clear(_ConditionalKey, bpy.types.Operator):
    bl_idname = CONTROL_CLEAR
    bl_label = 'Clear Selection'
    bl_options = {'INTERNAL'}
    expected = ('selection.clear',)
    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})


class AXISMELD_OT_control_select(_ConditionalKey, bpy.types.Operator):
    bl_idname = CONTROL_SELECT
    bl_label = 'Control Point Selection'
    bl_options = {'INTERNAL'}
    expected = CONTROL_SELECTION['Curve']
    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})


classes = (AXISMELD_OT_mask_return, AXISMELD_OT_control_clear, AXISMELD_OT_control_select)
