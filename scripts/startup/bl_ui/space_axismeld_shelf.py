# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""User shelves contain stable action names. Window and selection are resolved at click time."""
from pathlib import Path

import bpy
from bpy.types import Menu, Operator
from bpy.props import IntProperty, StringProperty
from axismeld import shelf_config, menubar_runtime
from . import space_axismeld_menubar as bar
from .space_axismeld_layout import _PRIMITIVES, _TOOLS, _TARGETS, _SHELVES, _t, _button, is_maya

_DEFAULTS = {en: keys.split() for en, _, keys in _SHELVES}
_NAMES = {en: zh for en, zh, _ in _SHELVES}
_COMMANDS = {'#' + key: node for key, node in bar._NODES.items()
             if node.get('kind') in {'command', 'action'} and (node.get('command') or node.get('action_key'))}
_ALLOWED = set(_PRIMITIVES) | set(_TOOLS) | {'@' + key for key in _TARGETS} | set(_COMMANDS) | {'|'}
_hidden = {'HIDDEN', 'SKIP_SAVE'}
_pages = None
_revision = None
# Deleting and recreating a tab can restore the exact same file digest.
_generation = 0
_problem = ''
# Keep one removal per tab, independent of the scene's undo stack.
_removed = {}


def path():
    folder = bpy.utils.user_resource('CONFIG')
    if not folder:
        raise OSError('Blender user configuration folder is unavailable')
    return Path(folder) / 'axismeld' / 'shelves.json'


def _reload():
    global _pages, _revision, _problem, _generation
    try:
        _pages, _revision = shelf_config.load_snapshot(path(), _DEFAULTS, _ALLOWED)
    except (OSError, ValueError) as error:
        # An external editor can leave a temporarily invalid file. Keep the last
        # usable tabs read-only until a complete configuration is loaded.
        _problem = str(error) or type(error).__name__
        if _pages is None:
            _pages = _DEFAULTS
        return
    _problem = ''
    _generation += 1
    _removed.clear()


def pages():
    if _pages is None:
        _reload()
    return _pages


def active(context):
    tab = context.window_manager.axismeld_shelf
    return tab if tab in pages() else 'Poly Modeling'


def _revision_token():
    digest = _revision.hex() if _revision is not None else 'defaults'
    return f'{_generation}:{digest}'


def _drag_token(tab):
    return _revision_token() + ':' + tab


def _redraw(context):
    # WorkSpace.tools is subscribed to by both the toolbox and the global headers.
    for window in context.window_manager.windows:
        if window.workspace.get('axismeld_maya_layout') == 1:
            bpy.msgbus.publish_rna(key=window.workspace.path_resolve('tools', False))
    if context.area:
        context.area.tag_redraw()


def _save(op, context, value, tab):
    global _pages, _revision, _generation
    try:
        if _problem:
            raise ValueError(_problem)
        revision = shelf_config.save(path(), value, _DEFAULTS, _ALLOWED, expected=_revision)
    except shelf_config.ShelfChangedError:
        op.report({'WARNING'}, _t(context, 'File changed. Reload shelves first.', '配置已变化，请先重新加载工具架'))
        return {'CANCELLED'}
    except (shelf_config.ShelfBusyError, PermissionError):
        op.report({'WARNING'}, _t(context, 'Shelf configuration is busy or read-only. Try again later.',
                                  '工具架配置正被占用或只读，请稍后重试'))
        return {'CANCELLED'}
    except (OSError, ValueError) as error:
        op.report({'WARNING'}, _t(context, 'Shelf unchanged. ', '工具架未更改。') + str(error))
        return {'CANCELLED'}
    if revision != _revision:
        _generation += 1
    _pages, _revision = value, revision
    # A drag can change both its origin and its destination. Discard only
    # records for changed or missing tabs (including a rename or deletion).
    for name, (_, _, snapshot) in list(_removed.items()):
        if value.get(name) != snapshot:
            del _removed[name]
    context.window_manager.axismeld_shelf = tab
    _redraw(context)
    return {'FINISHED'}


