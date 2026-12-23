# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One view of the current collection asset's published references and member controls."""

import bpy
from bpy.props import IntProperty, StringProperty

from . import asset_attach, asset_fields, asset_members, asset_nodes, asset_templates
from . import context_view, menubar_runtime, namespace_io
from .custom_axis import text

KEY = 'asset.controls'
_STALE = ('当前资产或公开记录已变化，请重新打开', 'Current asset or publication changed. Reopen the controls')
_ERRORS = asset_nodes._ERRORS
_ICONS = {'NODE': 'PINNED', 'PARENT': 'ORIENTATION_PARENT', 'CHILD': 'CON_CHILDOF',
          'SELECTION': 'OBJECT_ORIGIN', 'FIELD': 'RNA'}


def _asset(context):
    if not asset_members._view(context):
        raise ValueError(*asset_nodes._CURRENT)
    current = context.space_data.axismeld_current_asset()
    asset_nodes._asset(current)
    return current


def available(context, command=KEY):
    try:
        if command != KEY:
            raise ValueError
        _asset(context)
        return True, ''
    except _ERRORS:
        return False, asset_nodes._CURRENT[1]


def _caption(context, role):
    return text(context, *asset_nodes._LABELS.get(role, ('Attribute', '属性')))


class OBJECT_OT_axismeld_asset_focus(bpy.types.Operator):
    bl_idname = 'object.axismeld_asset_focus'
    bl_label = 'Select Published Member'
    bl_options = {'INTERNAL', 'UNDO'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    asset_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    object_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    role: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        try:
            col = _asset(context)
            if (str(col.session_uid) != self.asset_uid or context.screen.is_animation_playing or
                    self.role not in _ICONS):
                raise ValueError(*_STALE)
            entries = asset_fields.records(col) if self.role == 'FIELD' else asset_nodes.records(col)
            obj = next((r.obj for r in entries if r.token == self.token and r.valid and
                        getattr(r, 'role', 'FIELD') == self.role), None)
            if not obj or str(obj.session_uid) != self.object_uid or obj not in context_view.selectable(context):
                raise ValueError(*_STALE)
            snapshot = namespace_io.capture(context)
            if namespace_io.select(context, snapshot, (obj.session_uid,)):
                return {'FINISHED'}
        except namespace_io.RollbackError as exc:
            self.report({'ERROR'}, asset_members._message(context, exc))
            return {'FINISHED'}
        except _ERRORS as exc:
            self.report({'WARNING'}, asset_members._message(context, exc))
        return {'CANCELLED'}


def _draw_entry(ui, ctx, owner, name, role, record, selectable, active):
    row = ui.row(align=True)
    row.operator_context = 'INVOKE_REGION_WIN'
    label = _caption(ctx, role)
    if not record or not record.valid:
        state = text(ctx, 'Stale', '已失效') if record else text(ctx, 'Unbound', '待绑定')
        row.label(text=f'{name}  ·  {label}  ·  {state}', icon='UNLINKED', translate=False)
        return
    obj = record.obj
    select = row.row(align=True)
    select.enabled = obj in selectable
    op = select.operator('object.axismeld_asset_focus', text=obj.name_full, icon=_ICONS[role], translate=False)
    op.token, op.asset_uid, op.object_uid = record.token, str(owner.session_uid), str(obj.session_uid)
    op.role = role
    if role == 'FIELD':
        # Records for the displayed page were resolved together in this draw.
        asset_fields._draw(ui, ctx, record, active)
        return
    row.label(text=f'{label}  ·  {name}', translate=False)
    for as_parent, roles, en, zh in (
            (True, {'PARENT', 'SELECTION'}, 'Parent here', '接入子级'),
            (False, {'CHILD', 'SELECTION'}, 'Attach to', '接到父级')):
        if role not in roles:
            continue
        cell = row.row(align=True)
        cell.enabled = asset_attach.available(ctx, owner, record, as_parent)[0]
        op = cell.operator('object.axismeld_asset_attach', text=text(ctx, en, zh), translate=False)
        op.token, op.asset_uid, op.as_parent = record.token, str(owner.session_uid), as_parent


def _search(props, _context):
    props.page = 1


class OBJECT_OT_axismeld_asset_controls(bpy.types.Operator):
    bl_idname = 'object.axismeld_asset_controls'
    bl_label = 'Published Asset Controls'
    bl_options = {'INTERNAL'}

    command: StringProperty(options={'SKIP_SAVE', 'HIDDEN'}, default=KEY)
    query: StringProperty(options={'TEXTEDIT_UPDATE', 'SKIP_SAVE'}, update=_search)
    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        if not self._origin or not available(context, self.command)[0]:
            return {'CANCELLED'}
        owner = _asset(context)
        self._owner = owner.session_uid
        scale = max(context.preferences.system.ui_scale, 0.5)
        self._size = max(1, min(9, int((context.window.height / scale - 246) / 68)))
        width = max(280, min(600, int(context.window.width / scale) - 48))
        return context.window_manager.invoke_popup(self, width=width)

    def check(self, context):
        if self.page > getattr(self, '_pages', 1):
            self.page = self._pages
        return True

    def execute(self, context):
        return {'FINISHED'}

    def draw(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        if not source:
            self.layout.label(text=text(context, *_STALE[::-1]), icon='ERROR', translate=False)
            return
        try:
            with menubar_runtime._override(source):
                self._view(bpy.context)
        except _ERRORS as exc:
            self.layout.label(text=asset_members._message(context, exc), icon='ERROR', translate=False)

    def _view(self, ctx):
        owner = _asset(ctx)
        if owner.session_uid != self._owner:
            raise ValueError(*_STALE)
        ui = self.layout
        row = ui.row(align=True)
        row.label(text=owner.name, icon='OUTLINER_COLLECTION', translate=False)
        row.label(text=text(ctx, self.bl_label, '公开控件'), translate=False)
        source_name, requested = asset_templates.template(owner)
        public = asset_templates.bindings(owner)
        if source_name:
            pending = sum(1 for k in requested if k not in public or not public[k].valid)
            ui.label(text=text(ctx, f'{source_name}  ·  {pending} unbound or stale',
                               f'{source_name}  ·  {pending} 项待绑定或已失效'), icon='PRESET', translate=False)
        if not public and not requested:
            ui.label(text=text(ctx, 'Publish a member or attribute from Modify → Asset.',
                               '从“修改 → 资产”公开成员或属性。'), icon='INFO', translate=False)
            return
        selection = next((k for k in public if k[0] == 'SELECTION'), None)
        choices = {selection: None} if selection else {}
        choices.update(dict.fromkeys((*requested, *public)))
        query = self.query.casefold().strip()
        matches = []
        for role, name in choices:
            r = public.get((role, name))
            obj_name = r.obj.name_full if r and r.valid else ''
            if not query or query in ' '.join((name, obj_name, _caption(ctx, role))).casefold():
                matches.append((name, role, r))
        top = ui.row(align=True)
        top.prop(self, 'query', text='', icon='VIEWZOOM',
                 placeholder=text(ctx, 'Name, role or object', '名称、角色或物体'))
        pages = max(1, (len(matches) + self._size - 1) // self._size)
        self._pages = pages
        page = min(self.page, pages)
        if pages > 1 or self.page > 1:
            field = top.row(align=True)
            field.ui_units_x = 6
            field.prop(self, 'page', text=text(ctx, 'Page', '页码') + f' / {pages}', translate=False)
        if not matches:
            ui.label(text=text(ctx, 'No matching entries', '无匹配项'), translate=False)
            return
        start = (page - 1) * self._size
        selectable = context_view.selectable(ctx)
        active = asset_fields._selected(ctx, owner)
        for name, role, record in matches[start:start + self._size]:
            _draw_entry(ui, ctx, owner, name, role, record, selectable, active)
        ui.separator()
        ui.label(text=text(ctx, 'Select a member to edit. Select one outside object to attach.',
                           '选中成员可编辑，单选资产外的物体可使用挂点。'), icon='INFO', translate=False)


COMMAND_POLLS = {KEY: lambda context: available(context)[0]}
classes = (OBJECT_OT_axismeld_asset_focus, OBJECT_OT_axismeld_asset_controls)
