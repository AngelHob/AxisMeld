# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""User shelves contain stable action names. Window and selection are resolved at click time."""
from pathlib import Path

import bpy
from bpy.types import Menu, Operator
from bpy.props import BoolProperty, IntProperty, StringProperty
from axismeld import cad_commands, shelf_config, shelf_plugins, menubar_runtime, pane_shelf, popup_choices
from axismeld.workflows.modeling import SHELF_COMMAND_ICONS
from . import space_axismeld_menubar as bar
from . import space_axismeld_shelf_marking as shelf_marking
from .space_axismeld_layout import _PRIMITIVES, _TOOLS, _TARGETS, _SHELVES, _t, _button, is_maya

_DEFAULTS = {en: keys.split() for en, _, keys in _SHELVES}
_NAMES = {en: zh for en, zh, _ in _SHELVES}
_COMMANDS = {'#' + key: node for key, node in bar._NODES.items()
             if '#' + key not in shelf_config.RETIRED_KEYS and
             node.get('kind') in {'command', 'action'} and (node.get('command') or node.get('action_key'))}
_PANEL_ROWS, _panel_nodes = pane_shelf.build(_COMMANDS, extra=pane_shelf.DIRECT)
_COMMANDS.update(_panel_nodes)
_PANEL_KEYS = {command: key for _, key, command in _PANEL_ROWS.values()}
del _panel_nodes
# Keep pane matching and old body IDs independent of the adjacent settings buttons.
_COMMANDS.update(('#' + entry['id'], entry) for entry in bar._SHELF_OPTIONS.values())
# Keep the old shelf IDs when a command moves or a length constraint changes.
_LEGACY_TANGENTS = {
    '#menubar.command.curve.handle_aligned':
        ('#maya.modeling.curves.bezier_curves.tangent_options.smooth_anchor_tangents', 'Aligned Handles'),
    '#maya.modeling.curves.bezier_curves.tangent_options.uneven_anchor_tangents':
        ('#maya.modeling.curves.bezier_curves.tangent_options.break_anchor_tangents', 'Free Handles'),
    '#maya.modeling.curves.bezier_curves.tangent_options.even_anchor_tangents':
        ('#menubar.command.curve.even_anchor_tangents', 'Match Length Once'),
}
for _old, (_destination, _caption) in _LEGACY_TANGENTS.items():
    if _destination in _COMMANDS and _old not in _COMMANDS:
        _COMMANDS[_old] = dict(_COMMANDS[_destination], label=_caption)
_POPUP = {
    'selection.select_all': ('Select All', '全选'),
    'selection.clear': ('Deselect All', '取消全选'),
    'selection.grow': ('Grow Selection', '扩大选择'),
    'selection.shrink': ('Shrink Selection', '缩小选择'),
    'selection.toggle_component': ('Object / Component', '对象 / 组件'),
    'selection.vertex_mode': ('Vertices', '顶点'),
    'selection.edge_mode': ('Edges', '边'),
    'selection.face_mode': ('Faces', '面'),
    'transform.move': ('Move Tool', '移动工具'),
    'transform.rotate': ('Rotate Tool', '旋转工具'),
    'transform.scale': ('Scale Tool', '缩放工具'),
    'mesh.create_cube': ('Create Cube', '创建立方体'),
    'mesh.create_sphere': ('Create Sphere', '创建球体'),
    'mesh.create_cylinder': ('Create Cylinder', '创建圆柱体'),
    'mesh.create_cone': ('Create Cone', '创建圆锥体'),
    'mesh.create_torus': ('Create Torus', '创建圆环'),
    'mesh.create_plane': ('Create Plane', '创建平面'),
    'mesh.create_disc': ('Create Disc', '创建圆盘'),
}


_DOUBLE_COMMANDS = frozenset({
    'selection.select_all', 'selection.clear', 'selection.grow', 'selection.shrink',
    'selection.toggle_component', 'selection.vertex_mode', 'selection.edge_mode',
    'selection.face_mode', 'transform.move', 'transform.rotate', 'transform.scale',
})


class _ShelfActions(set):
    def __contains__(self, key):
        # Keep iteration (search and command assignment) limited to fixed actions.
        return super().__contains__(key) or shelf_plugins.identity(key) is not None

    @classmethod
    def double_choices(cls, key):
        # Match the built-in shelf buttons marked axismeld_shelf_tool by _button.
        return cls.popup_choices(key) & _DOUBLE_COMMANDS if key in _TOOLS else set()

    @staticmethod
    def popup_choices(key):
        primary = _COMMANDS.get(key, {}).get('command')
        if key == 'mode':
            primary = 'selection.toggle_component'
        elif key in {'move', 'rotate', 'scale'}:
            primary = 'transform.' + key
        elif key in _PRIMITIVES and key not in cad_commands.ITEMS:
            primary = 'mesh.create_' + key
        return (_POPUP.keys() & menubar_runtime.CORE_COMMANDS) - {primary}


_ALLOWED = _ShelfActions(set(_PRIMITIVES) | set(_TOOLS) | {'@' + key for key in _TARGETS} |
                         set(_COMMANDS) | {'|'})
_hidden = {'HIDDEN', 'SKIP_SAVE'}
_pages = None
_view_style = 'DEFAULT'
_view_revision = ''
_revision = None
# Deleting and recreating a tab can restore the exact same file digest.
_generation = 0
_problem = ''
# Keep one removal per tab, independent of the scene's undo stack.
_removed = {}
_edited = {}
# One cross-page operation (or an explicit copy), separate from scene undo.
_last_transfer = None
# The latest successful shelf deletion or reset, only for this loaded configuration.
_last_page = None


def path():
    from axismeld.runtime import profile_directory
    folder = profile_directory()
    if not folder:
        raise OSError('Blender user configuration folder is unavailable')
    return folder / 'shelves.json'


def _reload():
    global _view_style, _view_revision
    try:
        _view_style, _view_revision = shelf_config.load_view(path())
    except (OSError, ValueError):
        # Keep the last usable style. A bad display file never locks the pages.
        _view_revision = ''
    global _pages, _revision, _problem, _generation, _last_transfer, _last_page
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
    _edited.clear()
    _last_transfer = None
    _last_page = None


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
    global _pages, _revision, _generation, _last_transfer, _last_page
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
    for records in (_removed, _edited):
        for name, (_, _, snapshot) in list(records.items()):
            if value.get(name) != snapshot:
                del records[name]
    if _last_transfer and any(value.get(name) != items for name, items in _last_transfer['after'].items()):
        _last_transfer = None
    if _last_page and not _page_matches(value, _last_page):
        _last_page = None
    context.window_manager.axismeld_shelf = tab
    _redraw(context)
    return {'FINISHED'}


def _page_matches(value, record):
    return tuple(value) == record['order'] and value.get(record['name']) == record['after']


def _replace_page(op, context, value, tab):
    from copy import deepcopy
    global _last_page
    index = tuple(value).index(tab)
    before = value[tab]
    destination = tab
    if tab in _DEFAULTS:
        value[tab] = _DEFAULTS[tab].copy()
    else:
        del value[tab]
        destination = tuple(value)[max(0, index - 1)]
    result = _save(op, context, value, destination)
    if result == {'FINISHED'} and before != value.get(tab):
        _last_page = dict(name=tab, index=index, order=tuple(value),
                          before=deepcopy(before), after=deepcopy(value.get(tab)))
    return result


def _restore_page(op, context, value):
    record = _last_page
    if (not record or not op.revision or op.expected != record['name'] or
            not _page_matches(value, record)):
        return {'CANCELLED'}
    tab = record['name']
    value[tab] = record['before']
    if record['after'] is None:
        value = shelf_config.position_tab(value, tab, record['index'])
    # A successful save invalidates the post-operation snapshot. Failed writes keep it.
    return _save(op, context, value, tab)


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


def _transfer(op, context, tab):
    origin = active(context)
    current = pages()
    if (_problem or op.drag_token != _drag_token(origin) or op.origin or
            op.route not in {'copy', 'move', 'add'} or op.copy_index >= 0):
        return {'CANCELLED'}
    if op.route == 'add':
        if op.source != -1 or op.index != -1 or not op.destination:
            return {'CANCELLED'}
        source = None
    else:
        if op.source < 0:
            return {'CANCELLED'}
        if op.route == 'move':
            # A tab drop always has an explicit destination. Only the item popup
            # may move within the active page, using a gap in the original list.
            if origin == tab:
                if op.destination or op.index not in (0, len(current[tab])):
                    return {'CANCELLED'}
            elif op.index != -1:
                return {'CANCELLED'}
        elif op.index != -1 and (origin != tab or op.index != op.source + 1):
            return {'CANCELLED'}
        source = (origin, op.source)
    index = len(current[tab]) if op.index == -1 else op.index
    value = shelf_config.insert(current, tab, index, op.key, source, copy=op.route == 'copy')
    return _publish_transfer(op, context, tab, op.route, value)


def _publish_transfer(op, context, tab, route, value, *, move_from=None):
    global _last_transfer
    # An explicit source can differ from the active page. Moves must restore both lists.
    origin = move_from if move_from is not None else active(context)
    current = pages()
    if route == 'move' and origin == tab and value[tab] == current[tab]:
        return {'CANCELLED'}
    affected = {origin, tab}
    record = {
        'origin': origin,
        'route': route,
        'count': getattr(op, 'span_size', 1),
        'before': {name: current[name].copy() for name in affected},
        'after': {name: value[name].copy() for name in affected},
        'removed': {name: _removed[name] for name in affected if name in _removed},
        'edited': {name: _edited[name] for name in affected if name in _edited},
    }
    result = _save(op, context, value, tab)
    if result == {'FINISHED'}:
        _last_transfer = record
    return result


def _undo_transfer(op, context, value, tab):
    global _last_transfer
    record = _last_transfer
    if (not record or not op.revision or tab not in record['after'] or
            any(value.get(name) != items for name, items in record['after'].items())):
        return {'CANCELLED'}
    value.update(record['before'])
    result = _save(op, context, value, record['origin'])
    if result == {'FINISHED'}:
        _last_transfer = None
        _removed.update(record['removed'])
        _edited.update(record['edited'])
    return result


def _search_command(key, command):
    """Accept only a fixed menu body, never the search text or the captured source."""
    node = _COMMANDS.get(key)
    if (key in _LEGACY_TANGENTS or not node or node.get('option_owner') or
            node.get('kind') != 'command' or node.get('command') != command):
        return False
    if command in menubar_runtime.CORE_COMMANDS:
        return True
    from axismeld.modeling_registry import SPECS
    spec = SPECS.get(command)
    return bool(spec and spec.replayable and spec.calls and not command.endswith('.options') and
                all(not call.kwargs and not call.invoke and not call.finish_edit for call in spec.calls))


