# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Show native settings for the combined 3D transform tool."""

import bpy

from . import property_navigation
from .translations import iface

_BODY = 'transform.universal_tool'
_TOOL = 'builtin.transform'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _current(context):
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    return tool.idname if tool else None


def _allowed(context):
    from . import adapter

    try:
        return (property_navigation.menu_panel(context, 'TOOL', hotbox=True)[0] and
                adapter.is_tool_target(context, _BODY, menu=True))
    except _ERRORS:
        return False


class TRANSFORM_OT_axismeld_universal_options(bpy.types.Operator):
    bl_idname = 'transform.axismeld_universal_options'
    bl_label = 'Universal Transform Tool Options'
    bl_description = 'Activate the combined transform tool and show its settings in the right sidebar'
    bl_options = {'INTERNAL'}

    def execute(self, context):
        from . import adapter

        if not _allowed(context):
            return {'CANCELLED'}
        previous = _current(context)
        if not previous:
            return {'CANCELLED'}
        try:
            if previous != _TOOL and 'FINISHED' not in adapter._set_tool(_TOOL):
                return {'CANCELLED'}
            if _current(context) != _TOOL:
                return {'CANCELLED'}
            shown, reason = property_navigation.menu_panel(context, 'TOOL', hotbox=True, show=True)
            if shown:
                return {'FINISHED'}
        except _ERRORS as exc:
            reason = str(exc)

        if previous != _TOOL and _current(context) == _TOOL:
            try:
                adapter._set_tool(previous)
            except _ERRORS as exc:
                self.report({'WARNING'}, str(exc))
        self.report({'WARNING'}, iface(reason or 'Tool settings are unavailable in this view'))
        return {'CANCELLED'}


COMMAND_POLLS = {'transform.universal_tool.options': _allowed}
classes = (TRANSFORM_OT_axismeld_universal_options,)
