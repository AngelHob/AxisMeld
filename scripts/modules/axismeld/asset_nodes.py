# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Explicitly named object references on the current local collection asset."""

from dataclasses import dataclass

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from idprop.types import IDPropertyGroup

from . import asset_members, context_view, menubar_runtime, popup_choices, set_management as sets
from .custom_axis import text


_KEY = '_axismeld_asset_nodes_v1'
_TAG = 'AxisMeld.AssetNodes.1'
_LABELS = {'NODE': ('Published Node', '公开节点'), 'PARENT': ('Parent Anchor', '父挂点'),
           'CHILD': ('Child Anchor', '子挂点'), 'SELECTION': ('Selection Transform', '选择变换')}
_PUBLISH = {'asset.publish_node': 'NODE', 'asset.publish_as_selection_transform': 'SELECTION',
            'asset.publish_parent_anchor': 'PARENT', 'asset.publish_child_anchor': 'CHILD'}
_UNPUBLISH = {'asset.unpublish_node': 'NODE', 'asset.unpublish_selection_transform': 'SELECTION',
              'asset.unpublish_parent_anchor': 'PARENT', 'asset.unpublish_child_anchor': 'CHILD'}
COMMANDS = frozenset((*_PUBLISH, *_UNPUBLISH, *(key + '.options' for key in _PUBLISH
                                             if key != 'asset.publish_node')))
_INVALID = ('资产公开记录已损坏或属性同名，未改写', 'Invalid or conflicting asset publication data')
_STALE = ('来源、选择或资产记录已变化，请重新确认', 'Source, selection or asset records changed')
_CURRENT = ('请先在当前视图指定可编辑的本地集合资产', 'Set an editable local collection asset in this view')
_MEMBER = ('请仅选择当前资产中一个可见可选的本地成员', 'Select one visible local member of the current asset')
_LAST = ('请先把该物体链接到集合，以免失去最后一个真实用户',
         'Link the object to a collection before removing its last real user')
_ERRORS = (AttributeError, KeyError, IndexError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError)


@dataclass(frozen=True)
class Record:
    token: str
    name: str
    role: str
    obj: object
    valid: bool


def _asset(collection):
    if (not isinstance(collection, bpy.types.Collection) or collection.is_evaluated or
            collection.is_embedded_data or not collection.asset_data or not sets.writable(collection)):
        raise ValueError(*_CURRENT)
    return asset_members._stamp(collection)


def _read(collection):
    _asset(collection)
    if _KEY not in collection:
        return ()
    group = collection[_KEY]
    if not isinstance(group, IDPropertyGroup) or group.get('format') != _TAG:
        raise ValueError(*_INVALID)
    members = set(collection.all_objects)
    seen, names, rows = set(), set(), []
    for token, item in group.items():
        if token == 'format':
            continue
        if (not sets.valid_token(token) or not isinstance(item, IDPropertyGroup) or
                set(item.keys()) != {'name', 'role', 'object'}):
            raise ValueError(*_INVALID)
        name, role, obj = item['name'], item['role'], item['object']
        if (role not in _LABELS or name != sets.validate_name(name) or name in names or
                (obj is not None and not isinstance(obj, bpy.types.Object))):
            raise ValueError(*_INVALID)
        address = (role, None if role == 'SELECTION' else obj or token)
        if address in seen:
            raise ValueError(*_INVALID)
        seen.add(address)
        names.add(name)
        valid = bool(obj and obj in members and sets.writable(obj) and not obj.is_evaluated)
        rows.append(Record(token, name, role, obj, valid))
    return tuple(rows)


def records(collection):
    """Live read, including disconnected records. Never retain objects across events."""
    try:
        return _read(collection)
    except _ERRORS as exc:
        raise ValueError(*_INVALID) from exc


def resolve(collection, token, role=None):
    try:
        return next((row.obj for row in records(collection) if row.token == token and row.valid and
                     (role is None or row.role == role)), None)
    except ValueError:
        return None


def _identity(obj):
    return (obj.session_uid, obj.as_pointer(), obj.name_full, obj.users, obj.use_fake_user) if obj else ()


def _signature(rows):
    return tuple((r.token, r.name, r.role, _identity(r.obj), r.valid) for r in rows)


