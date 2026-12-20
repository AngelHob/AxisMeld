# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Assign a fixed action to a personal direction or lower list without running it."""

from copy import deepcopy
from hashlib import sha256

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty

from axismeld import hotbox_runtime, marking_editor, shelf_config, zone_actions
from axismeld.marking_profile import CUSTOM, DIRECTIONS, ROW_LIMIT
from . import space_axismeld_layout as ui
from .space_axismeld_layout import _t


_HIDDEN = {'HIDDEN', 'SKIP_SAVE'}
_BEFORE = tuple(f'BEFORE_{i}' for i in range(1, ROW_LIMIT + 1))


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
    return _unique_action(command)


def _unique_action(command):
    actions = [action for action, target in zone_actions._TARGETS.items() if target == command]
    return actions[0] if len(actions) == 1 else ''


_MENU_INDEX = -2
_PANEL_MENU = -3
_PANEL_BAR = -4
_OVERLAY = {'grid': 'display.grid', 'overlays': 'display.overlays', 'wire': 'display.wire_overlay'}


def _overlay_property(context, view, slot):
    if slot == 'grid':
        from axismeld.modeling_common_ops import viewport_grid_property
        return viewport_grid_property(view, context)
    return 'show_overlays' if slot == 'overlays' else 'show_wireframes'


def _panel_source(context, index, key):
    from axismeld import panel_icon_bar, panel_repeat, viewport_actions
    from . import space_axismeld_shelf as shelf

    if (context.area.type != 'VIEW_3D' or not ui.is_maya_panel(context) or
            context.window.workspace != context.workspace or context.window.view_layer != context.view_layer or
            getattr(context, 'is_menu_search', False)):
        return None
    token = panel_repeat.token(context)
    if not token:
        return None
    view = context.space_data
    state = ()
    if index == _PANEL_MENU:
        node = shelf._COMMANDS.get(key, {})
        command = node.get('command')
        if (not command or shelf._PANEL_KEYS.get(command) != key or node.get('children') or
                node.get('kind') not in {'command', 'pane_shelf'} or key.endswith('.options') or
                any(node.get(k) for k in ('preset', 'params', 'kwargs', 'properties', 'action_key')) or
                'value' in node):
            return None
    else:
        state = panel_icon_bar.state(context.workspace)
        if key in _OVERLAY:
            command = _OVERLAY[key]
            state += (_overlay_property(context, view, key),)
        elif key in viewport_actions.COMMANDS:
            command = key
        else:
            return None
    if command.endswith('.options'):
        return None
    action = _unique_action(command)
    if not action:
        return None
    return action, (token, view.as_pointer(), context.mode, view.shading.type, state, command)