def _remove_item(op, context, value, tab, index):
    items = value[tab]
    key = items.pop(index)
    result = _save(op, context, value, tab)
    if result == {'FINISHED'}:
        _removed[tab] = (index, key, items.copy())
    return result


class _Shelf:
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return is_maya(context)


class AXISMELD_OT_shelf_drop(_Shelf, Operator):
    bl_idname = 'axismeld.shelf_drop'
    bl_label = 'Add to Shelf'
    key: StringProperty(options=_hidden)
    source: IntProperty(default=-1, options=_hidden)
    index: IntProperty(default=-1, options=_hidden)
    origin: StringProperty(options=_hidden)
    destination: StringProperty(options=_hidden)
    drag_token: StringProperty(options=_hidden)

    def execute(self, context):
        tab = self.destination or active(context)
        if self.key not in _ALLOWED or tab not in pages():
            return {'CANCELLED'}
        # An indexed middle-drag belongs to the row drawn at press time.
        # Another window can change both the active tab and the in-memory revision.
        if self.drag_token and self.drag_token != _drag_token(active(context)):
            return {'CANCELLED'}
        try:
            index = len(pages()[tab]) if self.index == -1 else self.index
            source = (self.origin or active(context), self.source) if self.source >= 0 else None
            value = shelf_config.insert(pages(), tab, index, self.key, source)
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return _save(self, context, value, tab)


class AXISMELD_OT_shelf_tab(_Shelf, Operator):
    bl_idname = 'axismeld.shelf_tab'
    bl_label = 'Select Shelf'
    tab: StringProperty(options=_hidden)

    def execute(self, context):
        if self.tab not in pages():
            return {'CANCELLED'}
        context.window_manager.axismeld_shelf = self.tab
        _redraw(context)
        return {'FINISHED'}


def _title(context, tab):
    label = _t(context, tab, _NAMES.get(tab, tab))
    if tab in _DEFAULTS or not _t(context, False, True) or not shelf_config.name_taken(tab, {}, _NAMES):
        return label
    # Legacy Chinese labels may already exist, including the suffix itself.
    suffix = '（自定义）'
    while shelf_config.name_taken(label + suffix, pages(), _NAMES):
        suffix += '·'
    return label + suffix


def _page_error(op, context, error):
    if isinstance(error, FileExistsError):
        message = _t(context, 'Choose a new file. Existing files are never replaced.', '请选择新文件，不会覆盖已有文件。')
    elif isinstance(error, shelf_config.ShelfChangedError):
        message = _t(context, 'Source changed. Reload and try again.', '来源已变更，请重新加载后再试。')
    else:
        message = _t(context, 'Check the local .axmshelf file and permissions.', '请检查本地 .axmshelf 文件及权限。')
    op.report({'WARNING'}, message)
    return {'CANCELLED'}


class AXISMELD_OT_shelf_file(_Shelf, Operator):
    bl_idname = 'axismeld.shelf_file'
    bl_label = 'Shelf (.axmshelf)'
    action: StringProperty(options=_hidden)
    tab: StringProperty(options=_hidden)
    revision: StringProperty(options=_hidden)
    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options=_hidden)
    filter_glob: StringProperty(default='*' + shelf_config.PAGE_SUFFIX, options=_hidden)

    def invoke(self, context, event):
        if self.action == 'export':
            if not self.filepath:
                name = bpy.path.clean_name(self.tab).strip(' .') or 'Shelf'
                self.filepath = 'Shelf_' + name + shelf_config.PAGE_SUFFIX
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        if (_problem or self.tab != active(context) or self.revision != _revision_token() or
                self.action not in {'import', 'export'}):
            return {'CANCELLED'}
        try:
            if self.action == 'export':
                if shelf_config.load_snapshot(path(), _DEFAULTS, _ALLOWED)[1] != _revision:
                    raise shelf_config.ShelfChangedError()
                name = self.filepath
                if name and not name.endswith(('\\', '/')) and not Path(name).suffix:
                    name += shelf_config.PAGE_SUFFIX
                shelf_config.export_page(name, self.tab, pages()[self.tab], _ALLOWED)
                self.report({'INFO'}, _t(context, 'Shelf exported', '已导出工具架'))
            else:
                name, items, digest = shelf_config.read_page(self.filepath, _ALLOWED)
                bars = items.count('|')
                # The confirmation dialog owns its own lifetime after the file browser closes.
                result = bpy.ops.axismeld.shelf_edit(
                    'INVOKE_DEFAULT', action='import_page', tab=self.tab, revision=self.revision,
                    source_path=self.filepath, expected=digest, name=name, source_tab=name,
                    buttons=len(items)-bars, separators=bars)
                if 'CANCELLED' in result:
                    return {'CANCELLED'}
        except (OSError, ValueError, RuntimeError) as error:
            return _page_error(self, context, error)
        return {'FINISHED'}


