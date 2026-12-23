# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""FullHotboxDisplay selects the rows style without changing the user's row list."""

COMMAND = 'hotbox.display_rows'
COMMANDS = frozenset({COMMAND})


def available(context, command):
    import bpy
    from bl_ui.space_axismeld_layout import is_maya_panel
    from . import modeling_adapter

    if command != COMMAND:
        return False, 'Unknown AxisMeld command'
    if (modeling_adapter.menu_context(context) and is_maya_panel(context) and
            bpy.ops.view3d.axismeld_hotbox.poll()):
        return True, ''
    return False, 'Requires a supported modeling 3D View window'


def run(context, command):
    import bpy
    from . import hotbox_runtime

    if not available(context, command)[0]:
        return {'CANCELLED'}
    if hotbox_runtime.current_settings()['style'] == 'rows':
        return {'FINISHED'}
    return bpy.ops.wm.axismeld_hotbox_setting('EXEC_DEFAULT', False, setting='style', value='rows')
