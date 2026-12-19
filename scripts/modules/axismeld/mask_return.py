# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Conditional Object / Component exit for particle and armature editing."""

import bpy
from bpy.props import StringProperty

from .commands import PRESET_NAME
from .keymap import MASK_MAPS, MASK_RETURN, MASK_TOGGLE, _map_modes
from .profiles import KEY_TYPES, MODIFIERS


def _overlap(item, event):
    return item.type == event.type and (item.any or all(
        getattr(item, mod) in (-1, int(getattr(event, mod))) for mod in (*MODIFIERS, 'hyper')))


def _free(configs, mode, event):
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
            # A native edit or disable of either primary item must not leave a stale F8.
            for k in km.keymap_items:
                if (k.active and k.idname == 'axismeld.command' and
                        getattr(k.properties, 'command', '') == MASK_TOGGLE and _overlap(k, event)):
                    owners.add(km.name)
            continue
        if mode not in scopes:
            continue
        for k in km.keymap_items:
            if not k.active or not _overlap(k, event):
                continue
            if (km.name != mode or k.idname != MASK_RETURN or k.value != 'PRESS' or k.any or
                    k.key_modifier != 'NONE' or getattr(k.properties, 'command', '') != MASK_TOGGLE or
                    mode in owners):
                return False
            owners.add(mode)
            direct_edit = k.is_user_modified or k.is_user_defined
    return mode in owners and (direct_edit or {'Object Mode', 'Mesh'} <= owners)


class AXISMELD_OT_mask_return(bpy.types.Operator):
    bl_idname = MASK_RETURN
    bl_label = 'Object / Component'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        from bl_ui.space_axismeld_layout import is_maya_panel

        try:
            mode = MASK_MAPS.get(context.mode)
            configs = context.window_manager.keyconfigs
            obj = context.active_object
            if (not mode or self.command != MASK_TOGGLE or not configs.user or
                    configs.active.name != PRESET_NAME or not is_maya_panel(context) or
                    context.area.type != 'VIEW_3D' or context.region.type != 'WINDOW' or
                    context.area.spaces.active != context.space_data or context.window.modal_operators or
                    event.value != 'PRESS' or event.is_repeat or event.hyper or
                    event.type not in KEY_TYPES or event.type.endswith('MOUSE') or
                    not obj or obj != context.view_layer.objects.active):
                return {'PASS_THROUGH'}
            if mode == 'Armature':
                if obj.type != 'ARMATURE' or obj.mode != 'EDIT' or context.edit_object != obj:
                    return {'PASS_THROUGH'}
            elif obj.mode != 'PARTICLE_EDIT':
                return {'PASS_THROUGH'}
            if not bpy.ops.object.mode_set.poll() or not _free(configs, mode, event):
                return {'PASS_THROUGH'}
        except (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError):
            return {'PASS_THROUGH'}
        return bpy.ops.object.mode_set('EXEC_DEFAULT', True, mode='OBJECT', toggle=False)


classes = (AXISMELD_OT_mask_return,)