def signature(collection):
    rows = records(collection)
    return _asset(collection), _signature(rows)


def _role(command):
    return _UNPUBLISH.get(command) or _PUBLISH[command.removesuffix('.options')]


def _current(context, command):
    if command not in COMMANDS or not asset_members._view(context):
        raise ValueError(*_CURRENT)
    prefs = context.preferences.edit
    if not prefs.use_global_undo or not prefs.undo_steps or context.screen.is_animation_playing:
        raise ValueError('请停止播放并启用全局撤销', 'Stop playback and enable Global Undo')
    collection = context.space_data.axismeld_current_asset()
    _asset(collection)
    if collection.animation_data:
        raise ValueError('不修改含动画或驱动的集合资产', 'Collection animation or drivers are protected')
    return collection


def _subject(context, collection, command, rows):
    role = _role(command)
    if command in _UNPUBLISH:
        if not any(r.role == role for r in rows):
            raise ValueError('当前资产没有这种公开记录', 'No publication of this kind on the current asset')
        return None
    obj = context.active_object
    if (not obj or context.view_layer.objects.active != obj or tuple(context.selected_objects) != (obj,) or
            obj.mode != 'OBJECT' or obj.hide_select or obj.is_evaluated or not sets.writable(obj) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
            context_view.camera_hidden(context, obj) or
            (collection.all_objects.get(obj.name) != obj and obj not in set(collection.all_objects))):
        raise ValueError(*_MEMBER)
    if any(r.role == role and (r.obj == obj or role == 'SELECTION') for r in rows):
        raise ValueError('该角色已公开，请先取消对应记录', 'Already published in this role. Unpublish it first')
    return obj


def available(context, command):
    try:
        collection = _current(context, command)
        _subject(context, collection, command, records(collection))
        return True, ''
    except _ERRORS as exc:
        return False, exc.args[1] if isinstance(exc, ValueError) and len(exc.args) == 2 else _STALE[1]


def _plan(context, command):
    collection = _current(context, command)
    rows = records(collection)
    obj = _subject(context, collection, command, rows)
    if obj and obj not in context_view.selectable(context):
        raise ValueError(*_MEMBER)
    stamp = (command, context.workspace.session_uid, context.scene.session_uid, context.view_layer.as_pointer(),
             context.space_data.as_pointer(), _asset(collection), asset_members._members(collection),
             _signature(rows), _identity(context.active_object),
             tuple(sorted(_identity(o) for o in context.selected_objects)))
    return stamp, collection, rows, obj


def _write(collection, rows):
    if rows:
        value = {'format': _TAG}
        for r in rows:
            value[r.token] = {'name': r.name, 'role': r.role, 'object': r.obj}
        collection[_KEY] = value
    elif _KEY in collection:
        del collection[_KEY]


def _check_release(row):
    obj = row.obj
    if obj and obj.users - int(obj.use_fake_user) <= 1:
        raise ValueError(*_LAST)


def _update(op, context, collection, rows, obj):
    role = _role(op.command)
    if op.command in _UNPUBLISH:
        chosen = next((r for r in rows if r.token == op.entry and r.role == role), None)
        if not chosen:
            raise ValueError(*_STALE)
        _check_release(chosen)
        desired = tuple(r for r in rows if r.token != chosen.token)
    else:
        try:
            alias = sets.unique_name(((r.token, r.name) for r in rows), op.alias)
        except sets.SetError as exc:
            raise ValueError('请使用 1 至 80 个可打印字符，公开名称不能重复',
                             'Use a unique publication name of 1 to 80 printable characters') from exc
        desired = (*rows, Record(sets.new_token(), alias, role, obj, True))
    before = _signature(rows)
    try:
        _write(collection, desired)
        if records(collection) != desired:
            raise ValueError(*_STALE)
    except _ERRORS:
        try:
            _write(collection, rows)
            if signature(collection)[1] != before:
                raise ValueError
        except _ERRORS:
            op.report({'ERROR'}, text(context, 'Incomplete restoration. Undo immediately.',
                                     '恢复不完整，请立即撤销。'))
            return {'FINISHED'}
        raise
    return {'FINISHED'}


