# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Assign an existing fixed action to one personal marking direction, without running it."""

from copy import deepcopy
from hashlib import sha256

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty

from axismeld import hotbox_runtime, marking_editor, shelf_config, zone_actions
from axismeld.marking_profile import CUSTOM, DIRECTIONS
from . import space_axismeld_layout as ui
from .space_axismeld_layout import _t


_HIDDEN = {'HIDDEN', 'SKIP_SAVE'}


def _action(item):
    from . import space_axismeld_shelf as shelf
    from axismeld.modeling_mesh import MESH_TOOL_IDS

    if isinstance(item, dict) and item.keys() - {'key', 'label', 'tip', 'icon', 'badge'}:
        return ''
    key = shelf_config.action(item)
    if key not in shelf._ALLOWED or shelf_config.popup(item):
        return ''
    if key.startswith('#'):
        node = shelf._COMMANDS.get(key)
        if (not node or node.get('kind') != 'command' or node.get('children') or
                any(node.get(k) for k in ('preset', 'params', 'kwargs', 'properties', 'action_key'))):
            return ''
        command = node.get('command')
    elif key in ui._TOOLS:
        command = shelf._binding_id(key)
        if not command:
            # A native Poly Build slot cannot stand in for AxisMeld Quad Draw.
            matches = [cmd for cmd, name in MESH_TOOL_IDS.items() if name == 'builtin.' + key]
            command = matches[0] if len(matches) == 1 else ''
    elif key == 'fit' and ui._PRIMITIVES[key][3] == 'view3d.view_selected':
        command = 'view.focus_selected'
    else:
        return ''
    actions = [action for action, target in zone_actions._TARGETS.items() if target == command]
    return actions[0] if len(actions) == 1 else ''


_MENU_INDEX = -2


def _menu_source(context, key):
    from axismeld import menubar_runtime
    from . import space_axismeld_menubar as bar

    if (not key.startswith('#') or key.endswith('.options') or
            context.area.type != 'TOPBAR' or not bar.enabled(context) or
            context.window.workspace != context.workspace or
            context.window.view_layer != context.view_layer or
            ui._hidden_bars(context) & ui._BAR_BITS['MAIN_MENU']):
        return None
    style = ui._top_menu_set(context)
    node = bar._NODES.get(key[1:])
    if (style == 'BLENDER' or not node or node['id'] != key[1:] or
            node.get('kind') != 'command' or not node.get('command') or
            node['command'].endswith('.options')):
        return None
    token = menubar_runtime.source_token(context)
    source = menubar_runtime._from_token(context, token, True)
    if source:
        return token, source.area.spaces.active.as_pointer(), style, node['command']
    return None


def _source(context, tab, index, key, *, check_disk=False):
    from . import space_axismeld_shelf as shelf

    if not context.window or not context.area or not ui.is_maya(context):
        return None
    if not tab and index == _MENU_INDEX:
        revision = _menu_source(context, key)
        if not revision:
            return None
        item = key
    elif tab:
        items = shelf.pages().get(tab, ())
        if (shelf._problem or tab != shelf.active(context) or not 0 <= index < len(items) or
                shelf_config.action(items[index]) != key):
            return None
        item = items[index]
        revision = shelf._revision_token()
        if check_disk:
            _, saved = shelf_config.load_snapshot(shelf.path(), shelf._DEFAULTS, shelf._ALLOWED)
            if saved != shelf._revision:
                return None
    else:
        if index != -1 or context.area.type != 'OUTLINER':
            return None
        if key not in ui.TOOLBOX.split():
            recent = ui._recent_item(ui._source(context))
            if not recent or ui._shelf_builtin_key(recent.idname) != key:
                return None
        item, revision = key, ''
    action = _action(item)
    if not action:
        return None
    stamp = (context.window.as_pointer(), context.screen.session_uid, context.workspace.session_uid,
             context.area.as_pointer(), context.scene.session_uid, tab, index, item, revision, action)
    return action, sha256(repr(stamp).encode('utf8')).hexdigest()


def _button(layout, context, tab, index, key):
    source = _source(context, tab, index, key)
    if source:
        row = layout.row()
        row.operator_context = 'INVOKE_DEFAULT'
        op = row.operator('axismeld.shelf_to_marking', icon='ADD', translate=False,
                          text=_t(context, 'Add to Personal Marking Menu…', '添加到个人标记菜单…'))
        op.tab, op.index, op.key, op.stamp = tab, index, key, source[1]


def draw(layout, context, tab, index, item):
    """Call at the start of _popup_commands, before its empty-popup return."""
    from . import space_axismeld_shelf as shelf

    items = shelf.pages().get(tab, ())
    if tab and 0 <= index < len(items) and items[index] == item and not shelf_config.popup(item):
        _button(layout, context, tab, index, shelf_config.action(item))


def draw_toolbox(layout, context, key):
    """Call in the existing axismeld_toolbox_add branch of _status_context."""
    if key and key == getattr(context, 'axismeld_toolbox_add', ''):
        _button(layout, context, '', -1, key)


def draw_menu(layout, context, key):
    """Only the original static button has a valid button_operator at draw time."""
    if (not isinstance(key, str) or not context.window or not context.area or
            not ui.is_maya(context) or getattr(context, 'is_menu_search', False)):
        return
    button = getattr(context, 'button_operator', None)
    if (getattr(button, 'axismeld_shelf_key', '') != key or
            getattr(button, 'axismeld_shelf_index', None) != -1 or
            getattr(button, 'kind', '') != 'command'):
        return
    source = _menu_source(context, key)
    if (source and getattr(button, 'token', '') == source[0] and
            getattr(button, 'key', '') == source[3]):
        _button(layout, context, '', _MENU_INDEX, key)


