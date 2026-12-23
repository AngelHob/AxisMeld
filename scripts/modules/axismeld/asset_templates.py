# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Local collection templates contain names and roles, never code, property values or object paths."""

import json

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import asset_fields, asset_members, asset_nodes, menubar_runtime, popup_choices, set_management
from .custom_axis import text

KEY = 'asset.assign_template'
OPTIONS = KEY + '.options'
_STORE = '_axismeld_asset_template_v1'
_LIMIT = 256
_ROLES = frozenset({'NODE', 'PARENT', 'CHILD', 'SELECTION', 'FIELD'})
_ERRORS = (AttributeError, IndexError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError)
_BAD = ('当前集合的模板格式不兼容，未改写', 'Incompatible collection template data')
_NO_SOURCE = ('请先在其他本地集合资产上公开节点或属性', 'Publish nodes or fields on another local collection asset first')
_STALE = ('资产或公开名称已变化，请重新打开', 'Asset or published names changed. Reopen the command')


def template(collection):
    if _STORE not in collection:
        return '', ()
    try:
        raw = collection[_STORE]
        if not isinstance(raw, str) or len(raw) > 131072:
            raise ValueError
        version, source, entries = json.loads(raw)
        if (version != 'AxisMeld.Layout.1' or not isinstance(source, str) or not source or
                not isinstance(entries, list) or not 1 <= len(entries) <= _LIMIT):
            raise ValueError
        rows = []
        for entry in entries:
            if not isinstance(entry, list) or len(entry) != 2:
                raise ValueError
            role, name = entry
            if role not in _ROLES or set_management.validate_name(name) != name:
                raise ValueError
            rows.append((role, name))
        if len(rows) != len(set(rows)):
            raise ValueError
        return source, tuple(rows)
    except (*_ERRORS, RecursionError) as exc:
        raise ValueError(*_BAD) from exc


def bindings(collection):
    result = {(r.role, r.name): r for r in asset_nodes.records(collection)}
    result.update({('FIELD', r.name): r for r in asset_fields.records(collection)})
    return result


def _definition(collection):
    public = bindings(collection)
    rows = tuple(k for k, record in public.items() if record.valid)
    if len(rows) > _LIMIT:
        raise ValueError('每个模板最多包含 256 个名称', 'Each template supports up to 256 names')
    return rows


def _current(context):
    if not asset_members._view(context) or context.screen.is_animation_playing:
        raise ValueError(*_STALE)
    prefs = context.preferences.edit
    owner = context.space_data.axismeld_current_asset()
    asset_nodes._asset(owner)
    if owner.animation_data or not prefs.use_global_undo or not prefs.undo_steps:
        raise ValueError('需要无动画的本地集合资产和全局撤销',
                         'Use a local collection asset without animation and enable Global Undo')
    return owner


def available(context, command):
    try:
        if command not in {KEY, OPTIONS}:
            return False, _STALE[1]
        template(_current(context))
        return True, ''
    except _ERRORS as exc:
        return False, exc.args[1] if len(exc.args) == 2 else _STALE[1]


def _snapshot(context):
    owner = _current(context)
    public = bindings(owner)
    existing = template(owner)
    signature = (context.scene.session_uid, context.space_data.as_pointer(), asset_nodes.signature(owner),
                 asset_fields.signature(owner), owner.get(_STORE))
    return owner, signature, public, existing


def _reset(props, context):
    props.confirmed = False
    props.page = 1


