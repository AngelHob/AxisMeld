# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One private draft per dialog. Only the Apply button publishes assignments."""

from copy import deepcopy
from functools import lru_cache

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import hotbox_catalog, hotbox_runtime, hotbox_zones, translations
from .marking_profile import (CUSTOM, DIRECTIONS, MENU_LABELS, ROW_LIMIT, ZONES,
                              default_buttons, default_menus, link_error)


_BUTTONS = ('LEFTMOUSE', 'MIDDLEMOUSE', 'RIGHTMOUSE')
_ZONES = ('center', *ZONES)
_ZONE_NAMES = {
    'center': ('Center', '中心'), 'north': ('North', '北区'), 'east': ('East', '东区'),
    'south': ('South', '南区'), 'west': ('West', '西区'),
}
_BUILTINS = {
    'zone.north': ('Panel Layouts', '面板布局'), 'zone.east': ('Interface', '界面'),
    'zone.south': ('Editors', '编辑器'), 'zone.west': ('Selection Masks', '选择遮罩'),
    'views': ('Views', '视图'),
}
_COMPASS = (('NW', 'N', 'NE'), ('W', None, 'E'), ('SW', 'S', 'SE'))
_ASSIGN_TOOLS = (
    ('undo_assign', 'Undo', '撤回'),
    ('redo_assign', 'Redo', '重做'),
    ('revert_assign', 'As Opened', '恢复打开时分配'),
    ('default_assign', 'Factory Assignments', '恢复出厂分配'),
)
_ITEM_TOOLS = tuple((f'{verb}_item_{direction}', verb, direction)
                    for direction in DIRECTIONS for verb in ('copy', 'paste'))
_SWAPS = {**{f'swap_direction_{d}': (False, n) for n, d in enumerate(DIRECTIONS)},
          **{f'swap_row_{n}': (True, n) for n in range(ROW_LIMIT)}}
_ROW_TOOLS = {
    'copy': ('COPYDOWN', 'Copy Action / 复制操作'),
    'paste': ('PASTEDOWN', 'Paste Action / 粘贴操作'),
    'up': ('TRIA_UP', 'Move Up / 上移'),
    'down': ('TRIA_DOWN', 'Move Down / 下移'),
    'insert': ('ADD', 'Insert Above / 在上方插入'),
    'divider': ('REMOVE', 'Insert Separator Above / 在上方插入分隔线'),
    'delete': ('X', 'Remove Row / 移除此行'),
}
_PAGE_TOOLS = {
    'copy_ring': ('Copy Page / 复制整页',
                  'Copy directions and lower list / 复制八向与下方列表，仅在此对话框有效'),
    'paste_ring': ('Paste Page / 粘贴整页',
                   'Replace directions and lower list, keeping the page name / 替换八向与下方列表并保留本页名称'),
    'undo_ring': ('Undo Page Edit / 撤回本页修改', ''),
    'redo_ring': ('Redo Page Edit / 重做本页修改', ''),
}
_ORGANIZE = ('rotate_left', 'rotate_right', 'defaults', *_PAGE_TOOLS,
             *(f'copy_from_{i}' for i in range(1, len(CUSTOM) + 1)))
_DIRECTION_NAMES = dict(zip(('N', 'NE', 'E', 'SE', 'S', 'SW', 'W', 'NW'),
                            ('北', '东北', '东', '东南', '南', '西南', '西', '西北')))


def _zh(context):
    view = context.preferences.view
    return view.use_translate_interface and view.language.startswith('zh')


@lru_cache(maxsize=12)
def _choices(kind, chinese):
    # Non-suggestion searches are queried during redraw. Keep the immutable choice
    # lists separate from each dialog's private, editable names and assignments.
    entries = {None: ('留空' if chinese else 'Empty') if kind == 'action' else
               ('禁用' if chinese else 'Disabled')}
    if kind == 'action':
        # Only the fixed slot number participates in search and history, never a draft name.
        for i, key in enumerate(CUSTOM, 1):
            entries[key] = ('子菜单 · 个人 ' if chinese else 'Submenu · Personal ') + str(i)
        source = hotbox_zones.action_labels().items()
    elif kind == 'row':
        entries.clear()
        source = ((key, label) for key, label in hotbox_zones.action_labels().items()
                  if key in hotbox_zones.PARENTS and key not in CUSTOM)
    elif kind == 'center':
        source = (*hotbox_catalog.center_menu_choices(), *hotbox_catalog.registered_menu_choices())
    else:
        source = ()
    for key, label in source:
        if key and key != 'none' and key not in entries:
            entries[key] = translations.iface(label, 'AxisMeld') if chinese else label
    if kind not in {'action', 'row'}:
        for key, names in _BUILTINS.items():
            entries[key] = names[int(chinese)]
        for i, key in enumerate(CUSTOM, 1):
            entries[key] = ('个人菜单 ' if chinese else 'Personal ') + str(i)
    names, lookup, choices = {}, {}, []
    for key, label in entries.items():
        name = label or key
        if name in lookup:
            name = f'{name} ({key})'
        names[key] = name
        lookup[name] = key
        choices.append((name, key or ''))
    return names, lookup, tuple(choices)


def _search(kind):
    def search(_self, context, _text):
        return _choices(kind, _zh(context))[2]
    return search