class AXISMELD_OT_shelf_edit(_Shelf, Operator):
    bl_idname = 'axismeld.shelf_edit'
    bl_label = 'Edit Shelf'
    action: StringProperty(options=_hidden)
    source_path: StringProperty(options=_hidden)
    source_tab: StringProperty(options=_hidden)
    buttons: IntProperty(options=_hidden)
    separators: IntProperty(options=_hidden)
    name: StringProperty(name='Name', options={'SKIP_SAVE'}, maxlen=shelf_config.MAX_NAME)
    index: IntProperty(default=-1, options=_hidden)
    tab: StringProperty(options=_hidden)
    expected: StringProperty(options=_hidden)
    revision: StringProperty(options=_hidden)

    def draw(self, context):
        if self.action in {'new', 'new_after', 'duplicate', 'rename', 'import_page'}:
            if self.action == 'import_page':
                self.layout.label(text=self.source_tab, icon='IMPORT', translate=False)
                self.layout.label(text=_t(context, f'{self.buttons} buttons, {self.separators} separators',
                                          f'{self.buttons} 个按钮，{self.separators} 条分隔线'), translate=False)
            row = self.layout.row()
            row.activate_init = True
            row.context_string_set('axismeld_shelf_name', '1')
            row.prop(self, 'name')

    def invoke(self, context, event):
        if self.action in {'new', 'new_after', 'duplicate', 'rename', 'import_page'}:
            if self.action == 'import_page':
                self.name = shelf_config.suggested_name(self.name, pages(), _NAMES)
                return context.window_manager.invoke_props_dialog(
                    self, width=310, title=_t(context, 'Import as New Shelf', '导入为新工具架'),
                    confirm_text=_t(context, 'Import', '导入'))
            self.name = self.tab if self.action == 'rename' else ''
            if self.action == 'duplicate':
                return context.window_manager.invoke_props_dialog(
                    self, width=290, title=_t(context, 'Duplicate Shelf As', '复制本页为'),
                    confirm_text=_t(context, 'Duplicate', '复制'))
            return context.window_manager.invoke_props_dialog(self, width=290)
        if self.action in {'reset', 'delete'}:
            return context.window_manager.invoke_confirm(self, event, title=_t(
                context, 'Reset this shelf?' if self.action == 'reset' else 'Delete this shelf?',
                '恢复本页默认工具？' if self.action == 'reset' else '删除此工具架页？'))
        return self.execute(context)

    def execute(self, context):
        if self.action == 'reload':
            _reload()
            _redraw(context)
            if _problem:
                self.report({'WARNING'}, _t(context, 'Shelf unchanged. ', '工具架未更改。') + _problem)
                return {'CANCELLED'}
            return {'FINISHED'}
        tab = self.tab or active(context)
        value = {name: items.copy() for name, items in pages().items()}
        # A pending popup must not act on a replacement page or a reused item slot.
        # Direct calls without a menu stamp retain their original addressing.
        if getattr(self, 'revision', '') and (self.revision != _revision_token() or tab != active(context)):
            return {'CANCELLED'}
        if tab not in value:
            return {'CANCELLED'}
        if self.action in {'new_after', 'duplicate', 'page_left', 'page_right'}:
            if tab != active(context) or self.index != tuple(value).index(tab):
                return {'CANCELLED'}
        if self.action in {'new', 'new_after', 'duplicate', 'rename', 'import_page'}:
            name = self.name.strip()
            if not name or shelf_config.name_taken(name, value, _NAMES):
                self.report({'WARNING'}, _t(context, 'Enter a unique name', '请输入未使用的工具架名称'))
                return {'CANCELLED'}
            if self.action == 'import_page':
                if not self.revision or not self.expected or self.tab != active(context):
                    return {'CANCELLED'}
                try:
                    _, items, _ = shelf_config.read_page(self.source_path, _ALLOWED, expected=self.expected)
                except (OSError, ValueError) as error:
                    return _page_error(self, context, error)
                value[name] = items
            elif self.action in {'new', 'new_after', 'duplicate'}:
                if self.action == 'duplicate':
                    if not self.tab or not self.revision or _problem or len(value) >= shelf_config.MAX_TABS:
                        return {'CANCELLED'}
                    value[name] = value[tab].copy()
                else:
                    value[name] = []
                if self.action != 'new':
                    value = shelf_config.position_tab(value, name, self.index + 1)
            elif tab not in _DEFAULTS:
                value = {(name if old == tab else old): items for old, items in value.items()}
            else:
                return {'CANCELLED'}
            tab = name
        elif self.action in {'page_left', 'page_right'}:
            destination = self.index + (-1 if self.action == 'page_left' else 1)
            if not 0 <= destination < len(value):
                return {'CANCELLED'}
            value = shelf_config.position_tab(value, tab, destination)
        elif self.action == 'delete' and tab not in _DEFAULTS:
            index = tuple(value).index(tab)
            del value[tab]
            tab = tuple(value)[max(0, index - 1)]
        elif self.action == 'reset' and tab in _DEFAULTS:
            value[tab] = _DEFAULTS[tab].copy()
        elif self.action == 'save':
            return _save(self, context, value, tab)
        elif self.action == 'separator':
            value[tab].append('|')
        elif self.action == 'restore':
            if _problem or tab != active(context) or tab not in _removed:
                return {'CANCELLED'}
            index, key, snapshot = _removed[tab]
            if snapshot != value[tab]:
                return {'CANCELLED'}
            if (self.index >= 0 and self.index != index) or (self.expected and self.expected != key):
                return {'CANCELLED'}
            value[tab].insert(index, key)
        elif self.action in {'remove', 'left', 'right', 'separator_before', 'separator_after',
                             'remove_before', 'remove_after'}:
            items = value[tab]
            i = self.index
            if tab != active(context) or not 0 <= i < len(items) or items[i] != self.expected:
                return {'CANCELLED'}
            if self.action == 'remove':
                return _remove_item(self, context, value, tab, i)
            elif self.action in {'left', 'right'}:
                j = i + (-1 if self.action == 'left' else 1)
                if not 0 <= j < len(items):
                    return {'CANCELLED'}
                items[i], items[j] = items[j], items[i]
            else:
                after = self.action.endswith('_after')
                j = i + (1 if after else -1)
                adjacent = 0 <= j < len(items) and items[j] == '|'
                if items[i] == '|' or adjacent != self.action.startswith('remove_'):
                    return {'CANCELLED'}
                if adjacent:
                    return _remove_item(self, context, value, tab, j)
                items.insert(i + 1 if after else i, '|')
        else:
            return {'CANCELLED'}
        return _save(self, context, value, tab)


