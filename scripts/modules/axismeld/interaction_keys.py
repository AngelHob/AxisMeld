# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya file and display shortcuts. Only the registered viewport commands are callable."""

from . import cycle_background, cycle_rig, file_references, hotbox_rows_key, manipulator_size, menubar_visibility
from . import select_bones_entries

CREATE_CAMERA = 'view.create_camera_from_view'
DEFAULT_MATERIAL = 'view.use_default_material'
RECENT_TOOL = 'tool.recent'
ISOLATE_SELECTED = 'display.isolate_selected'
CYCLE_BACKGROUND = cycle_background.KEY
TOGGLE_PIVOT = 'transform.toggle_pivot'
SIZE_KEYS = frozenset({manipulator_size.LARGER, manipulator_size.SMALLER})
CYCLE_RIG = cycle_rig.KEY
BONE_COMMANDS = frozenset({CYCLE_RIG, select_bones_entries.BONES, select_bones_entries.NAMES})
MODELING = frozenset({'selection.vertex_face_pick', 'display.toggle_visibility', 'transform.show_manipulator',
                      select_bones_entries.BONES, select_bones_entries.NAMES})
PANEL_CHORDS = {CREATE_CAMERA: 'C', DEFAULT_MATERIAL: 'FIVE'}
OBJECT = frozenset({file_references.CREATE, CREATE_CAMERA})
VIEW = menubar_visibility.COMMANDS | hotbox_rows_key.COMMANDS | {DEFAULT_MATERIAL, CYCLE_BACKGROUND} | SIZE_KEYS
KEYS = OBJECT | VIEW | MODELING | BONE_COMMANDS | {RECENT_TOOL, ISOLATE_SELECTED}
ROUTED = KEYS.difference(PANEL_CHORDS, MODELING, BONE_COMMANDS)
ALIASES = {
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
    module = backend(key)
    if (not module or not is_maya_panel(context) or not modeling_adapter.menu_context(context) or
            (key in OBJECT and context.mode != 'OBJECT')):
        return False, 'Requires a supported Maya viewport'
    return module.available(context, key)


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return backend(key).run(context, key)