class WM_OT_axismeld_shelf_drop(_Shelf, Operator):
    bl_idname = 'wm.axismeld_shelf_drop'
    bl_label = 'Add to Shelf'
    search_command: StringProperty(options=_hidden)
    key: StringProperty(options=_hidden)
    source: IntProperty(default=-1, options=_hidden)
    index: IntProperty(default=-1, options=_hidden)
    origin: StringProperty(options=_hidden)
    destination: StringProperty(options=_hidden)
    drag_token: StringProperty(options=_hidden)
    copy_index: IntProperty(default=-1, options=_hidden)
    route: StringProperty(options=_hidden)

    @classmethod
    def description(cls, context, properties):
        if getattr(properties, 'route', '') == 'move':
            if properties.index == 0:
                return _t(context, 'Move to the start of this shelf', '移动到此页开头')
            return _t(context, 'Move to the end of this shelf', '移动到此页末尾')
        if getattr(properties, 'route', '') == 'copy':
            if properties.index >= 0:
                return _t(context, 'Duplicate after this item', '在此项后复制一份')
            return _t(context, 'Copy to the end of this shelf', '复制到此页末尾')
        return _t(context, 'Add to Shelf', '添加到工具架')

    def execute(self, context):
        search = getattr(self, 'search_command', '')
        if search and not _search_command(self.key, search):
            self.report({'WARNING'}, _t(context, 'Only fixed commands without options can be added from search',
                                        '搜索结果只支持添加不带参数的固定命令'))
            return {'CANCELLED'}
        tab = self.destination or active(context)
        if self.key not in _ALLOWED or tab not in pages():
            return {'CANCELLED'}
        if self.key.startswith(shelf_plugins.PREFIX) and self.source < 0 and getattr(self, 'copy_index', -1) < 0:
            # New add-on entries require live discovery. Existing slots can still be moved or copied.
            return {'CANCELLED'}
        # An indexed middle-drag belongs to the row drawn at press time.
        # Another window can change both the active tab and the in-memory revision.
        if self.drag_token and self.drag_token != _drag_token(active(context)):
            return {'CANCELLED'}
        try:
            if getattr(self, 'route', ''):
                return _transfer(self, context, tab)
            index = len(pages()[tab]) if self.index == -1 else self.index
            source = (self.origin or active(context), self.source) if self.source >= 0 else None
            if getattr(self, 'copy_index', -1) >= 0:
                if source or not self.drag_token or not self.origin or self.origin == tab:
                    return {'CANCELLED'}
                source = (self.origin, self.copy_index)
                value = shelf_config.insert(pages(), tab, index, self.key, source, copy=True)
                route = 'copy'
            else:
                value = shelf_config.insert(pages(), tab, index, self.key, source)
                route = 'move' if source else 'insert'
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return _publish_transfer(self, context, tab, route, value,
                                 move_from=source[0] if route == 'move' else None)


def panel_row(layout, context, command):
    """Tag exactly one real menu button. Its existing operator/property owns a plain click."""
    key = _PANEL_KEYS.get(command)
    if (key and context.area and context.area.type == 'VIEW_3D' and is_maya(context) and
            not getattr(context, 'is_menu_search', False)):
        layout.context_string_set('axismeld_panel_shelf_key', key)


def _option_key(owner, command):
    """Both surfaces must identify a gear already registered by the main menu."""
    entry = bar._SHELF_OPTIONS.get(owner)
    if not entry or entry['option_owner'] != owner:
        return ''
    field = 'command' if entry['kind'] == 'command' else 'action_key'
    option = bar._NODES[owner].get('options') or {}
    key = '#' + entry['id']
    if (not command or entry.get(field) != command or option.get(field) != command or
            option.get('kind') != entry['kind'] or _COMMANDS.get(key) is not entry):
        return ''
    return key


def _hotbox_option(row, command):
    from axismeld.maya_menu_catalog import MAYA_SHELF_OPTIONS, MAYA_SHELF_ROWS

    cell = MAYA_SHELF_OPTIONS.get(row)
    body = MAYA_SHELF_ROWS.get(cell[0]) if cell else None
    if not body or cell[2] != command:
        return None, ''
    parent, owner, primary = body
    node = bar._NODES.get(owner, {})
    field = 'command' if node.get('kind') == 'command' else 'action_key'
    if node.get(field) != primary or (node.get('options') or {}).get('id') != cell[1]:
        return None, ''
    return (parent, owner, command), _option_key(owner, command)


class WM_OT_axismeld_hotbox_shelf(_Shelf, Operator):
    bl_idname = 'wm.axismeld_hotbox_shelf'
    bl_label = 'Add to Shelf'

    row: StringProperty(options=_hidden)
    owner: StringProperty(options=_hidden)
    command: StringProperty(options=_hidden)
    option_box: BoolProperty(default=False, options=_hidden)

    def execute(self, context):
        from axismeld.maya_menu_catalog import MAYA_SHELF_ROWS

        command = self.command
        if self.option_box:
            entry, key = _hotbox_option(self.row, command)
        elif self.row.startswith('flow.'):
            from axismeld import hotbox_runtime, hotbox_workflow, workflow_shelf
            binding = hotbox_workflow.binding(self.row)
            if (not binding or command != self.row or
                    binding.row not in hotbox_workflow.rows(hotbox_runtime._settings)):
                return {'CANCELLED'}
            entry = workflow_shelf.lookup(self.row, binding, _COMMANDS)
            key = entry[1] if entry else ''
            command = binding.key
        elif self.row in _PANEL_ROWS:
            entry = _PANEL_ROWS[self.row]
            key = entry[1]
        else:
            entry = MAYA_SHELF_ROWS.get(self.row)
            key = '#' + entry[1] if entry else ''
        node = _COMMANDS.get(key, {})
        kind = node.get('kind')
        identity = node.get('action_key') if kind == 'action' else node.get('command')
        token = menubar_runtime.source_token(context)
        if (not entry or entry[0] != self.owner or entry[2] != command or
                not token or key not in _ALLOWED or identity != command or
                not menubar_runtime.available(context, kind, identity, token)[0]):
            self.report({'WARNING'}, _t(context, 'Use a static command with the main shelf visible',
                                        '请显示主工具架并选择可用的固定命令'))
            return {'CANCELLED'}
        tab = active(context)
        if _problem:
            self.report({'WARNING'}, _t(context, 'Shelf unchanged. ', '工具架未更改。') + _problem)
            return {'CANCELLED'}
        return bpy.ops.wm.axismeld_shelf_drop('EXEC_DEFAULT', False, key=key, destination=tab,
                                           route='add', drag_token=_drag_token(tab))



class WM_OT_axismeld_shelf_tab(_Shelf, Operator):
    bl_idname = 'wm.axismeld_shelf_tab'
    bl_label = 'Select Shelf'
    tab: StringProperty(options=_hidden)

    def execute(self, context):
        if self.tab not in pages():
            return {'CANCELLED'}
        context.window_manager.axismeld_shelf = self.tab
        if self.tab in {'Curves', 'Surfaces'}:
            from axismeld import cad_runtime
            cad_runtime.prepare_shelf()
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


class WM_OT_axismeld_shelf_file(_Shelf, Operator):
    bl_idname = 'wm.axismeld_shelf_file'
    bl_label = 'Shelf (.axmshelf)'
    action: StringProperty(options=_hidden)
    tab: StringProperty(options=_hidden)
    revision: StringProperty(options=_hidden)
    filepath: StringProperty(subtype='FILE_PATH', maxlen=1024, options=_hidden)
    filter_glob: StringProperty(default='*' + shelf_config.PAGE_SUFFIX, options=_hidden)

    def invoke(self, context, event):
        if self.action in {'export', 'export_v1'}:
            if not self.filepath:
                name = bpy.path.clean_name(self.tab).strip(' .') or 'Shelf'
                suffix = '_v1' if self.action == 'export_v1' else ''
                self.filepath = 'Shelf_' + name + suffix + shelf_config.PAGE_SUFFIX
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        if (_problem or self.tab != active(context) or self.revision != _revision_token() or
                self.action not in {'import', 'export', 'export_v1'}):
            return {'CANCELLED'}
        try:
            if self.action in {'export', 'export_v1'}:
                if shelf_config.load_snapshot(path(), _DEFAULTS, _ALLOWED)[1] != _revision:
                    raise shelf_config.ShelfChangedError()
                name = self.filepath
                if name and not name.endswith(('\\', '/')) and not Path(name).suffix:
                    name += shelf_config.PAGE_SUFFIX
                if self.action == 'export_v1':
                    shelf_config.export_page(name, self.tab, pages()[self.tab], _ALLOWED, legacy=True)
                    self.report({'INFO'}, _t(context, 'Exported v1 without styles, right-click or double-click commands',
                                            '已导出 v1 副本，不含外观、右键和双击命令'))
                else:
                    shelf_config.export_page(name, self.tab, pages()[self.tab], _ALLOWED)
                    count = sum(bool(shelf_config.double_click(item)) for item in pages()[self.tab])
                    self.report({'INFO'}, _t(context, f'Shelf exported · Double-click commands: {count}',
                                            f'工具架已导出 · 双击命令 {count} 个') if count else
                                _t(context, 'Shelf exported', '已导出工具架'))
            else:
                name, items, digest = shelf_config.read_page(self.filepath, _ALLOWED)
                bars = items.count('|')
                # The confirmation dialog owns its own lifetime after the file browser closes.
                result = bpy.ops.wm.axismeld_shelf_edit(
                    'INVOKE_DEFAULT', action='import_page', tab=self.tab, revision=self.revision,
                    source_path=self.filepath, expected=digest, name=name, source_tab=name,
                    buttons=len(items)-bars, separators=bars,
                    styled=sum(isinstance(item, dict) and any(item[k] for k in ('label', 'icon', 'tip'))
                               for item in items),
                    popup_count=sum(len(shelf_config.popup(item)) for item in items),
                    double_count=sum(bool(shelf_config.double_click(item)) for item in items))
                if 'CANCELLED' in result:
                    return {'CANCELLED'}
        except (OSError, ValueError, RuntimeError) as error:
            return _page_error(self, context, error)
        return {'FINISHED'}


_binding_cache = {}


def _bindable(key):
    if not key or key == '|' or key not in _ALLOWED or key.startswith(shelf_plugins.PREFIX):
        return False
    if not key.startswith('#'):
        return True
    command = _COMMANDS[key].get('command')
    if key.startswith('#application.command.') and command in _PANEL_KEYS:
        # Keep both source IDs for drag and drop, but offer a single assignment.
        if _search_command(_PANEL_KEYS[command], command):
            return False
    return bool(command and _search_command(key, command))


def _bindings(context):
    # Non-suggestion search callbacks also run on redraw. Cache only static labels and keys.
    view = context.preferences.view
    language = view.language if view.use_translate_interface else ''
    if language not in _binding_cache:
        labels = {}
        for key in sorted(_ALLOWED):
            if _bindable(key):
                labels[f'{_label(key, context)} · {key}'] = key
        if len(_binding_cache) >= 4:
            _binding_cache.clear()
        _binding_cache[language] = labels
    return _binding_cache[language]


def _keep(context):
    return _t(context, 'Keep current command', '保留当前命令')


def _binding_search(_self, context, _text):
    return (_keep(context), *_bindings(context)) if context else ()