def draw_panel(layout, context, menu, bar):
    # Only a button explicitly stamped by the panel may enter this path.
    if bool(menu) == bool(bar):
        return
    index, key = (_PANEL_MENU, menu) if menu else (_PANEL_BAR, bar)
    source = _panel_source(context, index, key)
    if not source:
        return
    token, _, _, _, state, command = source[1]
    button = getattr(context, 'button_operator', None)
    if bar in _OVERLAY:
        if (button is not None or getattr(context, 'button_pointer', None) != context.space_data.overlay or
                getattr(getattr(context, 'button_prop', None), 'identifier', '') != state[-1]):
            return
    elif button is None:
        return
    elif menu and button.bl_rna.identifier == 'AXISMELD_OT_m3_setting':
        if button.action != command:
            return
    elif (button.bl_rna.identifier != 'AXISMELD_OT_menubar_execute' or button.kind != 'command' or
          button.key != command or button.token != token or button.editor_subject or
          button.axismeld_shelf_key or button.axismeld_shelf_index != -1 or
          button.axismeld_toolkit_settings or button.axismeld_show_settings):
        return
    _button(layout, context, '', index, key)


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

    if not context.window or not context.area:
        return None
    panel = not tab and index in {_PANEL_MENU, _PANEL_BAR}
    if panel:
        source = _panel_source(context, index, key)
        if not source:
            return None
        action, revision = source
        item = key
    elif not ui.is_maya(context):
        return None
    elif not tab and index == _MENU_INDEX:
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
    if not panel:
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
    direction: EnumProperty(items=[('EMPTY', 'Choose Position', '')] + [(d, d, '') for d in DIRECTIONS] +
                            [('APPEND', 'Append', '')] +
                            [(key, str(i), 'Insert before this row / 在此行之前插入')
                             for i, key in enumerate(_BEFORE, 1)], options={'SKIP_SAVE'})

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

    def _candidate(self, position, zh):
        candidate = deepcopy(self._base)
        menus = candidate['marking_menus']
        menu = menus[self.menu]
        action = self._origin[0]
        if position in DIRECTIONS:
            if menu['actions'][position] == action:
                return None, ''
            menu['actions'][position] = action
            if 'labels' in menu:
                menu['labels'].pop(position, None)
                if not menu['labels']:
                    del menu['labels']
        else:
            rows = menu.setdefault('rows', [])
            for direction, current in menu['actions'].items():
                if current == action:
                    name = marking_editor._DIRECTION_NAMES[direction] if zh else direction
                    return None, (f'已在{name}方向，未重复添加。' if zh else f'Already assigned to {name}.')
            for i, row in enumerate(rows, 1):
                if row and row['action'] == action:
                    return None, (f'下方第 {i} 行已有此操作。' if zh else f'Already in lower row {i}.')
            if len(rows) >= ROW_LIMIT:
                return None, ('下方列表已满。' if zh else 'The lower list is full.')
            if position == 'APPEND':
                index = len(rows)
            elif position in _BEFORE[:len(rows)]:
                index = _BEFORE.index(position)
            else:
                return None, ('请选择有效位置。' if zh else 'Choose a valid position.')
            rows.insert(index, {'action': action})
        warning = marking_editor._link_message(menus, zh)
        return (None, warning) if warning else (candidate, '')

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
        rows = menu.get('rows', ())
        line = layout.row(align=True)
        line.label(text='下方列表 · 插在行前' if zh else 'Lower list · Before row', translate=False)
        choices = line.row(align=True)
        # All insertion positions have the same expansion cost.
        _, blocked = self._candidate('APPEND', zh)
        choices.enabled = not blocked
        for i, key in enumerate(_BEFORE[:len(rows)], 1):
            choices.prop_enum(self, 'direction', key, text=str(i), translate=False)
        choices.prop_enum(self, 'direction', 'APPEND', text='追加' if zh else 'Append', translate=False)
        if blocked:
            layout.label(text=blocked, icon='INFO', translate=False)
        old = menu['actions'].get(self.direction)
        if self.direction == 'EMPTY':
            text = '请选择方向或列表位置。' if zh else 'Choose a direction or list position.'
        elif self.direction == 'APPEND':
            text = f'追加为第 {len(rows) + 1} 行。' if zh else f'Append as row {len(rows) + 1}.'
        elif self.direction in _BEFORE[:len(rows)]:
            index = _BEFORE.index(self.direction)
            item = rows[index]
            name = '分隔线' if zh else 'Separator'
            if item:
                name = _caption(item['action'], menus, zh)
                if item.get('label'):
                    name = item['label'] + ' · ' + name
            text = (f'插入第 {index + 1} 行之前 · ' if zh else f'Insert before row {index + 1} · ') + name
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
        if not hasattr(self, '_origin') or self.direction == 'EMPTY' or self.menu not in CUSTOM:
            self.report({'WARNING'}, _t(context, 'Choose a direction or list position', '请选择方向或列表位置'))
            return {'CANCELLED'}
        try:
            if (_source(context, self.tab, self.index, self.key, check_disk=True) != self._origin or
                    hotbox_runtime.marking_settings() != self._base or
                    hotbox_runtime.settings_storage_note(context) != self._storage):
                return self._stale(context)
            candidate, warning = self._candidate(self.direction, marking_editor._zh(context))
            if candidate is None:
                if warning:
                    self.report({'WARNING'}, warning)
                return {'CANCELLED'}
            hotbox_runtime.apply_marking(context, self._base, candidate)
        except (OSError, ValueError, RuntimeError, ReferenceError) as error:
            self.report({'ERROR'}, _t(context, 'Could not assign action. ', '无法分配操作。') + str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (AXISMELD_OT_shelf_to_marking,)
