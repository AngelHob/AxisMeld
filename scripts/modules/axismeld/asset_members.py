# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Explicit selection, membership and viewport targeting of native collection assets."""

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import asset_links, namespace_io, popup_choices
from .custom_axis import text


_KEYS = {'asset.add_members': 'ADD', 'asset.remove_members': 'REMOVE', 'asset.select_contents': 'SELECT'}
CLEAR = 'asset.clear_current'
CHOOSE = 'asset.choose_current'
COMMANDS = frozenset((*_KEYS, CLEAR, CHOOSE, 'asset.add_members.options', 'asset.remove_members.options'))
_STALE = ('资产、来源或所选物体已改变，请重新确认', 'Asset, view or selection changed. Confirm again.')
_ERRORS = (RuntimeError, AttributeError, ReferenceError, KeyError, TypeError)
_ACTIONS = (('SELECT', 'Select Asset Contents', ''), ('ADD', 'Add to Asset', ''),
            ('REMOVE', 'Remove from Asset', ''))


def _message(context, exc):
    zh, en = exc.args if isinstance(exc, ValueError) and len(exc.args) == 2 else _STALE
    return text(context, en, zh)


def _view(context):
    return (context.mode == 'OBJECT' and getattr(context.area, 'type', '') == 'VIEW_3D' and
            getattr(context.region, 'type', '') == 'WINDOW' and not context.window_manager.is_interface_locked and
            callable(getattr(context.space_data, 'axismeld_current_asset', None)))


def _current(context):
    current = context.space_data.axismeld_current_asset()
    return current.session_uid if current else 0


def _stamp(collection):
    if (not collection or not collection.asset_data or collection.library or collection.override_library or
            not collection.is_editable):
        raise ValueError(*_STALE)
    return collection.session_uid, collection.name, collection.asset_data.as_pointer()


def _start(self, context):
    self._source = namespace_io.capture(context)
    self._current_uid = _current(context)
    self._entries = {}
    for block in bpy.data.collections:
        if block.asset_data and not block.library and not block.override_library and block.is_editable:
            uid, name, meta = _stamp(block)
            self._entries[str(uid)] = (uid, name, meta)
    if not self._entries:
        raise ValueError('请先创建本地集合资产', 'Create a local collection asset first')
    self._labels = tuple((key, value[1], '') for key, value in sorted(
        self._entries.items(), key=lambda pair: pair[1][1].casefold()))
    popup_choices.bind(self, asset=self._labels)
    self.asset = str(self._current_uid) if str(self._current_uid) in self._entries else self._labels[0][0]


def _resolve(self, context):
    spec = self._entries.get(self.asset)
    if not spec or self._current_uid != _current(context):
        raise ValueError(*_STALE)
    collection = bpy.data.collections.get((spec[1], None))
    if _stamp(collection) != spec:
        raise ValueError(*_STALE)
    return collection


def _members(collection):
    return tuple(sorted((obj.session_uid, obj.name) for obj in collection.all_objects))