def _popup_choices(self, context):
    zh = context is not None and _t(context, 'en', 'zh') == 'zh'
    # Python reads and writes enum identifiers with a null context. Keep the
    # numbers stable even when a change of primary makes an existing row invalid.
    key = _draft_key(self, context) if context else ''
    available = _ALLOWED.popup_choices(key)
    # OperatorProperties stores enum numbers. Don't ask for enum strings here,
    # which would recurse through this items callback.
    used = {self.get(f'popup_{i}', 0) for i in range(shelf_config.MAX_POPUP)}
    # Strings belong to the module, stable enum values survive omission of the primary action.
    return [('NONE', '无' if zh else 'None', '', 0)] + [
        (cmd, names[int(zh)], cmd, n) for n, (cmd, names) in enumerate(_POPUP.items(), 1)
        if cmd in available or (n in used and cmd in menubar_runtime.CORE_COMMANDS)]


def _draft_key(self, context):
    if not self.primary or self.primary == _keep(context):
        return self.expected
    return _bindings(context).get(self.primary, '')


def _double_choices(self, context):
    zh = context is not None and _t(context, 'en', 'zh') == 'zh'
    # RNA can request identifiers without a drawing context. Keep stable values
    # and the current draft even when a new primary makes it invalid.
    key = _draft_key(self, context) if context else self.expected
    available = _ALLOWED.double_choices(key) if context else _DOUBLE_COMMANDS
    default = ('默认 · 工具设置' if zh else 'Default · Tool Settings') if key in _TOOLS else (
        '无' if zh else 'None')
    return [('NONE', default, '', 0)] + [
        (cmd, names[int(zh)], cmd, n) for n, (cmd, names) in enumerate(_POPUP.items(), 1)
        if cmd in available or (cmd in _DOUBLE_COMMANDS and cmd == self.double_draft)]


def _remember_double(self, _context):
    self.double_draft = self.double_click


_ROW_CONTROLS = (
    ('UP', 'Move Up', 'TRIA_UP'),
    ('DOWN', 'Move Down', 'TRIA_DOWN'),
    ('REMOVE', 'Remove Command', 'X'),
)


def _popup_rows(op):
    return [getattr(op, f'popup_{i}') for i in range(shelf_config.MAX_POPUP)]


def _popup_neighbor(rows, index, step):
    i = index + step
    while 0 <= i < len(rows):
        if rows[i] != 'NONE':
            return i
        i += step
    return None


class WM_OT_axismeld_shelf_appearance(_Shelf, Operator):
    bl_idname = 'wm.axismeld_shelf_appearance'
    bl_label = 'Edit Shelf Button'
    tab: StringProperty(options=_hidden)
    revision: StringProperty(options=_hidden)
    index: IntProperty(default=-1, options=_hidden)
    expected: StringProperty(options=_hidden)
    primary: StringProperty(search=_binding_search, search_options=set(), options={'SKIP_SAVE'})
    double_draft: StringProperty(options=_hidden)
    double_click: bpy.props.EnumProperty(items=_double_choices, update=_remember_double,
                                         options={'SKIP_SAVE'})
    caption: StringProperty(options={'SKIP_SAVE'})
    hint: StringProperty(options={'SKIP_SAVE'})
    badge: StringProperty(options={'SKIP_SAVE'})
    icon: bpy.props.EnumProperty(
        items=[('DEFAULT', 'Default', '', 'FILE_REFRESH', 0)] + [
            (key, key.replace('_', ' ').title(), '', key, n)
            for n, key in enumerate(shelf_config.ICONS, 1)],
        default='DEFAULT', options={'SKIP_SAVE'})
    reset: bpy.props.BoolProperty(options={'SKIP_SAVE'})
    popup_0: bpy.props.EnumProperty(items=_popup_choices, options={'SKIP_SAVE'})
    popup_1: bpy.props.EnumProperty(items=_popup_choices, options={'SKIP_SAVE'})
    popup_2: bpy.props.EnumProperty(items=_popup_choices, options={'SKIP_SAVE'})
    popup_3: bpy.props.EnumProperty(items=_popup_choices, options={'SKIP_SAVE'})
    popup_edit: bpy.props.EnumProperty(
        items=[('IDLE', 'Right-click Commands', '')] + [
            (f'{action}_{i}', label, label)
            for i in range(shelf_config.MAX_POPUP) for action, label, _icon in _ROW_CONTROLS],
        default='IDLE', options=_hidden)

    def check(self, context):
        # Keep all edits local to this dialog, including repeated arrow clicks.
        if self.popup_edit == 'IDLE':
            return True
        action, slot = self.popup_edit.split('_')
        self.popup_edit = 'IDLE'
        i = int(slot)
        rows = _popup_rows(self)
        if rows[i] == 'NONE':
            return True
        if action == 'REMOVE':
            rows.pop(i)
            rows = [cmd for cmd in rows if cmd != 'NONE']
            rows += ['NONE'] * (shelf_config.MAX_POPUP - len(rows))
        else:
            j = _popup_neighbor(rows, i, -1 if action == 'UP' else 1)
            if j is None:
                return True
            rows[i], rows[j] = rows[j], rows[i]
        for index, command in enumerate(rows):
            setattr(self, f'popup_{index}', command)
        return True

    def _current(self, context):
        if (_problem or self.tab != active(context) or self.revision != _revision_token() or
                self.expected == '|' or self.expected not in _ALLOWED):
            return None
        items = pages()[self.tab]
        if 0 <= self.index < len(items) and shelf_config.action(items[self.index]) == self.expected:
            return items[self.index]
        return None

    def invoke(self, context, event):
        item = self._current(context)
        if item is None:
            return {'CANCELLED'}
        style = item if isinstance(item, dict) else {}
        self.primary = _keep(context)
        self.double_click = shelf_config.double_click(item) or 'NONE'
        self.caption = style.get('label', '')
        self.hint = style.get('tip', '')
        self.icon = style.get('icon') or 'DEFAULT'
        self.badge = style.get('badge', '')
        commands = shelf_config.popup(item)
        self.popup_edit = 'IDLE'
        for i in range(shelf_config.MAX_POPUP):
            setattr(self, f'popup_{i}', commands[i] if i < len(commands) else 'NONE')
        self.reset = False
        return context.window_manager.invoke_props_dialog(
            self, width=390, title=_t(context, 'Edit Shelf Button', '编辑工具架按钮'),
            confirm_text=_t(context, 'Apply', '应用'))

    def draw(self, context):
        layout = self.layout
        layout.label(text=_t(context, 'Action', '原操作') + ' · ' + _label(self.expected, context),
                     translate=False)
        layout.prop(self, 'primary', text=_t(context, 'Main Command', '主命令'), translate=False)
        key = _draft_key(self, context)
        choices = _ALLOWED.double_choices(key)
        double = self.double_click
        conflict = double != 'NONE' and double not in choices
        if choices or conflict:
            row = layout.row()
            row.alert = conflict
            row.prop(self, 'double_click', text=_t(context, 'Double-click Command', '双击命令'),
                     translate=False)
            if conflict:
                message = (('Choose another command or restore Tool Settings.',
                            '请更换双击命令或恢复默认工具设置。') if choices else
                           ('This command has no double-click action. Choose None.',
                            '此主命令不支持双击，请将双击命令设为“无”。'))
                layout.label(text=_t(context, *message), icon='ERROR', translate=False)
        col = layout.column()
        col.enabled = not self.reset
        col.prop(self, 'caption', text=_t(context, 'Display Name', '显示名'), translate=False)
        col.prop(self, 'hint', text=_t(context, 'Tooltip', '悬停提示'), translate=False)
        col.prop(self, 'icon', text=_t(context, 'Icon', '图标'), translate=False)
        badge = col.row()
        badge.enabled = self.icon != 'DEFAULT' or bool(self.badge)
        badge.prop(self, 'badge', text=_t(context, 'Icon Label', '图标角标'), translate=False)
        col.label(text=_t(context, 'Icon badge · 1 Han character or 1–2 letters/digits',
                          '选定图标后可标注 1 个汉字或 1–2 个英文字母、数字'), translate=False)
        layout.prop(self, 'reset', text=_t(context, 'Restore Default Appearance', '恢复默认外观'),
                    translate=False)
        layout.separator()
        layout.label(text=_t(context, 'Right-click commands · None removes a row',
                             '右键附加命令 · 选“无”移除该行'), translate=False)
        rows = _popup_rows(self)
        allowed = _ALLOWED.popup_choices(key)
        conflicts = {cmd for cmd in rows if cmd != 'NONE' and (cmd not in allowed or rows.count(cmd) > 1)}
        for i, cmd in enumerate(rows):
            row = layout.row(align=True)
            field = row.row(align=True)
            field.alert = cmd in conflicts
            field.prop(self, f'popup_{i}', text=str(i + 1))
            for action, _label_text, icon in _ROW_CONTROLS:
                button = row.row(align=True)
                button.enabled = cmd != 'NONE' and (
                    action == 'REMOVE' or _popup_neighbor(rows, i, -1 if action == 'UP' else 1) is not None)
                button.prop_enum(self, 'popup_edit', f'{action}_{i}', text='', icon=icon)
        if conflicts:
            layout.label(text=_t(context, 'Replace or remove repeated commands, including the main command.',
                                 '请更换或移除重复项，右键命令不能与主命令相同。'),
                         icon='ERROR', translate=False)

    def execute(self, context):
        item = self._current(context)
        if item is None:
            return {'CANCELLED'}
        try:
            key = self.expected
            if self.properties.is_property_set('primary') and self.primary != _keep(context):
                key = _bindings(context).get(self.primary)
                if not _bindable(key):
                    self.report({'WARNING'}, _t(context, 'Choose a registered shelf command.',
                                                '请选择已登记的工具架命令。'))
                    return {'CANCELLED'}
            replacement = key if self.reset else shelf_config.appearance(
                key, self.caption.strip(), self.hint.strip(),
                '' if self.icon == 'DEFAULT' else self.icon, self.badge.strip())
            popup = shelf_config.popup(item)
            if any(self.properties.is_property_set(f'popup_{i}') for i in range(shelf_config.MAX_POPUP)):
                names = (getattr(self, f'popup_{i}') for i in range(shelf_config.MAX_POPUP))
                popup = [k for k in names if k != 'NONE']
            if key != self.expected and not set(popup).issubset(_ALLOWED.popup_choices(key)):
                self.report({'WARNING'}, _t(context, 'Change the conflicting right-click command first.',
                                            '请先修改与新主命令冲突的右键附加命令。'))
                return {'CANCELLED'}
            double = shelf_config.double_click(item)
            if self.properties.is_property_set('double_click'):
                double = '' if self.double_click == 'NONE' else self.double_click
            if double and double not in _ALLOWED.double_choices(key):
                self.report({'WARNING'}, _t(context, 'Change or clear the conflicting double-click command.',
                                            '请更换或清除与主命令冲突的双击命令。'))
                return {'CANCELLED'}
            replacement = shelf_config.with_double_click(replacement, double, _ALLOWED)
            replacement = shelf_config.with_popup(replacement, popup, _ALLOWED)
        except ValueError:
            self.report({'WARNING'}, _t(context, 'Check the button style and remove duplicate commands.',
                                       '请检查按钮外观并移除重复命令。'))
            return {'CANCELLED'}
        if replacement == item:
            return {'CANCELLED'}
        value = {tab: items.copy() for tab, items in pages().items()}
        value[self.tab][self.index] = replacement
        result = _save(self, context, value, self.tab)
        if result == {'FINISHED'}:
            _edited[self.tab] = (self.index, item, value[self.tab].copy())
        return result


