# SPDX-License-Identifier: GPL-2.0-or-later
"""Publish direct RNA controls on a collection asset without copying values."""

from typing import NamedTuple
from uuid import uuid4

import bpy
from bpy.props import EnumProperty, StringProperty
from rna_prop_ui import rna_idprop_quote_path

from . import asset_members, channel_actions, context_view, menubar_runtime, namespace_io, popup_choices, set_management
from .custom_axis import text


PUBLISH = 'asset.publish_attributes'
UNPUBLISH = 'asset.unpublish_attributes'
CONNECTIONS = 'asset.publish_connections'
COMMANDS = frozenset((PUBLISH, UNPUBLISH, CONNECTIONS, PUBLISH + '.options', CONNECTIONS + '.options'))
_KEY = '_axismeld_asset_fields_v1'
_SELECT = ('请在当前集合资产中只选一个可见的本地成员', 'Select one visible local member of the current collection asset')
_INVALID = ('资产公开属性记录不兼容', 'Incompatible published attribute records')
_STALE = ('来源、字段或公开项已变化，请重新打开', 'Source, field or publication changed. Reopen the dialog.')
_NAME = ('请使用唯一的可打印名称，最多 63 个字符', 'Use a unique printable name of up to 63 characters')
_EMPTY = ('没有可用的成员属性', 'No eligible member attributes')
_LINK = ('没有跨资产的直接单属性驱动', 'No direct single-property drivers crossing this asset')
_ERRORS = (TypeError, ValueError, RuntimeError, ReferenceError, AttributeError, KeyError, IndexError)
_TYPES = {'TRANSFORM', 'bool', 'int', 'float', 'str'}


class Record(NamedTuple):
    token: str
    name: str
    obj: object
    path: str
    index: int
    valid: bool
    kind: str


def _fields(obj):
    from bl_ui.space_axismeld_channel_attributes import _properties
    fields = {}
    for path, index in channel_actions.rows(obj):
        axes = {'rotation_quaternion': 'WXYZ', 'rotation_axis_angle': 'AXYZ'}.get(path, 'XYZ')
        fields[path, index] = ('TRANSFORM', obj.bl_rna.properties[path].name + ' ' + axes[index])
    for key in _properties(obj):
        if key.isprintable():
            fields[rna_idprop_quote_path(key), -1] = (type(obj[key]).__name__, key)
    return fields


def _name_ok(name):
    return isinstance(name, str) and 0 < len(name) <= 63 and name.isprintable() and name == name.strip()


def records(collection):
    if _KEY not in collection:
        return ()
    try:
        rows, names, fields, seen = [], set(), {}, set()
        members = set(collection.all_objects)
        group = collection[_KEY]
        if group.get('format') != 'AxisMeld.AssetFields.1':
            raise ValueError
        for token, raw in group.items():
            if token == 'format':
                continue
            if (len(token) != 32 or any(c not in '0123456789abcdef' for c in token) or
                    set(raw.keys()) != {'name', 'object', 'path', 'index', 'kind'}):
                raise ValueError
            name, obj, path, index, kind = (raw[k] for k in ('name', 'object', 'path', 'index', 'kind'))
            if (not _name_ok(name) or name.casefold() in names or
                    (obj is not None and not isinstance(obj, bpy.types.Object)) or
                    not isinstance(path, str) or not path or type(index) is not int or
                    index not in range(-1, 4) or kind not in _TYPES or
                    (kind == 'TRANSFORM') != (index >= 0)):
                raise ValueError
            names.add(name.casefold())
            valid = False
            if obj:
                identity = obj, path, index
                if identity in seen:
                    raise ValueError
                seen.add(identity)
                if obj in members and set_management.writable(obj):
                    if obj not in fields:
                        fields[obj] = _fields(obj)
                    valid = fields[obj].get((path, index), (None,))[0] == kind
            rows.append(Record(token, name, obj, path, index, valid, kind))
        return tuple(rows)
    except _ERRORS as exc:
        raise ValueError(*_INVALID) from exc