def _reset(self, context):
    self.confirmed = False


class OBJECT_OT_axismeld_asset_node(bpy.types.Operator):
    bl_idname = 'object.axismeld_asset_node'
    bl_label = 'Publish Asset Member'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    alias: StringProperty(options={'SKIP_SAVE'}, update=_reset)
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    entry: EnumProperty(items=popup_choices.items('entry'), options={'SKIP_SAVE'}, update=_reset)
    confirmed: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        if not self._origin:
            return {'CANCELLED'}
        try:
            self._stamp, collection, rows, obj = _plan(context, self.command)
            self._collection = collection.name
            self._remove = self.command in _UNPUBLISH
            role = _role(self.command)
            self._role_label = text(context, *_LABELS[role])
            if self._remove:
                self._items = tuple((r.token, r.name, '') for r in rows if r.role == role)
                popup_choices.bind(self, entry=self._items)
                self._entries = {r.token: (r.obj.name_full if r.obj else '', r.valid,
                                           bool(r.obj and r.obj.users - int(r.obj.use_fake_user) <= 1))
                                 for r in rows if r.role == role}
                self.entry = next((r.token for r in rows if r.role == role and r.obj and
                                   r.obj == context.active_object), self._items[0][0])
            else:
                self._member = obj.name
                self._editable = role == 'NODE' or self.command.endswith('.options')
                suffix = {'NODE': '', 'SELECTION': ' · Selection', 'PARENT': ' · Parent', 'CHILD': ' · Child'}[role]
                stem = obj.name[:80 - len(suffix)] + suffix
                used = {r.name for r in rows}
                name = stem
                i = 1
                while name in used:
                    tag = f' {i}'
                    name = stem[:80 - len(tag)] + tag
                    i += 1
                self.alias = name
            self.confirmed = False
            verb = text(context, 'Unpublish', '取消公开') if self._remove else text(context, 'Publish', '公开')
            return context.window_manager.invoke_props_dialog(
                self, width=448, title=verb + ' · ' + self._role_label, confirm_text=verb, translate=False)
        except _ERRORS as exc:
            self.report({'WARNING'}, asset_members._message(context, exc))
            return {'CANCELLED'}

    def draw(self, context):
        ui = self.layout
        ui.label(text=self._collection, icon='OUTLINER_COLLECTION', translate=False)
        if self._remove:
            ui.prop(self, 'entry', text=self._role_label, translate=False)
            name, valid, blocked = self._entries[self.entry]
            ui.label(text=name or text(context, 'Missing object', '物体已丢失'), translate=False)
            if not valid:
                ui.label(text=text(context, 'Stale reference. Only its publication will be removed.',
                                   '引用已过期，仅移除此公开记录。'), icon='INFO', translate=False)
            if blocked:
                ui.label(text=text(context, *_LAST[::-1]), icon='ERROR', translate=False)
                return
        else:
            ui.label(text=self._member, icon='OBJECT_DATA', translate=False)
            if self._editable:
                ui.prop(self, 'alias', text=text(context, 'Published Name', '公开名称'), translate=False)
            else:
                ui.label(text=self.alias, translate=False)
        ui.label(text=text(context, 'Only this reference changes. Parenting and membership stay unchanged.',
                           '只更改这条引用，不改变父子关系或集合成员。'), translate=False)
        ui.prop(self, 'confirmed', text=text(context, 'Remove this reference', '确认移除此引用')
                if self._remove else text(context, 'Add a saved object reference', '确认保存一个物体引用'),
                translate=False)

    def execute(self, context):
        origin = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not origin or not self.confirmed or not hasattr(self, '_stamp'):
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(origin):
                ctx = bpy.context
                stamp, collection, rows, obj = _plan(ctx, self.command)
                if stamp != self._stamp:
                    raise ValueError(*_STALE)
                return _update(self, ctx, collection, rows, obj)
        except _ERRORS as exc:
            self.report({'WARNING'}, asset_members._message(context, exc))
            return {'CANCELLED'}


COMMAND_POLLS = {cmd: (lambda context, command=cmd: available(context, command)[0]) for cmd in COMMANDS}
classes = (OBJECT_OT_axismeld_asset_node,)