def _copyable(key):
    return bool(key and (key in CUSTOM or key in hotbox_zones.PARENTS))


def _link_message(menus, zh):
    error = link_error(menus)
    if error == 'cycle':
        return '子菜单不能指向自身或形成循环。请更换或清空引用。' if zh else (
            'A submenu links back to itself. Change or clear a link.')
    if error:
        return '菜单展开后超出容量，请减少引用或列表行。' if zh else (
            'Expanded menus exceed capacity. Remove links or list rows.')
    return ''


def _row_values(entry, zh):
    names = _choices('row', zh)[0]
    return tuple(None if row is None else (names[row['action']], row.get('label', ''))
                 for row in entry.get('rows', ()))


def _row_data(rows, i, zh):
    lookup = _choices('row', zh)[1]
    result = []
    for n, row in enumerate(rows, 1):
        if row is None:
            result.append(None)
            continue
        action = lookup.get(row[0])
        if not action:
            raise ValueError(f'个人菜单 {i} 第 {n} 行需选择操作。' if zh else
                             f'Personal {i}, row {n}: choose a listed action.')
        label = row[1].strip()
        if label and (len(label) > 24 or not label.isprintable()):
            raise ValueError(f'个人菜单 {i} 第 {n} 行标题限 24 个可显示字符。' if zh else
                             f'Personal {i}, row {n}: use up to 24 printable characters.')
        result.append({'action': action, **({'label': label} if label else {})})
    return result


def _copied_row(i, n, row, zh):
    if row is None:
        return None
    key = _choices('row', zh)[1].get(row[0])
    return (i, n + 1, key, row[1]) if key and key in _choices('action', zh)[0] else None


def _pasted_rows(rows, n, copied, zh):
    if not copied or not 0 <= n <= len(rows):
        return None
    key, caption = copied[2:]
    action = _choices('row', zh)[0].get(key)
    if not action or key in CUSTOM:
        return None
    append = n == len(rows)
    if (append and len(rows) >= ROW_LIMIT) or (not append and rows[n] is None):
        return None
    # Only append checks the entire list. Replacing a slot must never compact the draft.
    compare = rows if append else (rows[n],)
    if any(row and row[0] == action and row[1].strip() == caption.strip() for row in compare):
        return None
    return rows[:n] + ((action, caption),) + rows[n + 1:]


def _copy_source(copied, zh):
    page, slot = copied[:2]
    if isinstance(slot, int):
        slot = f'行 {slot}' if zh else f'Row {slot}'
    elif zh:
        slot = _DIRECTION_NAMES[slot]
    return f'{page} · {slot}'



def _changed_rows(rows, verb, n):
    # None marks a separator. A blank action is an unfinished draft, never a separator.
    if verb in {'insert', 'divider'}:
        if len(rows) >= ROW_LIMIT:
            return None
        row = None if verb == 'divider' else ('', '')
        result = rows[:n] + (row,) + rows[n:]
    elif verb == 'delete':
        result = []
        for j, row in enumerate(rows):
            if j != n and (row is not None or (result and result[-1] is not None)):
                result.append(row)
        if result and result[-1] is None:
            result.pop()
        return tuple(result)
    else:
        other = n + (-1 if verb == 'up' else 1)
        if not 0 <= other < len(rows):
            return None
        result = list(rows)
        result[n], result[other] = result[other], result[n]
    if (result[0] is None or result[-1] is None or
            any(a is b is None for a, b in zip(result, result[1:]))):
        return None
    return tuple(result)


def _assignment_fields(settings):
    for zone in _ZONES:
        center = zone == 'center'
        values = settings['center_buttons' if center else 'zone_buttons']
        for button in _BUTTONS:
            key = button if center else zone + '.' + button
            yield zone + '_' + button, 'center' if center else 'zone', values, key


def _fields(settings):
    yield from _assignment_fields(settings)
    for i, menu in enumerate(CUSTOM, 1):
        actions = settings['marking_menus'][menu]['actions']
        for direction in DIRECTIONS:
            yield f'item_{i}_{direction}', 'action', actions, direction


def _direct_key(context, i, zh, warnings=None):
    from .commands import PRESET_NAME
    from .hotkey_keyboard import binding_command
    from .profiles import KEY_TYPES

    configs = context.window_manager.keyconfigs
    if getattr(configs.active, 'name', None) != PRESET_NAME or not configs.user:
        return '快捷键 · 需要 Maya 键位预设' if zh else 'Shortcut · Requires the Maya keymap'

    key = f'hotbox.personal_{i}'
    keys = []
    for km in configs.user.keymaps:
        if (km.name != '3D View' or km.is_modal or km.space_type != 'VIEW_3D' or
                km.region_type != 'WINDOW'):
            continue
        for item in km.keymap_items:
            if (not item.active or item.idname != 'wm.axismeld_command' or
                    item.type not in KEY_TYPES or item.type.endswith('MOUSE') or
                    item.value not in {'PRESS', 'ANY'} or item.key_modifier != 'NONE'):
                continue
            command = binding_command(km, item)
            if command and command.id == key:
                chord = item.to_string() or item.type
                if chord not in keys:
                    keys.append(chord)
    if keys:
        if warnings is not None:
            from .keymap import live_conflicts
            for chord, owner, source, peer, _, _ in live_conflicts(configs):
                if key in (owner, peer):
                    other = peer if key == owner else owner
                    warnings.append(f'{chord} · {other}')
        suffix = f'  +{len(keys) - 2}' if len(keys) > 2 else ''
        return ('直接快捷键  ' if zh else 'Direct shortcut  ') + '  /  '.join(keys[:2]) + suffix

    # Keymap search resolves the fixed command label, never the editable ring name.
    name = MENU_LABELS[CUSTOM[i - 1]]
    if zh:
        return '未绑定 · 在键位映射中按名称查找“' + translations.iface(name, 'Operator') + '”'
    return f'Unbound · Search Keymap by name: {name}'