def _label(key, context):
    if key == '|':
        return _t(context, 'Separator', '分隔线')
    if key.startswith('#'):
        node = _COMMANDS[key]
        return bar.iface(node['label'], bar._caption_context(node))
    entry = _TARGETS[key[1:]] if key.startswith('@') else (_TOOLS.get(key) or _PRIMITIVES[key])
    return _t(context, *entry[:2])


def _restore_option(layout, context, tab):
    if not _problem and tab in _removed:
        index, key, _ = _removed[tab]
        if key == '|':
            label = _t(context, 'Restore Removed Separator', '恢复刚移除的分隔线')
        else:
            label = _t(context, 'Restore Removed Button', '恢复刚移除的按钮') + ' · ' + _label(key, context)
        op = layout.operator('axismeld.shelf_edit', text=label, translate=False, icon='LOOP_BACK')
        op.action, op.tab, op.index, op.expected = 'restore', tab, index, key
        op.revision = _revision_token()


class AXISMELD_MT_shelf_button(Menu):
    bl_label = 'Edit Shelf'

    def draw(self, context):
        tab = getattr(context, 'axismeld_shelf_tab', None)
        if not is_maya(context) or not tab or tab != active(context):
            return
        i = getattr(context, 'axismeld_shelf_index', -1)
        key = getattr(context, 'axismeld_shelf_key', None)
        items = pages()[tab]
        if not 0 <= i < len(items) or items[i] != key:
            return

        def option(action, en, zh, icon):
            op = self.layout.operator('axismeld.shelf_edit', text=_t(context, en, zh),
                                      translate=False, icon=icon)
            op.action, op.tab, op.index, op.expected = action, tab, i, key
            op.revision = _revision_token()

        self.layout.enabled = not _problem
        option('remove', 'Remove from Shelf', '从工具架移除', 'X')
        if key == '|':
            _restore_option(self.layout, context, tab)
            self.layout.separator()
            return
        if i > 0 and items[i - 1] == '|':
            option('remove_before', 'Remove Separator Before', '移除前方分隔线', 'REMOVE')
        else:
            option('separator_before', 'Insert Separator Before', '在前方插入分隔线', 'GRIP_V')
        if i + 1 < len(items) and items[i + 1] == '|':
            option('remove_after', 'Remove Separator After', '移除后方分隔线', 'REMOVE')
        else:
            option('separator_after', 'Insert Separator After', '在后方插入分隔线', 'GRIP_V')
        _restore_option(self.layout, context, tab)
        self.layout.separator()


