# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Assign native crease weights to verified, ordinary component set members."""
from array import array
from uuid import uuid4

import bmesh
import bpy
from bpy.props import EnumProperty, FloatProperty, StringProperty

from . import component_sets, popup_choices, set_management

_ATTR = {'EDGE': 'crease_edge', 'POINT': 'crease_vert'}
_MODE = {(True, False, False): 'POINT', (False, True, False): 'EDGE'}
# RNA needs stable enum strings even when the callback receives OperatorProperties.
_menus = {}
_ERRORS = (AttributeError, LookupError, ReferenceError, RuntimeError, TypeError, ValueError)


def _t(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _items(self, context):
    return _menus.get(self.request, ())


def _stamp(context):
    from . import menubar_runtime
    return (menubar_runtime.source_token(context), component_sets.signature(context),
            getattr(context.edit_object, component_sets.DIRECTORY, ''))


def _selection(context):
    domain = _MODE.get(tuple(context.tool_settings.mesh_select_mode))
    if domain is None:
        return None
    bm = bmesh.from_edit_mesh(context.edit_object.data)
    seq = bm.verts if domain == 'POINT' else bm.edges
    indices = array('I', (i for i, item in enumerate(seq) if item.select and not item.hide))
    return (domain, indices) if indices else None


def _values(context, token):
    (obj, domains, visible), = component_sets.details(context, token)
    (domain, members), = domains.items()
    if obj != context.edit_object or not members or len(visible.get(domain, ())) != len(members):
        raise ValueError
    mesh = obj.data
    bm = bmesh.from_edit_mesh(mesh)
    seq = bm.verts if domain == 'POINT' else bm.edges
    name = _ATTR[domain]
    attr = mesh.attributes.get(name)
    layer = seq.layers.float.get(name)
    if ((attr is None) != (layer is None) or
            (attr is not None and (attr.domain != domain or attr.data_type != 'FLOAT'))):
        raise ValueError
    seq.ensure_lookup_table()
    indices = array('I', sorted(members))
    values = array('f', (seq[i][layer] for i in indices)) if layer is not None else array('f', [0]) * len(indices)
    if not all(0 <= x <= 1 for x in values):
        raise ValueError
    return domain, indices, values, layer is not None


def _flush(mesh, active):
    if active:
        attrs = mesh.attributes
        if attrs.active != attrs[active]:
            attrs.active = attrs[active]
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)


def _assign(mesh, snapshot, weight):
    domain, indices, old, existed = snapshot
    bm = bmesh.from_edit_mesh(mesh)
    seq = bm.verts if domain == 'POINT' else bm.edges
    active = getattr(mesh.attributes.active, 'name', None)
    name = _ATTR[domain]
    layer = seq.layers.float.get(name) if existed else seq.layers.float.new(name)
    try:
        if layer.name != name:
            raise ValueError
        seq.ensure_lookup_table()
        for i in indices:
            seq[i][layer] = weight
        _flush(mesh, active)
    except _ERRORS:
        try:
            if existed:
                for i, value in zip(indices, old):
                    seq[i][layer] = value
            else:
                seq.layers.float.remove(layer)
            _flush(mesh, active)
        except _ERRORS:
            return False  # Keep an undo step for a partial edit.
        raise
    return True


