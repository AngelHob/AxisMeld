# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Live display sizing for the source Maya viewport, independent of armature data."""

import bpy

from .commands import PRESET_NAME
from .translations import iface


def available(context):
    from bl_ui.space_axismeld_layout import is_maya_panel

    view = context.space_data
    return bool(view and view.type == 'VIEW_3D' and
                getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME and
                is_maya_panel(context) and hasattr(view, 'axismeld_joint_size') and
                not view.is_property_readonly('axismeld_joint_size'))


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
        row = layout.row(align=True)
        row.prop(view, 'axismeld_joint_size', text=iface('Bone Endpoint Size'), slider=True, translate=False)
        reset = row.operator('wm.context_set_float', text='', icon='LOOP_BACK')
        reset.data_path, reset.value = 'space_data.axismeld_joint_size', 1.0
        layout.label(text=iface('Endpoint spheres in this viewport only.'), icon='BONE_DATA', translate=False)
        if not (view.show_object_viewport_armature and view.overlay.show_overlays and view.overlay.show_bones):
            layout.label(text=iface('Enable armatures and bone overlays to see the result.'), icon='INFO',
                         translate=False)
        else:
            layout.label(text=iface('Stick, Envelope and custom shapes stay unchanged.'), translate=False)


classes = (VIEW3D_PT_axismeld_joint_size,)
