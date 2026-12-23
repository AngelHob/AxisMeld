# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed scene bake presets and object membership. No color or render edits."""

from functools import partial

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import menubar_runtime, popup_choices, vertex_bake_sets as sets
from .custom_axis import text


_TITLES = {
    'CREATE': ('Assign New Vertex Bake Set', '新建并指定顶点烘焙集'),
    'ASSIGN': ('Assign Existing Vertex Bake Set', '指定现有顶点烘焙集'),
    'EDIT': ('Edit Assigned Vertex Bake Set', '编辑已指定的顶点烘焙集'),
}
_MODES = {'DIFFUSE': ('Diffuse', '漫反射'), 'COMBINED': ('Combined', '综合'),
          'AO': ('Ambient Occlusion', '环境光遮蔽'), 'EMIT': ('Emission', '自发光')}
_DOMAINS = {'POINT': ('Vertex', '顶点'), 'CORNER': ('Face Corner', '面角')}
_TASKS = {'ASSIGN': ('Assign', '指定'), 'EDIT': ('Edit', '编辑'),
          'REMOVE': ('Unassign Selected', '解除所选成员'), 'DELETE': ('Delete Set', '删除集')}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, KeyError)


def _local(item):
    return item and item.is_editable and not item.library and not item.override_library


def _targets(context):
    if (context.mode != 'OBJECT' or getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            not _local(context.scene)):
        return ()
    objects = tuple(context.selected_objects)
    if context.active_object not in objects or context.active_object != context.view_layer.objects.active:
        return ()
    for obj in objects:
        if (obj.type != 'MESH' or obj.mode != 'OBJECT' or not _local(obj) or not _local(obj.data) or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            return ()
    return objects


def _allowed(context, action):
    try:
        if not _targets(context):
            return False
        if action == 'EDIT':
            return sets.assigned(context.scene, context.active_object) is not None
        return action == 'CREATE' or bool(sets.rows(context.scene))
    except _ERRORS:
        return False


COMMAND_POLLS = {
    'color.bake_set_new': partial(_allowed, action='CREATE'),
    'color.bake_set_assign': partial(_allowed, action='ASSIGN'),
    'color.bake_set_edit': partial(_allowed, action='EDIT'),
}


def _snapshot(context):
    objects = _targets(context)
    if not objects or set(objects) != {o for o in context.view_layer.objects
                                       if o.select_get(view_layer=context.view_layer)}:
        raise ValueError(text(context, 'Select only visible local meshes in this view.',
                              '请仅选择此视图中可见且可编辑的本地网格。'))
    records = sets.rows(context.scene)
    grouped = sets.grouped(context.scene)
    members = {r.token: frozenset(o.session_uid for o in grouped[r.token]) for r in records}
    catalog = tuple((r.token, r.name, r.mode, r.domain, r.output, members[r.token]) for r in records)
    selected = sorted((o.session_uid, o.name, o.data.session_uid) for o in objects)
    stamp = (context.workspace.session_uid, context.scene.session_uid, context.space_data.as_pointer(),
             context.active_object.session_uid, selected, catalog)
    return stamp, objects, records, members


def _items(context, labels):
    return [(key, text(context, *pair), '', index) for index, (key, pair) in enumerate(labels.items())]


class MESH_OT_axismeld_vertex_bake_set(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_vertex_bake_set'
    bl_label = 'Vertex Bake Set'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((k, v[0], '') for k, v in _TITLES.items()), options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    preset: EnumProperty(items=popup_choices.items('preset'), options={'SKIP_SAVE'})
    task: EnumProperty(items=popup_choices.items('task'), options={'SKIP_SAVE'})
    mode: EnumProperty(items=popup_choices.items('mode'), options={'SKIP_SAVE'})
    domain: EnumProperty(items=popup_choices.items('domain'), options={'SKIP_SAVE'})
    set_name: StringProperty(options={'SKIP_SAVE'})
    output: StringProperty(default='Prelight', options={'SKIP_SAVE'})
    confirm: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(_targets(context))

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            self._stamp, objects, rows, self._members = _snapshot(context)
            self._action = self.action
            self._rows = {r.token: r for r in rows}
            self._ids = {o.session_uid for o in objects}
            self._assigned = {uid for ids in self._members.values() for uid in ids if uid in self._ids}
            current = sets.assigned(context.scene, context.active_object)
            if (self.action == 'EDIT' and not current) or (self.action == 'ASSIGN' and not rows):
                raise ValueError(text(context, 'No matching bake set.', '没有匹配的烘焙集。'))
            self._summary = ', '.join(o.name for o in objects[:3]) + (' …' if len(objects) > 3 else '')
            choices = [(r.token, f'{r.name} ({len(self._members[r.token])})', '', i)
                       for i, r in enumerate(rows)]
            tasks = {key: value for key, value in _TASKS.items()
                     if key != ('ASSIGN' if self.action == 'EDIT' else 'REMOVE')}
            popup_choices.bind(self, preset=choices, task=_items(context, tasks),
                               mode=_items(context, _MODES), domain=_items(context, _DOMAINS))
            if self.action == 'CREATE':
                names = {r.name for r in rows}
                i = 1
                while f'BakeSet{i}' in names:
                    i += 1
                self.set_name = f'BakeSet{i}'
                self.mode, self.domain = 'DIFFUSE', 'CORNER'
                self._token = ''
            else:
                self.preset = current.token if current else rows[0].token
                self._load()
            self._last = self._operation()
        except _ERRORS as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=405, title=text(context, *_TITLES[self.action]),
            confirm_text=text(context, 'Apply', '应用'))

    def _load(self):
        self._token = self.preset
        r = self._rows[self._token]
        self.set_name, self.mode, self.domain, self.output = r.name, r.mode, r.domain, r.output
        self.task = self._action
        self.confirm = False

    def _operation(self):
        if self._action == 'CREATE':
            return 'CREATE'
        if self._action == 'ASSIGN' and self._members[self._token]:
            return 'ASSIGN'
        return self.task

    def check(self, _context):
        if self._action == 'ASSIGN' and self.preset != self._token:
            self._load()
        if self._last != self._operation():
            self._last = self._operation()
            self.confirm = False
        return True

    def draw(self, context):
        ui = self.layout
        tr = partial(text, context)
        ui.use_property_decorate = False
        if self._action == 'ASSIGN':
            ui.prop(self, 'preset', text=tr('Set (Members)', '烘焙集（成员数）'))
        members = self._members.get(self._token, frozenset())
        if self._action == 'EDIT':
            ui.label(text=self._rows[self._token].name, translate=False, icon='OBJECT_DATA')
            ui.label(text=tr('Members: {} · Selected in set: {}', '成员 {} 个 · 已选其中 {} 个').format(
                len(members), len(self._ids & members)))
        if self._action == 'EDIT' or (self._action == 'ASSIGN' and not members):
            ui.prop(self, 'task', expand=True)
        op = self._operation()
        if op in {'CREATE', 'ASSIGN'}:
            ui.label(text=tr('Selected meshes: {}', '选中网格数：{}').format(len(self._ids)))
            ui.label(text=self._summary, translate=False, icon='MESH_DATA')
        if op in {'CREATE', 'EDIT'}:
            ui.prop(self, 'set_name', text=tr('Set Name', '集名称'))
            ui.prop(self, 'mode', text=tr('Bake Type', '烘焙类型'))
            ui.prop(self, 'domain', text=tr('Domain', '域'))
            ui.prop(self, 'output', text=tr('Output Base Name', '输出基础名'))
            ui.label(text=tr('Future bake: new float color attribute.', '后续烘焙将新建浮点颜色属性。'))
            if op == 'EDIT':
                ui.label(text=tr('Changes the preset for all members.', '修改本集全体成员共用的预设。'))
        elif op == 'ASSIGN':
            r = self._rows[self._token]
            ui.label(text=f'{tr(*_MODES[r.mode])} · {tr(*_DOMAINS[r.domain])} · {r.output}', translate=False)
        elif op == 'REMOVE':
            ui.label(text=tr('Only selected members of this set will be unassigned.',
                             '仅解除当前集中已选成员的归属。'))
        if op == 'DELETE':
            ui.label(text=tr('Objects and colors are kept.', '保留物体和颜色。'), icon='ERROR')
            ui.prop(self, 'confirm', text=tr('Delete this preset and unassign {} members',
                                             '确认删除预设并解除 {} 个成员').format(len(members)))
        elif op in {'CREATE', 'ASSIGN'} and self._assigned - members:
            ui.prop(self, 'confirm', text=tr('Replace existing assignments for {} meshes',
                                             '确认更换 {} 个网格的原归属').format(len(self._assigned - members)))
        ui.label(text=tr('No baking or render changes.', '不执行烘焙，不修改渲染设置。'), icon='INFO')

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not owner:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(owner):
                stamp, objects, _, _ = _snapshot(bpy.context)
                op = self._operation()
                if (self.action != self._action or stamp != self._stamp or self._last != op or
                        (self.action != 'CREATE' and self.preset != self._token) or
                        (self.action == 'EDIT' and op not in {'EDIT', 'REMOVE', 'DELETE'}) or
                        (self.action == 'ASSIGN' and op not in {'ASSIGN', 'EDIT', 'DELETE'})):
                    raise ValueError(text(context, 'Selection or preset changed. Reopen the dialog.',
                                          '选区或预设已变化，请重新打开对话框。'))
                members = self._members.get(self._token, frozenset())
                if (op == 'DELETE' or (op in {'CREATE', 'ASSIGN'} and self._assigned - members)) and not self.confirm:
                    raise ValueError(text(context, 'Confirm reassignment or deletion first.',
                                          '请先勾选确认更换归属或删除预设。'))
                args = {}
                if op in {'CREATE', 'EDIT'}:
                    args.update(name=self.set_name.strip(), mode=self.mode, domain=self.domain,
                                output=self.output.strip())
                if op in {'CREATE', 'ASSIGN'}:
                    if op == 'ASSIGN' and self._ids <= members:
                        raise ValueError(text(context, 'Already assigned to this set.', '已全部归属此集。'))
                    args['objects'] = objects
                elif op == 'REMOVE':
                    args['objects'] = tuple(o for o in objects if o.session_uid in members)
                sets.edit(bpy.context.scene, op, token=self._token, **args)
        except _ERRORS as exc:
            self.report({'WARNING'}, str(exc))
            return {'FINISHED'} if getattr(exc, 'rollback_incomplete', False) else {'CANCELLED'}
        return {'FINISHED'}


classes = (MESH_OT_axismeld_vertex_bake_set,)
