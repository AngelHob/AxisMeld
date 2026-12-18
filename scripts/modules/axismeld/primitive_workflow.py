# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session choices for native Object Mode placement. No preference or scene writes."""
import bpy
from bpy.props import EnumProperty
from bpy.types import Operator

from .creation_hotbox import EXIT_AFTER, INTERACTIVE, PLACEMENT


SETTINGS = {INTERACTIVE: False, EXIT_AFTER: True}
_tool_owner = None


def interactive(_context):
    return SETTINGS[INTERACTIVE]


def uses_placement(command):
    return SETTINGS[INTERACTIVE] and command in PLACEMENT


def _view(context):
    return bool(context.mode == 'OBJECT' and context.window and context.workspace and
                context.area and context.area.type == 'VIEW_3D' and context.region and
                context.region.type == 'WINDOW' and context.region_data and
                context.scene and context.scene.is_editable)


def _current(context):
    tool = context.workspace.tools.from_space_view3d_mode('OBJECT', create=False)
    return context.workspace.session_uid, tool.idname if tool else None


def _leave_owned_tool(context):
    global _tool_owner
    if _tool_owner and _current(context) == _tool_owner:
        from .adapter import TOOLS, _set_tool
        if 'FINISHED' not in _set_tool(TOOLS['tool.select']):
            return False
    _tool_owner = None
    return True


def available(context, command):
    if (_view(context) and uses_placement(command) and
            all(op.bl_idname == 'VIEW3D_OT_axismeld_hotbox' for op in context.window.modal_operators)):
        if SETTINGS[EXIT_AFTER]:
            if bpy.ops.view3d.interactive_add.poll():
                return True, ''
        else:
            from bl_ui.space_toolsystem_common import item_from_id
            if (bpy.ops.wm.tool_set_by_id.poll() and
                    item_from_id(context, 'VIEW_3D', PLACEMENT[command][1]) is not None):
                return True, ''
    return False, 'Native primitive creation is unavailable in this context'


def start(context, command):
    global _tool_owner
    if not available(context, command)[0]:
        return {'CANCELLED'}
    primitive, name = PLACEMENT[command]
    if SETTINGS[EXIT_AFTER]:
        return bpy.ops.view3d.interactive_add('INVOKE_DEFAULT', True, primitive_type=primitive,
                                               wait_for_input=True)
    from .adapter import _set_tool
    if 'FINISHED' not in _set_tool(name) or _current(context)[1] != name:
        return {'CANCELLED'}
    _tool_owner = _current(context)
    return {'FINISHED'}


class AXISMELD_OT_primitive_workflow(Operator):
    bl_idname = 'axismeld.primitive_workflow'
    bl_label = 'Polygon Creation Workflow'
    bl_options = {'INTERNAL'}

    setting: EnumProperty(items=((INTERACTIVE, 'Interactive Creation', ''),
                                 (EXIT_AFTER, 'Exit On Completion', '')),
                          options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _view(context)

    def execute(self, context):
        if self.setting == EXIT_AFTER and not SETTINGS[INTERACTIVE]:
            return {'CANCELLED'}
        if SETTINGS[INTERACTIVE] and not SETTINGS[EXIT_AFTER] and not _leave_owned_tool(context):
            return {'CANCELLED'}
        SETTINGS[self.setting] = not SETTINGS[self.setting]
        for window in context.window_manager.windows:
            if not window.screen:
                continue
            for area in window.screen.areas:
                if area.type == 'VIEW_3D':
                    area.tag_redraw()
        return {'FINISHED'}


classes = (AXISMELD_OT_primitive_workflow,)
