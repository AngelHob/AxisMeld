# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One private draft per dialog. Only the Apply button publishes assignments."""

from copy import deepcopy
from functools import lru_cache

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import hotbox_catalog, hotbox_runtime, hotbox_zones, translations
from .marking_profile import CUSTOM, DIRECTIONS, MENU_LABELS, ZONES, default_buttons, default_menus, link_error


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
_PAGE_TOOLS = {
    'copy_ring': ('Copy Page / 复制整页',
                  'Copy eight actions and labels in this dialog / 复制八个方向的操作和标题，仅在此对话框有效'),
    'paste_ring': ('Paste Page / 粘贴整页',
                   'Replace eight directions and keep the page name / 替换八个方向并保留本页名称'),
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
    elif kind == 'center':
        source = (*hotbox_catalog.center_menu_choices(), *hotbox_catalog.registered_menu_choices())
    else:
        source = ()
    for key, label in source:
        if key and key != 'none' and key not in entries:
            entries[key] = translations.iface(label, 'AxisMeld') if chinese else label
    if kind != 'action':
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
        return '展开的子菜单已超出容量，请减少引用。' if zh else (
            'Expanded menus exceed capacity. Remove some submenu links.')
    return ''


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


def _direct_key(context, i, zh):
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
            if (not item.active or item.idname != 'axismeld.command' or
                    item.type not in KEY_TYPES or item.type.endswith('MOUSE') or
                    item.value not in {'PRESS', 'ANY'} or item.key_modifier != 'NONE'):
                continue
            command = binding_command(km, item)
            if command and command.id == key:
                chord = item.to_string() or item.type
                if chord not in keys:
                    keys.append(chord)
    if keys:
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


class AXISMELD_OT_marking_editor(bpy.types.Operator):
    bl_idname = 'axismeld.marking_editor'
    bl_label = 'Marking Menu Editor'
    bl_options = {'INTERNAL'}

    page: EnumProperty(items=[('ASSIGN', 'Assignments', '')] +
                       [(str(i), f'Personal {i}', '') for i in range(1, len(CUSTOM) + 1)],
                       default='ASSIGN', options={'SKIP_SAVE'})
    rmb_popups: BoolProperty(options={'SKIP_SAVE'})
    edit_shortcut: BoolProperty(options={'SKIP_SAVE'})
    edit_labels: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        zh = self._chinese = _zh(context)
        self._base = hotbox_runtime.marking_settings()
        self._draft = deepcopy(self._base)
        self._draft.setdefault('zone_buttons', default_buttons())
        self._draft.setdefault('marking_menus', default_menus())
        self._shortcut_page = self.page = 'ASSIGN'
        self.edit_shortcut = False
        self.edit_labels = False
        self.rmb_popups = self._draft.get('center_rmb_popups', False)
        for i, menu in enumerate(CUSTOM, 1):
            entry = self._draft['marking_menus'][menu]
            setattr(self, f'label_{i}', entry['label'])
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
        self._copied_ring = None
        self._page_warning = ''
        self._copied_item = None
        for prop, _, _ in _ITEM_TOOLS:
            setattr(self, prop, False)
        for action in _ORGANIZE:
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

    def _snapshot(self, i):
        return (getattr(self, f'label_{i}'),
                tuple((getattr(self, f'item_{i}_{d}'), getattr(self, f'caption_{i}_{d}'))
                      for d in DIRECTIONS))

    def _search_changes(self, i):
        # Only a manual search replaces an action without supplying a new caption.
        # Paste, rotation and undo have already recorded both fields together.
        previous = self._history[i][-1][1]
        for direction, (action, _) in zip(DIRECTIONS, previous):
            if getattr(self, f'item_{i}_{direction}') != action:
                setattr(self, f'caption_{i}_{direction}', '')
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
            items = values if i == replace else self._snapshot(i)[1]
            menus[key] = {'actions': {d: lookup.get(label)
                                      for d, (label, _) in zip(DIRECTIONS, items)}}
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
        # Frozen search choices keep the same identifiers throughout this dialog.
        # Empty slots overwrite destination captions as well as actions.
        self._copied_ring = (i, tuple((label, caption if lookup.get(label) else '')
                                      for label, caption in values))

    def _organize(self, i, action):
        history = self._history[i]
        name, values = history[-1]
        if action == 'undo_ring':
            if len(history) < 2:
                return
            self._redo[i].append(history.pop())
            name, values = history[-1]
        elif action == 'redo_ring':
            if not self._redo[i]:
                return
            history.append(self._redo[i].pop())
            name, values = history[-1]
        elif action == 'copy_ring':
            self._copy_ring(i, values)
            return
        elif action == 'paste_ring':
            if not self._copied_ring or self._copied_ring[0] == i:
                return
            values = self._copied_ring[1]
            self._page_warning = self._ring_warning(i, values)
            if self._page_warning:
                return
        elif action == 'defaults':
            template = default_menus()[CUSTOM[i - 1]]
            labels = _choices('action', self._chinese)[0]
            name = template['label']
            values = tuple((labels[template['actions'][d]], template.get('labels', {}).get(d, ''))
                           for d in DIRECTIONS)
        elif action.startswith('copy_from_'):
            name, values = self._snapshot(int(action.removeprefix('copy_from_')))
        else:
            # DIRECTIONS runs clockwise from north, including empty positions.
            step = 1 if action == 'rotate_left' else -1
            values = values[step:] + values[:step]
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

    def _ring(self, layout, context, i, zh):
        title = layout.split(factor=0.72, align=True)
        title.prop(self, f'label_{i}', text='名称' if zh else 'Name', translate=False)
        title.prop(self, 'edit_labels', text='自定义标题' if zh else 'Custom Labels', translate=False, toggle=True)
        from .commands import PRESET_NAME
        keys = layout.row(align=True)
        keys.label(text=_direct_key(context, i, zh), translate=False)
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
            tools.prop(self, prop, text=cn if zh else en, toggle=True, translate=False)
        tools.separator()
        source, values = self._copied_ring or (None, ())
        for prop, text, icon, enabled in (
                ('undo_ring', '撤回' if zh else 'Undo', 'NONE', len(self._history[i]) > 1),
                ('redo_ring', '重做' if zh else 'Redo', 'NONE', bool(self._redo[i])),
                ('copy_ring', '', 'COPYDOWN', True),
                ('paste_ring', str(source or ''), 'PASTEDOWN',
                 source not in {None, i} and values != self._history[i][-1][1])):
            cell = tools.row(align=True)
            cell.enabled = enabled
            cell.prop(self, prop, text=text, icon=icon, toggle=True, translate=False)
        names, lookup, _ = _choices('action', zh)
        copied = self._copied_item
        grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, even_rows=True)
        for row in _COMPASS:
            for direction in row:
                cell = grid.column(align=True)
                if direction is None:
                    cell.alignment = 'CENTER'
                    if copied:
                        source, slot, key, copied_label = copied
                        caption = f'已复制 {source} · {_DIRECTION_NAMES[slot]}' if zh else f'Copied {source} · {slot}'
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
                    raise ValueError(f'个人菜单 {i} 至少需要一个操作。' if zh else
                                     f'Personal {i} needs at least one action.')
                entry['label'] = name
                self._search_changes(i)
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
_props = AXISMELD_OT_marking_editor.__annotations__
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
    for _direction in DIRECTIONS:
        _props[f'caption_{_i}_{_direction}'] = StringProperty(
            name='Custom Label / 自定义标题', options={'SKIP_SAVE'})
        _props[f'item_{_i}_{_direction}'] = StringProperty(
            search=_search('action'), search_options=set(), options={'SKIP_SAVE'})

classes = (AXISMELD_OT_marking_editor,)
