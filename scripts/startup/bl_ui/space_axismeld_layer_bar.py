# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Display-layer row selection and order belong to this view, not the collection tree."""
from itertools import count

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Menu, Operator

from .space_axismeld_layer_edit import _source, _writable
from .space_axismeld_layout import _t, is_maya_panel


_revisions = count(1)


class _Display:
    def __init__(self):
        self.row = ''
        self.alphabetical = False
        self.make_current = False
        self.orders = {}

    @property
    def row(self):
        return self._row

    @row.setter
    def row(self, token):
        # Creation and non-interactive callers also establish a new single focus.
        self._row = self.anchor = token
        self.selected = frozenset((token,)) if token else frozenset()
        self.same_parent = True
        self.revision = ''

    def choose(self, context, token, *, span):
        parents = dict(_listed(context, self))
        if token not in parents:
            return False
        if span:
            if self.anchor not in parents:
                self.row = token
                return True
            order = list(parents)
            lo, hi = sorted((order.index(self.anchor), order.index(token)))
            chosen = frozenset(order[lo:hi + 1])
        else:
            chosen = (self.selected.intersection(parents)) ^ {token}
        if len(chosen) < 2:
            self.row = next(iter(chosen), '')
            return True
        self.selected = frozenset(chosen)
        if token in chosen:
            self._row = token
        elif self.row not in chosen:
            self._row = next(item for item in parents if item in chosen)
        if self.anchor not in chosen:
            self.anchor = self.row
        self.same_parent = len({parents[item] for item in chosen}) == 1
        self.revision = str(next(_revisions))
        return True

    def ordered(self, parent, entries):
        if self.alphabetical:
            return sorted(entries, key=lambda item: item[1].name.casefold())
        order = self.orders.get(_identity(parent))
        if not order:
            return entries
        return sorted(entries, key=lambda item: order.get(item[1].collection.session_uid, len(order)))


_views = {}


def reset():
    _views.clear()


def _display(context, *, write=False):
    key = _source(context)
    state = _views.get(key)
    if state is None:
        state = _Display()
        if write:
            # Discard closed views and obsolete view layers. No live RNA references are stored.
            live = {(window.as_pointer(), window.screen.session_uid, area.as_pointer(), space.as_pointer(),
                     window.scene.session_uid, window.view_layer.as_pointer())
                    for window in context.window_manager.windows for area in window.screen.areas
                    for space in area.spaces if space.type == 'VIEW_3D'}
            for stale in _views.keys() - live:
                del _views[stale]
            _views[key] = state
    return state


def _identity(layer):
    # A linked collection may appear more than once under different parents.
    return f'{layer.as_pointer()}:{layer.collection.session_uid}'


def _row(context, token):
    if token:
        todo = [context.view_layer.layer_collection]
        while todo:
            parent = todo.pop()
            for child in parent.children:
                if _identity(child) == token and not child.exclude and not child.collection.hide_viewport:
                    return parent, child
                if child.children:
                    todo.append(child)
    return None, None


def _listed(context, state):
    # Match VIEW3D_PT_collections._draw_collection, including its native child-group order.
    pending = [context.view_layer.layer_collection]
    while pending:
        parent = pending.pop()
        children = list(parent.children)
        parent_id = _identity(parent)
        for _, child in state.ordered(parent, enumerate(children)):
            if not child.exclude and not child.collection.hide_viewport:
                yield _identity(child), parent_id
        pending.extend(child for child in reversed(children) if child.children)


def _move(state, parent, step):
    # A failed or out-of-range move must not split the selection into movable blocks.
    siblings = [child for _, child in state.ordered(parent, enumerate(parent.children))]
    slots = [i for i, child in enumerate(siblings)
             if not child.exclude and not child.collection.hide_viewport]
    chosen = [i for i, slot in enumerate(slots) if _identity(siblings[slot]) in state.selected]
    if (not chosen or len(chosen) != len(state.selected) or
            chosen[0] + step < 0 or chosen[-1] + step >= len(slots)):
        return False
    for i in (chosen if step < 0 else reversed(chosen)):
        a, b = slots[i], slots[i + step]
        siblings[a], siblings[b] = siblings[b], siblings[a]
    state.orders[_identity(parent)] = {child.collection.session_uid: i
                                       for i, child in enumerate(siblings)}
    return True