def _caption(action, menus, zh):
    if action in menus:
        return ('子菜单 · ' if zh else 'Submenu · ') + menus[action]['label']
    return marking_editor._choices('action', zh)[0].get(action, action or '')


def _switch_menu(self, context):
    self.direction = 'EMPTY'


class AXISMELD_OT_shelf_to_marking(bpy.types.Operator):
    bl_idname = 'axismeld.shelf_to_marking'
    bl_label = 'Add to Personal Marking Menu'
    bl_options = {'INTERNAL'}

    tab: StringProperty(options=_HIDDEN)
    index: IntProperty(default=-1, options=_HIDDEN)
    key: StringProperty(options=_HIDDEN)
    stamp: StringProperty(options=_HIDDEN)
    menu: EnumProperty(items=[(root, str(i), '') for i, root in enumerate(CUSTOM, 1)],
                       options={'SKIP_SAVE'}, update=_switch_menu)
    direction: EnumProperty(items=[('EMPTY', 'Choose Direction', '')] + [(d, d, '') for d in DIRECTIONS],
                            options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, props):
        return _t(context, 'Assign only the action. Do not run it or change the source button.',
                  '只分配操作，不执行命令，也不更改原按钮。')

    def _stale(self, context):
        self.report({'WARNING'}, _t(context, 'Source or menu changed. Reopen the button menu.',
                                   '来源或菜单配置已变化，请重新打开按钮菜单。'))
        return {'CANCELLED'}

    def invoke(self, context, event):
        source = _source(context, self.tab, self.index, self.key)
        if not source or source[1] != self.stamp:
            return self._stale(context)
        self._origin = source
        self._base = hotbox_runtime.marking_settings()
        self._storage = hotbox_runtime.settings_storage_note(context)
        self.menu, self.direction = CUSTOM[0], 'EMPTY'
        return context.window_manager.invoke_props_dialog(
            self, width=440, title=_t(context, 'Add to Personal Marking Menu', '添加到个人标记菜单'),
            confirm_text=_t(context, 'Apply', '应用'), translate=False)

    def draw(self, context):
        layout = self.layout
        zh = marking_editor._zh(context)
        menus = self._base['marking_menus']
        menu = menus[self.menu]
        action = self._origin[0]
        layout.label(text=('操作 · ' if zh else 'Action · ') + _caption(action, menus, zh), translate=False)
        if zone_actions._TARGETS[action].startswith('tool.mesh_'):
            layout.label(text='仅在网格编辑模式下切换工具。' if zh else 'Mesh Edit Mode only.',
                         translate=False, icon='INFO')
        row = layout.row(align=True)
        for i, root in enumerate(CUSTOM, 1):
            row.prop_enum(self, 'menu', root, text=('个人 ' if zh else 'Personal ') + str(i), translate=False)
        layout.label(text=menu['label'], translate=False)
        compass = layout.column(align=True)
        for directions in marking_editor._COMPASS:
            row = compass.row(align=True)
            for d in directions:
                if d:
                    label = marking_editor._DIRECTION_NAMES[d] if zh else d
                    row.prop_enum(self, 'direction', d, text=label, translate=False)
                else:
                    row.label(text='方向' if zh else 'Direction', translate=False)
        old = menu['actions'].get(self.direction)
        if self.direction == 'EMPTY':
            text = '请选择放置方向。' if zh else 'Choose a direction.'
        elif old == action:
            text = '该方向已有此操作，保留原标题。' if zh else 'Already assigned. Label retained.'
        elif old:
            text = ('将替换 · ' if zh else 'Replace · ') + _caption(old, menus, zh)
        else:
            text = '此方向为空。' if zh else 'Empty direction.'
        layout.label(text=text, translate=False)
        caption = menu.get('labels', {}).get(self.direction)
        if caption and old != action:
            layout.label(text=('将移除旧标题 · ' if zh else 'Remove old label · ') + caption,
                         translate=False, icon='INFO')
        layout.label(text=marking_editor._storage(context, zh), translate=False)

    def execute(self, context):
        if not hasattr(self, '_origin') or self.direction not in DIRECTIONS or self.menu not in CUSTOM:
            self.report({'WARNING'}, _t(context, 'Choose a direction first', '请先选择放置方向'))
            return {'CANCELLED'}
        try:
            if (_source(context, self.tab, self.index, self.key, check_disk=True) != self._origin or
                    hotbox_runtime.marking_settings() != self._base or
                    hotbox_runtime.settings_storage_note(context) != self._storage):
                return self._stale(context)
            candidate = deepcopy(self._base)
            menu = candidate['marking_menus'][self.menu]
            if menu['actions'][self.direction] == self._origin[0]:
                return {'CANCELLED'}
            menu['actions'][self.direction] = self._origin[0]
            if 'labels' in menu:
                menu['labels'].pop(self.direction, None)
                if not menu['labels']:
                    del menu['labels']
            hotbox_runtime.apply_marking(context, self._base, candidate)
        except (OSError, ValueError, RuntimeError, ReferenceError) as error:
            self.report({'ERROR'}, _t(context, 'Could not assign action. ', '无法分配操作。') + str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (AXISMELD_OT_shelf_to_marking,)
