# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native Blender library links and a library-filtered Outliner."""

CREATE = 'file.create_reference'
EDITOR = 'file.reference_editor'
COMMANDS = frozenset({CREATE, EDITOR})
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def available(context, command):
    import bpy
    from .menubar_actions import _live_window

    if command not in COMMANDS:
        return False, 'Unknown menubar action'
    try:
        win = context.window
        if (bpy.app.background or not _live_window(context) or win.screen != context.screen or
                win.scene != context.scene or win.view_layer != context.view_layer or
                win.workspace != context.workspace or win.screen.is_temporary):
            return False, 'Source window is unavailable'
        if context.window_manager.is_interface_locked:
            return False, 'Interface is locked'
        if command == CREATE:
            if not bpy.ops.wm.link.poll():
                return False, 'Native operation is unavailable'
        else:
            if not bpy.data.libraries:
                return False, 'The current file has no linked libraries'
            if not bpy.ops.wm.window_new.poll():
                return False, 'Cannot create a new window'
        return True, ''
    except _ERRORS:
        return False, 'Source window is unavailable'


def _editor(context):
    import bpy
    from .menubar_actions import _open_editor, focus_outliner

    result = focus_outliner(libraries=True)
    if result is not None:
        return result

    manager = context.window_manager
    windows = {win.as_pointer() for win in manager.windows}
    screens = {screen.session_uid for screen in bpy.data.screens}
    if 'FINISHED' not in _open_editor(context, 'editor.outliner'):
        return {'CANCELLED'}

    # Do not retarget any pre-existing Outliner, including a previously inactive screen.
    created = [win for win in manager.windows if win.as_pointer() not in windows]
    if len(created) != 1:
        return {'CANCELLED'}
    win = created[0]
    if win.screen.session_uid in screens or len(win.screen.areas) != 1:
        return {'CANCELLED'}
    area = win.screen.areas[0]
    if area.type != 'OUTLINER':
        return {'CANCELLED'}
    try:
        with bpy.context.temp_override(window=win, area=area):
            space = area.spaces.active
            space.display_mode = 'LIBRARIES'
            space.filter_text = ''
            space.filter_id_type = 'LIBRARY'
            space.use_filter_id_type = True
            if (space.display_mode != 'LIBRARIES' or space.filter_text or
                    not space.use_filter_id_type or space.filter_id_type != 'LIBRARY'):
                raise RuntimeError('Library filter unavailable')
            area.tag_redraw()
    except _ERRORS:
        with bpy.context.temp_override(window=win):
            bpy.ops.wm.window_close('EXEC_DEFAULT', False)
        return {'CANCELLED'}
    return {'FINISHED'}


def run(context, command):
    """Called after the hotbox release guard, or directly from the main menu."""
    import bpy
    if not available(context, command)[0]:
        return {'CANCELLED'}
    try:
        if command == CREATE:
            return bpy.ops.wm.link('INVOKE_DEFAULT', True)
        return _editor(context)
    except _ERRORS:
        return {'CANCELLED'}
