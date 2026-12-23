# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Browse object namespaces, preview one precise transaction and hand it to Blender."""

from collections import defaultdict

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import namespace_io as io, namespace_plan as names


KEY = 'window.namespace_editor'
_ROWS = 12
_PATHS = (('NONE', 'None', ''), ('ACTIVE', 'Active', ''), ('UP', 'Parent', '')) + tuple(
    (f'PATH{i}', str(i + 1), '') for i in range(_ROWS))
_ACTIONS = (
    ('SELECT', 'Members', '成员选择'),
    ('ASSIGN', 'Move Selected', '移入所选'),
    ('RENAME', 'Rename', '重命名'),
    ('PARENT', 'Merge to Parent', '合并到父级'),
    ('ROOT', 'Merge to Root', '合并到根'),
)
_EDIT = {'SKIP_SAVE', 'TEXTEDIT_UPDATE'}


def _t(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _error(context, exc):
    if len(exc.args) == 2:
        return _t(context, exc.args[1], exc.args[0])
    return _t(context, names.ERRORS.get(str(exc), str(exc)), str(exc))


def target(context, key):
    if key != KEY or context.mode != 'OBJECT':
        return None
    obj = context.active_object
    return (key, context.workspace.session_uid, context.scene.session_uid, context.view_layer.as_pointer(),
            obj.session_uid if obj else 0)


def available(context, key):
    from bl_ui import space_axismeld_dock as dock

    try:
        if (not context.window or not context.area or context.area.type != 'VIEW_3D' or
                not context.region or context.region.type != 'WINDOW' or not dock.is_maya(context) or
                context.area.spaces.active != context.space_data or context.window_manager.is_interface_locked):
            return False, 'Source window is unavailable'
        if not target(context, key):
            return False, 'Use Object Mode'
        return True, ''
    except (AttributeError, ReferenceError, RuntimeError):
        return False, 'Source window is unavailable'


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_namespace_editor('INVOKE_REGION_WIN', True)


def _page(data, size, number):
    pages = max(1, (len(data) + size - 1) // size)
    page = min(pages, max(1, number))
    start = (page - 1) * size
    return data[start:start + size], page, pages


def _path(context, path):
    return path or _t(context, '(Root)', '（根）')


class OBJECT_OT_axismeld_namespace_editor(bpy.types.Operator):
    bl_idname = "object.axismeld_namespace_editor"
    bl_label = "Namespace Editor"
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((key, en, '') for key, en, _ in _ACTIONS), options={'SKIP_SAVE'})
    jump: EnumProperty(items=_PATHS, default='NONE', options={'SKIP_SAVE'})
    query: StringProperty(options=_EDIT)
    destination: StringProperty(maxlen=256, options=_EDIT)
    new_leaf: StringProperty(maxlen=256, options=_EDIT)
    include_children: BoolProperty(default=True, options={'SKIP_SAVE'})
    to_root: BoolProperty(options={'SKIP_SAVE'})
    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})
    results: IntProperty(min=1, default=1, options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        if not available(context, KEY)[0]:
            return {'CANCELLED'}
        try:
            self._snapshot = snap = io.capture(context)
        except ValueError as exc:
            self.report({'WARNING'}, _error(context, exc))
            return {'CANCELLED'}

        self._paths = paths = defaultdict(int)
        paths[''] = 0
        self._rows = []
        self._active = ''
        self._invalid = self._selected = 0
        for uid, name, here, writable, selected in snap.rows:
            if not here:
                continue
            self._selected += selected
            path = names.scope(name)
            if path is None:
                self._invalid += 1
                continue
            if uid == snap.active:
                self._active = path
            for level in names.parents(path):
                paths[level] += 1
            self._rows.append((uid, name, path, writable))
        self._rows.sort(key=lambda row: (row[1].casefold(), row[0]))
        self._tree = sorted(paths, key=lambda path: tuple(part.casefold() for part in path.split(':')))
        self._source = self._active
        self._buttons = {}
        self._filter = self._drawn = self._signature = None
        self._found = self._tree
        self._last_action = self.action = 'SELECT'
        self.query = ''
        self.destination = self._source
        self.new_leaf = self._source.rpartition(':')[2]
        self.to_root = False
        self._hidden_count = 0
        scale = max(.5, context.preferences.system.ui_scale)
        width = max(280, min(850, int(context.window.width / scale) - 56))
        height = int(context.window.height / scale)
        self._stack = width < 640
        self._size = max(1, min(_ROWS, (height - (425 if self._stack else 329)) //
                                 (60 if self._stack else 32)))
        self.page = self._tree.index(self._source) // self._size + 1
        self.results = 1
        self._refresh(context)
        return context.window_manager.invoke_props_dialog(
            self, width=width, title=_t(context, 'Namespace Editor', '命名空间编辑器'),
            confirm_text=_t(context, 'Apply', '应用'))

    def _key(self):
        value = (self.new_leaf if self.action == 'RENAME' else
                 self.destination if self.action == 'ASSIGN' and not self.to_root else '')
        return self._source, self.action, value, self.include_children, self.to_root

    def _refresh(self, context):
        query = self.query.casefold().strip()
        if self._filter != query:
            self._filter = query
            self._found = [path for path in self._tree if query in _path(context, path).casefold()]
        signature = self._key()
        if self._signature == signature:
            return
        self._signature = signature
        self._error = self._issue_name = ''
        self._changes = self._members = self._preview = ()
        source, mode, value, nested, root = signature
        self._hidden_count = 0
        snap = self._snapshot
        if mode == 'SELECT':
            prefix = source + ':'
            self._preview = tuple((uid, name, '', writable) for uid, name, path, writable in self._rows
                                  if path == source or (nested and (not source or path.startswith(prefix))))
            self._members = tuple(row[0] for row in self._preview if row[0] in snap.pickable)
            self._hidden_count = len(self._preview) - len(self._members)
            if not self._members:
                self._error = _t(context, 'No selectable members in this view', '此视图内无可选成员')
            return

        if mode == 'ASSIGN' and not self._selected:
            self._error = _t(context, 'Select objects before opening the editor', '请先选择要移入的物体')
            return
        if mode == 'ASSIGN' and not root and not value:
            self._error = _t(context, 'Enter a namespace or choose Root', '请输入命名空间或选择移回根')
            return
        try:
            self._changes = names.plan(snap.rows, source, mode, value, nested, snap.limit)
        except ValueError as exc:
            self._error = _error(context, exc)
            self._issue_name = getattr(exc, 'name', '')
            return
        self._preview = tuple((uid, old, new, True) for uid, old, new in self._changes)
        self._hidden_count = sum(uid not in snap.pickable for uid, *_ in self._changes)
        if not self._changes:
            self._error = _t(context, 'No names to change', '没有需要修改的名称')

    def check(self, context):
        jump = self.jump
        self.jump = 'NONE'
        if jump in self._buttons or jump in {'ACTIVE', 'UP'}:
            if jump in self._buttons:
                path = self._buttons[jump]
            else:
                path = self._active if jump == 'ACTIVE' else self._source.rpartition(':')[0]
                self.query = ''
                self.page = self._tree.index(path) // self._size + 1
            self._source = path
            self.new_leaf = path.rpartition(':')[2]
            self.destination = path
            self.to_root = path == ''
        if self._filter != self.query.casefold().strip():
            self.page = 1
        if self.action != self._last_action:
            self._last_action = self.action
            if self.action == 'ASSIGN':
                self.destination = self._source
                self.to_root = False
        if self._signature != self._key():
            self.results = 1
        self._refresh(context)
        self.page = _page(self._found, self._size, self.page)[1]
        self.results = _page(self._preview, self._size, self.results)[1]
        return True

    def _pagebar(self, layout, prop, page, pages):
        if pages > 1:
            row = layout.row(align=True)
            row.prop(self, prop, text='', slider=False)
            row.label(text=f'/ {pages}', translate=False)

    def _draw_tree(self, context, layout):
        source = layout.box()
        row = source.row(align=True)
        row.prop_enum(self, 'jump', 'ACTIVE', text='', icon='PIVOT_ACTIVE')
        up = row.row(align=True)
        up.enabled = bool(self._source)
        up.prop_enum(self, 'jump', 'UP', text='', icon='FILE_PARENT')
        row.prop(self, 'query', text='', icon='VIEWZOOM',
                 placeholder=_t(context, 'Find a namespace', '搜索命名空间'))
        paths, page, pages = _page(self._found, self._size, self.page)
        self._buttons.clear()
        for i, path in enumerate(paths):
            key = f'PATH{i}'
            self._buttons[key] = path
            row = source.row(align=True)
            icon = 'RADIOBUT_ON' if path == self._source else 'RADIOBUT_OFF'
            row.prop_enum(self, 'jump', key, text=_path(context, path), translate=False, icon=icon)
            count = row.row()
            count.alignment = 'RIGHT'
            count.label(text=str(self._paths[path]), translate=False)
        if not paths:
            source.label(text=_t(context, 'No matches', '未找到匹配项'), translate=False)
        self._pagebar(source, 'page', page, pages)

    def _draw_results(self, context, layout):
        box = layout.box()
        mode = self.action
        if mode == 'ASSIGN':
            row = box.row(align=True)
            row.prop(self, 'to_root', text=_t(context, 'To Root', '移回根'), translate=False)
            field = row.row()
            field.enabled = not self.to_root
            field.prop(self, 'destination', text='', placeholder=_t(context, 'New or existing path', '新建或已有路径'))
        else:
            if mode == 'RENAME':
                box.prop(self, 'new_leaf', text=_t(context, 'New Name', '新名称'), translate=False)
            box.prop(self, 'include_children', text=_t(context, 'Include Children', '包含子命名空间'),
                     translate=False)

        if self._error:
            line = box.row()
            line.alert = True
            line.label(text=self._error, icon='ERROR', translate=False)
            if self._issue_name:
                box.label(text=self._issue_name, icon='OBJECT_DATA', translate=False)
            return
        selecting = mode == 'SELECT'
        if selecting:
            message = _t(context, f'Select {len(self._members)}', f'将选中 {len(self._members)} 个物体')
        else:
            message = _t(context, f'Rename {len(self._changes)}', f'将改名 {len(self._changes)} 个物体')
        box.label(text=message, translate=False, icon='RESTRICT_SELECT_OFF' if selecting else 'SORTALPHA')
        if self._hidden_count:
            n = self._hidden_count
            hint = (_t(context, f'Skip {n} hidden or locked', f'跳过 {n} 个不可见或不可选物体') if selecting else
                    _t(context, f'Includes {n} hidden or locked', f'包括 {n} 个不可见或不可选物体'))
            box.label(text=hint, translate=False, icon='HIDE_ON')
        rows, page, pages = _page(self._preview, self._size, self.results)
        for uid, old, new, writable in rows:
            row = box.row(align=True)
            pickable = uid in self._snapshot.pickable
            row.enabled = not selecting or pickable
            icon = 'LOCKED' if not writable else 'HIDE_ON' if not pickable else 'OBJECT_DATA'
            row.label(text=old, icon=icon, translate=False)
            if new:
                row.label(text=new, icon='FORWARD', translate=False)
        self._pagebar(box, 'results', page, pages)

    def draw(self, context):
        self._refresh(context)
        layout = self.layout
        layout.use_property_split = False
        row = layout.row(align=True)
        for i, (key, en, zh) in enumerate(_ACTIONS):
            if self._stack and i == 3:
                row = layout.row(align=True)
            row.prop_enum(self, 'action', key, text=_t(context, en, zh), translate=False)
        hint = _t(context, 'Namespace', '命名空间') + '  ' + _path(context, self._source)
        if self.action == 'ASSIGN':
            hint = _t(context, f'{self._selected} selected', f'已选 {self._selected} 个物体')
            hint += '  →  ' + (_path(context, '') if self.to_root else self.destination or '…')
        layout.label(text=hint, icon='SORTALPHA', translate=False)
        columns = layout.column() if self._stack else layout.split(factor=.38)
        self._draw_tree(context, columns.column())
        self._draw_results(context, columns.column())
        if self._invalid:
            n = self._invalid
            layout.label(text=_t(context, f'{n} names outside the namespace convention',
                                 f'有 {n} 个名称不符合分段规则，未列入层级'), translate=False, icon='INFO')
        if self.action != 'SELECT':
            layout.label(text=_t(context, 'Object names only. Update external scripts that use these names.',
                                 '只改物体名。外部脚本如按名称引用物体，请同步更新。'), translate=False, icon='INFO')
        self._drawn = self._signature

    def execute(self, context):
        if (not hasattr(self, '_snapshot') or not available(context, KEY)[0] or
                self._drawn != self._key() or self._signature != self._drawn):
            self.report({'WARNING'}, _t(context, 'Reopen and preview the changes', '请重新打开并预览变更'))
            return {'CANCELLED'}
        if self._error:
            self.report({'WARNING'}, '  '.join(filter(None, (self._error, self._issue_name))))
            return {'CANCELLED'}
        selecting = self.action == 'SELECT'
        try:
            if selecting:
                count = io.select(context, self._snapshot, self._members)
            else:
                count = io.apply_names(context, self._snapshot, self._changes)
        except io.RollbackError as exc:
            self.report({'ERROR'}, _error(context, exc))
            return {'FINISHED'}  # The remaining partial operation must be undoable.
        except ValueError as exc:
            self.report({'WARNING'}, _error(context, exc))
            return {'CANCELLED'}
        if not count:
            return {'CANCELLED'}
        message = (_t(context, f'Selected {count} objects', f'已选中 {count} 个物体') if selecting else
                   _t(context, f'Renamed {count} objects', f'已改名 {count} 个物体'))
        self.report({'INFO'}, message)
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_namespace_editor,)
