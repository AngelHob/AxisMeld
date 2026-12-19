# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Set one group of existing gizmo switches in the originating viewport."""
import bpy
from bpy.props import BoolProperty, EnumProperty

from .gizmo_entries import MODES, SPECS
from .translations import iface


_PROPERTIES = {
    'LIGHT': ('show_gizmo_light_size', 'show_gizmo_light_look_at'),
    'CAMERA': ('show_gizmo_camera_lens', 'show_gizmo_camera_dof_distance'),
}


def _available(context):
    area = context.area
    view = context.space_data
    return bool(area and area.type == 'VIEW_3D' and view and area.spaces.active == view and
                context.mode in MODES and context.screen and context.screen.is_editable)


class AXISMELD_OT_display_gizmos(bpy.types.Operator):
    bl_idname = 'axismeld.display_gizmos'
    bl_label = 'Viewport Manipulators'
    bl_options = {'INTERNAL'}

    kind: EnumProperty(items=(('LIGHT', 'Light', ''), ('CAMERA', 'Camera', '')),
                       options={'SKIP_SAVE'})
    show: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _available(context)

    def execute(self, context):
        if not all(self.properties.is_property_set(key) for key in ('kind', 'show')):
            return {'CANCELLED'}
        view = context.space_data
        names = _PROPERTIES[self.kind]
        previous = tuple(getattr(view, name) for name in names)
        try:
            for name, value in zip(names, previous):
                if value != self.show:
                    setattr(view, name, self.show)
        except (AttributeError, RuntimeError, TypeError):
            for name, value in zip(names, previous):
                if getattr(view, name) != value:
                    setattr(view, name, value)
            self.report({'WARNING'}, iface('Could not change viewport manipulators'))
            return {'CANCELLED'}

        if self.show and not (view.show_gizmo and view.show_gizmo_context):
            self.report({'INFO'}, iface('Manipulator settings enabled. Turn on Gizmos and Context Gizmos '
                                        'in this viewport to see them.'))
        return {'FINISHED'}


COMMAND_POLLS = {spec.id: _available for spec in SPECS}
classes = (AXISMELD_OT_display_gizmos,)
