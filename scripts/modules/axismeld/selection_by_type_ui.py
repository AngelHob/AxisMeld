# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Select objects by native type or physics settings without evaluating simulations."""

import bpy
from bpy.props import EnumProperty

from .selection_by_type import TYPES
from .translations import iface


def _available(context):
    return (context.mode == 'OBJECT' and context.view_layer is not None and
            getattr(context.space_data, 'type', '') == 'VIEW_3D')


def _matches(obj, action):
    if action == 'ATTACHED_HAIR':
        if obj.type != 'CURVES' or not obj.data or obj.data.is_missing:
            return False
        surface = obj.data.surface
        return bool(surface and surface.type == 'MESH' and not surface.is_missing and
                    surface.data and not surface.data.is_missing)
    if action == 'STROKES':
        return obj.type == 'GREASEPENCIL'
    if action == 'RIGID_BODY':
        return obj.rigid_body is not None
    if action == 'RIGID_CONSTRAINT':
        return obj.rigid_body_constraint is not None
    if action == 'FLUID_DOMAIN':
        return any(mod.type == 'FLUID' and mod.fluid_type == 'DOMAIN' and mod.domain_settings is not None
                   for mod in obj.modifiers)
    if action == 'PARTICLE_EMITTER':
        return any(system.settings is not None and system.settings.type == 'EMITTER'
                   for system in obj.particle_systems)
    if action == 'CLOTH':
        return any(mod.type == 'CLOTH' for mod in obj.modifiers)
    if action == 'COLLISION':
        # Disabling deflection can leave the Collision modifier on the object.
        return (obj.type == 'MESH' and obj.collision is not None and obj.collision.use and
                any(mod.type == 'COLLISION' and mod.show_viewport for mod in obj.modifiers))
    return False


class OBJECT_OT_axismeld_select_by_type(bpy.types.Operator):
    bl_idname = 'object.axismeld_select_by_type'
    bl_label = 'Select Objects by Type'
    bl_options = {'REGISTER', 'UNDO'}

    action: EnumProperty(name='Type', items=[
        (action, label, hint) for action, (_command, label, _rtc, hint) in TYPES.items()
    ])

    @classmethod
    def poll(cls, context):
        return _available(context)

    def execute(self, context):
        layer = context.view_layer
        active = layer.objects.active
        # BASE_SELECTABLE respects both local view and the viewport's type picking mask.
        eligible = tuple(context.selectable_objects)
        matches = [obj for obj in eligible if _matches(obj, self.action)]
        if not matches:
            self.report({'INFO'}, iface('No matching selectable objects in this viewport'))
            return {'CANCELLED'}

        targets = set(matches)
        previous = set(context.selected_objects).intersection(eligible)
        next_active = active if active in targets else matches[0]
        if previous == targets and active == next_active:
            return {'CANCELLED'}
        changed = previous ^ targets
        try:
            for obj in changed:
                obj.select_set(obj in targets, view_layer=layer)
            if active != next_active:
                layer.objects.active = next_active
        except RuntimeError as error:
            for obj in changed:
                obj.select_set(obj in previous, view_layer=layer)
            layer.objects.active = active
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {row[0]: _available for row in TYPES.values()}
classes = (OBJECT_OT_axismeld_select_by_type,)
