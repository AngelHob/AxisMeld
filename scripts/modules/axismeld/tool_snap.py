# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native shared 3D snap targets and the independent Affect flags."""

GRID = 'tool_snap.grid'
VERTEX = 'tool_snap.vertex'
FACE_CENTER = 'tool_snap.face_center'
INCREMENT = 'tool_snap.increment'
TRANSLATE = 'tool_snap.translate'
ROTATE = 'tool_snap.rotate'
SCALE = 'tool_snap.scale'

VIEW_GRID = 'tool_snap.view_grid'
VIEW_CURVE = 'tool_snap.view_curve'
VIEW_VERTEX = 'tool_snap.view_vertex'
VIEW_CENTER = 'tool_snap.view_center'
_VIEW_TARGETS = {VIEW_GRID: 'GRID', VIEW_CURVE: 'CURVE', VIEW_VERTEX: 'VERTEX', VIEW_CENTER: 'CENTER'}
CENTER_HINT = ('Move in Object or Mesh Edit Mode to the midpoint between the front and back surfaces '
               'of the nearest mesh under the pointer. Single sheets are not targets. '
               'Overrides X/C/V/J and Live. Click again to clear.')
_VIEW_HINT = 'For this view. Click again to clear. Held snap keys take priority during a drag'

ROTATE_RELATIVE = 'tool_snap.rotate_relative'
SCALE_RELATIVE = 'tool_snap.scale_relative'

_RELATIVE = {ROTATE_RELATIVE: 'axismeld_rotate_relative', SCALE_RELATIVE: 'axismeld_scale_relative'}

COMMANDS = {
    ROTATE_RELATIVE: ('Relative Angle (This View)',
                      'Off snaps the final XYZ angle on one local axis of a single static object with the other angles zero. Requires Rotate and Increment snapping. Otherwise native.'),
    SCALE_RELATIVE: ('Relative Scale Factor (This View)',
                     'Off snaps positive scale on one local axis of a single static object to 0.1 or 0.01. Requires Scale and Increment snapping. Otherwise native.'),
    GRID: ('Absolute Grid (Shared)', 'Use the absolute grid for moves. Change the shared target only.'),
    VERTEX: ('Vertex (Shared)', 'Use eligible vertices as the shared target. Live Move still takes priority.'),
    FACE_CENTER: ('Face Center (Shared)', 'Use mesh face centers as the shared target. Live Move still takes priority.'),
    INCREMENT: ('Relative Increment (Shared)', 'Use relative steps for affected transforms. Change the shared target only.'),
    TRANSLATE: ('Affect Move', 'Allow shared snapping for moves without changing the main switch.'),
    ROTATE: ('Affect Rotate', 'Allow shared snapping for rotations. Choose Increment for angular steps.'),
    SCALE: ('Affect Scale', 'Allow shared snapping for scaling. Choose Increment for scale steps.'),
    VIEW_GRID: ('Current View · Snap to Grid', _VIEW_HINT),
    VIEW_CURVE: ('Current View · Snap to Curves', _VIEW_HINT),
    VIEW_VERTEX: ('Current View · Snap to Points', _VIEW_HINT),
    VIEW_CENTER: ('Current View · Projected Center (Move)', CENTER_HINT),
}

_TARGETS = {GRID: 'GRID', VERTEX: 'VERTEX', FACE_CENTER: 'FACE_MIDPOINT', INCREMENT: 'INCREMENT'}
_FLAGS = {TRANSLATE: 'use_snap_translate', ROTATE: 'use_snap_rotate', SCALE: 'use_snap_scale'}


def center_supported(view):
    prop = getattr(getattr(view, 'bl_rna', None), 'properties', {}).get('axismeld_snap_target')
    return prop is not None and 'CENTER' in prop.enum_items_static


def available(context, command):
    if command in _VIEW_TARGETS:
        view = context.space_data
        if (context.mode not in {'OBJECT', 'EDIT_MESH'} or getattr(view, 'type', '') != 'VIEW_3D' or
                getattr(context.region, 'type', '') != 'WINDOW'):
            return False, 'Requires a Maya 3D View in Object or Mesh Edit Mode.'
        if getattr(view, 'axismeld_snap_target', None) is None:
            return False, 'This version does not support per-view snap targets.'
        if command == VIEW_CENTER and not center_supported(view):
            return False, 'This version does not support Projected Center snapping.'
        from bl_ui.space_axismeld_layout import is_maya_panel
        from .commands import PRESET_NAME
        if (not is_maya_panel(context) or
                getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME):
            return False, 'Requires the Maya layout and keymap.'
        return True, ''
    if (command not in COMMANDS or context.mode not in {'OBJECT', 'EDIT_MESH'} or
            getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            getattr(context.region, 'type', '') != 'WINDOW' or not context.tool_settings or
            not context.scene or not context.scene.is_editable):
        return False, 'Requires an editable 3D view in Object or Mesh Edit Mode.'
    if command in _RELATIVE:
        if context.mode != 'OBJECT' or not hasattr(context.space_data, _RELATIVE[command]):
            return False, 'Requires Object Mode and per-view snap support.'
        return True, ''
    if command in _TARGETS:
        selected = context.tool_settings.snap_elements
        if len(selected) != 1 or not selected.issubset(_TARGETS.values()):
            return False, 'Keep the current snap setup. Change custom or multiple targets in the viewport header.'
    return True, ''


def state(context, command):
    if command in _VIEW_TARGETS:
        return 'checkbox', getattr(context.space_data, 'axismeld_snap_target', None) == _VIEW_TARGETS[command]
    if command in _RELATIVE:
        return 'checkbox', bool(getattr(context.space_data, _RELATIVE[command], True))
    kind = 'radio' if command in _TARGETS else 'checkbox'
    if not available(context, command)[0]:
        return kind, False
    settings = context.tool_settings
    if command in _TARGETS:
        return kind, settings.snap_elements == {_TARGETS[command]}
    return kind, bool(getattr(settings, _FLAGS[command]))


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    if command in _VIEW_TARGETS:
        from bl_ui.space_axismeld_shelf import _redraw
        view = context.space_data
        target = _VIEW_TARGETS[command]
        view.axismeld_snap_target = 'OFF' if view.axismeld_snap_target == target else target
        _redraw(context)
        return {'FINISHED'}
    if command in _RELATIVE:
        prop = _RELATIVE[command]
        view = context.space_data
        setattr(view, prop, not getattr(view, prop))
        context.area.tag_redraw()
        return {'FINISHED'}
    settings = context.tool_settings
    if command in _TARGETS:
        target = {_TARGETS[command]}
        if settings.snap_elements == target:
            return {'CANCELLED'}
        settings.snap_elements = target
    else:
        option = _FLAGS[command]
        setattr(settings, option, not getattr(settings, option))
    context.area.tag_redraw()
    return {'FINISHED'}
