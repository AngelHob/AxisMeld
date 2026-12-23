# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Current-file object and collection assets. Browsing never changes scene selection."""

from typing import NamedTuple

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty

from . import namespace_io as io


KEY = 'window.asset_editor'
_ROWS = 12
_JUMP = (('NONE', 'None', ''),) + tuple((f'ITEM{i}', str(i + 1), '') for i in range(_ROWS))
_SKIP = {'SKIP_SAVE'}
_TEXT = {'SKIP_SAVE', 'TEXTEDIT_UPDATE'}
_STALE = ('资产或来源已变化，请重新打开', 'Asset or source changed. Reopen the editor.')


def _t(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def target(context, key):
    if key != KEY or context.mode != 'OBJECT':
        return None
    obj = context.active_object
    return (key, context.workspace.session_uid, context.scene.session_uid,
            context.view_layer.as_pointer(), obj.session_uid if obj else 0)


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
    return bpy.ops.object.axismeld_asset_editor('INVOKE_REGION_WIN', True)


class _Asset(NamedTuple):
    collection: bool
    uid: int
    name: str
    pointer: int
    author: str
    description: str
    tags: tuple
    tag_ids: tuple
    active: int
    writable: bool


def _asset(owner, collection):
    if not owner or owner.library or not owner.asset_data:
        return None
    meta = owner.asset_data
    writable = (owner.is_editable and not owner.override_library and
                not meta.is_property_readonly('author') and not meta.is_property_readonly('description'))
    return _Asset(collection, owner.session_uid, owner.name, meta.as_pointer(), meta.author,
                  meta.description, tuple(tag.name for tag in meta.tags),
                  tuple(tag.as_pointer() for tag in meta.tags), meta.active_tag, writable)


def _members(item):
    ids = bpy.data.collections if item.collection else bpy.data.objects
    owner = ids.get((item.name, None))
    if _asset(owner, item.collection) != item:
        raise ValueError(*_STALE)
    objects = owner.all_objects if item.collection else (owner,)
    members = {obj.session_uid: obj.name for obj in objects}
    return owner, sorted(members.items(), key=lambda pair: (pair[1].casefold(), pair[0]))


def _edit(meta, item, author, description):
    old = {'author': item.author, 'description': item.description}
    changes = {k: v for k, v in (('author', author), ('description', description)) if old[k] != v}
    if not item.writable or not changes:
        return False
    try:
        for key, value in changes.items():
            setattr(meta, key, value)
            if getattr(meta, key) != value:
                raise RuntimeError
    except Exception as exc:
        for key in changes:
            try:
                if getattr(meta, key) != old[key]:
                    setattr(meta, key, old[key])
                if getattr(meta, key) != old[key]:
                    raise RuntimeError
            except Exception as failure:
                raise io.RollbackError('恢复不完整，请立即撤销', 'Incomplete recovery. Undo immediately.') from failure
        raise ValueError('无法修改资产资料，已恢复原值', 'Cannot edit metadata. Original values restored.') from exc
    return True


def _current(context):
    return _asset(context.space_data.axismeld_current_asset(), True)


def _tag_plan(item, action, index, text):
    tags, active = list(item.tags), item.active
    if (not item.writable or len(tags) != len(set(tags)) or not 0 <= active < max(1, len(tags)) or
            (action != 'ADD' and not 0 <= index < len(tags))):
        raise ValueError('请检查标签列表及活动项', 'Check the tag list and active tag')
    name = text.strip()
    if action == 'REMOVE':
        tags.pop(index)
        active = min(active - int(index < active), max(0, len(tags) - 1))
    else:
        if not name or not name.isprintable() or len(name.encode('utf-8')) > 63:
            raise ValueError('请输入 1–63 个 UTF-8 字节的可打印标签', 'Enter a printable tag of 1–63 UTF-8 bytes')
        if name in tags:
            raise ValueError('已存在同名标签', 'This tag already exists')
        if action == 'ADD':
            tags.append(name)
        elif action == 'RENAME':
            tags[index] = name
        else:
            raise ValueError(*_STALE)
    return tuple(tags), active


def _write_tag(meta, item, action, index, text):
    expected, active = _tag_plan(item, action, index, text)
    tags = meta.tags

    def state():
        return tuple(tag.name for tag in tags), meta.active_tag

    try:
        if action == 'ADD':
            tags.new(expected[-1])
        elif action == 'RENAME':
            tags[index].name = expected[index]
        else:
            # Move to the final legal index before deleting the tag.
            if active != item.active:
                meta.active_tag = active
            tags.remove(tags[index])
        if state() != (expected, active):
            raise RuntimeError
    except Exception as exc:
        try:
            if action == 'ADD' and len(tags) == len(item.tags) + 1:
                tags.remove(tags[len(item.tags)])
            elif action == 'RENAME':
                tags[index].name = item.tags[index]
            elif action == 'REMOVE' and len(tags) + 1 == len(item.tags):
                # RNA can only append. Restore the affected suffix, never clear the list.
                tags.new(item.tags[index])
                for i in range(len(tags) - 1, index - 1, -1):
                    tags[i].name = item.tags[i]
            if meta.active_tag != item.active:
                meta.active_tag = item.active
            if state() != (item.tags, item.active):
                raise RuntimeError
        except Exception as failure:
            raise io.RollbackError('恢复不完整，请立即撤销', 'Incomplete recovery. Undo immediately.') from failure
        raise ValueError('未能修改标签，已恢复原值', 'Cannot edit tag. Original values restored.') from exc


def _page(data, number, size):
    pages = max(1, (len(data) + size - 1) // size)
    number = min(pages, number)
    return data[(number - 1) * size:number * size], number, pages


class OBJECT_OT_axismeld_asset_editor(bpy.types.Operator):
    bl_idname = 'object.axismeld_asset_editor'
    bl_label = 'Asset Editor'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=(('SELECT', 'Select Members', ''), ('EDIT', 'Edit Metadata', ''),
                                ('CURRENT', 'Current Collection Asset', '')), options=_SKIP)
    operation: EnumProperty(items=(('INFO', 'Details', ''), ('ADD', 'Add Tag', ''),
                                   ('RENAME', 'Rename Tag', ''), ('REMOVE', 'Remove Tag', '')), options=_SKIP)
    tag_number: IntProperty(min=1, default=1, options=_SKIP)
    tag_name: StringProperty(options=_TEXT)
    jump: EnumProperty(items=_JUMP, default='NONE', options=_SKIP)
    query: StringProperty(options=_TEXT)
    page: IntProperty(min=1, default=1, options=_SKIP)
    results: IntProperty(min=1, default=1, options=_SKIP)
    author: StringProperty(options=_TEXT)
    description: StringProperty(options=_TEXT)

    def invoke(self, context, _event):
        if not available(context, KEY)[0]:
            return {'CANCELLED'}
        try:
            self._snapshot = io.capture(context)
        except ValueError as exc:
            self.report({'WARNING'}, _t(context, exc.args[1], exc.args[0]))
            return {'CANCELLED'}
        items = []
        for collection, ids in ((False, bpy.data.objects), (True, bpy.data.collections)):
            for owner in ids:
                item = _asset(owner, collection)
                if item:
                    items.append(item)
        if not items:
            self.report({'INFO'}, _t(context, 'No local object or collection assets',
                                     '本文件没有本地物体或集合资产'))
            return {'CANCELLED'}
        self._items = sorted(items, key=lambda item: (item.name.casefold(), item.collection, item.uid))
        self._found = self._items
        self._filter = self.query = ''
        self._buttons = {}
        self._drafts = {}
        self._drawn = self._item = None
        self.action = 'SELECT'
        scale = max(.5, context.preferences.system.ui_scale)
        width = max(280, min(840, int(context.window.width / scale) - 56))
        self._stack = width < 610
        self._size = max(1, min(_ROWS, (int(context.window.height / scale) - 350) //
                                 (60 if self._stack else 32)))
        self._current = _current(context)
        focus = self._current.uid if self._current else self._snapshot.active
        index = next((i for i, a in enumerate(self._items) if a.uid == focus), 0)
        self.page = index // self._size + 1
        self._choose(self._items[index])
        return context.window_manager.invoke_props_dialog(
            self, width=width, title=_t(context, 'Asset Editor · Current File', '资产编辑器 · 当前文件'),
            confirm_text=_t(context, 'Apply', '应用'))

    def _choose(self, item):
        if self._item:
            self._drafts[self._item.uid] = (self.author, self.description, self.operation,
                                            self.tag_number, self.tag_name)
        self._item = item
        self._members = []
        self._count = 0
        self.results = 1
        self._stale = False
        if item:
            default = (item.author, item.description, 'INFO', min(len(item.tags), item.active + 1) or 1, '')
            (self.author, self.description, self.operation, self.tag_number,
             self.tag_name) = self._drafts.get(item.uid, default)
            self._tag_key = self.operation, self.tag_number
            try:
                self._members = _members(item)[1]
                self._count = sum(uid in self._snapshot.pickable for uid, name in self._members)
            except (ValueError, ReferenceError, RuntimeError, KeyError):
                self._stale = True

    def check(self, context):
        jump = self.jump
        self.jump = 'NONE'
        if self.action == 'SELECT':
            query = self.query.strip().casefold()
            if query != self._filter:
                self._filter = query
                self._found = [item for item in self._items if any(
                    query in value.casefold() for value in (item.name, item.author, *item.tags))]
                self.page = 1
                self._choose(self._found[0] if self._found else None)
            elif jump in self._buttons:
                self._choose(self._buttons[jump])
            self.page = _page(self._found, self.page, self._size)[1]
        if self.action == 'EDIT' and self._item:
            tags = self._item.tags
            self.tag_number = min(self.tag_number, max(1, len(tags)))
            if self._tag_key != (self.operation, self.tag_number):
                self._tag_key = self.operation, self.tag_number
                self.tag_name = tags[self.tag_number - 1] if self.operation == 'RENAME' and tags else ''
        self.results = _page(self._members, self.results, self._size)[1]
        return True

    def _key(self):
        return (self._item, self.action, self.author, self.description, self.query,
                self.operation, self.tag_number, self.tag_name)

    def _pagebar(self, layout, prop, pages):
        if pages > 1:
            row = layout.row(align=True)
            row.prop(self, prop, text='')
            row.label(text=f'/ {pages}', translate=False)

    def _draw_edit(self, layout, context, item):
        row = layout.row(align=True)
        for key, en, zh in (('INFO', 'Details', '资料'), ('ADD', 'Add Tag', '添加标签'),
                            ('RENAME', 'Rename', '改名'), ('REMOVE', 'Remove', '移除')):
            cell = row.row(align=True)
            cell.enabled = bool(item.tags) or key in {'INFO', 'ADD'}
            cell.prop_enum(self, 'operation', key, text=_t(context, en, zh), translate=False)
        if self.operation == 'INFO':
            layout.prop(self, 'author', text=_t(context, 'Author', '作者'), translate=False)
            layout.prop(self, 'description', text=_t(context, 'Description', '描述'), translate=False)
            layout.label(text=_t(context, 'Apply to this asset only', '仅应用到当前资产'),
                         icon='INFO', translate=False)
            return
        if self.operation != 'ADD' and item.tags:
            row = layout.row(align=True)
            row.prop(self, 'tag_number', text=_t(context, 'Tag', '标签'), translate=False)
            row.label(text=f'/ {len(item.tags)}', translate=False)
            i = self.tag_number - 1
            if i < len(item.tags):
                line = layout.row()
                line.alert = self.operation == 'REMOVE'
                line.label(text=item.tags[i], icon='TRASH' if line.alert else 'BOOKMARKS', translate=False)
        if self.operation != 'REMOVE':
            layout.prop(self, 'tag_name', text=_t(context, 'New Tag', '新标签名'), translate=False)
        try:
            _tag_plan(item, self.operation, self.tag_number - 1, self.tag_name)
        except ValueError as exc:
            layout.label(text=_t(context, exc.args[1], exc.args[0]), icon='INFO', translate=False)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = False
        editing = self.action == 'EDIT'
        item = self._item
        self._drawn = None
        row = layout.row(align=True)
        row.prop_enum(self, 'action', 'SELECT', text=_t(context, 'Select Members', '选择成员'), translate=False)
        edit = row.row(align=True)
        edit.enabled = bool(item and item.writable and not self._stale)
        edit.prop_enum(self, 'action', 'EDIT', text=_t(context, 'Edit Metadata', '编辑资产资料'), translate=False)
        current = row.row(align=True)
        current.enabled = bool(item and item.collection and item.writable and not self._stale)
        clearing = bool(item and item == self._current)
        title = _t(context, 'Clear Current', '清除当前') if clearing else _t(context, 'Set Current', '设为当前')
        current.prop_enum(self, 'action', 'CURRENT', text=title, translate=False)
        columns = layout.column() if self._stack else layout.split(factor=.43)
        left = columns.column().box()
        left.enabled = self.action == 'SELECT'
        left.prop(self, 'query', text='', icon='VIEWZOOM',
                  placeholder=_t(context, 'Name, author or tag', '名称、作者或标签'))
        items, _, pages = _page(self._found, self.page, self._size)
        self._buttons.clear()
        for i, asset in enumerate(items):
            key = f'ITEM{i}'
            self._buttons[key] = asset
            row = left.row(align=True)
            row.alignment = 'LEFT'
            if asset == self._current:
                row.label(text='', icon='PINNED')
            if asset == item:
                row.label(text='', icon='CHECKMARK')
            row.prop_enum(self, 'jump', key, text=asset.name, translate=False,
                          icon='OUTLINER_COLLECTION' if asset.collection else 'OBJECT_DATA')
        self._pagebar(left, 'page', pages)
        right = columns.column().box()
        if not item:
            right.label(text=_t(context, 'No matching assets', '无匹配资产'), translate=False)
            return
        kind = (_t(context, 'Collection', '集合资产') if item.collection else
                _t(context, 'Object', '物体资产'))
        right.label(text=f'{kind} · {item.name}', icon='OUTLINER_COLLECTION' if item.collection else 'OBJECT_DATA', translate=False)
        if self._stale:
            right.label(text=_t(context, _STALE[1], _STALE[0]), icon='ERROR', translate=False)
            return
        if clearing:
            right.label(text=_t(context, 'Current collection asset', '当前集合资产'), icon='PINNED', translate=False)
        if self.action == 'CURRENT':
            right.label(text=title + ' · ' + item.name, icon='OUTLINER_COLLECTION', translate=False)
            right.label(text=_t(context, 'Current for members and published controls', '用于成员和公开控件操作'),
                        translate=False)
            right.label(text=_t(context, 'New objects are not added automatically', '新物体不会自动加入'),
                        translate=False)
            self._drawn = self._key()
            return
        if editing:
            self._draw_edit(right, context, item)
        else:
            if item.author:
                right.label(text=item.author, icon='USER', translate=False)
            if item.description:
                right.label(text=item.description, icon='TEXT', translate=False)
            if not item.writable:
                right.label(text=_t(context, 'Read-only metadata', '资产资料只读'), icon='LOCKED', translate=False)
        if item.tags:
            right.label(text=', '.join(item.tags), icon='BOOKMARKS', translate=False)
        if not editing:
            total = len(self._members)
            scope = (_t(context, 'Including child collections', '含子集合') if item.collection else
                     _t(context, 'Object itself', '物体自身'))
            right.label(text=scope + ' · ' + _t(context, f'{self._count}/{total} selectable',
                                              f'可选 {self._count}/{total}'), translate=False)
            rows, _, pages = _page(self._members, self.results, self._size)
            for uid, name in rows:
                row = right.row()
                row.enabled = uid in self._snapshot.pickable
                row.label(text=name, icon='OBJECT_DATA' if row.enabled else 'RESTRICT_SELECT_ON',
                          translate=False)
            self._pagebar(right, 'results', pages)
            if not self._count:
                right.label(text=_t(context, 'Selection will not change', '保留原选择'), icon='INFO', translate=False)
        self._drawn = self._key()

    def execute(self, context):
        if (not hasattr(self, '_snapshot') or not available(context, KEY)[0] or
                self._drawn != self._key() or not self._item or self._stale):
            self.report({'WARNING'}, _t(context, 'Preview an asset first', '请先预览目标资产'))
            return {'CANCELLED'}
        try:
            owner, members = _members(self._item)
            if members != self._members:
                raise ValueError(*_STALE)
            if self.action == 'SELECT':
                if not self._count or not io.select(context, self._snapshot, (uid for uid, _ in members)):
                    return {'CANCELLED'}
            else:
                if io.capture(context) != self._snapshot:
                    raise ValueError(*_STALE)
                if self.action == 'CURRENT':
                    if (not self._item.collection or not self._item.writable or
                            _current(context) != self._current):
                        raise ValueError(*_STALE)
                    new = None if self._current == self._item else owner
                    if not context.space_data.axismeld_set_current_asset(new):
                        raise ValueError('请选择当前场景的集合资产或独立资产',
                                         'Choose a scene collection asset or a standalone asset')
                    context.area.tag_redraw()
                    return {'FINISHED'}
                if self.operation != 'INFO':
                    _write_tag(owner.asset_data, self._item, self.operation, self.tag_number - 1, self.tag_name)
                elif not _edit(owner.asset_data, self._item, self.author, self.description):
                    return {'CANCELLED'}
        except (ValueError, ReferenceError, RuntimeError, KeyError) as exc:
            zh, en = exc.args if isinstance(exc, ValueError) and len(exc.args) == 2 else _STALE
            incomplete = isinstance(exc, io.RollbackError)
            self.report({'ERROR'} if incomplete else {'WARNING'}, _t(context, en, zh))
            return {'FINISHED'} if incomplete else {'CANCELLED'}
        for area in context.screen.areas:
            if area.type == 'FILE_BROWSER':
                area.tag_redraw()
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_asset_editor,)