class AXISMELD_MT_shelf_items(Menu):
    bl_label = 'Edit Shelf Items'

    def draw(self, context):
        tab = active(context)
        items = pages()[tab]
        index = tuple(pages()).index(tab)
        count = len(pages())
        title = _title(context, tab)
        self.layout.label(text=f'{index + 1} / {count}  ·  {title}', translate=False)
        self.layout.operator_context = 'INVOKE_DEFAULT'
        for action, en, zh, icon, allowed in (
                ('page_left', 'Move Shelf Left', '将本页左移', 'TRIA_LEFT', index > 0),
                ('page_right', 'Move Shelf Right', '将本页右移', 'TRIA_RIGHT', index + 1 < count),
                ('new_after', 'New Shelf After This One…', '在本页后新建工具架…', 'ADD',
                 count < shelf_config.MAX_TABS),
                ('duplicate', 'Duplicate Shelf As…', '复制本页为…', 'DUPLICATE',
                 count < shelf_config.MAX_TABS)):
            cell = self.layout.row()
            cell.enabled = allowed and not _problem
            op = cell.operator('axismeld.shelf_edit', text=_t(context, en, zh), translate=False, icon=icon)
            op.action, op.tab, op.index = action, tab, index
            op.revision = _revision_token()
        self.layout.separator()
        # Nested cells must share the row's alignment group. Otherwise popup
        # sizing treats each button as a new column and pushes later rows offscreen.
        column = self.layout.column()
        for i, key in enumerate(items):
            row = column.row(align=True)
            row.label(text=_label(key, context), translate=False)
            for action, icon, allowed in (('left', 'TRIA_LEFT', i > 0), ('right', 'TRIA_RIGHT', i+1 < len(items)),
                                           ('remove', 'X', True)):
                cell = row.row(align=True)
                cell.enabled = allowed
                op = cell.operator('axismeld.shelf_edit', text='', icon=icon)
                op.action, op.tab, op.index, op.expected = action, tab, i, key
                op.revision = _revision_token()
        if not items:
            self.layout.label(text=_t(context, 'Empty shelf', '此工具架为空'))


