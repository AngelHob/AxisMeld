# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reviewed Settings/Preferences destinations shared by the menu and hotbox."""

# Each value names the captured command, optional native tab, and scope hint.
COMMANDS = {
    'preferences.preferences': (
        'PreferencesWindow', 'INTERFACE', 'Open Interface preferences'),
    'preferences.hotkey_editor': (
        'HotkeyPreferencesWindow', 'KEYMAP', 'Open the Blender Keymap preferences'),
    'preferences.color_settings': (
        'ColorPreferencesWindow', 'THEMES', 'Edit interface colors in Blender Themes'),
    'preferences.plug_in_manager': (
        'PluginManager', 'ADDONS', 'Manage installed Blender add-ons'),
    'preferences.marking_menu_editor': (
        'MarkingMenuPreferencesWindow', None, 'Edit marking menus and assign buttons to the five hotbox zones'),
    'preferences.panel_editor': (
        'PanelPreferencesWindow', None, 'Activate an existing panel, docked tab or floating window'),
    'preferences.shelf_editor': (
        'ShelfPreferencesWindow', None, 'Open the editor for the current AxisMeld shelf'),
}
ROWS = {key: 'maya.common.windows.settings_preferences.' + key.split('.')[1] for key in COMMANDS}
BINDINGS = {(ROWS[key], rtc): (key, reason) for key, (rtc, _, reason) in COMMANDS.items()}


def available(context, key):
    if key not in COMMANDS:
        return False, 'Unknown menubar command or action'
    try:
        import bpy
        if bpy.app.background or not context.window or context.window.screen != context.screen:
            return False, 'Source window is unavailable'
        if key == 'preferences.panel_editor':
            op = bpy.ops.screen.axismeld_panel_editor
        elif key == 'preferences.marking_menu_editor':
            op = bpy.ops.wm.axismeld_marking_editor
        elif key == 'preferences.shelf_editor':
            from bl_ui.space_axismeld_layout import is_maya
            if not is_maya(context):
                return False, 'Open the Shelf Editor in the main AxisMeld workspace'
            op = bpy.ops.wm.call_menu
        else:
            op = bpy.ops.screen.userpref_show
        return (True, '') if op.poll() else (False, 'Native operation is unavailable')
    except (ImportError, AttributeError, ReferenceError, RuntimeError):
        return False, 'Source context or native operation is unavailable'


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    import bpy
    if key == 'preferences.panel_editor':
        return bpy.ops.screen.axismeld_panel_editor('INVOKE_DEFAULT')
    if key == 'preferences.marking_menu_editor':
        return bpy.ops.wm.axismeld_marking_editor('INVOKE_DEFAULT')
    if key == 'preferences.shelf_editor':
        return bpy.ops.wm.call_menu('INVOKE_DEFAULT', name='AXISMELD_MT_shelf_items')
    result = bpy.ops.screen.userpref_show('EXEC_DEFAULT', section=COMMANDS[key][1])
    if key == 'preferences.hotkey_editor' and 'FINISHED' in result:
        from .commands import PRESET_NAME
        active = bpy.context.window_manager.keyconfigs.active
        if active and active.name == PRESET_NAME and active.preferences:
            active.preferences.hotkey_keyboard = True
    return result