def _storage(context, zh):
    note = hotbox_runtime.settings_storage_note(context)
    if note.startswith('User settings: '):
        path = note.removeprefix('User settings: ')
        if len(path) > 59:
            path = path[:3] + '…' + path[-55:]
        return ('用户配置  ' if zh else 'User settings  ') + path
    if zh and note.startswith('Session only'):
        return '仅本次会话有效，已关闭文件覆盖。'
    if zh and note == 'No configuration directory':
        return '无可用配置目录'
    return note


class WM_OT_axismeld_marking_editor(bpy.types.Operator):
    bl_idname = 'wm.axismeld_marking_editor'
    bl_label = 'Marking Menu Editor'
    bl_options = {'INTERNAL'}

    page: EnumProperty(items=[('ASSIGN', 'Assignments', '')] +
                       [(str(i), f'Personal {i}', '') for i in range(1, len(CUSTOM) + 1)],
                       default='ASSIGN', options={'SKIP_SAVE'})
    rmb_popups: BoolProperty(options={'SKIP_SAVE'})
    edit_shortcut: BoolProperty(options={'SKIP_SAVE'})
    edit_labels: BoolProperty(options={'SKIP_SAVE'})
    lower_list: BoolProperty(options={'SKIP_SAVE'})
    append_row: BoolProperty(options={'SKIP_SAVE'})
    append_paste: BoolProperty(
        name='Paste at End / 粘贴到末尾',
        description='Append a new action and label once / 追加操作和标题，跳过已存在的相同项',
        options={'SKIP_SAVE'})

    def invoke(self, context, event):
        zh = self._chinese = _zh(context)
        self._base = hotbox_runtime.marking_settings()
        self._draft = deepcopy(self._base)
        self._draft.setdefault('zone_buttons', default_buttons())
        self._draft.setdefault('marking_menus', default_menus())
        self._shortcut_page = self.page = 'ASSIGN'
        self.edit_shortcut = False
        self.edit_labels = False
        self.lower_list = False
        self._separators = {}
        self.rmb_popups = self._draft.get('center_rmb_popups', False)
        for i, menu in enumerate(CUSTOM, 1):
            entry = self._draft['marking_menus'][menu]
            setattr(self, f'label_{i}', entry['label'])
            try:
                self._set_rows(i, _row_values(entry, zh))
            except KeyError:
                self.report({'WARNING'}, '无法识别列表操作。' if zh else 'Unknown list action.')
                return {'CANCELLED'}
            for direction in DIRECTIONS:
                setattr(self, f'caption_{i}_{direction}', entry.get('labels', {}).get(direction, ''))
        for prop, kind, values, key in _fields(self._draft):
            names = _choices(kind, zh)[0]
            if values[key] not in names:
                # Never silently replace an unavailable legacy binding with None.
                self.report({'WARNING'}, ('无法识别原菜单或操作，配置未更改。' if zh else
                                         'Unknown existing binding. Settings left unchanged.'))
                return {'CANCELLED'}
            setattr(self, prop, names[values[key]])
        # Preserve masked assignments as well as the priority switch itself.
        defaults = hotbox_runtime.DEFAULT_SETTINGS
        self._assignment_props = tuple(prop for prop, *_ in _assignment_fields(defaults)) + ('rmb_popups',)
        self._factory = tuple(_choices(kind, zh)[0][values[key]]
                              for _, kind, values, key in _assignment_fields(defaults)) + (
                                  defaults['center_rmb_popups'],)
        self._initial = self._assignment_snapshot()
        self._past, self._future = [self._initial], []
        for prop, _, _ in _ASSIGN_TOOLS:
            setattr(self, prop, False)
        self._history = {i: [self._snapshot(i)] for i in range(1, len(CUSTOM) + 1)}
        self._opened = {i: entries[0] for i, entries in self._history.items()}
        self._redo = {i: [] for i in self._history}
        self._swap_source = None
        self._copied_ring = None
        self._page_warning = ''
        self._copied_item = None
        for prop, _, _ in _ITEM_TOOLS:
            setattr(self, prop, False)
        for action in (*_ORGANIZE, *_SWAPS):
            setattr(self, action, False)
        return context.window_manager.invoke_props_dialog(
            self, width=600, title='标记菜单编辑器' if zh else 'Marking Menu Editor',
            confirm_text='应用' if zh else 'Apply', translate=False)

    def _assignment_snapshot(self):
        return tuple(getattr(self, prop) for prop in self._assignment_props)

    def _remember_assignments(self, values):
        if self._past[-1] != values:
            self._past.append(values)
            del self._past[:-17]
            self._future.clear()

    def _edit_assignments(self, prop):
        if prop == 'undo_assign':
            if len(self._past) < 2:
                return
            self._future.append(self._past.pop())
        elif prop == 'redo_assign':
            if not self._future:
                return
            self._past.append(self._future.pop())
        elif prop in {'revert_assign', 'default_assign'}:
            self._remember_assignments(self._initial if prop == 'revert_assign' else self._factory)
        for field, value in zip(self._assignment_props, self._past[-1]):
            setattr(self, field, value)

    def _set_rows(self, i, rows):
        self._separators[i] = tuple(row is None for row in rows)
        for n, row in enumerate(rows):
            action, caption = row or ('', '')
            setattr(self, f'row_action_{i}_{n}', action)
            setattr(self, f'row_label_{i}_{n}', caption)

    def _snapshot(self, i):
        return (getattr(self, f'label_{i}'),
                tuple((getattr(self, f'item_{i}_{d}'), getattr(self, f'caption_{i}_{d}'))
                      for d in DIRECTIONS),
                tuple(None if divider else (getattr(self, f'row_action_{i}_{n}'),
                                            getattr(self, f'row_label_{i}_{n}'))
                      for n, divider in enumerate(self._separators[i])))

    def _search_changes(self, i):
        # Only a manual search replaces an action without supplying a new caption.
        # Paste, rotation and undo have already recorded both fields together.
        previous = self._history[i][-1][1]
        for direction, (action, _) in zip(DIRECTIONS, previous):
            if getattr(self, f'item_{i}_{direction}') != action:
                setattr(self, f'caption_{i}_{direction}', '')
        for n, row in enumerate(self._history[i][-1][2]):
            if row is not None and getattr(self, f'row_action_{i}_{n}') != row[0]:
                setattr(self, f'row_label_{i}_{n}', '')
        self._remember(i)

    def _remember(self, i):
        history = self._history[i]
        current = self._snapshot(i)
        if history[-1] != current:
            history.append(current)
            del history[:-17]
            self._redo[i].clear()

    def _ring_warning(self, replace=None, values=()):
        # Check a proposed paste against the live draft links, not the saved profile.
        lookup = _choices('action', self._chinese)[1]
        menus = {}
        for i, key in enumerate(CUSTOM, 1):
            items, rows = values if i == replace else self._snapshot(i)[1:]
            menus[key] = {'actions': {d: lookup.get(label)
                                      for d, (label, _) in zip(DIRECTIONS, items)}}
            if rows:
                try:
                    menus[key]['rows'] = _row_data(rows, i, self._chinese)
                except ValueError as error:
                    return str(error)
        return _link_message(menus, self._chinese)

    def _copy_ring(self, i, values):
        zh = self._chinese
        lookup = _choices('action', zh)[1]
        if any(label and label not in lookup for label, _ in values):
            self._page_warning = '请先从列表中选择操作。' if zh else 'Choose listed actions before copying.'
            return
        if not any(lookup.get(label) for label, _ in values):
            self._page_warning = '请至少保留一个操作。' if zh else 'Assign an action before copying.'
            return
        rows = self._snapshot(i)[2]
        try:
            _row_data(rows, i, zh)
        except ValueError as error:
            self._page_warning = str(error)
            return
        # Frozen search choices keep the same identifiers throughout this dialog.
        # Empty slots overwrite destination captions as well as actions.
        self._copied_ring = (i, (tuple((label, caption if lookup.get(label) else '')
                                       for label, caption in values), rows))

    def _organize(self, i, action):
        history = self._history[i]
        name, values, rows = history[-1]
        if action == 'undo_ring':
            if len(history) < 2:
                return
            self._redo[i].append(history.pop())
            name, values, rows = history[-1]
        elif action == 'redo_ring':
            if not self._redo[i]:
                return
            history.append(self._redo[i].pop())
            name, values, rows = history[-1]
        elif action == 'copy_ring':
            self._copy_ring(i, values)
            return
        elif action == 'paste_ring':
            if not self._copied_ring or self._copied_ring[0] == i:
                return
            values, rows = self._copied_ring[1]
            self._page_warning = self._ring_warning(i, (values, rows))
            if self._page_warning:
                return
        elif action == 'defaults':
            template = default_menus()[CUSTOM[i - 1]]
            labels = _choices('action', self._chinese)[0]
            name = template['label']
            rows = _row_values(template, self._chinese)
            values = tuple((labels[template['actions'][d]], template.get('labels', {}).get(d, ''))
                           for d in DIRECTIONS)
        elif action.startswith('copy_from_'):
            name, values, rows = self._snapshot(int(action.removeprefix('copy_from_')))
        else:
            # DIRECTIONS runs clockwise from north, including empty positions.
            step = 1 if action == 'rotate_left' else -1
            values = values[step:] + values[:step]
        self._set_rows(i, rows)
        setattr(self, f'label_{i}', name)
        for direction, (value, caption) in zip(DIRECTIONS, values):
            setattr(self, f'item_{i}_{direction}', value)
            setattr(self, f'caption_{i}_{direction}', caption)
        self._remember(i)

    def _edit_item(self, i, verb, direction):
        names, lookup, _ = _choices('action', self._chinese)
        field = f'item_{i}_{direction}'
        current = lookup.get(getattr(self, field))
        if verb == 'copy':
            if _copyable(current):
                # Snapshot the command, not a live reference to the source slot.
                self._copied_item = (i, direction, current, getattr(self, f'caption_{i}_{direction}'))
        elif verb == 'paste' and self._copied_item:
            key, caption = self._copied_item[2:]
            if key in names and _copyable(key):
                setattr(self, field, names[key])
                setattr(self, f'caption_{i}_{direction}', caption)
                self._remember(i)

    def _swap(self, i, lower, index):
        source, self._swap_source = self._swap_source, None
        if lower != self.lower_list:
            return
        snapshot = self._snapshot(i)
        items = list(snapshot[2 if lower else 1])
        if index >= len(items) or items[index] is None:
            return
        if not source or source[:2] != (i, lower) or source[3] != snapshot:
            self._swap_source = (i, lower, index, snapshot)
            return
        other = source[2]
        if index == other:
            return
        items[index], items[other] = items[other], items[index]
        if lower:
            self._set_rows(i, items)
        else:
            for n in (index, other):
                direction = DIRECTIONS[n]
                setattr(self, f'item_{i}_{direction}', items[n][0])
                setattr(self, f'caption_{i}_{direction}', items[n][1])
        self._remember(i)

    def check(self, context):
        if not hasattr(self, '_history'):
            return True
        self._page_warning = ''
        # A request on one page must never open the shortcut of a different ring.
        if self._shortcut_page != self.page:
            self._shortcut_page = self.page
            self.edit_shortcut = False
        # The popup check also runs after text/search edits and page changes.
        self._remember_assignments(self._assignment_snapshot())
        for prop, _, _ in _ASSIGN_TOOLS:
            if getattr(self, prop):
                setattr(self, prop, False)
                if self.page == 'ASSIGN':
                    self._edit_assignments(prop)
        for i in self._history:
            self._search_changes(i)
        # Native drag stages two buttons in one check. A click stages only one.
        swaps = [prop for prop in _SWAPS if getattr(self, prop)]
        for prop in swaps:
            setattr(self, prop, False)
        if len(swaps) != 1:
            self._swap_source = None
        if swaps:
            if self.page != 'ASSIGN' and len(swaps) <= 2:
                i = int(self.page)
                rows = self._separators[i]
                slots = [_SWAPS[prop] for prop in swaps]
                if all(lower == self.lower_list and
                       (not lower or (index < len(rows) and not rows[index])) for lower, index in slots):
                    for lower, index in slots:
                        self._swap(i, lower, index)
            return True
        if self.page != 'ASSIGN' and self.lower_list:
            i = int(self.page)
            rows = self._history[i][-1][2]
            for n in range(len(rows) + 1):
                for verb in (_ROW_TOOLS if n < len(rows) else ('insert', 'paste')):
                    prop = (f'row_{verb}_{n}' if n < len(rows) else
                            'append_paste' if verb == 'paste' else 'append_row')
                    if getattr(self, prop):
                        setattr(self, prop, False)
                        if verb == 'copy':
                            copied = _copied_row(i, n, rows[n], self._chinese)
                            if copied:
                                self._copied_item = copied
                            return True
                        updated = (_pasted_rows(rows, n, self._copied_item, self._chinese)
                                   if verb == 'paste' else _changed_rows(rows, verb, n))
                        if updated is not None:
                            self._set_rows(i, updated)
                            self._remember(i)
                        return True
        for prop, verb, direction in _ITEM_TOOLS:
            if getattr(self, prop):
                setattr(self, prop, False)
                if self.page != 'ASSIGN':
                    self._edit_item(int(self.page), verb, direction)
        for action in _ORGANIZE:
            if getattr(self, action):
                setattr(self, action, False)
                if self.page != 'ASSIGN':
                    self._organize(int(self.page), action)
        return True

    def draw(self, context):
        layout, zh = self.layout, self._chinese
        tabs = layout.row(align=True)
        tabs.prop_enum(self, 'page', 'ASSIGN', text='区域分配' if zh else 'Assignments', translate=False)
        for i in range(1, len(CUSTOM) + 1):
            tabs.prop_enum(self, 'page', str(i), text=('个人 ' if zh else 'Personal ') + str(i), translate=False)
        files = tabs.row(align=True)
        files.ui_units_x = 1.45
        dirty = (self._initial != self._assignment_snapshot() or
                 any(self._snapshot(i) != opened for i, opened in self._opened.items()))
        files.enabled = not dirty
        files.menu('AXISMELD_MT_marking_files', text='', icon='FILE_FOLDER')
        if self.page == 'ASSIGN':
            self._assignments(layout, zh)
        else:
            self._ring(layout, context, int(self.page), zh)
        layout.separator()
        # Give users a chance to correct links before Apply closes the dialog.
        warning = self._page_warning or self._ring_warning()
        hint = (('请先应用修改，再从文件菜单导入或导出。' if zh else
                 'Apply changes before importing or exporting from the file menu.')
                if dirty else _storage(context, zh))
        if self._swap_source:
            _, lower, n, _ = self._swap_source
            name = str(n + 1) if lower else (_DIRECTION_NAMES[DIRECTIONS[n]] if zh else DIRECTIONS[n])
            hint = (f'已选 {name}，点另一项的双箭头换位，再点当前项取消。' if zh else
                    f'Selected {name}. Click another swap icon to exchange, or the same one to cancel.')
        layout.label(text=warning or hint, icon='ERROR' if warning else 'INFO', translate=False)

    def _assignments(self, layout, zh):
        grid = layout.split(factor=0.14)
        names = grid.column()
        names.label(text='')
        for zone in _ZONES:
            names.label(text=_ZONE_NAMES[zone][int(zh)], translate=False)
        columns = grid.row()
        for button, title in zip(_BUTTONS, (('左键', '中键', '右键') if zh else ('Left', 'Middle', 'Right'))):
            col = columns.column()
            col.label(text=title, translate=False)
            for zone in _ZONES:
                cell = col.row()
                cell.enabled = not (zone == 'center' and button == 'RIGHTMOUSE' and self.rmb_popups)
                cell.prop(self, zone + '_' + button, text='')
        layout.prop(self, 'rmb_popups', text=('中心右键优先弹出菜单集，保留原分配' if zh else
                                            'Center RMB popups override the saved right-button assignment'),
                    translate=False)
        tools = layout.row(align=True)
        active = (len(self._past) > 1, bool(self._future),
                  self._past[-1] != self._initial, self._past[-1] != self._factory)
        for (prop, en, cn), enabled in zip(_ASSIGN_TOOLS, active):
            cell = tools.row(align=True)
            cell.enabled = enabled
            cell.prop(self, prop, text=cn if zh else en, translate=False, toggle=True)
        replaced = sum(old != new and old not in ('', _choices(kind, zh)[0][None])
                       for old, new, (_, kind, _, _) in zip(
                           self._initial, self._assignment_snapshot(), _assignment_fields(self._draft)))
        if replaced:
            layout.label(text=(f'应用后将替换 {replaced} 个已有鼠标分配。' if zh else
                               f'Apply will replace {replaced} existing mouse assignments.'),
                         icon='INFO', translate=False)
        legend = layout.grid_flow(columns=2, even_columns=True)
        for i in range(1, len(CUSTOM) + 1):
            legend.label(text=f'{i}    ' + getattr(self, f'label_{i}'), translate=False)

    def _bindings(self, i, zh):
        groups = []
        for zone in _ZONES:
            center = zone == 'center'
            lookup = _choices('center' if center else 'zone', zh)[1]
            buttons = []
            for button, short in zip(_BUTTONS, '左中右' if zh else 'LMR'):
                if lookup.get(getattr(self, zone + '_' + button)) != CUSTOM[i - 1]:
                    continue
                masked = (center and button == 'RIGHTMOUSE' and self.rmb_popups) or (
                    not center and self._draft['style'] == 'center')
                buttons.append(short + ('*' if masked else ''))
            if buttons:
                groups.append(_ZONE_NAMES[zone][int(zh)] + ' ' + ''.join(buttons))
        if not groups:
            return '热盒区域未分配 · 在区域分配页选择此菜单' if zh else 'No hotbox zones · Choose this menu in Assignments'
        return ('热盒区域  ' if zh else 'Hotbox zones  ') + '    '.join(groups)

    def _list(self, layout, i, zh):
        rows = self._snapshot(i)[2]
        column = layout.column(align=True)
        for n, item in enumerate(rows):
            line = column.row(align=True)
            if item is None:
                line.label(text='────────  分隔线  ────────' if zh else '────────  Separator  ────────',
                           translate=False)
            else:
                action, label = item
                line.prop(self, f'row_action_{i}_{n}', text=str(n + 1),
                          placeholder='搜索操作' if zh else 'Search actions', translate=False)
                if self.edit_labels:
                    line.prop(self, f'row_label_{i}_{n}', text='', placeholder=action, translate=False)
                elif label.strip():
                    line.label(text=label.strip(), translate=False)
                selected = self._swap_source and self._swap_source[2] == n
                line.prop(self, f'swap_row_{n}', text='', icon='CHECKMARK' if selected else 'ARROW_LEFTRIGHT',
                          toggle=True)
            for verb, (icon, _) in _ROW_TOOLS.items():
                cell = line.row(align=True)
                if verb == 'copy':
                    cell.enabled = _copied_row(i, n, item, zh) is not None
                elif verb == 'paste':
                    cell.enabled = _pasted_rows(rows, n, self._copied_item, zh) is not None
                else:
                    cell.enabled = _changed_rows(rows, verb, n) is not None
                cell.prop(self, f'row_{verb}_{n}', text='', icon=icon, toggle=True)
        add = column.row(align=True)
        add.enabled = len(rows) < ROW_LIMIT
        add.prop(self, 'append_row', text=('追加操作' if zh else 'Append Action') + f'  {len(rows)}/{ROW_LIMIT}',
                 icon='ADD', toggle=True, translate=False)
        copied = self._copied_item
        if copied and copied[2] in _choices('row', zh)[0]:
            paste = add.row(align=True)
            paste.enabled = _pasted_rows(rows, len(rows), copied, zh) is not None
            label = copied[3].strip() or _choices('row', zh)[0][copied[2]]
            text = ('粘贴到末尾' if zh else 'Paste at End') + ' · ' + label
            paste.prop(self, 'append_paste', text=text, icon='PASTEDOWN', toggle=True, translate=False)

    def _ring(self, layout, context, i, zh):
        title = layout.split(factor=0.52, align=True)
        title.prop(self, f'label_{i}', text='名称' if zh else 'Name', translate=False)
        options = title.row(align=True)
        options.prop(self, 'lower_list', text='下方列表' if zh else 'Lower List',
                     icon='PRESET', translate=False, toggle=True)
        options.prop(self, 'edit_labels', text='自定义标题' if zh else 'Custom Labels', translate=False, toggle=True)
        from .commands import PRESET_NAME
        keys = layout.row(align=True)
        conflicts = []
        keys.label(text=_direct_key(context, i, zh, conflicts), translate=False)
        if conflicts:
            layout.label(text=('快捷键可能冲突 · ' if zh else 'Potential shortcut conflict · ') + conflicts[0],
                         icon='ERROR', translate=False)
        if getattr(context.window_manager.keyconfigs.active, 'name', '') == PRESET_NAME:
            keys.prop(self, 'edit_shortcut', text='应用后编辑快捷键' if zh else 'Edit Shortcut on Apply',
                      translate=False, toggle=True, icon='KEYINGSET')
        bindings = self._bindings(i, zh)
        layout.label(text=bindings, translate=False)
        if '*' in bindings:
            layout.label(text='* 分配已保留，当前仅中心模式或中心右键优先使其暂不可用。' if zh else
                         '* Saved but inactive due to Center Only or Center RMB popups.', translate=False)
        tools = layout.row(align=True)
        copy = tools.row(align=True)
        copy.label(text='含名复制自' if zh else 'Copy name + items from', translate=False)
        for source in range(1, len(CUSTOM) + 1):
            cell = copy.row(align=True)
            cell.enabled = source != i
            cell.prop(self, f'copy_from_{source}', text=str(source), toggle=True, translate=False)
        tools.separator()
        for prop, en, cn in (('rotate_left', 'Left 45°', '左转 45°'),
                             ('rotate_right', 'Right 45°', '右转 45°'),
                             ('defaults', 'Defaults', '本页默认')):
            if not self.lower_list or prop == 'defaults':
                tools.prop(self, prop, text=cn if zh else en, toggle=True, translate=False)
        tools.separator()
        source, values = self._copied_ring or (None, ())
        for prop, text, icon, enabled in (
                ('undo_ring', '撤回' if zh else 'Undo', 'NONE', len(self._history[i]) > 1),
                ('redo_ring', '重做' if zh else 'Redo', 'NONE', bool(self._redo[i])),
                ('copy_ring', '', 'COPYDOWN', True),
                ('paste_ring', str(source or ''), 'PASTEDOWN',
                 source not in {None, i} and values != self._history[i][-1][1:])):
            cell = tools.row(align=True)
            cell.enabled = enabled
            cell.prop(self, prop, text=text, icon=icon, toggle=True, translate=False)
        if self.lower_list:
            self._list(layout, i, zh)
            return
        names, lookup, _ = _choices('action', zh)
        copied = self._copied_item
        grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, even_rows=True)
        for row in _COMPASS:
            for direction in row:
                cell = grid.column(align=True)
                if direction is None:
                    cell.alignment = 'CENTER'
                    if copied:
                        key, copied_label = copied[2:]
                        caption = ('已复制 ' if zh else 'Copied ') + _copy_source(copied, zh)
                        cell.label(text=caption, translate=False)
                        cell.label(text=copied_label.strip() or names[key], translate=False)
                    else:
                        cell.label(text=('个人菜单 ' if zh else 'Personal ') + str(i), translate=False)
                else:
                    field = f'item_{i}_{direction}'
                    current = lookup.get(getattr(self, field))
                    linked = current in CUSTOM
                    target = names.get(current, '')
                    if linked:
                        index = CUSTOM.index(current) + 1
                        target = getattr(self, f'label_{index}').strip() or target
                    header = cell.row(align=True)
                    compass = _DIRECTION_NAMES[direction] if zh else direction
                    prop = f'caption_{i}_{direction}'
                    caption = getattr(self, prop)
                    if self.edit_labels:
                        header.label(text=compass, translate=False)
                        editor = header.row(align=True)
                        editor.enabled = bool(current)
                        editor.prop(self, prop, text='', placeholder=target, translate=False)
                    else:
                        text = f'{compass} · {caption.strip()}' if caption.strip() and current else compass
                        header.label(text=text, translate=False)
                    selected = self._swap_source and self._swap_source[2] == DIRECTIONS.index(direction)
                    header.prop(self, f'swap_direction_{direction}', text='',
                                icon='CHECKMARK' if selected else 'ARROW_LEFTRIGHT', toggle=True)
                    copy_button = header.row(align=True)
                    copy_button.enabled = _copyable(current)
                    copy_button.prop(self, f'copy_item_{direction}', text='', icon='COPYDOWN', toggle=True)
                    paste_button = header.row(align=True)
                    paste_button.enabled = bool(copied and copied[2:] != (current, caption))
                    paste_button.prop(self, f'paste_item_{direction}', text='', icon='PASTEDOWN', toggle=True)
                    cell.prop(self, field, text='')
                    if linked:
                        cell.label(text=target, icon='TRIA_RIGHT', translate=False)
        if self.edit_labels:
            layout.label(text=('标题最多 24 个字符，留空沿用操作名称。更换操作会清除原标题。' if zh else
                               'Up to 24 characters. Blank uses the action name. Changing actions clears the label.'),
                         translate=False)
            return
        layout.label(text=('点击搜索操作，选择“留空”清除方向。每套至少保留一个操作。' if zh else
                           'Search for an action or choose Empty. Keep at least one action per menu.'),
                     translate=False)

    def execute(self, context):
        if not hasattr(self, '_base'):
            return {'CANCELLED'}
        zh = self._chinese
        candidate = deepcopy(self._draft)
        candidate['center_rmb_popups'] = self.rmb_popups
        try:
            for prop, kind, values, key in _fields(candidate):
                label = getattr(self, prop)
                lookup = _choices(kind, zh)[1]
                if label and label not in lookup:
                    raise ValueError('请选择列表中的项目。' if zh else 'Choose a listed item.')
                values[key] = lookup[label] if label else None
            for i, menu in enumerate(CUSTOM, 1):
                entry = candidate['marking_menus'][menu]
                name = getattr(self, f'label_{i}').strip()
                if not 1 <= len(name) <= 32 or not name.isprintable():
                    raise ValueError(f'个人菜单 {i} 需填写 1–32 个可显示字符。' if zh else
                                     f'Personal {i} needs 1–32 printable characters.')
                if not any(entry['actions'].values()):
                    raise ValueError(f'个人菜单 {i} 至少需要一个径向操作。' if zh else
                                     f'Personal {i} needs at least one radial action.')
                entry['label'] = name
                self._search_changes(i)
                rows = _row_data(self._snapshot(i)[2], i, zh)
                if rows:
                    entry['rows'] = rows
                else:
                    entry.pop('rows', None)
                captions = {}
                for direction, action in entry['actions'].items():
                    caption = getattr(self, f'caption_{i}_{direction}').strip()
                    if not action or not caption:
                        continue
                    if len(caption) > 24 or not caption.isprintable():
                        raise ValueError(
                            f'个人菜单 {i} · {_DIRECTION_NAMES[direction]} 的标题最多 24 个可显示字符。' if zh else
                            f'Personal {i} · {direction} needs a label of at most 24 printable characters.')
                    captions[direction] = caption
                if captions:
                    entry['labels'] = captions
                else:
                    entry.pop('labels', None)
            warning = _link_message(candidate['marking_menus'], zh)
            if warning:
                raise ValueError(warning)
            hotbox_runtime.apply_marking(context, self._base, candidate)
        except ValueError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        if self.edit_shortcut and self.page != 'ASSIGN' and self._shortcut_page == self.page:
            from . import hotkey_keyboard
            try:
                opened = hotkey_keyboard.open_bindings(context, f'hotbox.personal_{self.page}')
            except (AttributeError, ReferenceError, RuntimeError, TypeError):
                opened = set()
            if 'FINISHED' not in opened:
                self.report({'INFO'}, '菜单已应用，当前无法定位到对应的键位映射。' if zh else
                            'Menu applied. Its keymap entry could not be opened.')
        return {'FINISHED'}


