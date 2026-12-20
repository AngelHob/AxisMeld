# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Live display sizing for the source Maya viewport, independent of armature data."""

import bpy

from .commands import PRESET_NAME
from .translations import iface


def available(context, prop='axismeld_joint_size'):
    from bl_ui.space_axismeld_layout import is_maya_panel

    view = context.space_data
    return bool(view and view.type == 'VIEW_3D' and
                getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME and
                is_maya_panel(context) and hasattr(view, prop) and not view.is_property_readonly(prop))


def chain_available(context):
    return context.mode in {'OBJECT', 'POSE'} and available(context, 'axismeld_ik_joint_size')


def handle_available(context):
    return context.mode in {'OBJECT', 'POSE'} and available(context, 'axismeld_ik_handle_size')


def _slider(layout, view, prop, label):
    row = layout.row(align=True)
    row.prop(view, prop, text=iface(label), slider=True, translate=False)
    reset = row.operator('wm.context_set_float', text='', icon='LOOP_BACK')
    reset.data_path, reset.value = 'space_data.' + prop, 1.0


class VIEW3D_PT_axismeld_joint_size(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Bone Endpoint Size'
    bl_ui_units_x = 21

    @classmethod
    def poll(cls, context):
        return available(context)

    def draw(self, context):
        view = context.space_data
        layout = self.layout
        _slider(layout, view, 'axismeld_joint_size', self.bl_label)
        layout.label(text=iface('Endpoint spheres in this viewport only.'), icon='BONE_DATA', translate=False)
        if not (view.show_object_viewport_armature and view.overlay.show_overlays and view.overlay.show_bones):
            layout.label(text=iface('Enable armatures and bone overlays to see the result.'), icon='INFO',
                         translate=False)
        else:
            layout.label(text=iface('Stick, Envelope and custom shapes stay unchanged.'), translate=False)


class VIEW3D_PT_axismeld_ik_joint_size(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'IK Chain Endpoint Size'
    bl_ui_units_x = 22

    @classmethod
    def poll(cls, context):
        return chain_available(context)

    def draw(self, context):
        view = context.space_data
        layout = self.layout
        _slider(layout, view, 'axismeld_ik_joint_size', self.bl_label)
        layout.label(text=iface('Multiplies the regular bone endpoint size.') +
                     f'  × {view.axismeld_joint_size:g}', icon='BONE_DATA', translate=False)
        if not (view.show_object_viewport_armature and view.overlay.show_overlays and view.overlay.show_bones):
            layout.label(text=iface('Enable armatures and bone overlays to see the result.'), icon='INFO',
                         translate=False)
        else:
            layout.label(text=iface('Only endpoint spheres in active IK chains.'), translate=False)


class VIEW3D_PT_axismeld_ik_handle_size(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'IK Target Empty Size'
    bl_ui_units_x = 22

    @classmethod
    def poll(cls, context):
        return handle_available(context)

    def draw(self, context):
        view = context.space_data
        layout = self.layout
        _slider(layout, view, 'axismeld_ik_handle_size', self.bl_label)
        layout.label(text=iface('Direct IK targets of the active armature only.'),
                     icon='CON_KINEMATIC', translate=False)
        if not context.object or context.object.type != 'ARMATURE':
            layout.label(text=iface('Make an armature active to see its targets.'), icon='INFO', translate=False)
        elif not (view.show_object_viewport_empty and view.overlay.show_overlays and view.overlay.show_extras):
            layout.label(text=iface('Enable empties and the Extras overlay.'), icon='INFO', translate=False)
        else:
            layout.label(text=iface('Pole targets and image empties stay unchanged.'), translate=False)


classes = (VIEW3D_PT_axismeld_joint_size, VIEW3D_PT_axismeld_ik_joint_size, VIEW3D_PT_axismeld_ik_handle_size)
