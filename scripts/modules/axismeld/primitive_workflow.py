# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session choices for native Object Mode placement. No preference or scene writes."""
import bpy
from bpy.props import EnumProperty
from bpy.types import Operator

from .creation_hotbox import EXIT_AFTER, INTERACTIVE, PLACEMENT, PLANE


SETTINGS = {INTERACTIVE: False, EXIT_AFTER: True}
_tool_owner = None


def interactive(_context):
    return SETTINGS[INTERACTIVE]


def _plane_output():
    return 'MESH' if SETTINGS[EXIT_AFTER] else 'MESH_REPEAT'


def uses_placement(command, context=None, *, invoke=True):
    if not SETTINGS[INTERACTIVE] or command not in PLACEMENT:
        return False
    if command != PLANE:
        return True

    from bl_ui.space_axismeld_layout import is_maya
    from .commands import PRESET_NAME

    context = context if context is not None else bpy.context
    if (not invoke or context.mode != 'OBJECT' or not is_maya(context) or context.screen.show_fullscreen or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME):
        return False
    # Older builds must keep primitive_plane_add. CUBE alone would create the wrong mesh.
    prop = bpy.ops.view3d.interactive_add.get_rna_type().properties.get('axismeld_planar')
    return prop is not None and _plane_output() in prop.enum_items_static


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
    if (_view(context) and uses_placement(command, context) and
            all(op.bl_idname == 'VIEW3D_OT_axismeld_hotbox' for op in context.window.modal_operators)):
        if command == PLANE:
            from .set_management import writable
            view, col = context.space_data, context.collection
            if not (view.local_view is None and not view.use_local_collections and
                    view.show_object_viewport_mesh and view.show_object_select_mesh and
                    writable(context.scene) and col and writable(col) and
                    not col.hide_select and not col.hide_viewport and
                    (col == context.scene.collection or context.layer_collection.is_visible)):
                return False, 'Plane placement requires visible selectable meshes and an editable visible collection'
        if command == PLANE or SETTINGS[EXIT_AFTER]:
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
    if command == PLANE:
        return bpy.ops.view3d.interactive_add(
            'INVOKE_DEFAULT', True, primitive_type='CUBE', wait_for_input=True,
            axismeld_planar=_plane_output())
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
