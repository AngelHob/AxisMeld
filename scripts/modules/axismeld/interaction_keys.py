# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya file and display shortcuts. Only the registered viewport commands are callable."""

from . import cycle_background, cycle_rig, file_references, hotbox_rows_key, manipulator_size, menubar_visibility
from . import mask_menu, pixel_move_entries, select_bones_entries, viewport_time
from . import displacement_preview, marking_profile, repeat_pointer, step_selected_key
from .tool_hotbox import TRANSFORM_OPTIONS

CREATE_CAMERA = 'view.create_camera_from_view'
VIEW_HOME = 'view.default_view'
SEARCH = 'view.search_commands'
ASSIGN_MATERIAL = 'material.assign_new'
# Share a viewport binding across Object and Mesh, without taking the held tool keys.
TOOL_OPTION_KEYS = tuple(TRANSFORM_OPTIONS)
PERSONAL = {f'hotbox.personal_{i}': root for i, root in enumerate(marking_profile.CUSTOM, 1)}
VIEW_FALLBACKS = frozenset({VIEW_HOME, SEARCH, ASSIGN_MATERIAL, *TOOL_OPTION_KEYS, *PERSONAL})
WALK_TOOL = 'view.walk'
ARRANGEMENTS = {
    'panel.previous_arrangement': ('LEFT_BRACKET', 'Previous Arrangement', 'PreviousViewArrangement'),
    'panel.next_arrangement': ('RIGHT_BRACKET', 'Next Arrangement', 'NextViewArrangement'),
}
# These viewport commands already have menu handlers. Expose editable, unassigned keys only.
CAMERA_ACTIONS = ('view.cycle_through_cameras', 'view.select_camera')
OPTIONAL_OBJECT_KEYS = frozenset((*ARRANGEMENTS, *CAMERA_ACTIONS))
KEY_STEPS = frozenset({step_selected_key.PREVIOUS, step_selected_key.NEXT})
CAMERA_FRAME = 'view.camera_pan_zoom'
OBJECT_CHORDS = KEY_STEPS | {repeat_pointer.KEY, CAMERA_FRAME, displacement_preview.KEY}
PREVIEW_LEVELS = frozenset({'display.preview_level_up', 'display.preview_level_down'})
# Existing M3 commands can already have explicit mouse bindings. Guard only the new chords.
PROXY_KEYS = frozenset({'mesh.toggle_smooth_proxy', 'mesh.show_smooth_proxy', 'mesh.smooth_proxy.options'})
STRICT_FALLBACKS = VIEW_FALLBACKS | OPTIONAL_OBJECT_KEYS | OBJECT_CHORDS | PREVIEW_LEVELS
DEFAULT_MATERIAL = 'view.use_default_material'
RECENT_TOOL = 'tool.recent'
ISOLATE_SELECTED = 'display.isolate_selected'
CYCLE_BACKGROUND = cycle_background.KEY
TOGGLE_PIVOT = 'transform.toggle_pivot'
VIRTUAL_TIME = 'time.virtual_slider'
SIZE_KEYS = frozenset({manipulator_size.LARGER, manipulator_size.SMALLER})
CYCLE_RIG = cycle_rig.KEY
BONE_COMMANDS = frozenset({CYCLE_RIG, select_bones_entries.BONES, select_bones_entries.NAMES})
PIXEL_MOVE = frozenset(spec.id for spec in pixel_move_entries.SPECS)
MODELING = PIXEL_MOVE | PREVIEW_LEVELS | frozenset({
                      'selection.vertex_face_pick', 'display.toggle_visibility', 'transform.show_manipulator',
                      select_bones_entries.BONES, select_bones_entries.NAMES})
PANEL_CHORDS = {CREATE_CAMERA: 'C', DEFAULT_MATERIAL: 'FIVE'}
WALK = {'selection.walk_' + direction.lower(): direction for direction in ('UP', 'DOWN', 'LEFT', 'RIGHT')}
VIEW_TIME = frozenset((*viewport_time.ACTIONS, *viewport_time.PIES))
REPEAT = viewport_time.REPEAT | frozenset(WALK) | KEY_STEPS
OBJECT = frozenset({file_references.CREATE, CREATE_CAMERA, WALK_TOOL, *WALK, *OPTIONAL_OBJECT_KEYS, *OBJECT_CHORDS})
VIEW = (menubar_visibility.COMMANDS | hotbox_rows_key.COMMANDS |
        {DEFAULT_MATERIAL, CYCLE_BACKGROUND} | VIEW_FALLBACKS | SIZE_KEYS | VIEW_TIME)
KEYS = OBJECT | VIEW | MODELING | BONE_COMMANDS | {*mask_menu.TOOLS, RECENT_TOOL, ISOLATE_SELECTED, VIRTUAL_TIME}
ROUTED = KEYS.difference(PANEL_CHORDS, MODELING, BONE_COMMANDS, mask_menu.TOOLS, CAMERA_ACTIONS,
                         TOOL_OPTION_KEYS, PERSONAL, {VIRTUAL_TIME, VIEW_HOME, CAMERA_FRAME})
