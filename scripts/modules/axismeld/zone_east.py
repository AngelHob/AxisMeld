# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""HotboxEastMenu: fixed UI toggles in the initiating viewport."""

ROWS = (
    ('help_line', 'N', 'Help Line', 'zone.east.help_line'),
    ('status_line', 'NE', 'Status Line', 'zone.east.status_line'),
    ('toolbox', 'SE', 'Tool Box', 'zone.east.toolbox'),
    ('time_slider', 'S', 'Time Slider', 'zone.east.time_slider'),
    ('range_slider', 'SW', 'Range Slider', 'zone.east.range_slider'),
    ('shelf', 'W', 'Shelf', 'zone.east.shelf'),
    ('command_line', 'NW', 'Command Line', 'zone.east.command_line'),
)
ATTRIBUTES = (
    ('channel_box', 'E', 'Channel Box', 'zone.east.channel_box'),
    ('layer_editor', 'S', 'Layer Editor', 'zone.east.layer_editor'),
    ('attribute_editor', 'W', 'Attribute Editor', 'zone.east.attribute_editor'),
    ('tool_settings', 'N', 'Tool Settings', 'zone.east.tool_settings'),
)
_BARS = {key: 'display.' + suffix for suffix, _, _, key in ROWS}
_PAGES = {
    'zone.east.channel_box': 'CHANNEL',
    'zone.east.layer_editor': 'CHANNEL',
    'zone.east.attribute_editor': 'ATTRIBUTE',
    'zone.east.tool_settings': 'TOOL',
}
COMMANDS = frozenset(_BARS) | frozenset(_PAGES)
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _source(context, key):
    if key not in COMMANDS:
        return False
    from .commands import PRESET_NAME
    from bl_ui import space_axismeld_layout as ui
    return (context.area.type == 'VIEW_3D' and context.region.type == 'WINDOW' and
            getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME and
            not context.screen.show_fullscreen and ui.is_maya_panel(context))


def _visible_page(context, destination):
    from bl_ui import space_axismeld_dock as dock
    page, detached = dock._MENU_PAGES[destination]
    return not getattr(context.area, detached, False) and dock._current(context.area) == page


def available(context, key):
    try:
        if not _source(context, key):
            return False, 'Requires a Maya workspace sidebar'
        locked = context.workspace.get('axismeld_layout_locked') == 1
        if key in _BARS:
            from . import modeling_adapter
            from .modeling_common import WORKSPACE_BARS
            if locked:
                return False, 'Unlock the workspace layout first'
            command = _BARS[key]
            if command in WORKSPACE_BARS and type(context.workspace.get('axismeld_hidden_bars', 0)) is not int:
                return False, 'Requires a writable local workspace'
            return modeling_adapter.available(context, command)
        from . import property_navigation
        dest = _PAGES[key]
        if locked and _visible_page(context, dest):
            return False, 'Unlock the workspace layout first'
        return property_navigation.menu_panel(context, dest, hotbox=True)
    except _ERRORS:
        return False, 'Source window is unavailable'


def state(context, key):
    try:
        if not _source(context, key):
            return None
        if key in _BARS:
            from . import modeling_adapter
            return modeling_adapter.command_state(context, _BARS[key])
        return 'checkbox', _visible_page(context, _PAGES[key])
    except _ERRORS:
        return None


def run(context, key):
    try:
        if not available(context, key)[0]:
            return {'CANCELLED'}
        if key in _BARS:
            from . import modeling_adapter
            return modeling_adapter.run(context, _BARS[key], invoke=False)
        from . import property_navigation
        from bl_ui import space_axismeld_dock as dock
        dest = _PAGES[key]
        if _visible_page(context, dest):
            page, _ = dock._MENU_PAGES[dest]
            changed = dock._show(context.window, context.area, page, toggle=True)
        else:
            changed, _ = property_navigation.menu_panel(context, dest, hotbox=True, show=True)
        return {'FINISHED'} if changed else {'CANCELLED'}
    except _ERRORS:
        return {'CANCELLED'}