_ACTIONS = {
    'FOCUS': ('Choose rows only. Shift selects a range, Ctrl toggles a row',
              '仅选行。Shift 选择区间，Ctrl 增减单行'),
    'UP': ('Move selected sibling rows up in this view', '在本视图的同级列表中上移所选行'),
    'DOWN': ('Move selected sibling rows down in this view', '在本视图的同级列表中下移所选行'),
    'MANUAL': ('Manual Order', '手动顺序'),
    'ALPHA': ('Sort by Name', '按名称排序'),
    'RESET': ('Restore Collection Order', '恢复集合顺序'),
    'CURRENT': ('Choose the default collection for new objects in this view layer. Existing objects stay put',
                '为该视图层新建的物体指定默认集合，不移动现有物体'),
    'NEW_CURRENT': ('Offer to make new collections current when created here, for this session',
                    '本次会话从这里新建集合时，默认将其设为当前集合'),
}


def _can_choose(context):
    scene, view = context.scene, context.space_data
    return (context.mode == 'OBJECT' and scene.is_editable and not scene.library and
            not scene.override_library and not context.screen.is_animation_playing and
            not context.window_manager.is_interface_locked and
            not view.local_view and not view.use_local_collections)


def _destination(context, token):
    """Resolve the exact occurrence. Never select an alternate path to a shared collection."""
    if not token or not _can_choose(context):
        return None
    todo = [context.view_layer.layer_collection]
    while todo:
        layer = todo.pop()
        collection = layer.collection
        if (layer.exclude or collection.hide_viewport or collection.hide_select or
                not layer.visible_get() or not _writable(collection)):
            continue
        if _identity(layer) == token:
            return layer
        todo.extend(layer.children)
    return None


def _current_source(context, layer):
    active = context.view_layer.active_layer_collection
    return repr((_source(context), context.workspace.session_uid, _identity(active),
                 _identity(layer), layer.name, _display(context).row))


def _make_current(context, layer):
    if not layer or context.view_layer.active_layer_collection == layer:
        return False
    context.view_layer.active_layer_collection = layer
    return context.view_layer.active_layer_collection == layer


def _draw_current(layout, context, layer, *, root=False):
    current = layer == context.view_layer.active_layer_collection
    token = _identity(layer)
    row = layout.row()
    row.enabled = not current and _destination(context, token) is not None
    label = (_t(context, 'Use Scene Collection', '使用场景根集合') if root else
             _t(context, 'Make Current Collection', '设为当前集合'))
    _button(row, _current_source(context, layer), 'CURRENT', token,
            text=label, icon='CHECKMARK' if current else 'OUTLINER_COLLECTION')


