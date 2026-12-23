# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Blender operator adaptation; profile files cannot provide implementation code."""
import bpy

from .context_hotbox import COMPONENT_HOTBOX, COMPONENT_ROOT
from .context_conversion_hotbox import CONVERSION_HOTBOX, CONVERSION_ROOT
from .creation_hotbox import CREATE_HOTBOX, CREATE_OPERATORS, CREATE_ROOT
from . import interaction_keys, primitive_workflow, soft_selection, surface_axis
from .context_modeling_hotbox import MODEL_HOTBOX, modeling_root
from .object_modeling_hotbox import (EDGE_DISPLAY, OBJECT_ROOT, OBJECT_TOOLS, OBJECT_ACTION_COMMANDS,
                                     OBJECT_SURFACE_ACTIONS, snapshot_targets, object_modeling_targets, projection_targets)
from .commands import COMMANDS, MENU_SET_COMMANDS, PANEL_DISPLAY_COMMANDS, PRESET_NAME
from . import control_hotbox, mask_menu
from .tool_hotbox import (TOOL_ROOTS, ORIENTATIONS, AXIS_ORIENTATIONS, SELECTION_TOOLS, CURRENT_TOOL_HOTBOX,
                          TOOL_SETTINGS, TOOL_SETTINGS_ITEMS, TRANSFORM_OPTIONS, DIRECT_TOOL_MENUS, current_tool_root)
from .history_hotbox import HISTORY_ROOT, HISTORY_TRIGGER
from . import modeling_adapter
from . import viewport_actions, viewport_hud
from .modeling_registry import SPECS as MODELING_SPECS

TOOLS = {'tool.select': 'builtin.select_box', 'transform.move': 'builtin.move',
         'transform.rotate': 'builtin.rotate', 'transform.scale': 'builtin.scale', **SELECTION_TOOLS}
COMPONENTS = {'selection.vertex_mode': 'VERT', 'selection.edge_mode': 'EDGE',
              'selection.face_mode': 'FACE'}
MODE_COMMANDS = {'selection.toggle_component', 'mode.object', COMPONENT_HOTBOX, *COMPONENTS}
SELECTION_ACTIONS = {'selection.select_all', 'selection.clear', 'selection.grow', 'selection.shrink'}
VIEW_OPS = {'view.focus_selected': ('view_selected', {'use_all_regions': False}),
            'view.frame_all': ('view_all', {'center': False}),
            'view.orbit': ('rotate', {}), 'view.pan': ('move', {}),
            'view.dolly': ('zoom', {'use_axismeld_dolly': True})}
VIEW_ACTIONS = {TOOL_SETTINGS: 'TOOL_SETTINGS',
                'view.toggle_quad': 'TOGGLE_QUAD', 'view.perspective': 'PERSPECTIVE',
                'view.side': 'SIDE', 'view.front': 'FRONT', 'view.top': 'TOP',
                'view.left': 'LEFT', 'view.back': 'BACK', 'view.bottom': 'BOTTOM'}
FILE_SELECTORS = {'file.open': 'open_mainfile', 'file.save_as': 'save_as_mainfile'}


def modeling_context(context):
    return bool(context.area and context.area.type == 'VIEW_3D' and
                context.region and context.region.type == 'WINDOW' and
                context.mode in {'OBJECT', 'EDIT_MESH'})


def bone_tool_context(context):
    return bool(context.mode in {'EDIT_ARMATURE', 'POSE'} and
                context.area and context.area.type == 'VIEW_3D' and
                context.region and context.region.type == 'WINDOW' and
                getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME)


CONTROL_MODES = {'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_LATTICE'}


def _control_tool_command(context, command):
    if (context.mode not in CONTROL_MODES or not modeling_adapter.menu_context(context) or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME):
        return False
    from bl_ui.space_axismeld_layout import is_maya_panel
    if not is_maya_panel(context):
        return False
    if command in {'selection.grow', 'selection.shrink'}:
        return context.mode in {'EDIT_CURVE', 'EDIT_SURFACE'}
    if command in TOOLS or command in {TOOL_SETTINGS, CURRENT_TOOL_HOTBOX,
                                       'selection.select_all', 'selection.clear'}:
        return True
    return bool(command in ORIENTATIONS and command not in AXIS_ORIENTATIONS and
                context.scene and context.scene.is_editable and not context.scene.override_library)


