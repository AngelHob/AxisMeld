# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open fixed Edit popups after the Space hotbox has released both inputs."""

from .commands import PRESET_NAME

PREFIX = 'popup.edit.'
GROUPS = {'History': PREFIX + 'history', 'Search': PREFIX + 'find'}
PARENTS = {
    PREFIX + 'undo_history': GROUPS['History'],
    PREFIX + 'adjust_last': GROUPS['History'],
    PREFIX + 'repeat_history': GROUPS['History'],
    PREFIX + 'search': GROUPS['Search'],
    PREFIX + 'operator_search': GROUPS['Search'],
}


def _popup(context, command):
    import bpy

    if (command not in PARENTS or getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            getattr(context.region, 'type', '') != 'WINDOW' or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME):
        return None
    if command == PREFIX + 'operator_search' and not context.preferences.view.show_developer_ui:
        return None
    if command == PREFIX + 'undo_history':
        if not bpy.ops.ed.undo_history.poll():
            return None
        return bpy.ops.wm.call_menu, {'name': 'TOPBAR_MT_undo_history'}
    op = {
        PREFIX + 'adjust_last': bpy.ops.screen.redo_last,
        PREFIX + 'repeat_history': bpy.ops.screen.repeat_history,
        PREFIX + 'search': bpy.ops.wm.search_menu,
        PREFIX + 'operator_search': bpy.ops.wm.search_operator,
    }[command]
    return (op, {}) if op.poll() else None


def insert(context, menus):
    from .hotbox_catalog import _node
    from .menubar_catalog import NATIVE_GROUPS

    common = next(root for root in menus if root['id'] == 'common')
    edit = next(menu for menu in common['children'] if menu['id'] == 'common.edit')
    rows = edit['children']
    index = next(i + 1 for i, row in enumerate(rows)
                 if row['id'] == 'maya.common.edit.recent_commands_list')
    for root, path, items in NATIVE_GROUPS:
        if root != 'common.edit' or len(path) != 1 or path[0] not in GROUPS:
            continue
        parent = GROUPS[path[0]]
        children = []
        for key, label in items:
            command = 'popup.' + key
            if PARENTS.get(command) != parent:
                continue
            if key == 'edit.operator_search' and not context.preferences.view.show_developer_ui:
                continue
            enabled = _popup(context, command) is not None
            children.append(_node(command, 'command', label, command=command, enabled=enabled,
                                  reason='' if enabled else 'Operation unavailable'))
        if children:
            rows.insert(index, _node(parent, 'menu', path[0], presentation='list', children=children))
            index += 1


def run(context, command):
    from bl_ui import space_axismeld_dock

    if _popup(context, command) is None:
        return {'CANCELLED'}

    def released(ctx, _token):
        popup = _popup(ctx, command)
        if popup is None:
            return {'CANCELLED'}
        op, kwargs = popup
        # No history index or search text. Native UI owns subsequent operations.
        return op('INVOKE_DEFAULT', False, **kwargs)

    return space_axismeld_dock._after_hotbox_release(context, released, defer=True)
