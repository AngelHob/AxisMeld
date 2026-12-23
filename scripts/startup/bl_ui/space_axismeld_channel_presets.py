# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Personal Channel Box transform filters. Only an explicit dialog edits the profile."""

import hashlib
import json
import stat
import unicodedata

from bpy.props import EnumProperty, IntProperty, StringProperty
from bpy.types import Menu, Operator
from _bpy_internal.filesystem.locking import mutex_lock_and_open
from axismeld.runtime import profile_directory
from axismeld.workspace_config import _atomic_write, _unique_fields
from .space_axismeld_layout import _t

_PAIRS = (3, 5, 6)
_ERRORS = (OSError, ValueError, RecursionError)
_RESERVED = (
    'All', 'Show All', 'All Channels', 'All Types', 'Translation', 'Rotation', 'Scaling',
    '全部', '显示全部', '全部通道', '全部类型', '移动', '位移', '转动', '比例',
    'Custom Filters', '自定义筛选', 'Create Entry', '创建条目', 'Delete Entry', '删除条目',
)


def _key(name):
    return ' '.join(unicodedata.normalize('NFKC', name).casefold().split())


def _name(text, others):
    from . import space_axismeld_dock as dock
    if not isinstance(text, str) or any(unicodedata.category(c).startswith('C') or c in '\u2028\u2029' for c in text):
        raise ValueError
    name = unicodedata.normalize('NFC', text.strip())
    key = _key(name)
    if not key or len(name.encode()) > 60 or any(c in '<>:"/\\|?*' for c in key):
        raise ValueError
    reserved = {s for _, en, zh in (*dock._TYPE_SWITCHES, *dock._FILTERS) for s in (en, zh)}
    if any(key == _key(other) for other in (*reserved, *_RESERVED, *others)):
        raise ValueError
    return name


def _path():
    root = profile_directory()
    if root is None:
        raise ValueError
    return root / 'channel_types.json'


def _load(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return {}, 'missing'
    if not stat.S_ISREG(info.st_mode) or info.st_size > 4096:
        raise ValueError
    with path.open('rb') as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError
    data = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_unique_fields)
    if (not isinstance(data, dict) or set(data) != {'version', 'entries'} or
            type(data['version']) is not int or data['version'] != 1 or not isinstance(data['entries'], dict)):
        raise ValueError
    entries = {}
    for code, name in data['entries'].items():
        if code not in {'3', '5', '6'} or _name(name, entries.values()) != name:
            raise ValueError
        entries[int(code)] = name
    return entries, hashlib.sha256(raw).hexdigest()


