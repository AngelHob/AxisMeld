# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reviewed Windows preview routes shared by the top menu and Space menu."""

import sys

PLAY = 'window.playblast'
OPTIONS = PLAY + '.options'
RENDER = 'window.render_view'
OUTPUT = 'window.output_window'
ROW = 'maya.common.windows.playblast'
HINT = 'Confirm the current viewport animation and output path before rendering'
OPTION_HINT = 'Choose whether to update the viewport only on selected keyframes'
BINDINGS = {
    (ROW, 'PlayblastWindow'): (PLAY, HINT),
    ('maya.common.windows.rendering_editors.render_view', 'RenderViewWindow'): (
        RENDER, 'Show the native Render Result without starting a render'),
    ('maya.common.windows.output_window', 'OutputWindow'): (
        OUTPUT, 'Toggle the Blender system console on Windows'),
}
ROWS = {key: row for (row, _), (key, _) in BINDINGS.items()}
ROWS[OPTIONS] = ROW + '.options'


def option(reference, command):
    target = reference.get('options') or {}
    return bool(command == PLAY and reference.get('id') == ROW and
                reference.get('maya_command') == 'PlayblastWindow' and
                target.get('id') == ROW + '.options' and target.get('maya_command') == 'PlayblastOptions')


def valid_row(identifier, command, parent_id, parent_command, children):
    if ROWS.get(command) != identifier:
        return False
    if command == OPTIONS:
        return parent_id == ROW and parent_command == PLAY and not children
    if command == PLAY:
        return (parent_id == 'common.windows' and len(children) == 1 and
                children[0].get('kind') == 'command' and children[0].get('command') == OPTIONS)
    expected = 'common.windows' if command == OUTPUT else 'maya.common.windows.rendering_editors'
    return parent_id == expected and not children


def available(context, command):
    if command not in ROWS:
        return False, 'Unknown AxisMeld command'
    try:
        import bpy
        if (bpy.app.background or not context.window or context.window.screen != context.screen or
                context.scene != context.window.scene or not context.area or context.area.type != 'VIEW_3D' or
                not context.region or context.region.type != 'WINDOW'):
            return False, 'Source window is unavailable'
        if command in {PLAY, OPTIONS}:
            from . import window_playblast
            return window_playblast.available(context, options=command == OPTIONS)
        if command == OUTPUT and sys.platform != 'win32':
            return False, 'The system console is available on Windows only'
        op = bpy.ops.render.view_show if command == RENDER else bpy.ops.wm.console_toggle
        if op.poll():
            return True, ''
    except (AttributeError, ReferenceError, RuntimeError, ValueError):
        pass
    return False, 'Native operation is unavailable'


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    import bpy
    if command in {PLAY, OPTIONS}:
        return bpy.ops.screen.axismeld_playblast('INVOKE_DEFAULT', False, show_options=command == OPTIONS)
    op = bpy.ops.render.view_show if command == RENDER else bpy.ops.wm.console_toggle
    return op('INVOKE_DEFAULT', False)


def hotbox(context, command):
    from bl_ui import space_axismeld_dock as dock
    if not dock.hotbox_editor_available(context) or not available(context, command)[0]:
        return {'CANCELLED'}
    return dock._after_hotbox_release(context, lambda ctx, _token: run(ctx, command), defer=True)
