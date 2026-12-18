# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One private draft per dialog. Only the Apply button publishes assignments."""

from copy import deepcopy
from functools import lru_cache

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import hotbox_catalog, hotbox_runtime, hotbox_zones, translations
from .marking_profile import CUSTOM, DIRECTIONS, ZONES, default_buttons, default_menus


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


def _fields(settings):
    for zone in _ZONES:
        center = zone == 'center'
        values = settings['center_buttons' if center else 'zone_buttons']
        for button in _BUTTONS:
            key = button if center else zone + '.' + button
            yield zone + '_' + button, 'center' if center else 'zone', values, key
    for i, menu in enumerate(CUSTOM, 1):
        actions = settings['marking_menus'][menu]['actions']
        for direction in DIRECTIONS:
            yield f'item_{i}_{direction}', 'action', actions, direction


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

    def invoke(self, context, event):
        zh = self._chinese = _zh(context)
        self._base = hotbox_runtime.marking_settings()
        self._draft = deepcopy(self._base)
        self._draft.setdefault('zone_buttons', default_buttons())
        self._draft.setdefault('marking_menus', default_menus())
        self.page = 'ASSIGN'
        self.rmb_popups = self._draft.get('center_rmb_popups', False)
        for i, menu in enumerate(CUSTOM, 1):
            setattr(self, f'label_{i}', self._draft['marking_menus'][menu]['label'])
        for prop, kind, values, key in _fields(self._draft):
            names = _choices(kind, zh)[0]
            if values[key] not in names:
                # Never silently replace an unavailable legacy binding with None.
                self.report({'WARNING'}, ('无法识别原菜单或操作，配置未更改。' if zh else
                                         'Unknown existing binding. Settings left unchanged.'))
                return {'CANCELLED'}
            setattr(self, prop, names[values[key]])
        return context.window_manager.invoke_props_dialog(
            self, width=600, title='标记菜单编辑器' if zh else 'Marking Menu Editor',
            confirm_text='应用' if zh else 'Apply', translate=False)

    def check(self, context):
        return True

    def draw(self, context):
        layout, zh = self.layout, self._chinese
        tabs = layout.row(align=True)
        tabs.prop_enum(self, 'page', 'ASSIGN', text='区域分配' if zh else 'Assignments', translate=False)
        for i in range(1, len(CUSTOM) + 1):
            tabs.prop_enum(self, 'page', str(i), text=('个人 ' if zh else 'Personal ') + str(i), translate=False)
        if self.page == 'ASSIGN':
            self._assignments(layout, zh)
        else:
            self._ring(layout, int(self.page), zh)
        layout.separator()
        layout.label(text=_storage(context, zh), icon='INFO', translate=False)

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
        legend = layout.grid_flow(columns=2, even_columns=True)
        for i in range(1, len(CUSTOM) + 1):
            legend.label(text=f'{i}    ' + getattr(self, f'label_{i}'), translate=False)

    def _ring(self, layout, i, zh):
        layout.prop(self, f'label_{i}', text='名称' if zh else 'Name', translate=False)
        grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, even_rows=True)
        for row in _COMPASS:
            for direction in row:
                cell = grid.column(align=True)
                if direction is None:
                    cell.alignment = 'CENTER'
                    cell.label(text=('个人菜单 ' if zh else 'Personal ') + str(i), translate=False)
                else:
                    cell.label(text=_DIRECTION_NAMES[direction] if zh else direction, translate=False)
                    cell.prop(self, f'item_{i}_{direction}', text='')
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
            hotbox_runtime.apply_marking(context, self._base, candidate)
        except ValueError as error:
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


# Distinct RNA fields keep all five pages intact while the dialog is open.
_props = AXISMELD_OT_marking_editor.__annotations__
for _zone in _ZONES:
    for _button in _BUTTONS:
        _props[_zone + '_' + _button] = StringProperty(
            search=_search('center' if _zone == 'center' else 'zone'), search_options=set(), options={'SKIP_SAVE'})
for _i in range(1, len(CUSTOM) + 1):
    _props[f'label_{_i}'] = StringProperty(options={'SKIP_SAVE'})
    for _direction in DIRECTIONS:
        _props[f'item_{_i}_{_direction}'] = StringProperty(
            search=_search('action'), search_options=set(), options={'SKIP_SAVE'})

classes = (AXISMELD_OT_marking_editor,)