class WM_OT_axismeld_shelf_edit(_Shelf, Operator):
    bl_idname = 'wm.axismeld_shelf_edit'
    bl_label = 'Edit Shelf'
    action: StringProperty(options=_hidden)
    source_path: StringProperty(options=_hidden)
    source_tab: StringProperty(options=_hidden)
    buttons: IntProperty(options=_hidden)
    separators: IntProperty(options=_hidden)
    styled: IntProperty(options=_hidden)
    popup_count: IntProperty(options=_hidden)
    double_count: IntProperty(options=_hidden)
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
                self.layout.label(text=_t(context, f'Buttons with custom styles: {self.styled}',
                                          f'自定义外观按钮 · {self.styled}'), translate=False)
                if self.popup_count:
                    self.layout.label(text=_t(context, f'Right-click commands: {self.popup_count}',
                                              f'右键附加命令 · {self.popup_count}'), translate=False)
                if self.double_count:
                    self.layout.label(text=_t(context, f'Double-click commands: {self.double_count}',
                                              f'双击命令 · {self.double_count}'), translate=False)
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
        elif ((self.action == 'delete' and tab not in _DEFAULTS) or
              (self.action == 'reset' and tab in _DEFAULTS)):
            return _replace_page(self, context, value, tab)
        elif self.action == 'restore_page':
            return _restore_page(self, context, value)
        elif self.action == 'save':
            return _save(self, context, value, tab)
        elif self.action == 'separator':
            value[tab].append('|')
        elif self.action == 'undo_transfer':
            return _undo_transfer(self, context, value, tab)
        elif self.action == 'undo_appearance':
            if not self.revision or tab not in _edited:
                return {'CANCELLED'}
            index, item, snapshot = _edited[tab]
            if self.index != index or snapshot != value[tab] or self.expected != shelf_config.action(item):
                return {'CANCELLED'}
            value[tab][index] = item
        elif self.action == 'restore':
            if _problem or tab != active(context) or tab not in _removed:
                return {'CANCELLED'}
            index, key, snapshot = _removed[tab]
            if snapshot != value[tab]:
                return {'CANCELLED'}
            if ((self.index >= 0 and self.index != index) or
                    (self.expected and self.expected != shelf_config.action(key))):
                return {'CANCELLED'}
            value[tab].insert(index, key)
        elif self.action in {'remove', 'left', 'right', 'separator_before', 'separator_after',
                             'remove_before', 'remove_after'}:
            items = value[tab]
            i = self.index
            if (tab != active(context) or not 0 <= i < len(items) or
                    shelf_config.action(items[i]) != self.expected):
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
    if isinstance(key, dict):
        return key['label'] or _label(key['key'], context)
    if key == '|':
        return _t(context, 'Separator', '分隔线')
    if key.startswith(shelf_plugins.PREFIX):
        return shelf_plugins.identity(key)[2]
    if key.startswith('#'):
        node = _COMMANDS[key]
        if node.get('option_owner'):
            owner = bar._NODES[node['option_owner']]
            return (bar.iface(owner['label'], bar._caption_context(owner)) +
                    _t(context, ' · Options', ' · 选项'))
        if node.get('command') == pane_shelf.pane_renderer.MENU:
            return _t(context, 'Scene Renderer', '场景渲染器')
        return bar.iface(node['label'], bar._caption_context(node))
    entry = _TARGETS[key[1:]] if key.startswith('@') else (_TOOLS.get(key) or _PRIMITIVES[key])
    return _t(context, *entry[:2])


def _restore_option(layout, context, tab):
    if not _problem and _last_transfer and tab in _last_transfer['after']:
        en, zh = {
            'move': ('Undo Move to Shelf', '撤回工具架移动'),
            'copy': ('Undo Shelf Item Copy', '撤回工具架单项复制'),
            'add': ('Undo Add to Shelf Tab', '撤回拖入工具架页签'),
            'insert': ('Undo Add to Shelf', '撤回添加到工具架'),
        }[_last_transfer['route']]
        if _last_transfer.get('count', 1) > 1:
            if _last_transfer['route'] == 'copy':
                en, zh = 'Undo Copy of Shelf Items', '撤回工具架多项复制'
            else:
                en, zh = 'Undo Move of Shelf Items', '撤回工具架多项移动'
        op = layout.operator('wm.axismeld_shelf_edit', text=_t(context, en, zh),
                             translate=False, icon='LOOP_BACK')
        op.action, op.tab, op.revision = 'undo_transfer', tab, _revision_token()
    if not _problem and tab in _edited:
        index, item, _ = _edited[tab]
        current = pages()[tab][index]
        if (shelf_config.action(item) != shelf_config.action(current) or
                shelf_config.popup(item) != shelf_config.popup(current) or
                shelf_config.double_click(item) != shelf_config.double_click(current)):
            label = _t(context, 'Undo Button Edit', '撤回按钮修改')
        else:
            label = _t(context, 'Undo Button Appearance', '撤回按钮外观修改')
        op = layout.operator('wm.axismeld_shelf_edit', text=label, translate=False, icon='LOOP_BACK')
        op.action, op.tab, op.index = 'undo_appearance', tab, index
        op.expected, op.revision = shelf_config.action(item), _revision_token()
    if not _problem and tab in _removed:
        index, key, _ = _removed[tab]
        if key == '|':
            label = _t(context, 'Restore Removed Separator', '恢复刚移除的分隔线')
        else:
            label = _t(context, 'Restore Removed Button', '恢复刚移除的按钮') + ' · ' + _label(key, context)
        op = layout.operator('wm.axismeld_shelf_edit', text=label, translate=False, icon='LOOP_BACK')
        op.action, op.tab, op.index, op.expected = 'restore', tab, index, shelf_config.action(key)
        op.revision = _revision_token()


def _appearance_button(layout, tab, index, key, text):
    cell = layout.row(align=True)
    cell.operator_context = 'INVOKE_DEFAULT'
    cell.enabled = not _problem
    op = cell.operator('wm.axismeld_shelf_appearance', text=text, translate=False, icon='GREASEPENCIL')
    op.tab, op.index, op.expected, op.revision = tab, index, key, _revision_token()


_position_choices = ()


def _position_pages(self, context):
    # Blender may query an OperatorProperties wrapper rather than the Python operator.
    return _position_choices


class WM_OT_axismeld_shelf_position(_Shelf, Operator):
    bl_idname = 'wm.axismeld_shelf_position'
    bl_label = 'Place Shelf Item'
    index: IntProperty(default=-1, options=_hidden)
    key: StringProperty(options=_hidden)
    stamp: StringProperty(options=_hidden)
    destination: bpy.props.EnumProperty(items=_position_pages, options={'SKIP_SAVE'})
    position: IntProperty(min=1, max=shelf_config.MAX_ITEMS, options={'SKIP_SAVE'})
    span_size: IntProperty(default=1, min=1, max=shelf_config.MAX_ITEMS, options={'SKIP_SAVE'})
    duplicate: bpy.props.BoolProperty(options={'SKIP_SAVE'})

    def _current(self, context):
        origin = active(context)
        items = pages()[origin]
        return (not _problem and self.stamp == _drag_token(origin) and self.key in _ALLOWED and
                0 <= self.index < len(items) and shelf_config.action(items[self.index]) == self.key)

    def invoke(self, context, event):
        global _position_choices
        if not self._current(context):
            return {'CANCELLED'}
        # Keep dynamic enum strings alive, including translated and disambiguated labels.
        self._choices = tuple((tab, _title(context, tab), '', i) for i, tab in enumerate(pages()))
        _position_choices = self._choices
        self.destination = active(context)
        self.position = self.index + 1
        self.span_size = 1
        self.duplicate = False
        self._last_target = (self.destination, self.duplicate, self.span_size)
        return context.window_manager.invoke_props_dialog(
            self, width=405, title=_t(context, 'Place Shelf Item', '指定工具架位置'),
            confirm_text=_t(context, 'Apply', '应用'), translate=False)

    def _slots(self, context):
        if not self._current(context) or self.destination not in pages():
            return None
        slots = pages()[self.destination].copy()
        if self.destination == active(context) and not self.duplicate:
            del slots[self.index:self.index + self.span_size]
        return slots

    def check(self, context):
        target = self.destination, self.duplicate, self.span_size
        if target != self._last_target:
            self._last_target = target
            slots = self._slots(context)
            if (slots is not None and self.index + self.span_size <= len(pages()[active(context)])
                    and self.position > len(slots) + 1):
                self.position = len(slots) + 1
        return True

    def draw(self, context):
        layout = self.layout
        slots = self._slots(context)
        if slots is None:
            layout.label(text=_t(context, 'Shelf changed. Reopen this dialog.', '工具架已变化，请重新打开。'),
                         translate=False, icon='ERROR')
            return
        origin = active(context)
        items = pages()[origin]
        end = self.index + self.span_size
        layout.label(text=f'{_title(context, origin)} · {self.index + 1} · {_label(items[self.index], context)}',
                     translate=False)
        if len(items) - self.index > 1 or self.span_size > 1:
            row = layout.row()
            row.alert = end > len(items)
            label = _t(context, 'Consecutive items', '连续项数')
            row.prop(self, 'span_size', text=f'{label} (1–{len(items) - self.index})', translate=False)
            if row.alert:
                layout.label(text=_t(context, 'Range exceeds the source shelf', '范围超出来源页末尾'),
                             icon='ERROR', translate=False)
                return
            if self.span_size > 1:
                hint = _t(context, 'Source (including separators)', '来源（含分隔线）')
                layout.label(text=f'{hint} · {self.index + 1}–{end} · {_label(items[end - 1], context)}',
                             translate=False)
        layout.prop(self, 'destination', text=_t(context, 'Shelf', '工具架'), translate=False)
        layout.prop(self, 'duplicate', text=_t(context, 'Copy instead of moving', '保留原项并复制'),
                    translate=False)
        if len(slots) + self.span_size > shelf_config.MAX_ITEMS:
            free = shelf_config.MAX_ITEMS - len(slots)
            layout.label(text=_t(context, f'Not enough space · {free} slots available',
                                 f'目标页空间不足 · 剩余 {free} 个位置'), icon='ERROR', translate=False)
            return
        row = layout.row()
        row.alert = self.position > len(slots) + 1
        label = (_t(context, 'Final position', '最终位置') if self.span_size == 1 else
                 _t(context, 'First item position', '首项最终位置'))
        row.prop(self, 'position', text=f'{label} (1–{len(slots) + 1})', translate=False)
        if row.alert:
            return
        first = self.position - 1
        last = first + self.span_size - 1
        slots[first:first] = items[self.index:end]
        for i in range(max(0, first - 1), min(len(slots), last + 2)):
            if first < i < last and self.span_size > 4:
                if i == first + 1:
                    layout.label(text=f'…  {self.span_size - 2}  …', translate=False)
                continue
            layout.label(text=f'{i + 1} · {_label(slots[i], context)}', translate=False,
                         icon='TRIA_RIGHT' if first <= i <= last else 'BLANK1')

    def execute(self, context):
        slots = self._slots(context)
        if (slots is None or self.index + self.span_size > len(pages()[active(context)]) or
                len(slots) + self.span_size > shelf_config.MAX_ITEMS or self.position > len(slots) + 1):
            self.report({'WARNING'}, _t(context, 'Shelf or position unavailable', '工具架或位置不可用'))
            return {'CANCELLED'}
        origin, tab = active(context), self.destination
        # insert() takes a gap in the original list, before it removes the source.
        gap = self.position - 1
        if not self.duplicate and tab == origin and self.index < gap:
            gap += self.span_size
        value = shelf_config.insert(pages(), tab, gap, self.key, (origin, self.index),
                                    copy=self.duplicate, count=self.span_size)
        return _publish_transfer(self, context, tab, 'copy' if self.duplicate else 'move', value)