ALIASES = {
    'SearchEngine': SEARCH,
    'ToggleDisplacement': displacement_preview.KEY,
    'AssignNewMaterial': ASSIGN_MATERIAL,
    'RepeatLastActionAtMousePosition': repeat_pointer.KEY,
    'SelectPreviousKey': step_selected_key.PREVIOUS,
    'SelectNextKey': step_selected_key.NEXT,
    'GoToDefaultView': VIEW_HOME,
    **{rtc + 'Options': key for key, (_, _, rtc) in TRANSFORM_OPTIONS.items()},
    'CycleThroughCameras': 'view.cycle_through_cameras',
    **{rtc: key for key, (_, _, rtc) in ARRANGEMENTS.items()},
    'TogglePanZoomPress': CAMERA_FRAME,
    'TogglePanZoomRelease': CAMERA_FRAME,
    'TimeDraggerToolActivate': VIRTUAL_TIME,
    'TimeDraggerToolDeactivate': VIRTUAL_TIME,
    **{rtc: key for key, rtc, *_ in viewport_time.BINDINGS},
    **{'PickWalk' + direction.title(): key for key, direction in WALK.items()},
    'SelectComponentToolMarkingMenu': mask_menu.COMPONENT,
    'SelectPolygonToolMarkingMenu': mask_menu.POLYGON,
    'SelectIsolate': ISOLATE_SELECTED,
    'CycleDisplayMode': CYCLE_RIG,
    'CycleBackgroundColor': CYCLE_BACKGROUND,
    'LastTool': RECENT_TOOL,
    'ToggleEditPivot': TOGGLE_PIVOT,
    'IncreaseManipulatorSize': manipulator_size.LARGER,
    'DecreaseManipulatorSize': manipulator_size.SMALLER,
    'CreateReference': file_references.CREATE,
    'CreateCameraFromView': CREATE_CAMERA,
    'ToggleUseDefaultMaterial': DEFAULT_MATERIAL,
    'SelectVertexFaceMask': 'selection.vertex_face_pick',
    'ToggleVisibilityAndKeepSelection': 'display.toggle_visibility',
    'ToggleMainMenubar': menubar_visibility.MAIN,
    'TogglePanelMenubar': menubar_visibility.PANES,
    'ToggleModelEditorBars': menubar_visibility.MODEL,
    'FullHotboxDisplay': hotbox_rows_key.COMMAND,
}


def backend(key):
    if key == displacement_preview.KEY:
        return displacement_preview
    if key == ASSIGN_MATERIAL:
        from . import context_materials
        return context_materials
    if key == repeat_pointer.KEY:
        return repeat_pointer
    if key in KEY_STEPS:
        return step_selected_key
    if key in ARRANGEMENTS or key == WALK_TOOL:
        from . import viewport_actions
        return viewport_actions
    if key in VIEW_TIME:
        return viewport_time
    if key in WALK:
        from . import object_walk
        return object_walk
    if key == ISOLATE_SELECTED:
        from . import isolate_selected
        return isolate_selected
    if key == CYCLE_BACKGROUND:
        return cycle_background
    if key == RECENT_TOOL:
        from . import toolbox_recent
        return toolbox_recent
    if key in SIZE_KEYS:
        return manipulator_size
    if key == file_references.CREATE:
        return file_references
    if key in menubar_visibility.COMMANDS:
        return menubar_visibility
    if key in hotbox_rows_key.COMMANDS:
        return hotbox_rows_key
    # Camera, material and face-corner actions keep their existing adapters.
    return None


def available(context, key):
    from bl_ui.space_axismeld_layout import is_maya_panel
    from . import modeling_adapter
    if key == SEARCH:
        import bpy
        if (context.mode in {'OBJECT', 'EDIT_MESH'} and modeling_adapter.menu_context(context) and
                is_maya_panel(context) and context.area.spaces.active == context.space_data and
                bpy.ops.wm.search_menu.poll()):
            return True, ''
        return False, 'Requires a supported Maya viewport'
    module = backend(key)
    pose_time = (key in VIEW_TIME and context.mode == 'POSE' and
                 getattr(context.area, 'type', None) == 'VIEW_3D' and getattr(context.region, 'type', None) == 'WINDOW')
    if (not module or not is_maya_panel(context) or
            (not pose_time and not modeling_adapter.menu_context(context)) or
            (key in OBJECT and context.mode != 'OBJECT')):
        return False, 'Requires a supported Maya viewport'
    return module.available(context, key)


def run(context, key):
    if key == repeat_pointer.KEY or not available(context, key)[0]:
        return {'CANCELLED'}
    if key == WALK_TOOL:
        import bpy
        return bpy.ops.view3d.walk('INVOKE_DEFAULT', False) if bpy.ops.view3d.walk.poll() else {'CANCELLED'}
    if key == SEARCH:
        import bpy
        return bpy.ops.wm.search_menu('INVOKE_DEFAULT', False)
    return backend(key).run(context, key)