class AXISMELD_MT_shelf_copy(Menu):
    bl_label = 'Copy from Shelf'

    def draw(self, context):
        for tab, items in pages().items():
            if tab == active(context):
                continue
            keys = [k for k in items if k != '|']
            if not keys:
                continue
            self.layout.label(text=_title(context, tab), translate=False)
            for key in keys:
                op = self.layout.operator('axismeld.shelf_drop', text=_label(key, context), translate=False)
                op.key = key
                op.drag_token = _drag_token(active(context))


class AXISMELD_MT_shelf_pages(Menu):
    bl_label = 'Jump to Shelf'

    def draw(self, context):
        for name in pages():
            op = self.layout.operator('axismeld.shelf_tab', text=_title(context, name),
                                      translate=False, icon='RADIOBUT_ON' if active(context) == name else 'RADIOBUT_OFF')
            op.tab = name


class AXISMELD_MT_shelf_navigation(Menu):
    bl_label = 'Navigate Shelves'

    def draw(self, context):
        names = tuple(pages())
        index = names.index(active(context))
        for delta, en, zh in ((-1, 'Previous Shelf', '上一个工具架'), (1, 'Next Shelf', '下一个工具架')):
            op = self.layout.operator('axismeld.shelf_tab', text=_t(context, en, zh), translate=False)
            op.tab = names[(index + delta) % len(names)]
        self.layout.separator()
        self.layout.menu('AXISMELD_MT_shelf_pages', text=_t(context, 'Jump to Shelf…', '跳转到工具架…'))


# Keep every registered shortcut reachable even when it is absent from the
# defaults, or the user has removed the last copy from a personal page.
_ADD_GROUPS = (
    ('Tools', '工具', tuple(_TOOLS)),
    ('Create and View', '创建与视图', tuple(_PRIMITIVES)),
    ('Editors', '编辑器', tuple('@' + key for key in _TARGETS)),
)


def _add_menu(index):
    en, _, keys = _ADD_GROUPS[index]

    def draw(self, context):
        for key in keys:
            op = self.layout.operator('axismeld.shelf_drop', text=_label(key, context), translate=False)
            op.key, op.destination = key, active(context)
            op.drag_token = _drag_token(active(context))

    return type('AXISMELD_MT_shelf_add_' + str(index), (Menu,), {
        '__module__': __name__, 'bl_label': en, 'draw': draw})


class AXISMELD_MT_shelf_add(Menu):
    bl_label = 'Add Button'

    def draw(self, context):
        for i, (en, zh, _) in enumerate(_ADD_GROUPS):
            self.layout.menu('AXISMELD_MT_shelf_add_' + str(i), text=_t(context, en, zh), translate=False)


class AXISMELD_MT_shelf(Menu):
    bl_label = 'Shelf'

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'INVOKE_DEFAULT'
        tab = active(context)

        def option(action, en, zh, icon):
            op = layout.operator('axismeld.shelf_edit', text=_t(context, en, zh), icon=icon)
            op.action, op.tab = action, tab
            op.revision = _revision_token()

        from .space_axismeld_layout import _bar_switch
        _bar_switch(layout, context, 'TABS', _t(context, 'Shelf Tabs', '工具架选项卡'))
        layout.menu('AXISMELD_MT_shelf_items', text=_t(context, 'Shelf Editor…', '工具架编辑器…'), icon='PREFERENCES')
        _restore_option(layout, context, tab)
        layout.menu('AXISMELD_MT_shelf_navigation', text=_t(context, 'Navigate Shelves', '导航工具架'))
        layout.separator()
        option('new', 'New Shelf…', '新建工具架…', 'ADD')
        layout.label(text=_t(context, 'Middle-drag a tool here or Ctrl Shift click a menu action',
                             '中键拖入工具，或 Ctrl+Shift 单击菜单命令'))
        layout.menu('AXISMELD_MT_shelf_add', text=_t(context, 'Add Button', '添加按钮'), icon='ADD')
        layout.menu('AXISMELD_MT_shelf_copy', text=_t(context, 'Copy from Shelf', '从其他页复制'), icon='DUPLICATE')
        option('separator', 'Add Separator', '添加分隔线', 'GRIP_V')
        if tab in _DEFAULTS:
            option('reset', 'Reset This Shelf', '恢复本页默认工具', 'FILE_REFRESH')
        else:
            option('rename', 'Rename Shelf…', '重命名工具架…', 'GREASEPENCIL')
            option('delete', 'Delete Shelf…', '删除本页…', 'TRASH')
        layout.separator()
        for action, en, zh, icon in (
                ('export', 'Export This Shelf (.axmshelf)…', '导出本页 (.axmshelf)…', 'EXPORT'),
                ('import', 'Import as New Shelf…', '导入为新工具架…', 'IMPORT')):
            row = layout.row()
            row.enabled = not _problem and (action == 'export' or len(pages()) < shelf_config.MAX_TABS)
            op = row.operator('axismeld.shelf_file', text=_t(context, en, zh), translate=False, icon=icon)
            op.action, op.tab, op.revision = action, tab, _revision_token()
        option('reload', 'Reload Shelves', '重新加载工具架', 'FILE_REFRESH')
        if _problem:
            layout.label(text=_problem, icon='ERROR', translate=False)
        try:
            file = path()
            if file.exists():
                layout.operator('wm.path_open', text=_t(context, 'Open Configuration Folder', '打开配置文件夹'),
                                icon='FILE_FOLDER').filepath = str(file.parent)
            else:
                option('save', 'Create Configuration File', '生成配置文件', 'FILE_TICK')
        except OSError:
            pass