class WM_OT_axismeld_shelf_targets(_Shelf, Operator):
    bl_idname = 'wm.axismeld_shelf_targets'
    bl_label = 'Copy or Move Shelf Item'
    index: IntProperty(default=-1, options=_hidden)
    key: StringProperty(options=_hidden)
    stamp: StringProperty(options=_hidden)

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'Duplicate here, move to either end, or copy or move to another shelf',
                  '在本项后方复制、移至本页首尾，或复制、移动到其他工具架页')

    def invoke(self, context, event):
        origin = active(context)
        index, key, stamp = self.index, self.key, self.stamp
        items = pages()[origin]
        if (_problem or stamp != _drag_token(origin) or not 0 <= index < len(items) or
                shelf_config.action(items[index]) != key):
            return {'CANCELLED'}

        def draw(menu, ctx):
            if _problem or active(ctx) != origin or _drag_token(origin) != stamp:
                return
            layout = menu.layout
            layout.operator_context = 'EXEC_DEFAULT'
            cell = layout.row()
            cell.enabled = len(pages()[origin]) < shelf_config.MAX_ITEMS
            op = cell.operator('wm.axismeld_shelf_drop', text=_t(ctx, 'Duplicate After This Item',
                               '在此项后复制一份'), icon='DUPLICATE', translate=False)
            op.route, op.key, op.source, op.index, op.drag_token = 'copy', key, index, index + 1, stamp
            row = layout.row(align=True)
            for gap, crossed, en, zh in (
                    (0, items[:index], 'Move to Start', '移至本页开头'),
                    (len(items), items[index + 1:], 'Move to End', '移至本页末尾')):
                cell = row.row(align=True)
                cell.enabled = any(item != items[index] for item in crossed)
                op = cell.operator('wm.axismeld_shelf_drop', text=_t(ctx, en, zh), translate=False)
                op.route, op.key, op.source, op.index, op.drag_token = 'move', key, index, gap, stamp
            cell = layout.row()
            cell.operator_context = 'INVOKE_DEFAULT'
            op = cell.operator('wm.axismeld_shelf_position', text=_t(ctx, 'Place at Position…', '指定位置…'),
                               icon='SORTSIZE', translate=False)
            op.key, op.index, op.stamp = key, index, stamp
            layout.separator()
            column = layout.column()
            for tab, target in pages().items():
                if tab == origin:
                    continue
                row = column.row(align=True)
                row.enabled = len(target) < shelf_config.MAX_ITEMS
                row.label(text=_title(ctx, tab), translate=False)
                for route, en, zh in (('copy', 'Copy', '复制'), ('move', 'Move', '移动')):
                    op = row.operator('wm.axismeld_shelf_drop', text=_t(ctx, en, zh), translate=False)
                    op.route, op.key, op.source, op.destination, op.drag_token = route, key, index, tab, stamp

        context.window_manager.popup_menu(draw, title=_label(items[index], context))
        return {'FINISHED'}


def _target_button(layout, tab, index, key, text=''):
    cell = layout.row(align=True)
    cell.enabled = not _problem
    cell.operator_context = 'INVOKE_DEFAULT'
    op = cell.operator('wm.axismeld_shelf_targets', text=text, icon='DUPLICATE', translate=False)
    op.index, op.key, op.stamp = index, key, _drag_token(tab)


# Built-in slots predate drag-in menu IDs. Map only equivalent tools, never
# labels or user-provided text (e.g. the unfilled circle is not a Disc).
_MODEL_OPTIONS = {
    'knife': ('maya.modeling.mesh_tools.multi_cut', 'tool.mesh_knife'),
    'loop_cut': ('maya.modeling.mesh_tools.insert_edge_loop', 'tool.mesh_loopcut'),
    'poly_build': ('maya.modeling.mesh_tools.quad_draw', 'tool.mesh_poly_build'),
    'edge_slide': ('maya.modeling.mesh_tools.slide_edge', 'tool.mesh_edge_slide'),
    'bevel': ('maya.modeling.edit_mesh.bevel', 'mesh.bevel_edges'),
    'extrude_region': ('maya.modeling.edit_mesh.extrude', 'mesh.extrude_region'),
}
_OPTION_ROWS = {
    **{key: row for key, (row, _) in _MODEL_OPTIONS.items()},
    **{key: 'maya.common.create.polygon_primitives.' + key
       for key in ('sphere', 'cube', 'cylinder', 'cone', 'torus', 'plane')},
    'nurbs_circle': 'maya.common.create.nurbs_primitives.circle',
    'surface_sphere': 'maya.common.create.nurbs_primitives.sphere',
    'surface_cylinder': 'maya.common.create.nurbs_primitives.cylinder',
    **{key: 'maya.common.modify.transformation_tools.' + key + '_tool'
       for key in ('move', 'rotate', 'scale')},
}


def _command_options(layout, context, key):
    node = _COMMANDS.get(key) or bar._NODES.get(_OPTION_ROWS.get(key))
    if not node or node.get('kind') != 'command':
        return
    option = node.get('options') or {}
    command = option.get('command')
    if option.get('kind') != 'command' or command not in bar.OPTION_COMMANDS:
        return
    if key in _MODEL_OPTIONS:
        _, body = _MODEL_OPTIONS[key]
        if node.get('command') != body or command != body + '.options':
            return
    token = menubar_runtime.source_token(context)
    enabled, reason = menubar_runtime.available(context, 'command', command, token)
    layout.separator()
    row = layout.row()
    row.enabled = bool(token and enabled)
    # These two open confirmation dialogs, not the persistent tool's last settings.
    caption = _label(key, context)
    if key == 'bevel':
        caption = _t(context, 'Bevel Edges', '边倒角')
    elif key == 'extrude_region':
        caption = _t(context, 'Extrude Region', '区域挤出')
    title = caption + _t(context, ' · Command Options…', ' · 命令选项…')
    op = row.operator('wm.axismeld_menubar_execute', text=title, translate=False, icon='PREFERENCES')
    op.kind, op.key, op.token, op.reason = 'command', command, token, reason or option['reason']


class WM_OT_axismeld_shelf_popup_command(_Shelf, Operator):
    bl_idname = 'wm.axismeld_shelf_popup_command'
    bl_label = 'Run Shelf Menu Command'
    index: IntProperty(default=-1, options=_hidden)
    tab: StringProperty(options=_hidden)
    revision: StringProperty(options=_hidden)
    command: StringProperty(options=_hidden)
    token: StringProperty(options=_hidden)

    def execute(self, context):
        if (_problem or self.tab != active(context) or self.revision != _revision_token() or
                not self.token or not 0 <= self.index < len(pages()[self.tab])):
            return {'CANCELLED'}
        item = pages()[self.tab][self.index]
        if (self.command not in shelf_config.popup(item) or
                self.command not in _ALLOWED.popup_choices(shelf_config.action(item))):
            return {'CANCELLED'}
        try:
            result = menubar_runtime.run(context, 'command', self.command, self.token)
        except (RuntimeError, ValueError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'} if 'RUNNING_MODAL' in result else result


def _popup_commands(layout, context, tab, index, item):
    shelf_marking.draw(layout, context, tab, index, item)
    commands = shelf_config.popup(item)
    if not commands:
        return
    token = menubar_runtime.source_token(context)
    layout.separator()
    for cmd in commands:
        row = layout.row()
        row.enabled = bool(token and menubar_runtime.available(context, 'command', cmd, token)[0])
        op = row.operator('wm.axismeld_shelf_popup_command', text=_t(context, *_POPUP[cmd]), translate=False)
        op.tab, op.index, op.revision = tab, index, _revision_token()
        op.command, op.token = cmd, token


def _binding_id(key, tab=None):
    if shelf_plugins.identity(key):
        return ''
    node = _COMMANDS.get(key)
    if node and node.get('kind') == 'command':
        return node.get('command')
    # Use the same select_box identity as the toolbox shortcut hint. Do not
    # infer bindings from a label, the saved icon or a secondary action.
    if key in {'select_box', 'select_lasso', 'select_circle', 'move', 'rotate', 'scale'}:
        from axismeld.adapter import TOOLS
        command = 'tool.select' if key == 'select_box' else next(
            (name for name, tool in TOOLS.items() if tool == 'builtin.' + key), '')
        if TOOLS.get(command) == 'builtin.' + key:
            return command
    if node and node.get('kind') == 'pane_shelf' and _PANEL_KEYS.get(node.get('command')) == key:
        return node['command']
    # The marking menu also uses the original toolbox lookup without a shelf tab.
    if tab is None:
        return ''
    if key in _TOOLS:
        if key == 'transform':
            return 'transform.universal_tool'
        from axismeld.modeling_mesh import MESH_TOOL_IDS
        matches = [name for name, tool in MESH_TOOL_IDS.items() if tool == 'builtin.' + key]
        return matches[0] if len(matches) == 1 else ''
    if key == 'fit' and _PRIMITIVES[key][3] == 'view3d.view_selected':
        return 'view.focus_selected'
    # Custom tabs can contain native add operators that bypass interactive placement.
    from .space_axismeld_layout import _SHELF_PLACEMENT
    page, command = _SHELF_PLACEMENT.get(key, (None, ''))
    if tab == page and command:
        body = bar._NODES.get(_OPTION_ROWS.get(key), {})
        if body.get('kind') == 'command' and body.get('command') == command:
            return command
    return ''


def _binding_source(context, key, command):
    """Resolve a marked non-shelf button again after its context menu closes."""
    if not context.area or not context.window or not is_maya(context):
        return ''
    from .space_axismeld_layout import toolbox_key_available, toolbox_region
    if context.area.type == 'TOPBAR' and not toolbox_region(context):
        source = shelf_marking._menu_source(context, key)
        return repr(source) if source and source[-1] == command else ''
    if context.area.type == 'VIEW_3D' and _PANEL_KEYS.get(command) == key:
        from axismeld import panel_repeat
        token = panel_repeat.token(context)
    elif toolbox_region(context):
        if not toolbox_key_available(context, key):
            return ''
        token = menubar_runtime.source_token(context)
    else:
        return ''
    return repr((token, context.area.as_pointer(), context.workspace.session_uid, context.mode)) if token else ''


def _binding_button(layout, context):
    return layout.operator('wm.axismeld_shelf_bindings', icon='PREFERENCES', translate=False,
                           text=_t(context, 'Edit Command Shortcuts…', '编辑命令快捷键…'))


def draw_source_bindings(layout, context):
    """Only direct AxisMeld buttons, never native shortcut entries or a secondary action."""
    if not context.area or getattr(context, 'is_menu_search', False):
        return
    from .space_axismeld_layout import toolbox_region
    marker = 'axismeld_toolbox_add' if toolbox_region(context) else {
        'TOPBAR': 'axismeld_menu_marking', 'VIEW_3D': 'axismeld_panel_shelf_key'}.get(context.area.type)
    key = getattr(context, marker, '') if marker else ''
    button = getattr(context, 'button_operator', None)
    if not key or not button:
        return
    command = _binding_id(key, '')
    if not command or command.endswith('.options'):
        return
    identifier = button.bl_rna.identifier
    if toolbox_region(context):
        if (identifier != 'WM_OT_axismeld_shelf_action' or button.recent or
                button.axismeld_shelf_index != -1 or button.axismeld_shelf_key != key or
                (button.toolbox_id != 'builtin.' + key if button.toolbox_id else button.key != key)):
            return
    elif context.area.type == 'VIEW_3D' and identifier == 'OBJECT_OT_axismeld_m3_setting':
        if button.action != command:
            return
    elif (identifier != 'WM_OT_axismeld_menubar_execute' or button.kind != 'command' or
          button.key != command or button.token != menubar_runtime.source_token(context) or
          button.axismeld_shelf_index != -1 or button.editor_subject or
          button.axismeld_toolkit_settings or button.axismeld_show_settings or
          button.axismeld_shelf_key != (key if context.area.type == 'TOPBAR' else '')):
        return
    from axismeld import hotkey_keyboard
    source = _binding_source(context, key, command)
    if source and hotkey_keyboard.can_open_bindings(context, command):
        op = _binding_button(layout, context)
        op.expected, op.command, op.source = key, command, source


class WM_OT_axismeld_shelf_bindings(_Shelf, Operator):
    bl_idname = 'wm.axismeld_shelf_bindings'
    bl_label = 'Edit Command Shortcuts'
    tab: StringProperty(options=_hidden)
    index: IntProperty(default=-1, options=_hidden)
    revision: StringProperty(options=_hidden)
    expected: StringProperty(options=_hidden)
    command: StringProperty(options=_hidden)
    source: StringProperty(options=_hidden)

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'Show bindings for this command without running the shelf button',
                  '定位此命令的快捷键，不执行工具架按钮')

    def execute(self, context):
        from axismeld import hotkey_keyboard
        if not self.command or self.command != _binding_id(self.expected, self.tab):
            return {'CANCELLED'}
        if self.source:
            if (self.tab or self.index != -1 or
                    self.source != _binding_source(context, self.expected, self.command)):
                return {'CANCELLED'}
        elif (_problem or self.tab != active(context) or self.revision != _revision_token() or
              not 0 <= self.index < len(pages()[self.tab]) or
              shelf_config.action(pages()[self.tab][self.index]) != self.expected):
            return {'CANCELLED'}
        if not hotkey_keyboard.can_open_bindings(context, self.command):
            return {'CANCELLED'}
        return hotkey_keyboard.open_bindings(context, self.command)