class AXISMELD_OT_layer_row(Operator):
    bl_idname = 'axismeld.layer_row'
    bl_label = 'Display Layer Order'
    bl_options = {'INTERNAL'}

    action: EnumProperty(items=tuple((k, en, '') for k, (en, _) in _ACTIONS.items()),
                         options={'HIDDEN', 'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    revision: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return _t(context, *_ACTIONS[properties.action])

    @classmethod
    def poll(cls, context):
        return bool(context.area and context.area.type == 'VIEW_3D' and is_maya_panel(context))

    def invoke(self, context, event):
        if (self.action == 'FOCUS' and not event.alt and not event.oskey and
                event.shift != event.ctrl):
            if self.source != repr(_source(context)):
                return {'CANCELLED'}
            state = _display(context, write=True)
            if not state.choose(context, self.token, span=event.shift):
                return {'CANCELLED'}
            context.area.tag_redraw()
            return {'FINISHED'}
        return self.execute(context)

    def execute(self, context):
        if self.action == 'CURRENT':
            layer = _destination(context, self.token)
            if not layer or self.source != _current_source(context, layer):
                return {'CANCELLED'}
            return {'FINISHED'} if _make_current(context, layer) else {'CANCELLED'}
        if self.source != repr(_source(context)):
            return {'CANCELLED'}
        state = _display(context, write=True)
        if self.action == 'NEW_CURRENT':
            state.make_current = not state.make_current
        elif self.action in {'ALPHA', 'MANUAL', 'RESET'}:
            state.alphabetical = self.action == 'ALPHA'
            if self.action == 'RESET':
                state.orders.clear()
        else:
            parent, layer = _row(context, self.token)
            if not layer:
                return {'CANCELLED'}
            if self.action == 'FOCUS':
                state.row = self.token
            else:
                if (state.alphabetical or state.row != self.token or not state.same_parent or
                        self.revision != state.revision):
                    return {'CANCELLED'}
                if not _move(state, parent, 1 if self.action == 'DOWN' else -1):
                    return {'CANCELLED'}
        context.area.tag_redraw()
        return {'FINISHED'}


def _button(row, source, action, token='', **kwargs):
    op = row.operator('axismeld.layer_row', translate=False, **kwargs)
    op.source, op.action, op.token = source, action, token
    return op


def collection_controls(context, draw_members):
    state = _display(context)
    source = repr(_source(context))

    def members(row, child, icon):
        token = _identity(child)
        row.context_string_set('axismeld_layer_origin', source)
        row.context_string_set('axismeld_layer_occurrence', token)
        row.context_string_set('axismeld_layer_title', child.name)
        previous = row.operator_context
        row.operator_context = 'INVOKE_DEFAULT'
        _button(row, source, 'FOCUS', token, text='', emboss=False,
                icon='RADIOBUT_ON' if token in state.selected else 'RADIOBUT_OFF')
        row.operator_context = previous
        mark = draw_members(row, child, icon)
        if mark != 'NONE':
            return mark
        # Keep layer names aligned when the active destination changes.
        return 'CHECKMARK' if child == context.view_layer.active_layer_collection else 'BLANK1'

    return members, state.ordered


def _menu_row(state):
    # RNA reads an empty context string as None. Require an explicit no-row marker
    # distinct from a missing or expired source and from real pointer:UID pairs.
    return ('multi:' + state.revision) if state.revision else (state.row or '-')


def _menu_target(context):
    state = _display(context)
    if (getattr(context, 'axismeld_display_source', '') != repr(_source(context)) or
            getattr(context, 'axismeld_display_row', '') != _menu_row(state)):
        return None
    return state


def _tools(layout, context, state, *, labels=False):
    source = repr(_source(context))
    if labels:
        layout.operator_context = 'INVOKE_DEFAULT'
    for action, icon, en, zh in (('UP', 'TRIA_UP', 'Move Layer Up', '上移层'),
                                 ('DOWN', 'TRIA_DOWN', 'Move Layer Down', '下移层')):
        button = layout.row(align=True)
        button.enabled = bool(state.row) and state.same_parent and not state.alphabetical
        op = _button(button, source, action, state.row,
                     text=_t(context, en, zh) if labels else '', icon=icon)
        op.revision = state.revision
    for include, icon, en, zh in ((False, 'COLLECTION_NEW', 'New Empty Layer...', '新建空层…'),
                                   (True, 'GROUP', 'New Layer from Selection...', '从选中物体新建层…')):
        button = layout.row(align=True)
        if include:
            view = context.space_data
            button.enabled = not (view.local_view or view.use_local_collections)
        op = button.operator('axismeld.layer_create', text=_t(context, en, zh) if labels else '',
                             translate=False, icon=icon)
        op.include_selected = include


def _request(context, layer):
    # Only built when opening or executing a context action. A layer can occur
    # in more than one branch and the circle may be on an unrelated row.
    from hashlib import sha256
    selected = sorted(obj.session_uid for obj in context.selected_objects)
    signature = repr((_source(context), context.workspace.session_uid, context.mode, layer.name, selected))
    return _identity(layer) + '|' + sha256(signature.encode()).hexdigest()


def requested_layer(context, token, request):
    if not context.area or context.area.type != 'VIEW_3D' or not is_maya_panel(context):
        return None
    _, layer = _row(context, request.partition('|')[0])
    if layer and str(layer.collection.session_uid) == token and _request(context, layer) == request:
        return layer
    return None


def _draw_members(layout, context, layer, request=''):
    if not request:
        layout.label(text=layer.name, translate=False, icon='OUTLINER_COLLECTION')
    token = str(layer.collection.session_uid)
    row = layout.row()
    row.enabled = layer.visible_get()
    row.operator_context = 'INVOKE_DEFAULT'
    if not request:
        row.context_pointer_set('layer_collection', layer)
    op = row.operator('axismeld.layer_members', icon='RESTRICT_SELECT_OFF',
                      text=_t(context, 'Select Objects in Layer', '选择层内物体'), translate=False)
    op.token, op.row_request = token, request
    return token


class VIEW3D_MT_axismeld_layer_row_context(Menu):
    bl_label = 'Display Layer'

    def draw(self, context):
        from .space_axismeld_layer_edit import draw_edit_actions
        if (not is_maya_panel(context) or
                getattr(context, 'axismeld_layer_origin', '') != repr(_source(context))):
            return
        _, layer = _row(context, getattr(context, 'axismeld_layer_occurrence', ''))
        if not layer or layer.name != getattr(context, 'axismeld_layer_title', ''):
            return
        request = _request(context, layer)
        layout = self.layout
        _draw_members(layout, context, layer, request)
        _draw_current(layout, context, layer)
        if _writable(layer.collection) and bpy.ops.axismeld.layer_edit.poll():
            draw_edit_actions(layout, context, layer.collection, request)
        layout.separator()


class VIEW3D_MT_axismeld_layers(Menu):
    bl_label = 'Layers'

    def draw(self, context):
        state = _menu_target(context)
        if state is None:
            return
        layout = self.layout
        if getattr(context, 'axismeld_display_compact', '') == '1':
            _tools(layout, context, state, labels=True)
            layout.separator()
        _draw_current(layout, context, context.view_layer.layer_collection, root=True)
        layout.separator()
        if len(state.selected) > 1:
            if not state.same_parent:
                layout.label(text=_t(context, 'Move rows under one parent only', '仅可移动同一父级下的行'),
                             translate=False, icon='INFO')
            layout.label(text=_t(context, 'Right-click a row to edit it', '右键单击一行进行编辑'),
                         translate=False, icon='RADIOBUT_ON')
            return
        _, layer = _row(context, state.row)
        if not layer:
            layout.label(text=_t(context, 'Choose a row with its circle', '请单击圆点选择一行'),
                         translate=False, icon='RADIOBUT_OFF')
            return
        token = _draw_members(layout, context, layer)
        _draw_current(layout, context, layer)
        row = layout.row()
        row.enabled = _writable(layer.collection) and bpy.ops.axismeld.layer_edit.poll()
        row.context_string_set('axismeld_layer_token', token)
        row.menu('VIEW3D_MT_axismeld_layer_edit', text=_t(context, 'Edit Collection', '编辑集合'),
                 translate=False, icon='OUTLINER_COLLECTION')


class VIEW3D_MT_axismeld_layer_options(Menu):
    bl_label = 'Options'

    def draw(self, context):
        state = _menu_target(context)
        if state is None:
            return
        source = repr(_source(context))
        for action in ('MANUAL', 'ALPHA', 'RESET'):
            if action == 'RESET':
                self.layout.separator()
                icon = 'FILE_REFRESH'
            else:
                icon = 'RADIOBUT_ON' if (action == 'ALPHA') == state.alphabetical else 'RADIOBUT_OFF'
            _button(self.layout, source, action, text=_t(context, *_ACTIONS[action]), icon=icon)
        self.layout.separator()
        self.layout.label(text=_t(context, 'View Layer', '视图层'), translate=False)
        self.layout.template_search(context.window, 'view_layer', context.scene, 'view_layers',
                                    new='scene.view_layer_add', unlink='scene.view_layer_remove')
        self.layout.prop(context.space_data, 'use_local_collections')
        _button(self.layout, source, 'NEW_CURRENT',
                text=_t(context, 'Make New Collections Current', '将新建集合设为当前'),
                icon='CHECKBOX_HLT' if state.make_current else 'CHECKBOX_DEHLT')


class VIEW3D_MT_axismeld_layer_help(Menu):
    bl_label = 'Help'

    def draw(self, context):
        for icon, en, zh in (
                ('RADIOBUT_ON', 'Circle selects a row. Arrows reorder this view only.', '圆点选行，箭头只调整本视图顺序'),
                ('RADIOBUT_ON', 'Shift selects a range. Ctrl toggles a row.', 'Shift 选连续行，Ctrl 增减单行'),
                ('LAYER_USED', 'Select members. Shift-click adds to selection.', '成员图标选择物体，Shift 单击追加'),
                ('CHECKMARK', 'Current collection for new objects in this view layer.', '该视图层中新建物体的默认集合'),
                ('HIDE_OFF', 'Click a name to isolate. The eye toggles visibility.', '单击名称独显，眼睛切换可见性'),
                ('GROUP', 'New from selection keeps all previous memberships.', '从选择新建时保留原有集合归属'),
                ('INFO', 'Local Collections limit visibility changes to this view.', '局部集合将显隐变化限制在本视图')):
            self.layout.label(text=_t(context, en, zh), icon=icon, translate=False)


_MENUS = (
    ('VIEW3D_MT_axismeld_layers', 'Layers', '层'),
    ('VIEW3D_MT_axismeld_layer_options', 'Options', '选项'),
    ('VIEW3D_MT_axismeld_layer_help', 'Help', '帮助'),
)


def _titles(layout, context):
    for menu, en, zh in _MENUS:
        layout.menu(menu, text=_t(context, en, zh), translate=False)


class VIEW3D_MT_axismeld_layer_bar(Menu):
    bl_label = 'Layer Editor'

    def draw(self, context):
        if _menu_target(context) is not None:
            _titles(self.layout, context)


def draw_bar(layout, context, *, popup=False):
    width = context.region.width / context.preferences.system.ui_scale
    state = _display(context)
    compact = not popup and width < 175
    row = layout.row(align=True)
    row.alignment = 'LEFT'
    row.context_string_set('axismeld_display_source', repr(_source(context)))
    row.context_string_set('axismeld_display_row', _menu_row(state))
    row.context_string_set('axismeld_display_compact', '1' if compact else '0')
    if not popup and width < 222:
        row.menu('VIEW3D_MT_axismeld_layer_bar', text='' if compact else _t(context, 'Layers', '层'),
                 icon='DOWNARROW_HLT', translate=False)
    else:
        _titles(row, context)
    if not compact:
        controls = layout.row(align=True)
        controls.alignment = 'RIGHT'
        _tools(controls, context, state)


classes = (
    AXISMELD_OT_layer_row,
    VIEW3D_MT_axismeld_layers,
    VIEW3D_MT_axismeld_layer_row_context,
    VIEW3D_MT_axismeld_layer_options,
    VIEW3D_MT_axismeld_layer_help,
    VIEW3D_MT_axismeld_layer_bar,
)