class OBJECT_OT_axismeld_current_asset(bpy.types.Operator):
    bl_idname = 'object.axismeld_current_asset'
    bl_label = 'Set Current Asset'
    bl_options = {'INTERNAL'}

    clear: BoolProperty(options={'SKIP_SAVE', 'HIDDEN'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    asset: EnumProperty(items=popup_choices.items('asset'), options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _view(context)

    def invoke(self, context, _event):
        if self.clear:
            return self.execute(context)
        try:
            _start(self, context)
        except (ValueError, *_ERRORS) as exc:
            self.report({'WARNING'}, _message(context, exc))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=368, title=text(context, 'Set Current Asset', '设置当前资产'),
            confirm_text=text(context, 'Set Current', '设为当前'))

    def draw(self, context):
        self.layout.prop(self, 'asset', text=text(context, 'Collection Asset', '集合资产'), translate=False)
        self.layout.label(text=text(context, 'Default for asset commands in this view',
                                    '作为此视图中资产命令的默认目标'), translate=False, icon='INFO')

    def execute(self, context):
        if not _view(context):
            return {'CANCELLED'}
        try:
            if self.clear:
                if not _current(context):
                    return {'CANCELLED'}
                block = None
            else:
                if namespace_io.capture(context) != self._source:
                    raise ValueError(*_STALE)
                block = _resolve(self, context)
            if not context.space_data.axismeld_set_current_asset(block):
                raise ValueError('请选择当前场景的集合资产或独立资产',
                                 'Choose a scene collection asset or a standalone asset')
        except (ValueError, *_ERRORS) as exc:
            self.report({'WARNING'}, _message(context, exc))
            return {'CANCELLED'}
        return {'FINISHED'}


class OBJECT_OT_axismeld_asset_members(bpy.types.Operator):
    bl_idname = 'object.axismeld_asset_members'
    bl_label = 'Asset Members'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=_ACTIONS, options={'HIDDEN', 'SKIP_SAVE'})
    advanced: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    hierarchy: BoolProperty(options={'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    asset: EnumProperty(items=popup_choices.items('asset'), options={'SKIP_SAVE'})
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _view(context)

    def invoke(self, context, _event):
        try:
            _start(self, context)
        except (ValueError, *_ERRORS) as exc:
            self.report({'WARNING'}, _message(context, exc))
            return {'CANCELLED'}
        self._drawn = self._key = None
        self.hierarchy = False
        self._preview(context)
        scale = max(.5, context.preferences.system.ui_scale)
        self._size = max(1, min(10, (int(context.window.height / scale) - 330) // 26))
        title = {'SELECT': text(context, 'Select Asset Contents', '选择资产内容'),
                 'ADD': text(context, 'Add to Asset', '添加到资产'),
                 'REMOVE': text(context, 'Remove from Asset', '从资产中移除')}[self.action]
        if self.advanced:
            title += text(context, ' Options', '选项')
        return context.window_manager.invoke_props_dialog(
            self, width=max(280, min(440, int(context.window.width / scale) - 48)), title=title,
            confirm_text=text(context, 'Apply', '应用'))

    def _identity(self):
        return self.asset, self.action, self.advanced, self.advanced and self.hierarchy

    def _preview(self, context):
        key = self._identity()
        if key == self._key:
            return
        self._key = key
        self._names = self._records = ()
        self._plan = None
        self._problem = ''
        self.page = 1
        try:
            collection = _resolve(self, context)
            if self.action == 'SELECT':
                self._records = _members(collection)
                self._names = sorted((name for uid, name in self._records if uid in self._source.pickable),
                                     key=str.casefold)
                if not self._names:
                    self._problem = text(context, 'No selectable members in this view', '当前视图中没有可选成员')
            else:
                plan = asset_links.capture(context, collection, self.action == 'REMOVE', key[-1])
                if plan.source != self._source:
                    raise ValueError(*_STALE)
                self._plan = plan
                self._names = sorted(plan.names, key=str.casefold)
                if not self._names:
                    self._problem = text(context, 'No membership changes', '没有成员需要变更')
        except (ValueError, *_ERRORS) as exc:
            self._problem = _message(context, exc)

    def check(self, context):
        self._preview(context)
        self.page = min(self.page, max(1, (len(self._names) + self._size - 1) // self._size))
        return True

    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'asset', text=text(context, 'Collection Asset', '集合资产'), translate=False)
        selecting = self.action == 'SELECT'
        if self.advanced and not selecting:
            layout.prop(self, 'hierarchy', text=text(context, 'Include Descendants', '包含所有子级'), translate=False)
        if self._problem:
            layout.label(text=self._problem, icon='ERROR', translate=False)
            return
        if not selecting:
            layout.label(text=text(context, 'Only changes links in this standalone collection',
                                   '只修改此独立集合的成员关系'), icon='INFO', translate=False)
        box = layout.box()
        header = box.row(align=True)
        count = len(self._names)
        title = {'ADD': text(context, 'Add', '将添加'), 'REMOVE': text(context, 'Remove', '将移除'),
                 'SELECT': text(context, 'Select', '将选中')}[self.action]
        header.label(text=f'{title}  {count}', translate=False)
        pages = (count + self._size - 1) // self._size
        if pages > 1:
            header.prop(self, 'page', text='')
            header.label(text=f'/ {pages}', translate=False)
        first = (self.page - 1) * self._size
        for name in self._names[first:first + self._size]:
            box.label(text=name, translate=False, icon='OBJECT_DATA')
        if selecting and count < len(self._records):
            layout.label(text=text(context, 'Hidden or unavailable objects are skipped',
                                   '已跳过隐藏或不可选的成员'), icon='HIDE_ON', translate=False)
        self._drawn = self._key

    def execute(self, context):
        if (not hasattr(self, '_drawn') or self._drawn != self._identity() or self._drawn != self._key or
                self._problem or not self._names):
            return {'CANCELLED'}
        try:
            collection = _resolve(self, context)
            if self.action == 'SELECT':
                if self._records != _members(collection):
                    raise ValueError(*_STALE)
                count = namespace_io.select(context, self._source, (uid for uid, name in self._records))
            else:
                count = asset_links.apply(context, collection, self._plan)
        except (asset_links.RollbackError, namespace_io.RollbackError) as exc:
            self.report({'ERROR'}, _message(context, exc))
            return {'FINISHED'}
        except (ValueError, *_ERRORS) as exc:
            self.report({'WARNING'}, _message(context, exc))
            return {'CANCELLED'}
        return {'FINISHED'} if count else {'CANCELLED'}


def _selected(context):
    return _view(context) and bool(context.selected_objects)


classes = (OBJECT_OT_axismeld_current_asset, OBJECT_OT_axismeld_asset_members)
COMMAND_POLLS = {key: _selected if key.startswith(('asset.add_', 'asset.remove_')) else _view for key in COMMANDS}