def draw_rail(layout, context):
    rail = layout.column(align=True)
    rail.emboss = 'NONE'
    rail.menu('AXISMELD_MT_shelf_pages', text='', icon='DOWNARROW_HLT')
    if context.region.height > 2.7 * 20 * context.preferences.system.ui_scale:
        rail.separator(factor=1.2)
    rail.menu('AXISMELD_MT_shelf', text='', icon='ERROR' if _problem else 'PREFERENCES')


def draw_tabs(layout, context):
    current = active(context)
    row = layout.row(align=True)
    row.scale_x = 1.08
    for name in pages():
        op = row.operator('axismeld.shelf_tab', text=_title(context, name),
                          translate=False, depress=current == name)
        op.tab = name


def draw_items(layout, context, source):
    row = layout.row(align=True)
    row.scale_x = 1.7
    row.scale_y = 1.7
    row.emboss = 'NORMAL'
    tab = active(context)
    row.context_string_set('axismeld_shelf_tab', tab)
    row.context_string_set('axismeld_shelf_drag', _drag_token(tab))
    items = pages()[tab]
    if not items:
        row.label(text=_t(context, 'Middle-drag tools here', '用鼠标中键将工具拖到这里'), icon='ADD')
    for index, key in enumerate(items):
        if key == '|':
            # A separator has no operator. Scope the context to its own slot
            # so other separators and the neighboring buttons keep their identity.
            cell = row.row(align=True)
            cell.context_string_set('axismeld_shelf_separator', str(index))
            cell.separator(type='LINE')
        elif key.startswith('#'):
            node = _COMMANDS[key]
            kind = node['kind']
            command = node.get('command') or node.get('action_key')
            token = menubar_runtime.source_token(context)
            available, reason = menubar_runtime.available(context, kind, command, token)
            cell = row.row(align=True)
            cell.enabled = available
            title = _label(key, context)
            cell.context_string_set('axismeld_help', title)
            op = cell.operator('axismeld.menubar_execute', text=title, translate=False)
            op.kind, op.key, op.token, op.reason = kind, command, token, reason or node.get('reason', '')
            op.axismeld_shelf_index, op.axismeld_shelf_key = index, key
        else:
            _button(row, context, source, key, index=index)


classes = (AXISMELD_OT_shelf_tab, AXISMELD_OT_shelf_drop, AXISMELD_OT_shelf_edit, AXISMELD_OT_shelf_file,
           *(_add_menu(i) for i in range(len(_ADD_GROUPS))), AXISMELD_MT_shelf_add,
           AXISMELD_MT_shelf_button, AXISMELD_MT_shelf_items, AXISMELD_MT_shelf_copy, AXISMELD_MT_shelf_pages,
           AXISMELD_MT_shelf_navigation, AXISMELD_MT_shelf)