def _selection_operation(context, command):
    if command in {'selection.select_all', 'selection.clear'} and context.mode in CONTROL_MODES:
        operation = bpy.ops.lattice.select_all if context.mode == 'EDIT_LATTICE' else bpy.ops.curve.select_all
        return operation, {'action': 'DESELECT' if command == 'selection.clear' else 'SELECT'}
    if command in {'selection.select_all', 'selection.clear'} and context.mode in {'EDIT_ARMATURE', 'POSE'}:
        operation = bpy.ops.armature.select_all if context.mode == 'EDIT_ARMATURE' else bpy.ops.pose.select_all
        return operation, {'action': 'DESELECT' if command == 'selection.clear' else 'SELECT'}
    if command in {'selection.select_all', 'selection.clear'}:
        operation = bpy.ops.mesh.select_all if context.mode == 'EDIT_MESH' else bpy.ops.object.select_all
        return operation, {'action': 'DESELECT' if command == 'selection.clear' else 'SELECT'}
    if context.mode in {'EDIT_CURVE', 'EDIT_SURFACE'} and command in {'selection.grow', 'selection.shrink'}:
        return (bpy.ops.curve.select_more if command == 'selection.grow' else bpy.ops.curve.select_less), {}
    if context.mode == 'EDIT_MESH' and command in {'selection.grow', 'selection.shrink'}:
        operation = bpy.ops.mesh.select_more if command == 'selection.grow' else bpy.ops.mesh.select_less
        return operation, {'use_face_step': True}
    return None


def misc_pick_enabled(view):
    return view.show_object_select_armature and view.axismeld_pick_image_empties


def _misc_available(context):
    ok, reason = available(context, mask_menu.IMAGES)
    if not ok:
        return False, reason
    view = context.space_data
    if not (view.show_object_viewport_armature and view.overlay.show_overlays and view.overlay.show_bones):
        return False, 'Enable Armatures in Object Types and Bones in Overlays first'
    if (context.window_manager.is_interface_locked or
            view.is_property_readonly('show_object_select_armature') or
            view.is_property_readonly('axismeld_pick_image_empties')):
        return False, 'Armature and image empty picking must both be editable in this viewport'
    # Re-enabling must not depend on being able to pick an excluded object first.
    if misc_pick_enabled(view):
        obj = context.active_object
        if (not obj or not (obj.type == 'ARMATURE' or
                            (obj.type == 'EMPTY' and obj.empty_display_type == 'IMAGE')) or
                not obj.visible_get(view_layer=context.view_layer, viewport=view)):
            return False, 'Activate a visible armature or image empty to disable both picking filters'
    return True, ''


def _toggle_misc_pick(context):
    view = context.space_data
    old = view.show_object_select_armature, view.axismeld_pick_image_empties
    enabled = not all(old)
    try:
        if old[0] != enabled:
            view.show_object_select_armature = enabled
        if old[1] != enabled:
            view.axismeld_pick_image_empties = enabled
        if (view.show_object_select_armature, view.axismeld_pick_image_empties) != (enabled, enabled):
            raise RuntimeError
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        if view.show_object_select_armature != old[0]:
            view.show_object_select_armature = old[0]
        if view.axismeld_pick_image_empties != old[1]:
            view.axismeld_pick_image_empties = old[1]
        return {'CANCELLED'}
    context.area.tag_redraw()
    return {'FINISHED'}


