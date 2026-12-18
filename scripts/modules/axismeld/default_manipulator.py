# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-object tool choices, kept outside object data and user preferences."""

import bpy
from bpy.props import EnumProperty
from bpy.types import Operator

from .modeling_common import MANIPULATOR_TOOLS

_choices = {}
_prune_at = 1024


def _ids(context):
    if context.mode != 'OBJECT' or getattr(context.space_data, 'type', '') != 'VIEW_3D':
        return ()
    objects = context.selected_objects
    if not objects or context.active_object not in objects:
        return ()
    for obj in objects:
        if (not obj.session_uid or not obj.is_editable or obj.library or obj.override_library or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            return ()
    return tuple(obj.session_uid for obj in objects)


def common_choice(context):
    ids = _ids(context)
    if not ids:
        return None
    choice = _choices.get(ids[0], 'NONE')
    return choice if all(_choices.get(uid, 'NONE') == choice for uid in ids) else None


def show_call(context, calls):
    name = MANIPULATOR_TOOLS.get(common_choice(context))
    if not name or not context.space_data.show_gizmo or not context.space_data.show_gizmo_tool:
        return None
    from bl_ui.space_toolsystem_common import item_from_id
    if item_from_id(context, 'VIEW_3D', name) is None:
        return None
    return next((call for call in calls if dict(call.kwargs)['name'] == name), None)


class AXISMELD_OT_m3_default_manipulator(Operator):
    bl_idname = 'axismeld.m3_default_manipulator'
    bl_label = 'Default Object Manipulator'
    bl_description = 'Set or clear the default tool for selected objects for this session only'
    bl_options = {'INTERNAL'}

    choice: EnumProperty(
        items=[(key, key.title(), '') for key in MANIPULATOR_TOOLS],
        options={'SKIP_SAVE'},
    )

    @classmethod
    def poll(cls, context):
        return bool(_ids(context))

    def execute(self, context):
        global _prune_at
        ids = _ids(context)
        if not ids or not self.properties.is_property_set('choice'):
            return {'CANCELLED'}
        if len(_choices) >= _prune_at:
            # No ID references or application handlers. Amortize cleanup across edits.
            live = {obj.session_uid for obj in bpy.data.objects}
            for uid in _choices.keys() - live:
                del _choices[uid]
            _prune_at = max(1024, len(_choices) * 2)
        for uid in ids:
            if self.choice == 'NONE':
                _choices.pop(uid, None)
            else:
                _choices[uid] = self.choice
        context.area.tag_redraw()
        return {'FINISHED'}