class AXISMELD_OT_crease_set(bpy.types.Operator):
    bl_idname = 'axismeld.crease_set'
    bl_label = 'Crease Weight by Selection Set'
    bl_options = {'INTERNAL', 'UNDO'}

    page: EnumProperty(items=(('CREATE', 'Create', ''), ('WEIGHT', 'Weight', '')), options={'SKIP_SAVE'})
    request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    name: StringProperty(options={'SKIP_SAVE'})
    choice: EnumProperty(items=_items, options={'SKIP_SAVE'}, translation_context='AXISMELD_SET_NAME')
    weight: FloatProperty(min=0, max=1, default=0.5, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        obj = context.edit_object
        view = context.space_data
        return bool(context.mode == 'EDIT_MESH' and obj and view and view.type == 'VIEW_3D' and
                    not view.local_view and len(context.objects_in_mode) == 1 and obj.data.users == 1 and
                    obj.visible_get(view_layer=context.view_layer, viewport=view) and
                    set_management.writable(obj) and set_management.writable(obj.data))

    def invoke(self, context, event):
        try:
            self._source = _stamp(context)
            self._selected = _selection(context)
            rows = component_sets.rows(context)
        except _ERRORS:
            return self._reject(context)
        items = [('PICK', _t(context, 'Choose a set', '请选择集合'), '')]
        for token, name, domain in rows:
            if domain in _ATTR:
                kind = _t(context, 'Edges', '边') if domain == 'EDGE' else _t(context, 'Vertices', '点')
                items.append((token, f'{kind} · {name}', ''))
        self.request = uuid4().hex
        if len(_menus) >= 32:
            _menus.pop(next(iter(_menus)))
        _menus[self.request] = items
        self.choice = 'PICK'
        self._token = 'PICK'
        self._preview = None
        return context.window_manager.invoke_props_dialog(self, width=420)

    def check(self, context):
        if not hasattr(self, '_token'):
            return False
        if self.choice != self._token:
            self._token = self.choice
            self._preview = None
            if self.choice != 'PICK':
                try:
                    self._preview = _values(context, self.choice)
                except _ERRORS:
                    return True
                values = self._preview[2]
                self._range = min(values), max(values)
                self.weight = self._range[0] if self._range[0] == self._range[1] else 0.5
        return True

    def draw(self, context):
        layout = self.layout
        t = lambda en, zh: _t(context, en, zh)
        row = layout.row(align=True)
        row.prop_enum(self, 'page', 'CREATE', text=t('Create Set', '创建选择集'), translate=False)
        row.prop_enum(self, 'page', 'WEIGHT', text=t('Assign Weight', '赋予折痕权重'), translate=False)
        if self.page == 'CREATE':
            layout.prop(self, 'name', text=t('Name', '名称'), translate=False)
            if not self._selected:
                layout.label(text=t('Select vertices or edges in one mode', '请在单一点或边模式中选择成员'),
                             icon='ERROR', translate=False)
            layout.label(text=t('Save a component set without changing creases', '仅保存组件选择集，保留原折痕'),
                         translate=False)
        else:
            layout.prop(self, 'choice', text=t('Set', '集合'), translate=False)
            if self._preview:
                lo, hi = self._range
                layout.label(text=t('Members / current weights', '成员数量 / 当前权重') +
                             f'   {len(self._preview[1])}    {lo:.4g} – {hi:.4g}', translate=False)
                layout.prop(self, 'weight', text=t('New weight', '新权重'), translate=False)
            elif self.choice != 'PICK':
                layout.label(text=t('Check members, visibility and crease attributes', '请检查成员、可见性和折痕属性'),
                             icon='ERROR', translate=False)
            layout.label(text=t('Overwrites shared members. No automatic updates.', '重叠成员也会改值。成员变化后需重新赋权。'),
                         translate=False)

    def _reject(self, context):
        self.report({'WARNING'}, _t(context, 'Check set, visible members and edit context',
                                    '请检查选择集、可见成员和编辑环境'))
        return {'CANCELLED'}

    def cancel(self, context):
        _menus.pop(self.request, None)

    def execute(self, context):
        if not self.request or self.request not in _menus or not hasattr(self, '_source'):
            return {'CANCELLED'}
        try:
            if not self.poll(context) or self._source != _stamp(context):
                return self._reject(context)
            if self.page == 'CREATE':
                if not self._selected or self._selected != _selection(context):
                    return self._reject(context)
                return bpy.ops.axismeld.component_set('EXEC_DEFAULT', False, action='CREATE',
                                                       source=self._source[0], owners=self._source[1], name=self.name)
            if not self._preview or self.choice != self._token or self._preview != _values(context, self.choice):
                return self._reject(context)
            if all(value == self.weight for value in self._preview[2]):
                self.report({'INFO'}, _t(context, 'Weight unchanged', '折痕权重未改变'))
                return {'CANCELLED'}
            if not _assign(context.edit_object.data, self._preview, self.weight):
                self.report({'WARNING'}, _t(context, 'Incomplete crease edit. Undo to restore',
                                            '折痕修改未完成，请撤销恢复'))
            return {'FINISHED'}
        except _ERRORS:
            return self._reject(context)
        finally:
            self.cancel(context)


class AXISMELD_OT_crease_quick_set(bpy.types.Operator):
    """Route tool actions to the component set operators that own undo."""
    bl_idname = 'axismeld.crease_quick_set'
    bl_label = 'Crease Selection Sets'
    bl_options = {'INTERNAL'}
    bl_property = 'choice'

    action: EnumProperty(items=(('CREATE', 'Create Set', '', 0),
                                ('NAMED', 'Create Named Set', '', 1),
                                ('RECALL', 'Select Set', '', 2)),
                         options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice: EnumProperty(items=popup_choices.items('choice'), options={'SKIP_SAVE'},
                         translation_context='AXISMELD_SET_NAME')

    @classmethod
    def poll(cls, context):
        return (bpy.ops.axismeld.crease_drag.poll() and bpy.ops.axismeld.crease_set.poll() and
                bpy.ops.axismeld.component_set.poll())

    def _reject(self, context):
        self.report({'WARNING'}, _t(context, 'Check set, visible members and edit context',
                                    '请检查选择集、可见成员和编辑环境'))
        return {'CANCELLED'}

    def invoke(self, context, event):
        try:
            if self.action == 'RECALL':
                self._source = _stamp(context)
                choices = []
                for token, name, domain in component_sets.rows(context):
                    if domain in _ATTR:
                        kind = _t(context, 'Edges', '边') if domain == 'EDGE' else _t(context, 'Vertices', '点')
                        choices.append((token, f'{kind} · {name}', ''))
                if not choices:
                    self.report({'INFO'}, _t(context, 'No vertex or edge sets on this mesh',
                                             '此网格没有点集或边集'))
                    return {'CANCELLED'}
                popup_choices.bind(self, choice=choices)
                context.window_manager.invoke_search_popup(self)
                return {'RUNNING_MODAL'}

            if not _selection(context):
                self.report({'WARNING'}, _t(context, 'Select vertices or edges in one mode',
                                            '请在单一点或边模式中选择成员'))
                return {'CANCELLED'}
            if self.action == 'NAMED':
                status = bpy.ops.axismeld.crease_set('INVOKE_DEFAULT', True, page='CREATE')
                return {'FINISHED'} if 'RUNNING_MODAL' in status else status
            if self.action != 'CREATE':
                return {'CANCELLED'}
            source, owners, _ = _stamp(context)
            names = {name for _, name, _ in component_sets.rows(context)}
            name = next(f'creaseSet{i}' for i in range(1, len(names) + 2) if f'creaseSet{i}' not in names)
            return bpy.ops.axismeld.component_set('EXEC_DEFAULT', True, action='CREATE',
                                                   source=source, owners=owners, name=name)
        except _ERRORS:
            return self._reject(context)

    def execute(self, context):
        try:
            token = self.choice
            if (self.action != 'RECALL' or not self.poll(context) or
                    getattr(self, '_source', None) != _stamp(context) or
                    not any(candidate == token for candidate, _, _ in self._popup_choices['choice'])):
                return self._reject(context)
            return bpy.ops.axismeld.component_set('EXEC_DEFAULT', True, action='SELECT',
                                                   source=self._source[0], owners=self._source[1],
                                                   token=token)
        except _ERRORS:
            return self._reject(context)


classes = (AXISMELD_OT_crease_set, AXISMELD_OT_crease_quick_set)