def _signature(rows):
    return tuple((r.token, r.name, (r.obj.session_uid, r.obj.name) if r.obj else (),
                  r.path, r.index, r.valid, r.kind) for r in rows)


def signature(collection):
    return _signature(records(collection))


def _selected(ctx, collection):
    obj = ctx.active_object
    if (asset_members._view(ctx) and ctx.space_data.axismeld_current_asset() == collection and
            collection and collection.asset_data and set_management.writable(collection) and
            obj and obj.mode == 'OBJECT' and obj == ctx.view_layer.objects.active and
            tuple(ctx.selected_objects) == (obj,) and set_management.writable(obj) and
            collection.all_objects.get(obj.name) == obj and obj in context_view.selectable(ctx) and
            obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) and
            not ctx.screen.is_animation_playing):
        return obj
    return None


def _editable(record, active):
    obj, path, index = record.obj, record.path, record.index
    if not record.valid or obj != active:
        return False
    anim = obj.animation_data
    if anim and (anim.use_tweak_mode or anim.drivers.find(path, index=max(0, index))):
        return False
    if index == -1:
        return True
    lock, axis = channel_actions.lock_field(path, index)
    if path in {'rotation_quaternion', 'rotation_axis_angle'} and not obj.lock_rotations_4d:
        if any(obj.lock_rotation):
            return False
    locked = getattr(obj, lock)
    return not (obj.is_property_readonly(path) or (locked if axis is None else locked[axis]))


def _draw(layout, context, record, active):
    row = layout.row(align=True)
    if not record.valid:
        row.label(text=record.name + text(context, ' (Unavailable)', '（失效）'), icon='ERROR', translate=False)
        return
    row.enabled = _editable(record, active)
    row.prop(record.obj, record.path, index=record.index, text=record.name, translate=False)


def draw_record(layout, context, collection, record):
    # Re-resolve the token rather than trusting a possibly stale path supplied by a caller.
    current = next((r for r in records(collection) if r.token == record.token), None)
    if current:
        _draw(layout, context, current, _selected(context, collection))


def draw(layout, context, collection):
    rows = records(collection)
    active = _selected(context, collection)
    for record in rows:
        _draw(layout, context, record, active)


def _connections(ctx, collection, obj):
    members = set(collection.all_objects)
    scene_objects = set(ctx.scene.objects)
    external = {o for o in bpy.data.user_map(subset={obj})[obj]
                if isinstance(o, bpy.types.Object) and o not in members and o in scene_objects}
    found = {}
    by_path = {}

    def paths(owner):
        if owner not in by_path:
            by_path[owner] = {(p if i < 0 else f'{p}[{i}]'): (p, i) for p, i in _fields(owner)}
        return by_path[owner]

    for dest in (obj, *external):
        data = dest.animation_data
        if not data:
            continue
        for fc in data.drivers:
            driver = fc.driver
            if (fc.mute or not fc.is_valid or not driver or driver.type != 'AVERAGE' or
                    len(driver.variables) != 1 or driver.variables[0].type != 'SINGLE_PROP'):
                continue
            variable = driver.variables[0].targets[0]
            source = variable.id
            if not isinstance(source, bpy.types.Object):
                continue
            if dest == obj:
                if source in members or source not in scene_objects:
                    continue
                direction, other = 'IN', source
            elif source == obj:
                direction, other = 'OUT', dest
            else:
                continue
            start = paths(source).get(variable.data_path)
            end = paths(dest).get(f'{fc.data_path}[{fc.array_index}]')
            if end is None and fc.array_index == 0:
                end = paths(dest).get(fc.data_path)
            if start and end:
                field = end if dest == obj else start
                found.setdefault(field, []).append((direction, other.session_uid, other.name_full,
                                                     start, end, fc.as_pointer()))
    return {field: tuple(sorted(items)) for field, items in found.items()}


