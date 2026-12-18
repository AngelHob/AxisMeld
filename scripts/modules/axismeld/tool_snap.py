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

COMMANDS = {
    GRID: ('Absolute Grid (Shared)', 'Use the absolute grid for moves. Change the shared target only.'),
    VERTEX: ('Vertex (Shared)', 'Use eligible vertices as the shared target. Live Move still takes priority.'),
    FACE_CENTER: ('Face Center (Shared)', 'Use mesh face centers as the shared target. Live Move still takes priority.'),
    INCREMENT: ('Relative Increment (Shared)', 'Use relative steps for affected transforms. Change the shared target only.'),
    TRANSLATE: ('Affect Move', 'Allow shared snapping for moves without changing the main switch.'),
    ROTATE: ('Affect Rotate', 'Allow shared snapping for rotations. Choose Increment for angular steps.'),
    SCALE: ('Affect Scale', 'Allow shared snapping for scaling. Choose Increment for scale steps.'),
}

_TARGETS = {GRID: 'GRID', VERTEX: 'VERTEX', FACE_CENTER: 'FACE_MIDPOINT', INCREMENT: 'INCREMENT'}
_FLAGS = {TRANSLATE: 'use_snap_translate', ROTATE: 'use_snap_rotate', SCALE: 'use_snap_scale'}


def available(context, command):
    if (command not in COMMANDS or context.mode not in {'OBJECT', 'EDIT_MESH'} or
            getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            getattr(context.region, 'type', '') != 'WINDOW' or not context.tool_settings or
            not context.scene or not context.scene.is_editable):
        return False, 'Requires an editable 3D view in Object or Mesh Edit Mode.'
    if command in _TARGETS:
        selected = context.tool_settings.snap_elements
        if len(selected) != 1 or not selected.issubset(_TARGETS.values()):
            return False, 'Keep the current snap setup. Change custom or multiple targets in the viewport header.'
    return True, ''


def state(context, command):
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
