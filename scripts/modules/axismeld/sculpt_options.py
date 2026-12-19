# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Show the current sculpt brush in the native Tool sidebar."""

import bpy
from bpy.props import StringProperty

from . import property_navigation, sculpt_brushes
from .translations import iface


def available(context, command, *, cache=None):
    from . import modeling_adapter
    body = sculpt_brushes.OPTIONS.get(command)
    if not body:
        return False, 'Unknown AxisMeld command'
    ok, reason = modeling_adapter.available(context, body, cache=cache)
    if not ok:
        return False, reason
    return property_navigation.menu_panel(context, 'TOOL', hotbox=True)


class AXISMELD_OT_sculpt_tool_settings(bpy.types.Operator):
    bl_idname = 'axismeld.sculpt_tool_settings'
    bl_label = 'Sculpt Brush Settings'
    bl_description = 'Activate the sculpt brush and show its settings in the right sidebar'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(context.mode == 'SCULPT' and context.area and context.area.type == 'VIEW_3D' and
                    context.region and context.region.type == 'WINDOW')

    def execute(self, context):
        from . import modeling_adapter
        ok, reason = available(context, self.command)
        if not ok:
            self.report({'WARNING'}, iface(reason))
            return {'CANCELLED'}
        body = sculpt_brushes.OPTIONS[self.command]
        if not sculpt_brushes.active(context, body):
            # The main command checks the full brush reference after activation.
            try:
                result = modeling_adapter.run(context, body, invoke=False)
            except (RuntimeError, ValueError) as exc:
                self.report({'WARNING'}, str(exc))
                return {'CANCELLED'}
            if 'FINISHED' not in result:
                return {'CANCELLED'}
        ok, _ = property_navigation.menu_panel(context, 'TOOL', hotbox=True, show=True)
        if not ok:
            self.report({'WARNING'}, iface('Tool active. Open Tool Settings in the sidebar.'))
        return {'FINISHED'}


classes = (AXISMELD_OT_sculpt_tool_settings,)