def _base(ctx, command):
    from bl_ui.space_axismeld_dock import is_maya

    if command not in COMMANDS or not asset_members._view(ctx) or not is_maya(ctx):
        raise ValueError(*_SELECT)
    collection = ctx.space_data.axismeld_current_asset()
    if (not collection or collection.animation_data or ctx.screen.is_animation_playing or
            not collection.asset_data or not set_management.writable(collection)):
        raise ValueError(*_SELECT)
    obj = _selected(ctx, collection)
    if not obj and command != UNPUBLISH:
        raise ValueError(*_SELECT)
    undo = ctx.preferences.edit
    if not undo.use_global_undo or not undo.undo_steps:
        raise ValueError('请启用全局撤销', 'Enable Global Undo')
    rows = records(collection)
    if command == UNPUBLISH and not rows:
        raise ValueError(*_EMPTY)
    return collection, obj, rows


def _plan(ctx, command):
    collection, obj, rows = _base(ctx, command)
    token = menubar_runtime.source_token(ctx)
    if not token:
        raise ValueError(*_STALE)
    linked = command.startswith(CONNECTIONS)
    choices = []
    if command == UNPUBLISH:
        for r in sorted(rows, key=lambda item: item.obj != obj):
            owner = r.obj.name_full if r.obj else text(ctx, 'Missing object', '物体已丢失')
            title = f'{r.name}  ·  {owner}'
            if not r.valid:
                title += text(ctx, ' (Stale)', '（已失效）')
            choices.append((r.path, r.index, r.kind, title, r.token, ()))
    else:
        fields = _fields(obj)
        existing = {(r.path, r.index) for r in rows if r.obj == obj}
        links = _connections(ctx, collection, obj) if linked else {}
        for field, (kind, title) in fields.items():
            if field not in existing and (not linked or field in links):
                choices.append((*field, kind, title, '', links.get(field, ())))
    if not choices:
        raise ValueError(*(_LINK if linked else _EMPTY))
    stamp = (command, token, ctx.workspace.session_uid, ctx.scene.session_uid,
             ctx.view_layer.as_pointer(), asset_members._stamp(collection), obj.session_uid if obj else 0,
             obj.name if obj else '', obj.rotation_mode if obj else '', _signature(rows), tuple(choices))
    return stamp, collection, obj, choices


