# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Per-directory middle-click history. No bpy object or operator instance is retained."""

from functools import lru_cache

import bpy
from bpy.app.handlers import persistent
from bpy.props import StringProperty
from bpy.types import Operator

from . import hotbox_catalog, menubar_actions, menubar_runtime as runtime, panel_repeat
from .translations import iface

_history = {}
_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


@persistent
def clear(*_):
    _history.clear()
    _ancestors.cache_clear()


@lru_cache(maxsize=1)
def _ancestors():
    from bl_ui import space_axismeld_menubar as bar
    paths = {}

    def visit(nodes, parents):
        for node in nodes:
            if node['kind'] == 'menu':
                name = node['id']
                path = (name, *parents)
                # A reused submenu may have more than one parent. Never publish
                # history to an unrelated path in another menu set.
                if name in paths and paths[name] != path:
                    paths[name] = (name,)
                else:
                    paths[name] = path
                visit(node.get('children', ()), path)
    visit(bar._CATALOG['menus'], ())
    return paths


def _group(context, identifier, token):
    from bl_ui import space_axismeld_menubar as bar
    from bl_ui.space_axismeld_layout import is_maya_panel

    if not bar.enabled(context) or not is_maya_panel(context):
        return None
    panel = identifier in panel_repeat.ACTIONS
    if not panel and identifier not in bar._MENU_NAMES:
        return None
    source = runtime._from_token(context, token, panel)
    if not source:
        return None
    key = (source.window.as_pointer(), source.window.workspace.session_uid,
           source.screen.session_uid, source.scene.session_uid, source.view_layer.as_pointer())
    if panel:
        if source.area != context.area or context.space_data != source.area.spaces.active:
            return None
        key += (source.area.as_pointer(), source.region.as_pointer(), source.area.spaces.active.as_pointer())
    return key


def _save(group, owner, record):
    if not group:
        return
    targets = (owner,) if owner in panel_repeat.ACTIONS else _ancestors().get(owner, (owner,))
    for directory in targets:
        slot = (group, directory)
        _history.pop(slot, None)
        if record:
            _history[slot] = record
    while len(_history) > 512:
        del _history[next(iter(_history))]


def reset_group(context, owner, token):
    if owner:
        try:
            _save(_group(context, owner, token), owner, None)
        except _ERRORS:
            pass


def _route(context, owner, row, kind, key):
    from bl_ui import space_axismeld_menubar as bar

    if not row or not key or owner not in bar._MENU_NAMES:
        return False
    if kind == 'command':
        if not hotbox_catalog.command_policy(key)[1]:
            return False
        field = 'command'
    elif kind == 'action':
        if key not in menubar_actions.ACTIONS or not (
                key.startswith(('editor.', 'properties.', 'create.')) or
                key in {'window.drivers', 'window.render_layers', 'window.file_paths',
                        'window.attribute_spreadsheet'}):
            return False
        field = 'action_key'
    else:
        return False
    return any(n.get('id') == row and n.get('kind') == kind and n.get(field) == key
               for n in bar._menu_nodes(context, owner))


def remember(context, owner, token, shelf_key, kind, key):
    if not owner or not shelf_key.startswith('#'):
        return
    try:
        row = shelf_key[1:]
        group = _group(context, owner, token)
        if group and _route(context, owner, row, kind, key):
            _save(group, owner, (owner, row, kind, key))
    except _ERRORS:
        # An action can close or reconfigure its own window.
        pass


def mark_title(layout, context, identifier, name, source=None):
    if context is None or getattr(context, 'is_menu_search', False):
        return layout
    if source is None:
        source = runtime.source_token(context)
    if not source:
        return layout
    title = layout.row(align=True)
    title.context_string_set('axismeld_repeat_menu', identifier)
    title.context_string_set('axismeld_repeat_name', name)
    title.context_string_set('axismeld_repeat_token', source)
    return title


class WM_OT_axismeld_note_menu(Operator):
    """Internal completion notification from an actual menu button."""
    bl_idname = 'wm.axismeld_note_menu'
    bl_label = 'Remember Menu Selection'
    bl_options = {'INTERNAL'}
    identifier: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    source: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    action: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    def execute(self, context):
        try:
            group = _group(context, self.identifier, self.source)
            if not group:
                return {'CANCELLED'}
            action = self.action if self.action in panel_repeat.ACTIONS.get(self.identifier, ()) else None
            _save(group, self.identifier, action)
            return {'FINISHED'}
        except _ERRORS:
            return {'CANCELLED'}


class WM_OT_axismeld_repeat_menu(Operator):
    bl_idname = 'wm.axismeld_repeat_menu'
    bl_label = 'Repeat Last Menu Command'
    bl_options = {'INTERNAL'}
    identifier: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    source: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    def execute(self, context):
        directory = self.identifier
        try:
            group = _group(context, directory, self.source)
            if not group or context.window_manager.is_interface_locked:
                return {'CANCELLED'}
            record = _history.get((group, directory))
            if not record:
                self.report({'INFO'}, iface('No repeatable command in this menu yet.'))
                return {'CANCELLED'}
            if context.window.modal_operators:
                self.report({'INFO'}, iface('Finish the current action in the source view first.'))
                return {'CANCELLED'}
            if directory in panel_repeat.ACTIONS:
                source = runtime._from_token(context, self.source, True)
                if not source:
                    return {'CANCELLED'}
                with runtime._override(source):
                    reverse = panel_repeat.next_action(bpy.context, directory, record)
                    if not reverse:
                        self.report({'INFO'}, iface('This display setting is unavailable in the current viewport'))
                        return {'CANCELLED'}
                    result = panel_repeat.run(bpy.context, directory, record)
                if result == {'FINISHED'}:
                    _save(group, directory, reverse)
            else:
                owner, row, kind, key = record
                if (directory not in _ancestors().get(owner, (owner,)) or
                        not _route(context, owner, row, kind, key)):
                    return {'CANCELLED'}
                allowed, reason = runtime.available(context, kind, key, self.source)
                if not allowed:
                    self.report({'INFO'}, iface(reason or 'Unavailable in Blender'))
                    return {'CANCELLED'}
                result = runtime.run(context, kind, key, self.source)
                if result == {'FINISHED'}:
                    _save(group, owner, record)
            return {'FINISHED'} if 'RUNNING_MODAL' in result else result
        except _ERRORS:
            return {'CANCELLED'}


classes = (WM_OT_axismeld_note_menu, WM_OT_axismeld_repeat_menu)