class AXISMELD_MT_shelf_button(Menu):
    bl_label = 'Edit Shelf'

    def draw(self, context):
        tab = getattr(context, 'axismeld_shelf_tab', None)
        if not is_maya(context) or not tab or tab != active(context):
            return
        i = getattr(context, 'axismeld_shelf_index', -1)
        key = getattr(context, 'axismeld_shelf_key', None)
        items = pages()[tab]
        if not 0 <= i < len(items) or shelf_config.action(items[i]) != key:
            return

        def option(action, en, zh, icon):
            op = self.layout.operator('wm.axismeld_shelf_edit', text=_t(context, en, zh),
                                      translate=False, icon=icon)
            op.action, op.tab, op.index, op.expected = action, tab, i, key
            op.revision = _revision_token()

        self.layout.enabled = not _problem
        option('remove', 'Remove from Shelf', '从工具架移除', 'X')
        if key.startswith(shelf_plugins.PREFIX):
            reason = shelf_plugins.Catalog(bpy.types, context.workspace).reason(key)
            if reason:
                self.layout.label(text=_t(context, *reason), translate=False, icon='INFO')
        target_text = _t(context, 'Copy or Move To…', '复制或移动到…')
        if key == '|':
            _restore_option(self.layout, context, tab)
            _target_button(self.layout, tab, i, key, target_text)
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
        _appearance_button(self.layout, tab, i, key, _t(context, 'Edit Button…', '编辑按钮…'))
        from axismeld import hotkey_keyboard
        command = _binding_id(key, tab)
        if command and hotkey_keyboard.can_open_bindings(context, command):
            op = _binding_button(self.layout, context)
            op.tab, op.index, op.expected = tab, i, key
            op.revision, op.command = _revision_token(), command
        _restore_option(self.layout, context, tab)
        _target_button(self.layout, tab, i, key, target_text)
        _command_options(self.layout, context, key)
        _popup_commands(self.layout, context, tab, i, items[i])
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
            op = cell.operator('wm.axismeld_shelf_edit', text=_t(context, en, zh), translate=False, icon=icon)
            op.action, op.tab, op.index = action, tab, index
            op.revision = _revision_token()
        self.layout.separator()
        # Nested cells must share the row's alignment group. Otherwise popup
        # sizing treats each button as a new column and pushes later rows offscreen.
        column = self.layout.column()
        for i, item in enumerate(items):
            key = shelf_config.action(item)
            row = column.row(align=True)
            if key == '|':
                row.label(text=_label(key, context), translate=False)
            else:
                _appearance_button(row, tab, i, key, _label(item, context))
            _target_button(row, tab, i, key)
            for action, icon, allowed in (('left', 'TRIA_LEFT', i > 0), ('right', 'TRIA_RIGHT', i+1 < len(items)),
                                           ('remove', 'X', True)):
                cell = row.row(align=True)
                cell.enabled = allowed
                op = cell.operator('wm.axismeld_shelf_edit', text='', icon=icon)
                op.action, op.tab, op.index, op.expected = action, tab, i, key
                op.revision = _revision_token()
        if not items:
            self.layout.label(text=_t(context, 'Empty shelf', '此工具架为空'))


def _copy_sources(context, origin=''):
    destination = active(context)
    for number, (tab, items) in enumerate(pages().items(), 1):
        if tab == destination or (origin and tab != origin):
            continue
        slots = [(i, item) for i, item in enumerate(items) if shelf_config.action(item) != '|']
        if slots:
            yield number, tab, slots


# As for shelf_jump, keep enum strings alive while WM owns copied properties.
_copy_requests = {}


class WM_OT_axismeld_shelf_find_copy(_Shelf, Operator):
    bl_idname = 'wm.axismeld_shelf_find_copy'
    bl_label = 'Find and Copy Shelf Button'
    bl_property = 'choice'

    stamp: StringProperty(options=_hidden)
    origin: StringProperty(options=_hidden)
    choice_request: StringProperty(options=_hidden)
    choice: bpy.props.EnumProperty(items=popup_choices.items('choice'), options={'SKIP_SAVE'},
                                   translation_context='AXISMELD_SHELF_NAME')

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'Find by shelf, label or command and copy with styles, right-click and double-click commands',
                  '按页名、按钮名或命令查找，连同外观、右键和双击命令复制到本页末尾')

    def invoke(self, context, event):
        tab = active(context)
        if (_problem or self.stamp != _drag_token(tab) or len(pages()[tab]) >= shelf_config.MAX_ITEMS):
            return {'CANCELLED'}
        choices, slots = [], {}
        for number, source, items in _copy_sources(context, self.origin):
            title = _title(context, source)
            for index, item in items:
                key = shelf_config.action(item)
                label = _label(item, context)
                node = _COMMANDS.get(key, {})
                names = dict.fromkeys((label, title, source, _label(key, context),
                                       node.get('label'), node.get('command') or node.get('action_key'), key))
                text = f'{number:02d}/{index + 1:03d}  ' + ' · '.join(n for n in names if n)
                token = str(len(choices))
                choices.append((token, text, '', len(choices)))
                slots[token] = (source, index, key)
        if not choices:
            return {'CANCELLED'}
        popup_choices.bind(self, choice=choices)
        window = context.window.as_pointer()
        _copy_requests.pop(window, None)
        if len(_copy_requests) >= 8:
            del _copy_requests[next(iter(_copy_requests))]
        _copy_requests[window] = (self.choice_request, self.stamp, slots, self._popup_choices)
        context.window_manager.invoke_search_popup(self)
        return {'INTERFACE'}

    def execute(self, context):
        window = context.window.as_pointer()
        request = _copy_requests.get(window)
        if not request or request[0] != self.choice_request:
            return {'CANCELLED'}
        del _copy_requests[window]
        tab = active(context)
        if (_problem or request[1] != _drag_token(tab) or len(pages()[tab]) >= shelf_config.MAX_ITEMS or
                not self.properties.is_property_set('choice')):
            return {'CANCELLED'}
        slot = request[2].get(self.choice)
        if not slot:
            return {'CANCELLED'}
        source, index, key = slot
        return bpy.ops.wm.axismeld_shelf_drop('EXEC_DEFAULT', False, origin=source, copy_index=index,
                                           key=key, drag_token=request[1])


class AXISMELD_MT_shelf_copy(Menu):
    bl_label = 'Copy from Shelf'

    def draw(self, context):
        tab = active(context)
        sources = tuple(_copy_sources(context))
        if not sources:
            self.layout.label(text=_t(context, 'No buttons on other shelves', '其他页没有按钮'), translate=False)
            return
        self.layout.enabled = not _problem and len(pages()[tab]) < shelf_config.MAX_ITEMS
        stamp = _drag_token(tab)

        def search(text, origin=''):
            row = self.layout.row()
            row.operator_context = 'INVOKE_DEFAULT'
            op = row.operator('wm.axismeld_shelf_find_copy', text=text, icon='VIEWZOOM', translate=False)
            op.origin, op.stamp = origin, stamp

        search(_t(context, 'Search Other Shelves…', '搜索其他页按钮…'))
        self.layout.separator()
        compact = sum(len(keys) + 1 for _, _, keys in sources) > 40
        for number, tab, keys in sources:
            if compact:
                search(f'{number:02d}  {_title(context, tab)}  ({len(keys)})…', tab)
                continue
            bar.section_row(self.layout, context).label(text=_title(context, tab), translate=False)
            for index, item in keys:
                op = self.layout.operator('wm.axismeld_shelf_drop', text=_label(item, context), translate=False)
                op.key = shelf_config.action(item)
                # Keep the source slot even for plain buttons, so undo describes a copy.
                op.origin, op.copy_index = tab, index
                op.drag_token = _drag_token(active(context))


