# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reviewed bindings, kept independent of runtime tables and context polling."""

FILE = {
    'maya.common.file.' + row: 'file.' + command
    for row, command in (
        ('new_scene', 'new_scene'), ('open_scene', 'open'), ('save_scene', 'save'),
        ('save_scene_as', 'save_as'), ('increment_and_save', 'save_incremental'),
        ('save_preferences', 'save_preferences'), ('import', 'import'), ('export_all', 'export'),
        ('view_image', 'view_image'), ('view_sequence', 'view_sequence'),
        ('recent_files', 'recent'), ('exit', 'quit'),
    )
}

WINDOWS = {
    'maya.common.windows.general_editors.attribute_editor': 'properties.attribute',
    'maya.common.windows.general_editors.channel_box_layer_editor': 'properties.channel',
    'maya.common.windows.general_editors.tool_settings': 'properties.tool_settings',
    'maya.common.windows.animation_editors.graph_editor': 'editor.graph',
    'maya.common.windows.animation_editors.dope_sheet': 'editor.dopesheet',
    'maya.common.windows.rendering_editors.render_settings': 'properties.render',
    'maya.common.windows.relationship_editors.sets': 'sets.editor',
    'maya.common.windows.outliner': 'editor.outliner',
    'maya.common.windows.raise_main_window': 'window.raise_main_window',
    'maya.common.windows.raise_application_windows': 'window.raise_application_windows',
    'm3.mesh.crease_set_weight': 'mesh.crease_set_weight',
    **{'m3.display.' + key: 'display.' + key for key in (
        'show_modeling_toolkit', 'status_line', 'shelf', 'time_slider', 'range_slider',
        'command_line', 'help_line', 'toolbox', 'hide_ui', 'show_ui', 'restore_ui',
    )},
    **{'maya.common.windows.settings_preferences.' + key: 'preferences.' + key for key in (
        'preferences', 'hotkey_editor', 'color_settings', 'marking_menu_editor',
        'shelf_editor', 'panel_editor', 'plug_in_manager',
    )},
}