def available(context, command):
    try:
        _base(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, _message(exc)[1]


def target(context, command):
    try:
        return _plan(context, command)[0]
    except _ERRORS:
        return None


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_asset_fields('INVOKE_DEFAULT', True, command=command)


def _message(exc):
    return exc.args if isinstance(exc, ValueError) and len(exc.args) == 2 else _STALE


def _save(collection, obj, choice, alias):
    path, index, kind, title, remove, _ = choice
    rows = records(collection)
    token = remove or uuid4().hex
    old = collection[_KEY].to_dict() if _KEY in collection else None
    updated = old.copy() if old else {'format': 'AxisMeld.AssetFields.1'}
    if remove:
        # A stale entry can be the last remaining real Blender reference.
        item = next(r for r in rows if r.token == token)
        if item.obj and item.obj.users - int(item.obj.use_fake_user) <= 1:
            raise ValueError('请先将该物体链接到集合，再移除最后一个真实用户',
                             'Link the object to a collection before removing its last real user')
        del updated[token]
    else:
        names = {r.name.casefold() for r in rows}
        name = alias.strip()
        if not name:
            base = title[:63].strip()
            name = base
            i = 2
            while name.casefold() in names:
                suffix = f' {i}'
                name = base[:63-len(suffix)] + suffix
                i += 1
        if not _name_ok(name) or name.casefold() in names or token in updated:
            raise ValueError(*_NAME)
        updated[token] = dict(name=name, object=obj, path=path, index=index, kind=kind)
    try:
        if len(updated) == 1:
            del collection[_KEY]
            if _KEY in collection:
                raise RuntimeError
        else:
            collection[_KEY] = updated
            if collection[_KEY].to_dict() != updated:
                raise RuntimeError
        records(collection)
    except Exception as exc:
        try:
            if old is not None:
                collection[_KEY] = old
            elif _KEY in collection:
                del collection[_KEY]
            if signature(collection) != _signature(rows):
                raise RuntimeError
        except Exception as failure:
            raise namespace_io.RollbackError('恢复不完整，请立即撤销', 'Incomplete recovery. Undo immediately.') from failure
        raise ValueError(*_STALE) from exc


class OBJECT_OT_axismeld_asset_fields(bpy.types.Operator):
    bl_idname = 'object.axismeld_asset_fields'
    bl_label = 'Published Asset Attributes'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    field: EnumProperty(items=popup_choices.items('field'), options={'SKIP_SAVE'})
    alias: StringProperty(maxlen=256, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp, collection, obj, choices = _plan(context, self.command)
        except _ERRORS as exc:
            self.report({'WARNING'}, text(context, *_message(exc)[::-1]))
            return {'CANCELLED'}
        self._owner = collection.name if self.command == UNPUBLISH else collection.name + ' · ' + obj.name
        self._items = {}
        labels = []
        for choice in choices:
            links = choice[-1]
            directions = sorted({link[0] for link in links}) if self.command == CONNECTIONS + '.options' else ['']
            for direction in directions:
                uid = 'FIELD_' + str(len(labels))
                prefix = {'IN': text(context, 'Input · ', '输入 · '),
                          'OUT': text(context, 'Output · ', '输出 · '), '': ''}[direction]
                labels.append((uid, prefix + choice[3], choice[0]))
                self._items[uid] = choice, direction
        popup_choices.bind(self, field=labels)
        self.field = labels[0][0]
        self.alias = ''
        title = {PUBLISH: ('Publish Member Attribute', '公开成员属性'),
                 UNPUBLISH: ('Unpublish Member Attribute', '取消公开成员属性'),
                 CONNECTIONS: ('Publish Driver Endpoint', '公开驱动端点属性')}
        return context.window_manager.invoke_props_dialog(
            self, width=420, title=text(context, *title[self.command.removesuffix('.options')]),
            confirm_text=text(context, 'Apply', '应用'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._owner, icon='OUTLINER_COLLECTION', translate=False)
        layout.prop(self, 'field', text=text(context, 'Attribute', '属性'), translate=False)
        if self.field not in self._items:
            return
        choice, direction = self._items[self.field]
        path, index, kind, title, token, links = choice
        layout.label(text=path if index < 0 else f'{path}[{index}]', translate=False)
        if links:
            selected = [item for item in links if not direction or item[0] == direction]
            for side, _, name, start, end, _ in selected[:3]:
                layout.label(text=('← ' if side == 'IN' else '→ ') + name, translate=False)
            if len(selected) > 3:
                layout.label(text=f'+ {len(selected)-3}', translate=False)
        if self.command.endswith('.options'):
            layout.prop(self, 'alias', text=text(context, 'Public Name (Optional)', '公开名（可选）'), translate=False)
        if self.command != UNPUBLISH:
            layout.label(text=text(context, 'Adds one saved member reference to the asset.',
                                   '会为该集合资产增加一个成员引用。'), translate=False)
        layout.label(text=text(context, 'Only the shortcut changes. Values and drivers are kept.',
                               '仅更改属性入口，保留原值和驱动。'), icon='INFO', translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or self.command != stamp[0] or self.field not in self._items:
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, stamp[1], True)
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                current, collection, obj, choices = _plan(bpy.context, self.command)
                choice, direction = self._items[self.field]
                if stamp != current or choice not in choices:
                    raise ValueError(*_STALE)
                _save(collection, obj, choice, self.alias if self.command.endswith('.options') else '')
        except namespace_io.RollbackError as exc:
            self.report({'WARNING'}, text(context, *_message(exc)[::-1]))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, text(context, *_message(exc)[::-1]))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {key: (lambda context, key=key: available(context, key)[0]) for key in COMMANDS}
classes = (OBJECT_OT_axismeld_asset_fields,)
