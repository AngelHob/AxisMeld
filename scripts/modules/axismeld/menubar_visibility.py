# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Hotbox Window Options for Maya workspaces. No cached Window or Space handles."""

from .modeling_common import BAR_BITS

MAIN = 'window.main_menubar'
PANES = 'window.pane_menubars'
MODEL = 'window.model_bars'
ROWS = {'center.controls.window.main': MAIN, 'center.controls.window.pane': PANES,
        'center.controls.window.model': MODEL}
COMMANDS = frozenset(ROWS.values())
_WORKSPACE = {MAIN: 'MAIN_MENU', MODEL: 'MODEL'}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _panes(context, owner):
    for window in context.window_manager.windows:
        if ((window != owner and window.parent != owner) or window.workspace != owner.workspace or
                window.screen.is_temporary or window.screen.show_fullscreen):
            continue
        for area in window.screen.areas:
            if area.type != 'VIEW_3D' or not area.spaces.active.show_region_header:
                continue
            region = next((r for r in area.regions if r.type == 'WINDOW'), None)
            if region and any(r.type == 'TOOL_HEADER' for r in area.regions):
                yield window, area, region, area.spaces.active.show_region_tool_header


def _query(context, command):
    from bl_ui import space_axismeld_layout as ui

    if command not in COMMANDS or not ui.is_maya_panel(context):
        return False, 'Requires a Maya workspace', False
    owner = context.window.parent or context.window
    workspace = owner.workspace
    if (owner.parent or workspace != context.workspace or owner.screen.is_temporary or
            owner.screen.show_fullscreen or context.screen.show_fullscreen):
        return False, 'Requires a regular Maya workspace window', False
    if command in _WORKSPACE:
        if command == MAIN and ui._top_menu_set(context) == 'BLENDER':
            return False, 'Switch to a Maya menu set first', False
        mask = workspace.get('axismeld_hidden_bars', 0)
        if type(mask) is not int or not workspace.is_editable or workspace.library or workspace.override_library:
            return False, 'Requires a writable local workspace', False
        checked = not (mask & BAR_BITS[_WORKSPACE[command]])
    else:
        panes = tuple(_panes(context, owner))
        if not panes:
            return False, 'No 3D viewport with a visible button row', False
        checked = all(visible for _, _, _, visible in panes)
        if any(area.spaces.active.is_property_readonly('show_region_tool_header') for _, area, _, _ in panes):
            return False, 'A viewport menu row is read-only', checked
    if workspace.get('axismeld_layout_locked') == 1:
        return False, 'Unlock the workspace layout first', checked
    return True, '', checked


def available(context, command):
    try:
        return _query(context, command)[:2]
    except _ERRORS:
        return False, 'Source window is unavailable'


def state(context, command):
    try:
        return 'checkbox', _query(context, command)[2]
    except _ERRORS:
        return 'checkbox', False


def _set_pane(context, target, show):
    window, area, region, _ = target
    with context.temp_override(window=window, area=area, region=region):
        view = area.spaces.active
        if area.type != 'VIEW_3D' or not view.show_region_header:
            raise RuntimeError('The viewport has changed')
        view.show_region_tool_header = show
        if view.show_region_tool_header != show:
            raise RuntimeError('The viewport rejected the change')
        area.tag_redraw()


def run(context, command):
    import bpy

    changed = []
    try:
        allowed, _, checked = _query(context, command)
        if not allowed:
            return {'CANCELLED'}
        owner = context.window.parent or context.window
        if command in _WORKSPACE:
            with context.temp_override(window=owner):
                return bpy.ops.screen.axismeld_bar('EXEC_DEFAULT', False, element=_WORKSPACE[command])

        for target in tuple(_panes(context, owner)):
            if target[3] == checked:
                changed.append(target)
                _set_pane(context, target, not checked)
        return {'FINISHED'} if changed else {'CANCELLED'}
    except _ERRORS:
        for target in reversed(changed):
            try:
                _set_pane(context, target, target[3])
            except _ERRORS:
                pass
        return {'CANCELLED'}
