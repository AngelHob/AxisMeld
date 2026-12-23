# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shared selection set entries for the hotbox, menu bar and user shelves."""
from . import pose_sets, set_management


CREATE = 'sets.quick_create'
SELECT = 'sets.quick_select'
EDITOR = 'sets.editor'
COMMANDS = frozenset({CREATE, SELECT, EDITOR})
_CREATE_ROW = 'maya.common.create.sets.quick_select_set'
_SELECT_MENU = 'maya.common.select.quick_select_sets'
_EDITOR_ROW = 'maya.common.windows.relationship_editors.sets'
CREATE_HINT = 'Create a quick selection set for objects, mesh components or pose bones in the current view.'
EDITOR_HINT = 'Manage selection set membership for the current object, component or pose mode.'
BINDINGS = {
    ('common.create', _CREATE_ROW, 'CreateQuickSelectSet'): (CREATE, CREATE_HINT),
    ('common.windows', _EDITOR_ROW, 'SetEditor'): (EDITOR, EDITOR_HINT),
}


def insert(context, menus):
    """Only adapt the fresh runtime tree. Preserve the menu ID for center mappings."""
    route = set_management.route(getattr(context, 'mode', None))
    if not route:
        return
    view = getattr(getattr(context, 'preferences', None), 'view', None)
    chinese = getattr(view, 'use_translate_interface', False) and view.language.startswith('zh')
    pending = [root for root in menus if root['id'] == 'common']
    while pending:
        node = pending.pop()
        pending.extend(node['children'])
        identifier = node['id']
        if identifier == _SELECT_MENU:
            node.update(enabled=True, reason='')
            node['children'].append(dict(id='panel.' + SELECT, kind='command',
                                         label='选择集成员…' if chinese else 'Select Set Members…',
                                         command=SELECT, enabled=True, reason='', children=[]))


def available(context, command):
    if (getattr(getattr(context, 'area', None), 'type', None) != 'VIEW_3D' or
            getattr(getattr(context, 'space_data', None), 'type', None) != 'VIEW_3D' or
            getattr(getattr(context, 'region', None), 'type', None) != 'WINDOW'):
        return False, 'Requires a 3D viewport'
    route = set_management.route(getattr(context, 'mode', None))
    if not route or command not in COMMANDS:
        return False, 'Unavailable mode'
    if command == CREATE:
        if route == 'POSE':
            try:
                if not pose_sets.writable(context):
                    return False, 'The active rig is not editable'
            except set_management.SetError:
                return False, 'Select a pose armature'
        elif not set_management.writable(context.scene):
            return False, 'Scene is not editable'
    return True, ''


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    import bpy
    route = set_management.route(context.mode)
    if route == 'POSE' and command != EDITOR and pose_sets.native_quick(context, create=command == CREATE):
        if command == CREATE:
            return bpy.ops.pose.selection_set_add_and_assign('INVOKE_DEFAULT', True)
        return bpy.ops.wm.call_menu('INVOKE_DEFAULT', name='POSE_MT_selection_sets_select')

    if command == SELECT:
        from bl_ui import space_axismeld_menubar as bar
        return bpy.ops.wm.call_menu('INVOKE_DEFAULT', name=bar._MENU_NAMES[_SELECT_MENU])

    from . import menubar_runtime
    source = menubar_runtime.source_token(context)
    if not source:
        return {'CANCELLED'}
    if command == EDITOR:
        return bpy.ops.object.axismeld_set_editor('INVOKE_DEFAULT', source=source)
    if route == 'POSE':
        try:
            owners = pose_sets.signature(context)
        except set_management.SetError:
            return {'CANCELLED'}
        return bpy.ops.pose.axismeld_pose_set('EXEC_DEFAULT', True, action='CREATE', source=source, owners=owners)
    create = bpy.ops.mesh.axismeld_component_set if route == 'COMPONENT' else bpy.ops.object.axismeld_quick_set
    return create('INVOKE_DEFAULT', action='CREATE', source=source)
