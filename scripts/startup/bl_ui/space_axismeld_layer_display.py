# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Display layer type cells and explicit assignment to the highlighted rows."""

from hashlib import sha256

from bpy.props import EnumProperty, StringProperty
from bpy.types import Menu, Operator

from axismeld import layer_display
from .space_axismeld_layout import _t, is_maya_panel


_HIDDEN = {'HIDDEN', 'SKIP_SAVE'}
_TYPES = {
    'NORMAL': ('Normal', '普通', ' ', 'TEMPLATE'),
    'TEMPLATE': ('Template (T)', '模板 (T)', 'T', 'REFERENCE'),
    'REFERENCE': ('Reference (R)', '参考 (R)', 'R', 'NORMAL'),
}


def _allowed(context):
    from .space_axismeld_layer_bar import _can_choose
    # Do not require selectable members. A locked layer must still be restorable.
    return bool(context.area and context.area.type == 'VIEW_3D' and is_maya_panel(context) and
                context.area.spaces.active == context.space_data and
                context.window.scene == context.scene and context.window.view_layer == context.view_layer and
                _can_choose(context))


def _stamp(context, records, selection=None):
    from .space_axismeld_layer_edit import _source
    identity = (_source(context), context.workspace.session_uid, selection, records)
    return sha256(repr(identity).encode('utf8')).hexdigest()


def _record(token, layer, mode):
    return token, layer.name, mode, layer_display.stamp(layer.collection)


def _batch(context, state):
    from .space_axismeld_layer_bar import _identity

    if not state.selected or not _allowed(context):
        return None
    rows = []
    collections = {}
    modes = set()
    pending = [context.view_layer.layer_collection]
    while pending:
        parent = pending.pop()
        for layer in parent.children:
            if layer.children:
                pending.append(layer)
            token = _identity(layer)
            if token not in state.selected:
                continue
            collection = layer.collection
            if layer.exclude or collection.hide_viewport or not layer_display.writable(collection):
                return None
            mode = layer_display.mode(collection)
            if mode not in _TYPES:
                return None
            rows.append((_identity(parent), _record(token, layer, mode)))
            collections[collection.session_uid] = collection
            modes.add(mode)
    if len(rows) != len(state.selected):
        return None
    return _stamp(context, rows, (state.row, state.revision)), tuple(collections.values()), modes


class AXISMELD_OT_layer_display_type(Operator):
    bl_idname = 'axismeld.layer_display_type'
    bl_label = 'Display Layer Type'
    bl_options = {'INTERNAL', 'UNDO'}

    token: StringProperty(options=_HIDDEN)
    source: StringProperty(options=_HIDDEN)
    target: EnumProperty(items=[(key, item[0], '') for key, item in _TYPES.items()], options=_HIDDEN)

    @classmethod
    def poll(cls, context):
        return _allowed(context)

    @classmethod
    def description(cls, context, properties):
        title = _t(context, *_TYPES[properties.target][:2])
        prefix = (_t(context, 'Switch this layer to ', '此层切换为') if properties.token else
                  _t(context, 'Set selected layers to ', '所选层设为'))
        return prefix + title + _t(
            context,
            '. T/R lock collection selection in all sharing scenes and may deselect objects. '
            'Other selectable paths still apply. T adds a template only for regular meshes in Solid '
            'with overlays. The lock remains in other views',
            '。T/R 禁止选择集合，影响所有共享场景，可能取消物体选择。仍可通过其他可选路径选择。'
            'T 只在开启叠加的实体视图为普通网格显示模板，其他视图仍锁定')

    def execute(self, context):
        from .space_axismeld_layer_bar import _display, _row

        if self.token:
            _, layer = _row(context, self.token)
            if not layer or not layer_display.writable(layer.collection):
                return {'CANCELLED'}
            mode = layer_display.mode(layer.collection)
            if (mode not in _TYPES or self.target != _TYPES[mode][3] or
                    self.source != _stamp(context, _record(self.token, layer, mode))):
                return {'CANCELLED'}
            collections = (layer.collection,)
        else:
            plan = _batch(context, _display(context))
            if not plan or plan[0] != self.source or plan[2] == {self.target}:
                return {'CANCELLED'}
            collections = plan[1]
        try:
            changed = layer_display.apply(context, collections, self.target)
            if changed:
                # A T/R switch keeps hide_select set and only changes the template flag.
                for window in context.window_manager.windows:
                    for area in window.screen.areas:
                        if area.type == 'VIEW_3D':
                            area.tag_redraw()
        except ValueError as error:
            self.report({'ERROR'}, str(error))
            return {'FINISHED'} if getattr(error, 'rollback_incomplete', False) else {'CANCELLED'}
        return {'FINISHED'} if changed else {'CANCELLED'}


class VIEW3D_MT_axismeld_layer_display_type(Menu):
    bl_label = 'Selected Layer Type'

    def draw(self, context):
        from .space_axismeld_layer_bar import _display

        layout = self.layout
        plan = _batch(context, _display(context))
        if not plan or plan[0] != getattr(context, 'axismeld_layer_type_origin', ''):
            layout.label(text=_t(context, 'Reopen the Layers menu', '请重新打开层菜单'),
                         icon='INFO', translate=False)
            return
        source, collections, modes = plan
        layout.label(text=_t(context, '{} collections · Shared across scenes',
                             '{} 个集合 · 跨场景共享').format(len(collections)), translate=False)
        layout.label(text=_t(context, 'T/R may deselect objects', 'T/R 可能取消物体选择'),
                     icon='INFO', translate=False)
        layout.separator()
        layout.operator_context = 'EXEC_DEFAULT'
        for key, (en, zh, _, _) in _TYPES.items():
            selected = modes == {key}
            row = layout.row()
            row.enabled = not selected
            op = row.operator('axismeld.layer_display_type', text=_t(context, en, zh), translate=False,
                              icon='RADIOBUT_ON' if selected else 'RADIOBUT_OFF')
            op.target, op.source, op.token = key, source, ''


def draw_button(row, context, layer):
    from .space_axismeld_layer_bar import _identity

    collection = layer.collection
    mode = layer_display.mode(collection)
    if mode not in _TYPES:
        return
    button = row.row(align=True)
    button.ui_units_x = 1.1
    button.operator_context = 'EXEC_DEFAULT'
    button.enabled = _allowed(context) and layer_display.writable(collection)
    _, _, label, target = _TYPES[mode]
    op = button.operator('axismeld.layer_display_type', text=label, translate=False, emboss=True)
    token = _identity(layer)
    op.token, op.target = token, target
    op.source = _stamp(context, _record(token, layer, mode))


def draw_menu(layout, context, state):
    plan = _batch(context, state)
    row = layout.row()
    row.enabled = bool(plan)
    if plan:
        row.context_string_set('axismeld_layer_type_origin', plan[0])
    row.menu('VIEW3D_MT_axismeld_layer_display_type',
             text=_t(context, 'Selected Layer Type', '所选层类型'), translate=False)


classes = (AXISMELD_OT_layer_display_type, VIEW3D_MT_axismeld_layer_display_type)
