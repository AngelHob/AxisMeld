# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Mask gestures enter one domain without converting the old component selection."""

import bpy
from bpy.props import EnumProperty

from .mask_menu import DOMAINS


def available(context):
    obj = getattr(context, 'active_object', None)
    if (context.mode not in {'OBJECT', 'EDIT_MESH'} or not obj or obj.type != 'MESH' or
            getattr(context.area, 'type', None) != 'VIEW_3D' or getattr(context.region, 'type', None) != 'WINDOW' or
            not obj.is_editable or not obj.data.is_editable or not obj.select_get(view_layer=context.view_layer) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return False, 'Select a visible, editable mesh first'
    if context.mode == 'OBJECT':
        if len(context.selected_objects) != 1 or not bpy.ops.object.mode_set.poll():
            return False, 'Select one editable mesh'
    elif (len(context.objects_in_mode) != 1 or context.edit_object != obj or
          not bpy.ops.mesh.select_mode.poll() or not bpy.ops.mesh.select_all.poll()):
        return False, 'Edit one mesh to change its picking mask'
    return True, 'Switch selection mode and clear selected components'


class AXISMELD_OT_select_mask(bpy.types.Operator):
    bl_idname = 'axismeld.select_mask'
    bl_label = 'Set Polygon Selection Mask'
    bl_options = {'INTERNAL', 'UNDO'}

    domain: EnumProperty(items=tuple((value, value.title(), '') for value in DOMAINS.values()),
                         options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def execute(self, context):
        if not self.properties.is_property_set('domain') or not available(context)[0]:
            return {'CANCELLED'}
        entered = context.mode == 'OBJECT'
        if entered and bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='EDIT') != {'FINISHED'}:
            return {'CANCELLED'}
        # Re-resolve after entering edit mode. Do not clear a multi-object session.
        if context.mode != 'EDIT_MESH' or not available(context)[0]:
            if entered and bpy.ops.object.mode_set.poll():
                bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT')
            return {'CANCELLED'}
        selected = tuple(self.domain == domain for domain in DOMAINS.values())
        if tuple(context.tool_settings.mesh_select_mode) != selected:
            if bpy.ops.mesh.select_mode('EXEC_DEFAULT', False, type=self.domain,
                                        use_extend=False, use_expand=False) != {'FINISHED'}:
                if entered:
                    bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='OBJECT')
                return {'CANCELLED'}
        # The native operator also clears active selection history and flushes BMesh flags.
        bpy.ops.mesh.select_all('EXEC_DEFAULT', False, action='DESELECT')
        return {'FINISHED'}


classes = (AXISMELD_OT_select_mask,)