# Distinct RNA fields keep all five pages intact while the dialog is open.
_props = WM_OT_axismeld_marking_editor.__annotations__
for _action in _SWAPS:
    _props[_action] = BoolProperty(name='Swap / 换位', options={'SKIP_SAVE'},
                                   description='Drag between positions or click two to swap / 拖到另一位置或依次点击两处换位')
for _n in range(ROW_LIMIT):
    for _verb, (_, _name) in _ROW_TOOLS.items():
        _props[f'row_{_verb}_{_n}'] = BoolProperty(name=_name, options={'SKIP_SAVE'})
for _action, _verb, _slot in _ITEM_TOOLS:
    _props[_action] = BoolProperty(
        name='Copy Action / 复制操作' if _verb == 'copy' else 'Paste Action / 粘贴操作',
        options={'SKIP_SAVE'})
for _action, _, _ in _ASSIGN_TOOLS:
    _props[_action] = BoolProperty(options={'SKIP_SAVE'})
for _action in _ORGANIZE:
    if _action in _PAGE_TOOLS:
        _name, _description = _PAGE_TOOLS[_action]
        _props[_action] = BoolProperty(name=_name, description=_description, options={'SKIP_SAVE'})
    else:
        _props[_action] = BoolProperty(options={'SKIP_SAVE'})
for _zone in _ZONES:
    for _button in _BUTTONS:
        _props[_zone + '_' + _button] = StringProperty(
            search=_search('center' if _zone == 'center' else 'zone'), search_options=set(), options={'SKIP_SAVE'})
for _i in range(1, len(CUSTOM) + 1):
    _props[f'label_{_i}'] = StringProperty(options={'SKIP_SAVE'})
    for _n in range(ROW_LIMIT):
        _props[f'row_action_{_i}_{_n}'] = StringProperty(
            search=_search('row'), search_options=set(), options={'SKIP_SAVE'})
        _props[f'row_label_{_i}_{_n}'] = StringProperty(name='Custom Label / 自定义标题', options={'SKIP_SAVE'})
    for _direction in DIRECTIONS:
        _props[f'caption_{_i}_{_direction}'] = StringProperty(
            name='Custom Label / 自定义标题', options={'SKIP_SAVE'})
        _props[f'item_{_i}_{_direction}'] = StringProperty(
            search=_search('action'), search_options=set(), options={'SKIP_SAVE'})

classes = (WM_OT_axismeld_marking_editor,)
