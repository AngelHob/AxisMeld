# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Session choices for native Object Mode placement. No preference or scene writes."""
import bpy
from bpy.props import EnumProperty
from bpy.types import Operator

from .creation_hotbox import EXIT_AFTER, INTERACTIVE, PLACEMENT, POLYGON_GESTURES, TORUS


SETTINGS = {INTERACTIVE: False, EXIT_AFTER: True}
_tool_owner = None


def interactive(_context):
    return SETTINGS[INTERACTIVE]


def placement_args(shape):
    """Return explicit RNA properties only if this host understands the complete gesture."""
    try:
        props = bpy.ops.view3d.interactive_add.get_rna_type().properties
    except (AttributeError, KeyError, RuntimeError):
        return None
    base = POLYGON_GESTURES.get(shape)
    mode = shape if base or shape in {'PLANE', 'CIRCLE', 'SQUARE', 'TORUS'} else 'STANDARD'
    prop = props.get('axismeld_shape')
    if prop is None or mode not in prop.enum_items_static or 'axismeld_repeat' not in props:
        return None
    if base:
        primitive = props.get('primitive_type')
        if primitive is None or base not in primitive.enum_items_static:
            return None
        if shape in {'SOCCER_BALL', 'PLATONIC', 'PIPE', 'HELIX'}:
            try:
                extra = bpy.ops.mesh.axismeld_m3_polygon_extra.get_rna_type().properties
            except (AttributeError, KeyError, RuntimeError):
                return None
            if not all(key in extra for key in ('use_placement', 'placement_location', 'placement_rotation')):
                return None
    else:
        base = 'CYLINDER' if mode == 'TORUS' else 'CUBE' if mode != 'STANDARD' else shape
    args = {'primitive_type': base, 'axismeld_shape': mode}
    if shape in POLYGON_GESTURES or shape in {'CYLINDER', 'CONE'}:
        args.update(plane_origin_base='CENTER', plane_aspect_base='FIXED')
    return args


def _maya(context):
    from bl_ui.space_axismeld_layout import is_maya
    from .commands import PRESET_NAME

    return bool(context.mode == 'OBJECT' and context.window and context.screen and
                is_maya(context) and not context.screen.show_fullscreen and
                getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME)


def uses_placement(command, context=None, *, invoke=True):
    if not SETTINGS[INTERACTIVE] or command not in PLACEMENT:
        return False
    if PLACEMENT[command][1] is not None:  # Four solids retain their legacy tool fallback.
        return True
    context = context if context is not None else bpy.context
    return bool(invoke and _maya(context) and placement_args(PLACEMENT[command][0]))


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


def modal_state(context):
    """The outgoing placement can offer a destination but cannot start it."""
    if not context.window:
        return 'BLOCKED'
    state = 'READY'
    for op in context.window.modal_operators:
        # WM clears the old operator before removing its handler on return to the event loop.
        if op is None or op.bl_idname == 'VIEW3D_OT_axismeld_hotbox':
            continue
        if state != 'READY' or op.bl_idname != 'VIEW3D_OT_interactive_add':
            return 'BLOCKED'
        props = op.properties
        shape = getattr(props, 'axismeld_shape', 'NONE')
        if shape == 'NONE' or not props.wait_for_input:
            return 'BLOCKED'
        # AddTorus uses object_data_add, which may enter Edit Mode on completion.
        if (shape == 'TORUS' and props.axismeld_nurbs == 'NONE' and
                context.preferences.edit.use_enter_edit_mode):
            return 'BLOCKED'
        state = 'REPLACE'
    return state


def handoff_target(context, command):
    """Only interactive shapes can replace an active AxisMeld placement."""
    if command in PLACEMENT:
        if not uses_placement(command, context):
            return False
        shape = PLACEMENT[command][0]
    elif command.startswith(('surface.create_', 'curve.create_nurbs_')):
        from . import nurbs_primitives
        shape = nurbs_primitives.placement(context, command)
    else:
        return False
    return bool(shape and _view(context) and _maya(context) and placement_args(shape) and
                modal_state(context) == 'REPLACE')


def available(context, command):
    if _view(context) and uses_placement(command, context):
        shape = PLACEMENT[command][0]
        gesture = _maya(context) and placement_args(shape)
        state = modal_state(context)
        if state == 'BLOCKED' or (state == 'REPLACE' and not gesture):
            return False, 'Native primitive creation is unavailable in this context'
        if gesture:
            from .set_management import writable
            view, col = context.space_data, context.collection
            if not (view.local_view is None and not view.use_local_collections and
                    view.show_object_viewport_mesh and view.show_object_select_mesh and
                    writable(context.scene) and col and writable(col) and
                    not col.hide_select and not col.hide_viewport and
                    (col == context.scene.collection or context.layer_collection.is_visible)):
                return False, 'Placement requires visible selectable meshes and an editable visible collection'
            if command == TORUS and not bpy.ops.mesh.primitive_torus_add.poll():
                return False, 'Native primitive creation is unavailable in this context'
        if gesture or SETTINGS[EXIT_AFTER]:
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
    if modal_state(context) != 'READY' or not available(context, command)[0]:
        return {'CANCELLED'}
    primitive, name = PLACEMENT[command]
    gesture = _maya(context) and placement_args(primitive)
    if gesture:
        return bpy.ops.view3d.interactive_add(
            'INVOKE_DEFAULT', True, wait_for_input=True, axismeld_repeat=not SETTINGS[EXIT_AFTER], **gesture)
    # Hosts predating the shape contract still provide the four native solid tools.
    if not name:
        return {'CANCELLED'}
    if SETTINGS[EXIT_AFTER]:
        return bpy.ops.view3d.interactive_add('INVOKE_DEFAULT', True, primitive_type=primitive,
                                               wait_for_input=True)
    from .adapter import _set_tool
    if 'FINISHED' not in _set_tool(name) or _current(context)[1] != name:
        return {'CANCELLED'}
    _tool_owner = _current(context)
    return {'FINISHED'}


class MESH_OT_axismeld_primitive_workflow(Operator):
    bl_idname = 'mesh.axismeld_primitive_workflow'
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


classes = (MESH_OT_axismeld_primitive_workflow,)