def _save(path, revision, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    lock, release = mutex_lock_and_open(path.with_suffix('.json.lock'), 'ab')
    if lock is None:
        raise ValueError
    try:
        if (_load(path)[1] != revision or
                (revision != 'missing' and not path.stat().st_mode & 0o222)):
            raise ValueError
        data = json.dumps({'version': 1, 'entries': entries}, ensure_ascii=False, sort_keys=True)
        _atomic_write(path, (data + '\n').encode())
    finally:
        release(lock)


def _stamp(context, token, view):
    from . import space_axismeld_dock as dock
    return repr((dock._panel_token(context, context.area), context.workspace.session_uid,
                 context.view_layer.as_pointer(), token, view))


def _source(context, stamp):
    from . import space_axismeld_dock as dock
    token = dock._channel_token(context)
    if not token or token in dock._scrub_preview:
        return None
    view = dock._channel_view(context, token)
    if stamp != _stamp(context, token, view):
        return None
    target = dock._target(context)
    bits = dock.type_bits(target, view[1])
    full = bits in _PAIRS and dock.type_mask(target, bits) == view[1]
    return token, view, bits if full else 0


def _label(context, bits):
    from . import space_axismeld_dock as dock
    return ' + '.join(_t(context, en, zh) for i, (_, en, zh) in enumerate(dock._TYPE_SWITCHES)
                      if bits & (1 << i))


class UI_OT_axismeld_channel_filter_preset(Operator):
    bl_idname = 'ui.axismeld_channel_filter_preset'
    bl_label = 'Custom Transform Filter'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    revision: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    bits: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})
    entry_name: StringProperty(options={'SKIP_SAVE'})
    choice: EnumProperty(items=[('PAIR_' + str(bit), str(bit), '') for bit in _PAIRS], options={'SKIP_SAVE'})

    def invoke(self, context, event):
        from . import space_axismeld_dock as dock
        current = _source(context, self.source)
        if not current:
            return {'CANCELLED'}
        token, view, shown = current
        try:
            self._path = _path()
            self._entries, revision = _load(self._path)
        except _ERRORS:
            revision = None
        if revision != self.revision:
            self.report({'WARNING'}, _t(context, 'Filters changed or unreadable. Reopen Show',
                                      '筛选配置已改变或无法读取，请重新打开“显示”'))
            return {'CANCELLED'}
        if self.action == 'APPLY':
            if self.bits in self._entries and dock.apply_types(context, token, view, self.bits):
                return {'FINISHED'}
            return {'CANCELLED'}
        if self.action == 'CREATE' and shown and self.bits == shown and shown not in self._entries:
            title = _t(context, 'Create Transform Filter', '创建变换筛选')
            confirm = _t(context, 'Create', '创建')
        elif self.action == 'DELETE' and self._entries:
            self.choice = 'PAIR_' + str(shown if shown in self._entries else min(self._entries))
            title = _t(context, 'Delete Transform Filter', '删除变换筛选')
            confirm = _t(context, 'Delete', '删除')
        else:
            return {'CANCELLED'}
        self._dialog = (self.source, self.revision, self.action, self.bits)
        return context.window_manager.invoke_props_dialog(self, width=340, title=title, confirm_text=confirm)

    def draw(self, context):
        layout = self.layout
        if self.action == 'CREATE':
            layout.label(text=_label(context, self.bits), translate=False)
            layout.prop(self, 'entry_name', text=_t(context, 'Name', '名称'), translate=False)
        else:
            for bits, name in sorted(self._entries.items()):
                layout.prop_enum(self, 'choice', 'PAIR_' + str(bits), text=name, translate=False)
            layout.label(text=_t(context, 'Current rows stay visible as before', '删除不会改变当前显示的行'),
                         translate=False)

    def execute(self, context):
        if (getattr(self, '_dialog', None) != (self.source, self.revision, self.action, self.bits) or
                not _source(context, self.source)):
            return {'CANCELLED'}
        entries = self._entries.copy()
        if self.action == 'CREATE':
            try:
                entries[self.bits] = _name(self.entry_name, entries.values())
            except ValueError:
                self.report({'WARNING'}, _t(context, 'Use a unique, non-reserved name up to 60 UTF-8 bytes',
                                           '请使用不重复、非保留的有效名称，最多 60 个 UTF-8 字节'))
                return {'CANCELLED'}
        else:
            bits = int(self.choice.removeprefix('PAIR_'))
            if bits not in entries:
                return {'CANCELLED'}
            del entries[bits]
        try:
            if _path() != self._path:
                raise ValueError
            _save(self._path, self.revision, entries)
        except _ERRORS:
            self.report({'WARNING'}, _t(context, 'Cannot save filters. Check the profile and reopen Show',
                                       '无法保存筛选，请检查个人配置并重新打开“显示”'))
            return {'CANCELLED'}
        return {'FINISHED'}


class VIEW3D_MT_axismeld_channel_presets(Menu):
    bl_label = 'Custom Transform Filters'

    def draw(self, context):
        stamp = getattr(context, 'axismeld_filter_source', '')
        current = _source(context, stamp)
        if not current:
            return
        shown = current[2]
        layout = self.layout
        layout.operator_context = 'INVOKE_REGION_WIN'
        try:
            entries, revision = _load(_path())
        except _ERRORS:
            layout.label(text=_t(context, 'Cannot read channel_types.json', '无法读取 channel_types.json'),
                         translate=False, icon='ERROR')
            return

        def button(action, text, icon, bits=0, enabled=True):
            row = layout.row()
            row.enabled = enabled
            op = row.operator('ui.axismeld_channel_filter_preset', text=text, translate=False, icon=icon)
            op.source, op.revision, op.action, op.bits = stamp, revision, action, bits

        for bits, name in sorted(entries.items()):
            button('APPLY', name, 'RADIOBUT_ON' if bits == shown else 'RADIOBUT_OFF', bits)
        if entries:
            layout.separator()
        if not shown:
            layout.label(text=_t(context, 'Show two complete types to create', '完整显示两类行后可创建'),
                         translate=False)
        button('CREATE', _t(context, 'Create Entry…', '创建条目…'), 'ADD', shown,
               enabled=bool(shown and shown not in entries))
        button('DELETE', _t(context, 'Delete Entry…', '删除条目…'), 'REMOVE', enabled=bool(entries))


def draw(layout, context, token, view):
    from . import space_axismeld_dock as dock
    if not token:
        return
    row = layout.row()
    row.enabled = token not in dock._scrub_preview
    row.context_string_set('axismeld_filter_source', _stamp(context, token, view))
    row.menu('VIEW3D_MT_axismeld_channel_presets', text=_t(context, 'Custom Filters', '自定义筛选'),
             translate=False, icon='FILTER')


classes = (UI_OT_axismeld_channel_filter_preset, VIEW3D_MT_axismeld_channel_presets)