class AXISMELD_MT_shelf_pages(Menu):
    bl_label = 'Jump to Shelf'

    def draw(self, context):
        for name in pages():
            op = self.layout.operator('wm.axismeld_shelf_tab', text=_title(context, name),
                                      translate=False, icon='RADIOBUT_ON' if active(context) == name else 'RADIOBUT_OFF')
            op.tab = name


# invoke_search_popup copies RNA properties. Keep the enum strings alive per window.
_jump_requests = {}


class WM_OT_axismeld_shelf_jump(_Shelf, Operator):
    bl_idname = 'wm.axismeld_shelf_jump'
    bl_label = 'Jump to Shelf'
    bl_property = 'choice'

    choice_request: StringProperty(options=_hidden)
    choice: bpy.props.EnumProperty(items=popup_choices.items('choice'), options={'SKIP_SAVE'},
                                   translation_context='AXISMELD_SHELF_NAME')

    def invoke(self, context, event):
        names = tuple(pages())
        choices = []
        for i, name in enumerate(names):
            aliases = dict.fromkeys((_title(context, name), name, _NAMES.get(name, name)))
            label = f'{i + 1:02d}  ' + ' · '.join(aliases)
            choices.append((str(i), label, '', 'CHECKMARK' if name == active(context) else 'NONE', i))
        popup_choices.bind(self, choice=choices)
        window = context.window.as_pointer()
        _jump_requests.pop(window, None)
        if len(_jump_requests) >= 8:
            del _jump_requests[next(iter(_jump_requests))]
        _jump_requests[window] = (self.choice_request, _drag_token(active(context)), names,
                                  self._popup_choices)
        context.window_manager.invoke_search_popup(self)
        return {'INTERFACE'}

    def execute(self, context):
        window = context.window.as_pointer()
        request = _jump_requests.get(window)
        if not request or request[0] != self.choice_request:
            return {'CANCELLED'}
        del _jump_requests[window]
        names = tuple(pages())
        if (request[1] != _drag_token(active(context)) or request[2] != names or
                not self.properties.is_property_set('choice')):
            return {'CANCELLED'}
        choice = self.choice
        tab = next((name for i, name in enumerate(names) if str(i) == choice), None)
        if not tab or tab == active(context):
            return {'CANCELLED'}
        return bpy.ops.wm.axismeld_shelf_tab('EXEC_DEFAULT', False, tab=tab)


class AXISMELD_MT_shelf_navigation(Menu):
    bl_label = 'Navigate Shelves'

    def draw(self, context):
        names = tuple(pages())
        index = names.index(active(context))
        for delta, en, zh in ((-1, 'Previous Shelf', '上一个工具架'), (1, 'Next Shelf', '下一个工具架')):
            op = self.layout.operator('wm.axismeld_shelf_tab', text=_t(context, en, zh), translate=False)
            op.tab = names[(index + delta) % len(names)]
        self.layout.separator()
        self.layout.operator_context = 'INVOKE_DEFAULT'
        self.layout.operator('wm.axismeld_shelf_jump', text=_t(context, 'Jump to Shelf…', '跳转到工具架…'),
                             icon='VIEWZOOM', translate=False)


# Keep every registered shortcut reachable even when it is absent from the
# defaults, or the user has removed the last copy from a personal page.
_ADD_GROUPS = (
    ('Tools', '工具', tuple(_TOOLS)),
    ('Create and View', '创建与视图', tuple(k for k in _PRIMITIVES if k not in cad_commands.ITEMS)),
    ('Editors', '编辑器', tuple('@' + key for key in _TARGETS)),
    ('CAD Curves', 'CAD 曲线', tuple(k for k in cad_commands.CURVES if k != '|')),
    ('CAD Surfaces', 'CAD 曲面', tuple(k for k in cad_commands.SURFACES if k != '|')),
)


def _add_menu(index):
    en, _, keys = _ADD_GROUPS[index]

    def draw(self, context):
        for key in keys:
            op = self.layout.operator('wm.axismeld_shelf_drop', text=_label(key, context), translate=False)
            op.key, op.destination = key, active(context)
            op.drag_token = _drag_token(active(context))

    return type('AXISMELD_MT_shelf_add_' + str(index), (Menu,), {
        '__module__': __name__, 'bl_label': en, 'draw': draw})


class AXISMELD_MT_shelf_add(Menu):
    bl_label = 'Add Button'

    def draw(self, context):
        for i, (en, zh, _) in enumerate(_ADD_GROUPS):
            self.layout.menu('AXISMELD_MT_shelf_add_' + str(i), text=_t(context, en, zh), translate=False)


class WM_OT_axismeld_shelf_view(Operator):
    bl_idname = 'wm.axismeld_shelf_view'
    bl_label = 'Shelf Button Display'
    bl_options = {'INTERNAL'}

    style: StringProperty(options=_hidden)
    revision: StringProperty(options=_hidden)

    def execute(self, context):
        global _view_style, _view_revision
        if not is_maya(context) or not self.revision or self.revision != _view_revision:
            return {'CANCELLED'}
        try:
            _view_revision = shelf_config.save_view(path(), self.style, expected=self.revision)
        except shelf_config.ShelfChangedError:
            self.report({'WARNING'}, _t(context, 'Reload shelves before changing button display',
                                        '按钮显示已变更，请先重新加载工具架'))
            return {'CANCELLED'}
        except (OSError, ValueError):
            self.report({'WARNING'}, _t(context, 'Could not save shelf-view.json', '无法保存 shelf-view.json'))
            return {'CANCELLED'}
        _view_style = self.style
        _redraw(context)
        return {'FINISHED'}


class AXISMELD_MT_shelf_view(Menu):
    bl_label = 'Shelf Button Display'

    def draw(self, context):
        pages()
        if not _view_revision:
            self.layout.label(text=_t(context, 'Check shelf-view.json and reload shelves',
                                      '请检查 shelf-view.json 并重新加载工具架'), icon='ERROR', translate=False)
            return
        for style, en, zh in (
                ('DEFAULT', 'Default', '原样'),
                ('ICONS', 'Prefer Icons', '优先图标'),
                ('TEXT', 'Text Only', '仅文字'),
                ('BOTH', 'Text Beside Icons', '图标旁文字')):
            icon = 'RADIOBUT_ON' if style == _view_style else 'RADIOBUT_OFF'
            op = self.layout.operator('wm.axismeld_shelf_view', text=_t(context, en, zh),
                                      icon=icon, translate=False)
            op.style, op.revision = style, _view_revision


def _plugin_pin_reason(context, catalog, key, items):
    if reason := catalog.reason(key):
        return _t(context, *reason)
    if _problem or len(items) >= shelf_config.MAX_ITEMS:
        return _problem or _t(context, 'Shelf is full', '工具架已满')
    if any(shelf_config.action(item) == key for item in items):
        return _t(context, 'Already on this shelf', '本页已有此插件页签')
    return ''


def _plugin_reason(context, catalog, key, source):
    if reason := catalog.reason(key):
        return _t(context, *reason)
    from . import space_axismeld_dock as dock
    sidebar = dock._sidebar(source.area) if source else None
    if not sidebar:
        return _t(context, 'Requires a 3D viewport', '需要可用的三维视图')
    if context.workspace.get('axismeld_layout_locked') == 1 and (
            not dock._current(source.area) or sidebar.is_property_readonly('active_panel_category')):
        return _t(context, 'Unlock the workspace to expand the sidebar', '请解锁工作区以展开侧栏')
    return ''


def _open_plugin(context, key, index, revision, token):
    from . import space_axismeld_dock as dock

    # The timer retains only data. Check the live registry on click and once after real sidebar draw.
    def still_valid(ctx, *, live=True):
        if not is_maya(ctx):
            return False
        tab = active(ctx)
        items = pages()[tab]
        if (revision != _drag_token(tab) or not 0 <= index < len(items) or
                shelf_config.action(items[index]) != key):
            return False
        current = menubar_runtime._from_token(ctx, token, True)
        if not current or current.area != ctx.area:
            return False
        if not live:
            return True
        catalog = shelf_plugins.Catalog(bpy.types, ctx.workspace)
        return not _plugin_reason(ctx, catalog, key, current)

    source = menubar_runtime._from_token(context, token, True)
    if not source:
        return False
    with context.temp_override(window=source.window, area=source.area, region=source.region):
        return dock.show_plugin_category(source.window, source.area, key, still_valid)


class WM_OT_axismeld_shelf_plugin(_Shelf, Operator):
    bl_idname = 'wm.axismeld_shelf_plugin'
    bl_label = 'Open Add-on Tab'
    pin: BoolProperty(options=_hidden)
    token: StringProperty(options=_hidden)
    hint: StringProperty(options=_hidden)
    axismeld_shelf_index: IntProperty(default=-1, options=_hidden)
    axismeld_shelf_key: StringProperty(options=_hidden)
    axismeld_shelf_revision: StringProperty(options=_hidden)

    @classmethod
    def description(cls, context, properties):
        identity = shelf_plugins.identity(properties.axismeld_shelf_key)
        if not identity:
            return cls.bl_label
        package, panel, category = identity
        title = (_t(context, 'Add Add-on Tab', '添加插件页签') if properties.pin else
                 _t(context, 'Open Add-on Tab', '打开插件页签'))
        return '\n'.join(filter(None, (properties.hint, f'{title} · {category}', f'{package} · {panel}')))

    def execute(self, context):
        key, index = self.axismeld_shelf_key, self.axismeld_shelf_index
        revision = self.axismeld_shelf_revision
        if not is_maya(context) or not shelf_plugins.identity(key):
            return {'CANCELLED'}
        if not self.pin:
            return {'FINISHED'} if _open_plugin(context, key, index, revision, self.token) else {'CANCELLED'}
        tab = active(context)
        items = pages()[tab]
        catalog = shelf_plugins.Catalog(bpy.types, context.workspace)
        if (index != -1 or revision != _drag_token(tab) or key not in catalog.choices() or
                _plugin_pin_reason(context, catalog, key, items)):
            return {'CANCELLED'}
        value = shelf_config.insert(pages(), tab, len(items), key)
        return _publish_transfer(self, context, tab, 'insert', value)


class AXISMELD_MT_shelf_plugins(Menu):
    bl_label = 'Add Add-on Tab'

    @classmethod
    def poll(cls, context):
        return is_maya(context)

    def draw(self, context):
        tab = active(context)
        items = pages()[tab]
        catalog = shelf_plugins.Catalog(bpy.types, context.workspace)
        if not catalog.panels:
            self.layout.label(text=_t(context, 'No enabled add-on tabs in the 3D viewport',
                                      '暂无已启用的三维视图插件页签'), icon='INFO', translate=False)
        for key in catalog.choices():
            package, _, category = shelf_plugins.identity(key)
            reason = _plugin_pin_reason(context, catalog, key, items)
            row = self.layout.row()
            row.enabled = not reason
            op = row.operator('wm.axismeld_shelf_plugin', text=f'{category} · {package}',
                              icon='INFO' if reason else 'PLUGIN', translate=False)
            op.pin, op.hint = True, reason
            op.axismeld_shelf_key, op.axismeld_shelf_revision = key, _drag_token(tab)


