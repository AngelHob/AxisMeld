# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exit only an AxisMeld-owned paint session before selecting an Object tool."""

import bpy
from bpy.props import StringProperty

from .commands import PRESET_NAME
from .translations import iface

KEYS = {'select_box': 'tool.select', 'move': 'transform.move',
        'rotate': 'transform.rotate', 'scale': 'transform.scale'}
_MODES = {'SCULPT': 'SCULPT', 'PAINT_VERTEX': 'VERTEX_PAINT', 'PAINT_WEIGHT': 'WEIGHT_PAINT',
          'PAINT_GREASE_PENCIL': 'PAINT_GREASE_PENCIL'}
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def _maya(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    return (context.window and is_maya_panel(context) and
            context.window_manager.keyconfigs.active.name == PRESET_NAME and
            context.area and context.area.type == 'VIEW_3D' and
            context.area.spaces.active == context.space_data and context.region and
            context.region.type == 'WINDOW')


def remember(context):
    # Never make a successful native mode change depend on keyboard integration.
    try:
        if context.mode in _MODES and _maya(context):
            if not context.window.axismeld_paint_session(action='CHECK'):
                from . import surface_sculpt
                surface_sculpt.forget()
            return context.window.axismeld_paint_session(action='SET')
    except _ERRORS:
        pass
    return False


def active(context):
    if context.mode not in _MODES:
        return False
    try:
        obj = context.active_object
        pencil = context.mode == 'PAINT_GREASE_PENCIL'
        if (not _maya(context) or not obj or obj.type != ('GREASEPENCIL' if pencil else 'MESH') or
                obj.mode != _MODES[context.mode] or
                context.window.modal_operators or context.window_manager.is_interface_locked or
                context.screen.is_animation_playing or not context.scene.is_editable or
                not obj.is_editable or not obj.data.is_editable or not obj.select_get(view_layer=context.view_layer) or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                (context.mode == 'SCULPT' and obj.use_dynamic_topology_sculpting) or
                (context.mode == 'PAINT_WEIGHT' and context.pose_object)):
            return False
        if pencil and any(op.bl_idname.startswith(('GREASE_PENCIL_OT_', 'TRANSFORM_OT_'))
                          for window in context.window_manager.windows if window != context.window
                          for op in window.modal_operators):
            return False
        return context.window.axismeld_paint_session(action='CHECK') and bpy.ops.object.mode_set.poll()
    except _ERRORS:
        return False


def target(context, key):
    if key not in KEYS or not active(context):
        return None
    from bl_ui.space_toolsystem_common import ToolSelectPanelHelper
    cls = ToolSelectPanelHelper._tool_class_from_space_type('VIEW_3D')
    if cls:
        tools = cls.tools_from_context(context, mode='OBJECT')
        return next((item for item in cls._tools_flatten(tools)
                     if item is not None and item.idname == 'builtin.' + key), None)
    return None


def switch(context, command, operator, *, keyboard=False):
    from . import adapter
    key = next((key for key, value in KEYS.items() if value == command), None)
    item = target(context, key)
    if item is None or adapter.TOOLS.get(command) != item.idname:
        return {'PASS_THROUGH'} if keyboard else {'CANCELLED'}
    obj = context.active_object
    try:
        result = bpy.ops.object.mode_set('EXEC_DEFAULT', True, mode='OBJECT', toggle=False)
        if 'FINISHED' not in result or context.mode != 'OBJECT':
            operator.report({'WARNING'}, iface('Could not leave the current paint mode'))
            return {'CANCELLED'}
        if context.active_object == obj:
            if obj.type == 'MESH':
                from . import surface_sculpt
                surface_sculpt.restore(context, obj)
            adapter.run(context, command, keyboard_tool_session=keyboard)
            active_tool = context.workspace.tools.from_space_view3d_mode('OBJECT', create=False)
            if active_tool and active_tool.idname == item.idname:
                return {'FINISHED'}
    except _ERRORS:
        if context.mode != 'OBJECT':
            operator.report({'WARNING'}, iface('Could not leave the current paint mode'))
            return {'CANCELLED'}
    # Entering paint again can reinitialize sculpt data. Keep the completed
    # strokes and the actual Object mode instead of retrying a mode round trip.
    operator.report({'WARNING'}, iface('Back in Object Mode. Select the desired tool in the Toolbox.'))
    return {'FINISHED'}


class VIEW3D_OT_axismeld_return_tool(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_return_tool'
    bl_label = 'Finish Painting and Select Tool'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return active(context)

    def invoke(self, context, event):
        from . import paint_return_keys
        if not paint_return_keys.accepts(context, event, self.command):
            return {'PASS_THROUGH'}
        return switch(context, self.command, self, keyboard=True)


classes = (VIEW3D_OT_axismeld_return_tool,)