class OBJECT_OT_axismeld_asset_template(bpy.types.Operator):
    bl_idname = 'object.axismeld_asset_template'
    bl_label = 'Assign Published Layout'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: EnumProperty(items=popup_choices.items('source'), options={'SKIP_SAVE'}, update=_reset)
    include_nodes: BoolProperty(default=True, options={'SKIP_SAVE'}, update=_reset)
    include_fields: BoolProperty(default=True, options={'SKIP_SAVE'}, update=_reset)
    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})
    confirmed: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        if not self._origin or self.command not in {KEY, OPTIONS}:
            return {'CANCELLED'}
        try:
            owner, self._stamp, public, self._existing = _snapshot(context)
            self._name = owner.name
            self._bound = {k for k, entry in public.items() if entry.valid}
            self._definitions = {}
            choices = []
            for col in sorted(bpy.data.collections, key=lambda c: c.name.casefold()):
                if col == owner or not col.asset_data or not set_management.writable(col):
                    continue
                try:
                    definition = _definition(col)
                except _ERRORS:
                    continue
                if not definition:
                    continue
                uid = str(col.session_uid)
                self._definitions[uid] = (col.name, definition)
                choices.append((uid, f'{col.name}  ({len(definition)})', ''))
            if self._existing[1]:
                choices.append(('CLEAR', text(context, 'Detach layout', '解除布局模板'), ''))
            if not choices:
                raise ValueError(*_NO_SOURCE)
            popup_choices.bind(self, source=choices)
            self.source = choices[0][0]
            self.confirmed = False
            self._size = min(10, max(2, int((context.window.height / max(0.5, context.preferences.system.ui_scale)
                                             - 350) / 27)))
            return context.window_manager.invoke_props_dialog(
                self, width=480, title=text(context, self.bl_label, '指定公开控件模板'), translate=False)
        except _ERRORS as exc:
            self.report({'WARNING'}, asset_members._message(context, exc))
            return {'CANCELLED'}

    def _entries(self):
        if self.source == 'CLEAR':
            return ()
        entries = self._definitions[self.source][1]
        if self.command == OPTIONS:
            entries = tuple((r, n) for r, n in entries if
                            (self.include_fields if r == 'FIELD' else self.include_nodes))
        return entries

    def check(self, context):
        pages = max(1, (len(self._entries()) + self._size - 1) // self._size)
        if self.page > pages:
            self.page = pages
        return True

    def draw(self, context):
        ui = self.layout
        ui.label(text=self._name, icon='OUTLINER_COLLECTION', translate=False)
        if self._existing[1]:
            ui.label(text=text(context, 'Current layout', '当前模板') + '  ·  ' + self._existing[0], translate=False)
        ui.prop(self, 'source', text=text(context, 'Template', '模板'), translate=False)
        if self.source != 'CLEAR':
            if self.command == OPTIONS:
                row = ui.row(align=True)
                row.prop(self, 'include_nodes', text=text(context, 'Nodes and Anchors', '节点与挂点'), translate=False)
                row.prop(self, 'include_fields', text=text(context, 'Attributes', '属性'), translate=False)
            entries = self._entries()
            pending = sum(k not in self._bound for k in entries)
            ui.label(text=text(context, f'{len(entries)} names · {pending} unbound',
                               f'{len(entries)} 个名称 · {pending} 个待绑定'), translate=False)
            pages = (len(entries) + self._size - 1) // self._size
            if pages > 1:
                ui.prop(self, 'page', text=text(context, 'Page', '页码') + f' / {pages}', translate=False)
            start = self._size * (self.page - 1)
            for role, name in entries[start:start + self._size]:
                label = text(context, *asset_nodes._LABELS.get(role, ('Attribute', '属性')))
                ui.label(text=f'{label}  ·  {name}', translate=False,
                         icon='CHECKMARK' if (role, name) in self._bound else 'UNLINKED')
        ui.label(text=text(context, 'Keep all bindings, object references and values.',
                           '保留全部既有绑定、物体引用和数值。'), icon='INFO', translate=False)
        ui.prop(self, 'confirmed', text=text(context, 'Change the layout on this asset',
                                            '确认更改此资产的模板'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not source or not self.confirmed:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            try:
                owner, stamp, _, old = _snapshot(ctx)
                if stamp != self._stamp:
                    raise ValueError(*_STALE)
                entries = self._entries()
                if self.source == 'CLEAR':
                    desired = ('', ())
                else:
                    name, expected = self._definitions[self.source]
                    col = bpy.data.collections.get((name, None))
                    if (not col or str(col.session_uid) != self.source or _definition(col) != expected):
                        raise ValueError(*_STALE)
                    if not entries:
                        raise ValueError('请至少保留一个模板名称', 'Include at least one published name')
                    desired = (name, entries)
                if desired == old:
                    return {'CANCELLED'}
            except _ERRORS as exc:
                self.report({'WARNING'}, asset_members._message(ctx, exc))
                return {'CANCELLED'}
            raw = owner.get(_STORE)
            try:
                if entries:
                    owner[_STORE] = json.dumps(('AxisMeld.Layout.1', *desired), ensure_ascii=False)
                else:
                    del owner[_STORE]
                if template(owner) != desired:
                    raise ValueError
            except _ERRORS:
                try:
                    if raw is not None:
                        owner[_STORE] = raw
                    elif _STORE in owner:
                        del owner[_STORE]
                    if template(owner) != old:
                        raise ValueError
                except _ERRORS:
                    self.report({'ERROR'}, text(ctx, 'Incomplete restoration. Undo immediately.',
                                               '恢复不完整，请立即撤销。'))
                    return {'FINISHED'}
                self.report({'WARNING'}, text(ctx, 'Layout unchanged', '模板未更改'))
                return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {key: (lambda context, command=key: available(context, command)[0]) for key in (KEY, OPTIONS)}
classes = (OBJECT_OT_axismeld_asset_template,)