class AXISMELD_MT_shelf(Menu):
    bl_label = 'Shelf'

    def draw(self, context):
        layout = self.layout
        layout.operator_context = 'INVOKE_DEFAULT'
        tab = active(context)

        def option(action, en, zh, icon):
            op = layout.operator('wm.axismeld_shelf_edit', text=_t(context, en, zh), icon=icon)
            op.action, op.tab = action, tab
            op.revision = _revision_token()

        from .space_axismeld_layout import _bar_switch
        _bar_switch(layout, context, 'TABS', _t(context, 'Shelf Tabs', '工具架选项卡'))
        layout.menu('AXISMELD_MT_shelf_view', text=_t(context, 'Button Display', '按钮显示'), translate=False)
        layout.menu('AXISMELD_MT_shelf_items', text=_t(context, 'Shelf Editor…', '工具架编辑器…'), icon='PREFERENCES')
        _restore_option(layout, context, tab)
        if not _problem and _last_page:
            name = _last_page['name']
            label = (_t(context, 'Restore Deleted Shelf', '恢复已删除的工具架')
                     if _last_page['after'] is None else
                     _t(context, 'Undo Shelf Reset', '撤回工具架重置'))
            op = layout.operator('wm.axismeld_shelf_edit', text=label + ' · ' + _title(context, name),
                                 translate=False, icon='LOOP_BACK')
            op.action, op.tab, op.expected = 'restore_page', tab, name
            op.revision = _revision_token()
        layout.menu('AXISMELD_MT_shelf_navigation', text=_t(context, 'Navigate Shelves', '导航工具架'))
        layout.separator()
        option('new', 'New Shelf…', '新建工具架…', 'ADD')
        layout.label(text=_t(context, 'Middle-drag a tool here or Ctrl Shift click a menu action',
                             '中键拖入工具，或 Ctrl+Shift 单击菜单命令'))
        layout.menu('AXISMELD_MT_shelf_add', text=_t(context, 'Add Button', '添加按钮'), icon='ADD')
        layout.menu('AXISMELD_MT_shelf_plugins', text=_t(context, 'Add Add-on Tab', '添加插件页签'),
                    translate=False, icon='PLUGIN')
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
                ('export_v1', 'Export v1 Without Styles, Right-click or Double-click…',
                 '导出 v1 副本（不含外观、右键和双击命令）…', 'DUPLICATE'),
                ('import', 'Import as New Shelf…', '导入为新工具架…', 'IMPORT')):
            if action == 'export_v1' and (not any(isinstance(item, dict) for item in pages()[tab]) or
                                          any(shelf_plugins.identity(shelf_config.action(item)) for item in pages()[tab])):
                continue
            row = layout.row()
            row.enabled = not _problem and (action != 'import' or len(pages()) < shelf_config.MAX_TABS)
            op = row.operator('wm.axismeld_shelf_file', text=_t(context, en, zh), translate=False, icon=icon)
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
    row.context_string_set('axismeld_shelf_destination', _drag_token(current))
    row.context_string_set('axismeld_shelf_current', current)
    row.scale_x = 1.08
    for name, items in pages().items():
        row.context_string_set('axismeld_shelf_room', _drop_room(items))
        row.context_string_set('axismeld_shelf_target', name)
        op = row.operator('wm.axismeld_shelf_tab', text=_title(context, name),
                          translate=False, depress=current == name)
        op.tab = name


def _drop_room(items):
    if _problem:
        return 'BLOCK'
    return 'FULL' if len(items) >= shelf_config.MAX_ITEMS else 'OPEN'


def _placement_feedback(context, source):
    """Read the actual modal once per shelf draw, independent of how it was invoked."""
    if not source or context.window != source.window or not is_maya(context):
        return '', ''
    from axismeld import primitive_workflow
    if not primitive_workflow._maya(context):
        return '', ''
    result = ('', '')
    for op in context.window.modal_operators:
        if op is None or op.bl_idname != 'VIEW3D_OT_interactive_add':
            continue
        props = op.properties
        shape = getattr(props, 'axismeld_shape', 'NONE')
        if shape == 'NONE' or not props.wait_for_input:
            continue
        if result[0]:
            return '', ''
        if shape == 'STANDARD':
            shape = props.primitive_type
        if props.axismeld_nurbs == 'NONE':
            command = next((key for key, (kind, _) in primitive_workflow.PLACEMENT.items()
                            if kind == shape), '')
            repeat = props.axismeld_repeat
        else:
            from axismeld import nurbs_primitives
            command = next((key for key, kind in nurbs_primitives.PLACEMENT.items()
                            if kind == shape), '')
            repeat = props.axismeld_nurbs == 'REPEAT'
        if not command:
            return '', ''
        hint = (_t(context, ' · Placing repeatedly', ' · 连续放置中') if repeat else
                _t(context, ' · Placing once', ' · 单次放置中'))
        result = command, hint
    return result


def draw_items(layout, context, source):
    row = layout.row(align=True)
    row.scale_x = 1.7
    row.scale_y = 1.7
    row.emboss = 'NORMAL'
    tab = active(context)
    row.context_string_set('axismeld_shelf_tab', tab)
    row.context_string_set('axismeld_shelf_drag', _drag_token(tab))
    items = pages()[tab]
    row.context_string_set('axismeld_shelf_room', _drop_room(items))
    feedback = _placement_feedback(context, source)
    # One draw has one source viewport. Capture lazily and retry an empty token.
    token = ''
    catalog = None
    if not items:
        row.label(text=_t(context, 'Middle-drag tools here', '用鼠标中键将工具拖到这里'), icon='ADD')
    for index, item in enumerate(items):
        key = shelf_config.action(item)
        style = item if isinstance(item, dict) else {}
        custom = '\n'.join(filter(None, (style.get('label'), style.get('tip'))))
        if key == '|':
            # A separator has no operator. Scope the context to its own slot
            # so other separators and the neighboring buttons keep their identity.
            cell = row.row(align=True)
            cell.context_string_set('axismeld_shelf_separator', str(index))
            cell.separator(type='LINE')
        elif key.startswith(shelf_plugins.PREFIX):
            if catalog is None:
                catalog = shelf_plugins.Catalog(bpy.types, context.workspace)
                token = token or menubar_runtime.source_token(context)
                viewport = menubar_runtime._from_token(context, token, True)
            reason = _plugin_reason(context, catalog, key, viewport)
            cell = row.row(align=True)
            cell.enabled = not reason
            if style.get('badge') and _view_style != 'TEXT':
                cell.context_string_set('axismeld_shelf_badge', style['badge'])
            title = _label(item, context)
            cell.context_string_set('axismeld_help', reason or style.get('tip') or title)
            icon = 'NONE' if _view_style == 'TEXT' else style.get('icon') or 'PLUGIN'
            op = cell.operator('wm.axismeld_shelf_plugin', text='' if _view_style == 'ICONS' else title,
                               translate=False, icon=icon)
            op.axismeld_shelf_index, op.axismeld_shelf_key = index, key
            op.axismeld_shelf_revision = _drag_token(tab)
            op.token, op.hint = token, reason or custom
        elif key.startswith('#'):
            node = _COMMANDS[key]
            kind = node['kind']
            command = node.get('command') or node.get('action_key')
            if not token:
                token = menubar_runtime.source_token(context)
            available, reason = menubar_runtime.available(context, kind, command, token)
            cell = row.row(align=True)
            cell.enabled = available
            if available and kind == 'command':
                cell.context_string_set('axismeld_handoff_button', key)
            title = _label(item, context)
            if style.get('badge') and _view_style != 'TEXT':
                cell.context_string_set('axismeld_shelf_badge', style['badge'])
            help_text = style.get('tip') or title
            if style and not available and reason:
                help_text = bar.tip(reason, 'Operator')
            placing = bool(feedback[0] and kind == 'command' and command == feedback[0])
            if placing:
                help_text += feedback[1]
            cell.context_string_set('axismeld_help', help_text)
            icon = (style.get('icon') or SHELF_COMMAND_ICONS.get(key)) if _view_style != 'TEXT' else None
            compact = _view_style == 'ICONS' or (_view_style == 'DEFAULT' and not style and key in SHELF_COMMAND_ICONS)
            caption = '' if icon and compact else title
            op = cell.operator('wm.axismeld_menubar_execute', text=caption, translate=False,
                               icon=icon or 'NONE', depress=placing)
            op.kind, op.key, op.token, op.reason = kind, command, token, reason or node.get('reason', '')
            if available and kind == 'action' and node.get('option_owner'):
                stamp = menubar_runtime.editor_stamp(context, command, token)
                cell.enabled = bool(stamp)
                op.editor_subject = stamp
            op.axismeld_shelf_index, op.axismeld_shelf_key = index, key
            op.axismeld_shelf_revision = _drag_token(tab)
            if style:
                op.axismeld_shelf_tip = '\n'.join(filter(None, (_label(key, context), custom)))
            if placing:
                op.axismeld_shelf_tip = (op.axismeld_shelf_tip + feedback[1]).lstrip(' ·')
        else:
            if style:
                cell = row.row(align=True)
                if style['badge'] and _view_style != 'TEXT':
                    cell.context_string_set('axismeld_shelf_badge', style['badge'])
                _button(cell, context, source, key, index=index, appearance=style, custom_tip=custom,
                        shelf_view=_view_style, placement_feedback=feedback)
            else:
                _button(row, context, source, key, index=index, shelf_view=_view_style,
                        placement_feedback=feedback)


classes = (WM_OT_axismeld_shelf_tab, WM_OT_axismeld_shelf_drop, WM_OT_axismeld_shelf_edit, WM_OT_axismeld_shelf_file,
           WM_OT_axismeld_shelf_appearance, WM_OT_axismeld_shelf_popup_command, WM_OT_axismeld_shelf_bindings,
           WM_OT_axismeld_shelf_position, WM_OT_axismeld_shelf_targets, WM_OT_axismeld_shelf_jump,
           WM_OT_axismeld_shelf_find_copy, *shelf_marking.classes,
           WM_OT_axismeld_hotbox_shelf,
           WM_OT_axismeld_shelf_plugin, AXISMELD_MT_shelf_plugins,
           *(_add_menu(i) for i in range(len(_ADD_GROUPS))), AXISMELD_MT_shelf_add,
           AXISMELD_MT_shelf_button, AXISMELD_MT_shelf_items, AXISMELD_MT_shelf_copy, AXISMELD_MT_shelf_pages,
           AXISMELD_MT_shelf_navigation, WM_OT_axismeld_shelf_view, AXISMELD_MT_shelf_view, AXISMELD_MT_shelf)