def available(context, command, *, source_id=None, cache=None, invoke=True):
    if command == mask_menu.TRIM:
        from . import trim_domain
        return trim_domain.available(context)
    if command == mask_menu.MISC:
        return _misc_available(context)
    if command in mask_menu.PICK_FIELDS:
        field = mask_menu.PICK_FIELDS[command][0]
        if context.mode != 'OBJECT' or not modeling_context(context) or not hasattr(context.space_data, field):
            return False, 'Requires a 3D View in Object Mode'
        from bl_ui.space_axismeld_layout import is_maya_panel
        if (not is_maya_panel(context) or
                getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME):
            return False, 'Requires the Maya workspace and keymap'
        if command == mask_menu.HANDLES:
            if not context.space_data.axismeld_show_selection_handles:
                return False, 'Enable Selection Handles in Show > Viewport first'
            return True, ''
        if not (context.space_data.show_object_viewport_empty and context.space_data.show_object_select_empty):
            return False, 'Enable visibility and picking for Empties in Object Types first'
        if command == mask_menu.IMAGES and not getattr(context.space_data, 'axismeld_show_image_empties', True):
            return False, 'Enable Image Empties in Show > Viewport first'
        return True, ''
    if command in mask_menu.PIVOT_TARGETS:
        from . import mask_pivot
        return mask_pivot.available(context, mask_menu.PIVOT_TARGETS[command])
    if command == mask_menu.CAGE:
        from . import cage_points
        return cage_points.available(context)
    if command == mask_menu.PARTICLES:
        from . import particle_mask
        return particle_mask.available(context)
    if command in {mask_menu.JOINTS, mask_menu.AXES}:
        from . import joint_mask
        return joint_mask.available(context, command == mask_menu.AXES)
    if command == mask_menu.PARAMETERS:
        from . import parameter_pick
        if parameter_pick.all_mode(context):
            return True, ''
        return False, 'Enable overlays and select or edit one static open NURBS curve or surface'
    if command == mask_menu.LINES:
        from . import mask_select
        return mask_select.lines_available(context)
    if command == mask_menu.LATTICE:
        from . import mask_select
        return mask_select.lattice_available(context)
    if command == mask_menu.POINTS:
        from . import mask_select
        return mask_select.points_available(context)
    if command in mask_menu.DOMAINS:
        from . import mask_select
        return modeling_adapter._cached(cache, ('mask_select',), lambda: mask_select.available(context))
    if command in mask_menu.TOOLS:
        if command == mask_menu.COMPONENT and context.mode in {'EDIT_CURVE', 'EDIT_SURFACE'}:
            return available(context, 'tool.select')
        if not modeling_context(context):
            return False, 'Requires a 3D View window in Object or mesh Edit Mode'
        return available(context, 'tool.select')
    if command in TRANSFORM_OPTIONS:
        from . import property_navigation
        if not is_tool_target(context, TRANSFORM_OPTIONS[command][0], menu=True):
            return False, 'Native operation is unavailable'
        return property_navigation.menu_panel(context, 'TOOL', hotbox=True)
    if command == 'view.material_preview':
        if (not modeling_adapter.menu_context(context) or context.space_data.type != 'VIEW_3D'
                or context.engine not in {'BLENDER_EEVEE', 'CYCLES'}):
            return False, 'Material Preview requires an Eevee or Cycles 3D viewport'
        view = context.space_data
        if context.mode == 'EDIT_MESH' and view.local_view is not None and view.axismeld_isolate_counts():
            return False, 'Leave face isolation before entering Material Preview'
        return True, ''
    if command in interaction_keys.ROUTED:
        return interaction_keys.available(context, command)
    if command in viewport_hud.COMMANDS:
        return viewport_hud.available(context, command)
    if command in viewport_actions.COMMANDS:
        return viewport_actions.available(context, command)
    if (command not in COMMANDS or command in MENU_SET_COMMANDS or command in PANEL_DISPLAY_COMMANDS or
            command == 'view.swap_attribute_channel'):
        return False, 'Unknown AxisMeld command'
    if command == soft_selection.TOGGLE:
        return soft_selection.available(context, command)
    if command in MODELING_SPECS:
        return modeling_adapter.available(context, command, invoke=invoke)
    if command == 'hotbox.open':
        return (True, '') if (modeling_adapter.menu_context(context) and
                             bpy.ops.view3d.axismeld_hotbox.poll()) else (
            False, 'Requires a supported modeling 3D View window')
    control = control_hotbox.mode_target(context, command)
    if control:
        return control_hotbox.mode_available(context, control)
    bone_command = (command in TOOLS or command in ORIENTATIONS or
                    command in {'selection.select_all', 'selection.clear', TOOL_SETTINGS})
    if (not modeling_context(context) and not (bone_command and bone_tool_context(context))
            and not _control_tool_command(context, command)):
        return False, 'Requires a 3D View window in Object or mesh Edit Mode'
    if command in AXIS_ORIENTATIONS:
        scene = getattr(context, 'scene', None)
        if (context.mode not in {'OBJECT', 'EDIT_MESH'} or not getattr(scene, 'is_editable', False)
                or scene.library or scene.override_library):
            return False, 'Use Object or Mesh Edit Mode in a local editable scene'
        obj = getattr(context, 'active_object', None)
        if (not obj or not obj.select_get(view_layer=context.view_layer) or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            return False, 'Select a visible active object'
        if obj.parent and obj.parent_type != 'OBJECT':
            return False, 'Requires ordinary object parenting or no parent'
        # Native Gimbal silently falls back to Parent for quaternion rotations.
        if (AXIS_ORIENTATIONS[command][1] == 'GIMBAL' and
                obj.rotation_mode not in {'XYZ', 'XZY', 'YXZ', 'YZX', 'ZXY', 'ZYX'}):
            return False, 'Requires an active object with Euler rotation'
        return True, ''
    if command == 'file.import_svg':
        from . import svg_creation
        return svg_creation.available(context)
    if command in FILE_SELECTORS:
        operation = getattr(bpy.ops.wm, FILE_SELECTORS[command])
        return (True, '') if operation.poll() else (False, 'Native file selector is unavailable')
    if command == CONVERSION_HOTBOX:
        obj = context.active_object
        if not (obj and obj.type == 'MESH' and obj.select_get() and obj.is_editable and
                obj.data.is_editable and obj.visible_get(view_layer=context.view_layer)):
            return False, 'Select a visible, editable mesh first'
    if command == CURRENT_TOOL_HOTBOX and not current_tool_root(context):
        return False, 'The active tool has no supported context menu'
    if command == TOOL_SETTINGS:
        active = current_tool_root(context)
        if source_id is not None:
            if source_id not in TOOL_SETTINGS_ITEMS:
                return False, 'Unknown AxisMeld command'
            required, reason = TOOL_SETTINGS_ITEMS[source_id]
            if active != required:
                return False, reason
        elif not any(active == root for root, _ in TOOL_SETTINGS_ITEMS.values()):
            return False, 'Activate Move, Rotate or Scale first'
        # Only the three validated options rows can request explicit window navigation.
        # Direct commands still cannot toggle an empty local page.
        if (getattr(context.area, 'axismeld_tool_settings_detached', False) and
                not getattr(context.area, 'axismeld_outliner_tool', False)):
            if source_id is None:
                return False, 'This page is already in a separate dock or window'
            from . import property_navigation
            return property_navigation.menu_panel(context, 'TOOL', windows=True, hotbox=True)
    if command in OBJECT_TOOLS:
        from .object_modeling_hotbox import tool_available
        return tool_available(command, snapshot_targets(context, cache), context=context)
    if command in OBJECT_ACTION_COMMANDS:
        targets = snapshot_targets(context, cache)
        if command in OBJECT_SURFACE_ACTIONS:
            from .object_modeling_ops import surface_available
            return surface_available(context, command, targets)
        return (True, '') if targets and context.active_object.data.polygons else (
            False, 'Requires an active selected editable Mesh with faces')
    if command == MODEL_HOTBOX:
        if not ((object_modeling_targets(context) or projection_targets(context)) if context.mode == 'OBJECT' else modeling_root(context)):
            return False, 'Requires a single Edit Mesh domain with visible editable component selection'
        if not bpy.ops.view3d.axismeld_hotbox.poll():
            return False, 'Component modeling hotbox is unavailable in this context'
    if command in {'tool.empty_poly_build', 'tool.empty_poly_build.options'}:
        from . import empty_poly_build
        from .modeling_tool_entries import LAYOUT_HINT, maya_tools_visible
        if not maya_tools_visible(context):
            return False, LAYOUT_HINT
        if empty_poly_build.allowed(context, show_options=command.endswith('.options')):
            return True, ''
        return False, 'Deselect all objects in an editable 3D viewport'
    if command == CREATE_HOTBOX or command in CREATE_OPERATORS:
        # AddTorus has no native poll; enforce the scene check used by C++ primitives.
        if not context.scene or not context.scene.is_editable:
            return False, 'Primitive creation requires an editable scene'
    if command == CREATE_HOTBOX:
        if context.mode != 'OBJECT' or context.selected_objects:
            return False, 'Creation hotbox requires Object Mode with no selected objects'
        if not bpy.ops.view3d.axismeld_hotbox.poll():
            return False, 'Creation hotbox is unavailable in this context'
    if command in CREATE_OPERATORS:
        if context.mode != 'OBJECT':
            return False, 'Primitive creation requires Object Mode'
        if primitive_workflow.uses_placement(command, context, invoke=invoke):
            return primitive_workflow.available(context, command)
        operator_name, _properties = CREATE_OPERATORS[command]
        operation = getattr(bpy.ops.mesh, operator_name, None)
        if operation is None or not operation.poll():
            return False, 'Native primitive creation is unavailable in this context'
    if command in MODE_COMMANDS:
        obj = context.active_object
        if not (obj and obj.type == 'MESH' and obj.is_editable and obj.data.is_editable and
                obj.select_get() and obj.visible_get(view_layer=context.view_layer)):
            return False, 'Select a visible, editable mesh first'
    if command in SELECTION_ACTIONS:
        resolved = _selection_operation(context, command)
        if resolved is None:
            return False, 'Requires mesh Edit Mode'
        operation, _properties = resolved
        if not operation.poll():
            return False, 'Blender selection operator is unavailable in this context'
    if command in VIEW_OPS:
        operation = getattr(bpy.ops.view3d, VIEW_OPS[command][0], None)
        if operation is None or not operation.poll():
            return False, 'Blender view operator is unavailable in this context'
    if command in VIEW_ACTIONS and not bpy.ops.view3d.axismeld_view.poll():
        return False, 'AxisMeld view operator is unavailable in this context'
    if command == 'hotbox.open' and not bpy.ops.view3d.axismeld_hotbox.poll():
        return False, 'AxisMeld hotbox is unavailable in this context'
    return True, ''


def is_tool_target(context, command, *, menu=False):
    """Preflight the same mode-specific destinations used by run(), without activating them."""
    if menu and command.startswith('mode_tools.'):
        from .toolbox_tools import resolve_mode_tool
        target = resolve_mode_tool(context, command)
        return bool(target and target[1])
    if primitive_workflow.handoff_target(context, command):
        return available(context, command)[0]
    if command == interaction_keys.RECENT_TOOL:
        return available(context, command)[0]
    if command in TRANSFORM_OPTIONS or command == 'transform.universal_tool.options':
        return menu and available(context, command)[0]
    from bl_ui.space_toolsystem_common import item_from_id
    if command in OBJECT_TOOLS:
        # This adapter enters Edit Mode before setting its tool.
        return available(context, command)[0]
    if command in MODELING_SPECS:
        call = modeling_adapter.resolve(context, command)
        if not call:
            return False
        if call.operator in {'object.axismeld_object_modeling_tool', 'mesh.axismeld_edit_target_weld', 'curve.axismeld_surface_handles'}:
            # The tool is registered in the destination domain, not necessarily the current one.
            return available(context, command)[0]
        if call.finish_edit:
            # The WM commits the old modal edit first, then dispatches the original input.
            # Poll here too: an unavailable next action must not commit pending edits.
            return available(context, command)[0]
        if call.operator != 'wm.tool_set_by_id':
            # Explicit menu choices can start interactive edits (including native macros).
            # Other immediate operations, dialogs and view commands are not tool choices.
            return bool(menu and call.invoke and call.undo and
                        (call.operator.startswith(('mesh.', 'curve.', 'transform.')) or
                         call.operator == 'object.duplicate_move') and available(context, command)[0])
        args = dict(call.kwargs)
        if args.get('as_fallback') or args.get('space_type', 'VIEW_3D') != 'VIEW_3D':
            return False
        name = args.get('name')
    else:
        name = TOOLS.get('tool.select' if command in mask_menu.TOOLS else command)
    return bool(name and available(context, command)[0] and
                item_from_id(context, 'VIEW_3D', name) is not None)


def _set_tool(name):
    return bpy.ops.wm.tool_set_by_id('EXEC_DEFAULT', name=name, cycle=False)


def _activate_with_settings(context, body):
    from . import property_navigation

    def current():
        tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
        return tool.idname if tool else None

    previous, target = current(), TOOLS[body]
    if previous != target and 'FINISHED' not in _set_tool(target):
        return {'CANCELLED'}
    if current() != target:
        return {'CANCELLED'}
    shown, _ = property_navigation.menu_panel(context, 'TOOL', hotbox=True, show=True)
    if shown:
        return {'FINISHED'}
    if previous and previous != target and current() == target:
        _set_tool(previous)
    return {'CANCELLED'}


def run(context, command, *, invoke=True, keyboard_tool_session=False, file_release_token=0, select_event=None):
    if command == 'file.import_svg':
        from . import svg_creation
        return svg_creation.run(context) if invoke else {'CANCELLED'}
    valid, reason = available(context, command, invoke=invoke)
    if not valid:
        raise ValueError(reason)
    if command == soft_selection.TOGGLE:
        return soft_selection.run(context, command)
    if command in TRANSFORM_OPTIONS:
        return _activate_with_settings(context, TRANSFORM_OPTIONS[command][0])
    if command in interaction_keys.ARRANGEMENTS:
        # Never route a generic execute or a pending hotbox release into an area join.
        if not invoke or not keyboard_tool_session or context.window.modal_operators:
            return {'CANCELLED'}
        op = getattr(bpy.ops.view3d, viewport_actions.PANE_ACTIONS[command][0])
        return op('EXEC_DEFAULT', False) if op.poll() else {'CANCELLED'}
    if command in interaction_keys.ROUTED:
        return interaction_keys.run(context, command) if invoke else {'CANCELLED'}
    if command in viewport_hud.COMMANDS:
        return viewport_hud.run(context, command)
    if command in viewport_actions.COMMANDS:
        return viewport_actions.run(context, command)
    if command == 'view.material_preview':
        # ED_view3d_engine_type routes MATERIAL to Eevee for both supported engines.
        shading = context.space_data.shading
        if shading.type != 'MATERIAL':
            shading.type = 'MATERIAL'
        if shading.use_scene_lights:
            shading.use_scene_lights = False
        if shading.type != 'MATERIAL' or shading.use_scene_lights:
            return {'CANCELLED'}
        from . import flat_viewport
        flat_viewport.exit_bounds(context.space_data)
        return {'FINISHED'}
    if command in FILE_SELECTORS:
        if not invoke:
            raise ValueError('File selectors require explicit invoke and user confirmation')
        properties = {'display_file_selector': True} if command == 'file.open' else {
            'show_save_modified_images_dialog': True}
        if file_release_token:
            properties['axismeld_release_token'] = file_release_token
        return getattr(bpy.ops.wm, FILE_SELECTORS[command])('INVOKE_DEFAULT', **properties)
    if command in MODELING_SPECS:
        return modeling_adapter.run(context, command, invoke=invoke)
    if command == HISTORY_TRIGGER and invoke and keyboard_tool_session:
        from . import hotbox_runtime
        return bpy.ops.view3d.axismeld_hotbox(
            'INVOKE_DEFAULT', menu_json=hotbox_runtime.snapshot(
                context, include_workflows=False, direct_root=HISTORY_ROOT), tool_menu=HISTORY_ROOT,
            use_trigger_event=True)
    if command in {CONVERSION_HOTBOX, CURRENT_TOOL_HOTBOX}:
        if not invoke:
            raise ValueError('Context hotbox requires an invoke event')
        root = CONVERSION_ROOT if command == CONVERSION_HOTBOX else current_tool_root(context)
        if not root:
            return {'CANCELLED'}
        if root in DIRECT_TOOL_MENUS.values():
            return bpy.ops.view3d.axismeld_hotbox(
                'INVOKE_DEFAULT', tool_menu=root, direct_context=True)
        from . import hotbox_runtime
        return bpy.ops.view3d.axismeld_hotbox(
            'INVOKE_DEFAULT', menu_json=hotbox_runtime.snapshot(context, include_workflows=False, direct_root=root),
            tool_menu=root, direct_context=True)
    if command in OBJECT_TOOLS:
        # Explicit outer undo: bpy calls otherwise suppress this transaction's undo push.
        return bpy.ops.object.axismeld_object_modeling_tool('EXEC_DEFAULT', True, command=command)
    if command == EDGE_DISPLAY:
        return bpy.ops.view3d.axismeld_object_edge_display('EXEC_DEFAULT', False, command=command)
    if command in OBJECT_ACTION_COMMANDS:
        return bpy.ops.object.axismeld_object_modeling_action(
            'INVOKE_DEFAULT' if command.endswith('_options') or command == 'object.modeling_extrude' else
            'EXEC_DEFAULT', True, command=command)
    if command in {'tool.empty_poly_build', 'tool.empty_poly_build.options'}:
        return bpy.ops.mesh.axismeld_empty_poly_build('EXEC_DEFAULT', True, show_options=command.endswith('.options'))
    if command in CREATE_OPERATORS:
        if primitive_workflow.uses_placement(command, context, invoke=invoke):
            if not invoke:
                return {'CANCELLED'}
            return primitive_workflow.start(context, command)
        operator_name, properties = CREATE_OPERATORS[command]
        # The native child owns its geometry and single undo entry; wrappers remain non-undoable.
        return getattr(bpy.ops.mesh, operator_name)(
            'EXEC_DEFAULT', True, align='WORLD', location=tuple(context.scene.cursor.location),
            rotation=(0.0, 0.0, 0.0), **properties)
    if command == MODEL_HOTBOX:
        if not invoke:
            raise ValueError('Component modeling hotbox requires an invoke event')
        from . import hotbox_runtime
        root = OBJECT_ROOT if context.mode == 'OBJECT' else modeling_root(context)
        return bpy.ops.view3d.axismeld_hotbox(
            'INVOKE_DEFAULT', menu_json=hotbox_runtime.snapshot(context, include_workflows=False, direct_root=root),
            tool_menu=root)
    if command == CREATE_HOTBOX:
        if not invoke:
            raise ValueError('Creation hotbox requires an invoke event')
        from . import hotbox_runtime
        return bpy.ops.view3d.axismeld_hotbox(
            'INVOKE_DEFAULT', menu_json=hotbox_runtime.snapshot(
                context, include_workflows=False, direct_root=CREATE_ROOT), tool_menu=CREATE_ROOT)
    if command == mask_menu.TRIM:
        from . import trim_domain
        return trim_domain.run(context) if invoke else {'CANCELLED'}
    if command == mask_menu.MISC:
        return _toggle_misc_pick(context) if invoke else {'CANCELLED'}
    if command in mask_menu.PICK_FIELDS:
        if not invoke or not available(context, command)[0]:
            return {'CANCELLED'}
        view = context.space_data
        field = mask_menu.PICK_FIELDS[command][0]
        setattr(view, field, not getattr(view, field))
        context.area.tag_redraw()
        return {'FINISHED'}
    if command in mask_menu.PIVOT_TARGETS:
        from . import mask_pivot
        return mask_pivot.run(context, mask_menu.PIVOT_TARGETS[command]) if invoke else {'CANCELLED'}
    if command == mask_menu.PARTICLES:
        from . import particle_mask
        return particle_mask.run(context) if invoke else {'CANCELLED'}
    if command in {mask_menu.JOINTS, mask_menu.AXES}:
        from . import joint_mask
        return joint_mask.run(context, command == mask_menu.AXES) if invoke else {'CANCELLED'}
    if command == mask_menu.PARAMETERS:
        from . import parameter_pick
        mode = parameter_pick.all_mode(context) if invoke else None
        return bpy.ops.view3d.axismeld_parameter_pick('INVOKE_DEFAULT', True, mode=mode) if mode else {'CANCELLED'}
    if command == mask_menu.LINES:
        return bpy.ops.view3d.axismeld_mask_lines('EXEC_DEFAULT', True) if invoke else {'CANCELLED'}
    if command == mask_menu.CAGE:
        from . import cage_points
        return cage_points.run(context) if invoke else {'CANCELLED'}
    if command in {mask_menu.POINTS, mask_menu.LATTICE}:
        if not invoke:
            return {'CANCELLED'}
        return bpy.ops.view3d.axismeld_mask_points('EXEC_DEFAULT', True, show_lattice=command == mask_menu.LATTICE)
    if command in mask_menu.DOMAINS:
        if not invoke:
            return {'CANCELLED'}
        return bpy.ops.view3d.axismeld_select_mask('EXEC_DEFAULT', True, domain=mask_menu.DOMAINS[command])
    if command in TOOLS or command in mask_menu.TOOLS:
        # Explicit selection is idempotent; repeated W must not cycle tools.
        root = mask_menu.TOOLS.get(command) or TOOL_ROOTS.get(command)
        if command == 'tool.select' and select_event is not None:
            from .toolbox_tools import select_press
            result = select_press(context, select_event, _set_tool)
        else:
            result = _set_tool(TOOLS['tool.select' if command in mask_menu.TOOLS else command])
        if (result == {'FINISHED'} and command == 'selection.marquee' and
                hasattr(context.space_data, 'axismeld_drag_selection')):
            # Explicit Marquee restores box selection. Q/W/E/R keep the chosen style.
            context.space_data.axismeld_drag_selection = False
        if result == {'FINISHED'} and keyboard_tool_session and root:
            # The held menu takes a live snapshot on its first mouse press.
            return bpy.ops.view3d.axismeld_hotbox(
                'INVOKE_DEFAULT', tool_menu=root, use_trigger_event=True)
        return result
    if command in ORIENTATIONS:
        index, orientation = ORIENTATIONS[command]
        slot = context.scene.transform_orientation_slots[index]
        slot.type = orientation
        slot.use = True  # SELECT enables the tool slot in BKE_scene_orientation_slot_get.
        if index in {1, 3}:
            surface_axis.clear(context, index)
        context.area.tag_redraw()
        return {'FINISHED'}
    if command == COMPONENT_HOTBOX:
        if not invoke:
            raise ValueError('Component hotbox requires an invoke event')
        from . import hotbox_runtime
        return bpy.ops.view3d.axismeld_hotbox(
            'INVOKE_DEFAULT', menu_json=hotbox_runtime.snapshot(
                context, include_workflows=False, component_actions=True), tool_menu=COMPONENT_ROOT)
    control = control_hotbox.mode_target(context, command)
    if control:
        return control_hotbox.switch_mode(context, control)
    if command == 'mode.object':
        if context.mode == 'OBJECT':
            return {'FINISHED'}
        return bpy.ops.object.mode_set('EXEC_DEFAULT', mode='OBJECT')
    if command == 'selection.toggle_component':
        mode = 'OBJECT' if context.mode == 'EDIT_MESH' else 'EDIT'
        return bpy.ops.object.mode_set('EXEC_DEFAULT', mode=mode)
    if command in COMPONENTS:
        if context.mode != 'EDIT_MESH':
            result = bpy.ops.object.mode_set('EXEC_DEFAULT', mode='EDIT')
            if result != {'FINISHED'}:
                return result
        expected = tuple(COMPONENTS[command] == value for value in ('VERT', 'EDGE', 'FACE'))
        if tuple(context.tool_settings.mesh_select_mode) == expected:
            return {'FINISHED'}
        return bpy.ops.mesh.select_mode('EXEC_DEFAULT', type=COMPONENTS[command],
                                        use_extend=False, use_expand=False)
    if command in SELECTION_ACTIONS:
        operation, properties = _selection_operation(context, command)
        # bpy.ops Python calls default their child-undo argument to false. Keep the generic
        # AxisMeld wrapper non-undoable while allowing the native selection operator to own it.
        return operation('EXEC_DEFAULT', True, **properties)
    if command in VIEW_OPS:
        name, properties = VIEW_OPS[command]
        if command == 'view.focus_selected':
            # Keep the shared VIEW_OPS entry unchanged for Sculpt's last-stroke framing.
            properties = dict(properties, use_axismeld_empty_selection=True)
        return getattr(bpy.ops.view3d, name)('INVOKE_DEFAULT' if invoke else 'EXEC_DEFAULT', **properties)
    if command in VIEW_ACTIONS:
        return bpy.ops.view3d.axismeld_view('EXEC_DEFAULT', action=VIEW_ACTIONS[command])
    if command == 'hotbox.open':
        if not invoke:
            raise ValueError('hotbox.open requires a keyboard invoke event')
        preferences = context.window_manager.keyconfigs.active.preferences
        # The native modal builds the catalog only if a keyboard gesture opens a menu.
        # Non-keyboard invocations still validate their initial snapshot before taking input.
        options = {}
        if not keyboard_tool_session:
            from . import hotbox_runtime
            options['menu_json'] = hotbox_runtime.snapshot(context)
        return bpy.ops.view3d.axismeld_hotbox(
            'INVOKE_DEFAULT', tap_seconds=preferences.hotbox_tap_seconds,
            tap_quad=getattr(preferences, 'hotbox_tap_quad', True),
            use_trigger_event=keyboard_tool_session, **options)
    if command in {'view.wireframe', 'view.shaded'}:
        from . import flat_viewport
        if command == 'view.shaded':
            flat_viewport.reset(context)
        mode = 'WIREFRAME' if command == 'view.wireframe' else 'SOLID'
        context.space_data.shading.type = mode
        if context.space_data.shading.type != mode:
            return {'CANCELLED'}
        flat_viewport.exit_bounds(context.space_data)
        return {'FINISHED'}
    raise ValueError('No Blender adapter for this command')
