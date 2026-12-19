# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open native project settings after the File dispatcher releases the source menu."""

WINDOW = 'file.project_window'
SET_PROJECT = 'file.set_project'
HINT = 'Open Blender Project Settings for the current file'
SET_REASON = (
    'The file location determines the project. To switch projects, '
    'use Project Tools > Blender Project > Open File...'
)


def available(context, command):
    if command == SET_PROJECT:
        return False, SET_REASON
    if command != WINDOW:
        return False, 'Unknown project command'
    from . import menubar_runtime

    try:
        source = menubar_runtime._base(context)
        if not source or source.screen != context.screen or source.window.workspace != context.workspace:
            return False, 'Source window is unavailable'
        if context.window_manager.is_interface_locked:
            return False, 'Interface is locked'
        import bpy
        if bpy.context.window == source.window and bpy.ops.screen.project_settings_show.poll():
            return True, ''
    except (AttributeError, ReferenceError, RuntimeError):
        pass
    return False, 'Project Settings are unavailable in this window'


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    import bpy
    return bpy.ops.screen.project_settings_show('EXEC_DEFAULT', False)
