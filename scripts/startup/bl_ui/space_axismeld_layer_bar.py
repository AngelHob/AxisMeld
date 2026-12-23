# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Display-layer row selection and order belong to this view, not the collection tree."""
from itertools import count

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy.types import Menu, Operator, UIList

from .space_axismeld_channel_host import is_common, view_space
from .space_axismeld_layer_edit import _host_key, _layer_host, _selected, _source, _source_view, _writable
from . import space_axismeld_layer_membership as membership
from .space_axismeld_layout import _t


_revisions = count(1)


class _Display:
    def __init__(self):
        self.row = ''
        self.alphabetical = False
        self.make_current = False
        self.isolate_names = False
        self.orders = {}

    @property
    def row(self):
        return self._row

    @row.setter
    def row(self, token):
        # Creation and non-interactive callers also establish a new single focus.
        self._row = self.anchor = self.extend_anchor = token
        self.selected = frozenset((token,)) if token else frozenset()
        self.same_parent = True
        self.revision = ''

    def choose(self, context, token, *, span, extend=False):
        parents = dict(_listed(context, self))
        if token not in parents:
            return False
        if span:
            start = self.extend_anchor if extend else self.anchor
            if start not in parents:
                start = token
            order = list(parents)
            lo, hi = sorted((order.index(start), order.index(token)))
            chosen = frozenset(order[lo:hi + 1])
            if extend:
                chosen |= self.selected.intersection(parents)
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
        # A Ctrl-click can seed a second range without moving the plain Shift anchor.
        self.extend_anchor = start if span else self.row
        self.same_parent = len({parents[item] for item in chosen}) == 1
        self.revision = str(next(_revisions))
        return True

    def select_empty(self, context):
        rows = dict(_listed(context, self, empty_only=True))
        if not rows:
            return 0
        self.select_rows(rows)
        return len(rows)

    def select_rows(self, rows, focus=''):
        # The row setter resets both range anchors, including on deselect.
        self.row = focus if focus in rows else next(iter(rows), '')
        if len(rows) > 1:
            self.selected = frozenset(rows)
            self.same_parent = len(set(rows.values())) == 1
            self.revision = str(next(_revisions))

    def ordered(self, parent, entries):
        if self.alphabetical:
            return sorted(entries, key=lambda item: item[1].name.casefold())
        order = self.orders.get(_identity(parent))
        if not order:
            return entries
        return sorted(entries, key=lambda item: order.get(item[1].collection.session_uid, len(order)))


_views = {}
_eye_history = {}  # Scene and view layer, matching the native eye controls.


def reset():
    _views.clear()
    _eye_history.clear()


def _display(context, *, write=False):
    key = _host_key(context)
    state = _views.get(key)
    if state is None:
        state = _Display()
        if write:
            # Discard closed views and obsolete view layers. No live RNA references are stored.
            live = {(window.as_pointer(), window.screen.session_uid, area.as_pointer(), space.as_pointer(),
                     window.scene.session_uid, window.view_layer.as_pointer())
                    for window in context.window_manager.windows for area in window.screen.areas
                    for space in area.spaces if space.type in {'VIEW_3D', 'PROPERTIES'}}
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


def _listed(context, state, *, empty_only=False):
    # Match VIEW3D_PT_collections._draw_collection, including its native child-group order.
    pending = [context.view_layer.layer_collection]
    while pending:
        parent = pending.pop()
        children = list(parent.children)
        parent_id = _identity(parent)
        for _, child in state.ordered(parent, enumerate(children)):
            if not child.exclude and not child.collection.hide_viewport:
                # Test membership, not visibility. An excluded child still makes a container.
                if empty_only and (child.collection.children or next(iter(child.collection.objects), None)):
                    continue
                yield _identity(child), parent_id
        pending.extend(child for child in reversed(children) if child.children)


def _slots(siblings):
    return [i for i, child in enumerate(siblings)
            if not child.exclude and not child.collection.hide_viewport]


def _store_order(state, parent, siblings):
    state.orders[_identity(parent)] = {child.collection.session_uid: i
                                       for i, child in enumerate(siblings)}


def _move(state, parent, step):
    # A failed or out-of-range move must not split the selection into movable blocks.
    siblings = [child for _, child in state.ordered(parent, enumerate(parent.children))]
    slots = _slots(siblings)
    chosen = [i for i, slot in enumerate(slots) if _identity(siblings[slot]) in state.selected]
    if (not chosen or len(chosen) != len(state.selected) or
            chosen[0] + step < 0 or chosen[-1] + step >= len(slots)):
        return False
    for i in (chosen if step < 0 else reversed(chosen)):
        a, b = slots[i], slots[i + step]
        siblings[a], siblings[b] = siblings[b], siblings[a]
    _store_order(state, parent, siblings)
    return True


def _order_stamp(context, state, parent, siblings):
    from hashlib import blake2b

    rows = tuple((_identity(child), child.name, child.exclude, child.collection.hide_viewport)
                 for child in siblings)
    signature = (_source(context), context.workspace.session_uid, context.mode,
                 _identity(context.view_layer.active_layer_collection), _identity(parent),
                 state.row, _menu_row(state), rows)
    return blake2b(repr(signature).encode(), digest_size=16).hexdigest()


def reorder(context, source, target, stamp, before):
    """Move displayed sibling rows only. Never change collection links or native indices."""
    from .space_axismeld_dock import _anim_views, _attribute_view

    try:
        if (not source or not target or source == target or not stamp or not _layer_host(context) or
                _attribute_view(context) in _anim_views or context.window_manager.is_interface_locked):
            return {'CANCELLED'}
        state = _display(context)
        if state.alphabetical or state.isolate_names:
            return {'CANCELLED'}
        parent, layer = _row(context, source)
        if not layer:
            return {'CANCELLED'}
        siblings = [child for _, child in state.ordered(parent, enumerate(parent.children))]
        if stamp != _order_stamp(context, state, parent, siblings):
            return {'CANCELLED'}

        slots = _slots(siblings)
        keys = [_identity(siblings[i]) for i in slots]
        moving = state.selected if source in state.selected else {source}
        if target in moving or target not in keys or not moving.issubset(keys):
            return {'CANCELLED'}
        block = [key for key in keys if key in moving]
        rest = [key for key in keys if key not in moving]
        position = rest.index(target) + (0 if before else 1)
        rest[position:position] = block
        if rest == keys:
            return {'CANCELLED'}
        rows = {key: siblings[i] for key, i in zip(keys, slots)}
        for i, key in zip(slots, rest):
            siblings[i] = rows[key]
        _store_order(_display(context, write=True), parent, siblings)
    except (AttributeError, ReferenceError, RuntimeError):
        return {'CANCELLED'}
    context.area.tag_redraw()
    return {'FINISHED'}


_ROW_SELECTION = {
    'ROWS_ALL': ('Select All Listed Collection Rows', '选中全部所列集合行', 'RESTRICT_SELECT_OFF'),
    'ROWS_CLEAR': ('Deselect Collection Rows', '取消选择集合行', 'SELECT_SUBTRACT'),
    'ROWS_INVERT': ('Invert Listed Collection Row Selection', '反选所列集合行', 'SELECT_DIFFERENCE'),
}


def _row_selection(context, state):
    from hashlib import sha256

    rows = dict(_listed(context, state))
    selected = len(state.selected.intersection(rows))
    enabled = {'ROWS_ALL': selected < len(rows), 'ROWS_CLEAR': bool(state.selected),
               'ROWS_INVERT': 0 < selected < len(rows)}
    signature = (context.workspace.session_uid, _menu_row(state), tuple(rows.items()))
    return rows, enabled, sha256(repr(signature).encode()).hexdigest()


_ACTIONS = {
    'FOCUS': ('Choose rows only. Shift selects a range, Ctrl toggles a row, Ctrl+Shift adds a range',
              '仅选行。Shift 选择区间，Ctrl 增减单行，Ctrl＋Shift 追加区间'),
    'UP': ('Move selected sibling rows up in this view', '在本视图的同级列表中上移所选行'),
    'DOWN': ('Move selected sibling rows down in this view', '在本视图的同级列表中下移所选行'),
    'MANUAL': ('Manual Order', '手动顺序'),
    'ALPHA': ('Sort by Name', '按名称排序'),
    'RESET': ('Restore Collection Order', '恢复集合顺序'),
    'CURRENT': ('Choose the default collection for new objects in this view layer. Existing objects stay put',
                '为该视图层新建的物体指定默认集合，不移动现有物体'),
    'NAME_ISOLATE': ('Click Layer Names to Isolate (Blender)', '单击层名独显（Blender）'),
    'NEW_CURRENT': ('Offer to make new collections current when created here, for this session',
                    '本次会话从这里新建集合时，默认将其设为当前集合'),
    'LOCAL_EYE': ('Toggle this collection in the source viewport', '仅在来源视口切换此集合的可见性'),
    'SELECT_EMPTY': ('Select listed rows with no objects or child collections. Nothing is deleted',
                     '选择没有物体和子集合的列表行，不删除任何内容'),
    **{key: labels[:2] for key, labels in _ROW_SELECTION.items()},
}


def _can_choose(context):
    scene, view = context.scene, view_space(context)
    return (view is not None and context.mode == 'OBJECT' and scene.is_editable and not scene.library and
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


def _native_index(root, target):
    """Match BKE_layer_collection_from_index, including excluded occurrences."""
    pending = [root]
    index = 0
    while pending:
        parent = pending.pop()
        group = list(parent.children)
        for layer in group:
            index += 1
            if layer == target:
                return index
        pending.extend(reversed(group))
    return None


class OUTLINER_OT_axismeld_layer_name(Operator):
    bl_idname = 'outliner.axismeld_layer_name'
    bl_label = 'Display Layer'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    title: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axismeld_show_settings: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _layer_host(context)

    @classmethod
    def description(cls, context, properties):
        return _t(context,
                  'Select a layer and make it current for new objects if available. '
                  'Shift selects a range, Ctrl toggles, Ctrl+Shift adds a range. '
                  'Double-click edits. Alt isolates, Alt+Shift extends',
                  '选中此层，条件允许时将新物体建在此集合。Shift 连选，Ctrl 增减，Ctrl＋Shift 追加区间，双击编辑。'
                  'Alt 独显，Alt＋Shift 扩展独显')

    def invoke(self, context, event):
        if (self.source != repr((_source(context), context.workspace.session_uid)) or
                event.oskey or event.hyper or event.is_repeat):
            return {'CANCELLED'}
        _, layer = _row(context, self.token)
        if not layer or layer.name != self.title:
            return {'CANCELLED'}
        state = _display(context, write=True)
        if state.isolate_names:
            return {'CANCELLED'}
        if self.axismeld_show_settings:
            if (not _writable(layer.collection) or not bpy.ops.outliner.axismeld_layer_properties.poll()):
                return {'CANCELLED'}
            result = bpy.ops.outliner.axismeld_layer_properties(
                'INVOKE_DEFAULT', True, token=str(layer.collection.session_uid), row_request=_request(context, layer),
                rename_only=is_common(context.area))
            return {'FINISHED'} if 'RUNNING_MODAL' in result else result
        if event.alt:
            index = _native_index(context.view_layer.layer_collection, layer)
            if event.ctrl or index is None:
                return {'CANCELLED'}
            with _source_view(context) as area:
                if not area or not bpy.ops.object.hide_collection.poll():
                    return {'CANCELLED'}
                return bpy.ops.object.hide_collection(
                    'EXEC_DEFAULT', True, collection_index=index, extend=event.shift)
        if event.ctrl or event.shift:
            if not state.choose(context, self.token, span=event.shift, extend=event.ctrl and event.shift):
                return {'CANCELLED'}
            if (event.ctrl and not event.shift and self.token not in state.selected and
                    context.view_layer.active_layer_collection == layer):
                root = context.view_layer.layer_collection
                _make_current(context, _destination(context, _identity(root)))
        else:
            state.row = self.token
            _make_current(context, _destination(context, self.token))
        context.area.tag_redraw()
        return {'FINISHED'}


class OUTLINER_OT_axismeld_layer_row(Operator):
    bl_idname = 'outliner.axismeld_layer_row'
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
        return _layer_host(context)

    def invoke(self, context, event):
        if (self.action == 'FOCUS' and not event.alt and not event.oskey and
                (event.shift or event.ctrl)):
            if self.source != repr(_source(context)):
                return {'CANCELLED'}
            state = _display(context, write=True)
            if not state.choose(context, self.token, span=event.shift, extend=event.ctrl and event.shift):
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
        if self.action == 'LOCAL_EYE':
            return _toggle_local_eye(context, self.token)
        state = _display(context, write=True)
        if self.action in _ROW_SELECTION:
            rows, enabled, revision = _row_selection(context, state)
            if self.revision != revision or not enabled[self.action]:
                return {'CANCELLED'}
            if self.action == 'ROWS_CLEAR':
                state.row = ''
            elif self.action == 'ROWS_INVERT':
                state.select_rows({key: parent for key, parent in rows.items() if key not in state.selected})
            else:
                state.select_rows(rows, state.row)
        elif self.action == 'SELECT_EMPTY':
            if self.token != _menu_row(state):
                return {'CANCELLED'}
            count_rows = state.select_empty(context)
            if not count_rows:
                self.report({'INFO'}, _t(context, 'No empty collection rows', '没有空集合行'))
                return {'CANCELLED'}
            self.report({'INFO'}, _t(context, 'Empty rows selected: ', '已选空集合行数：') + str(count_rows))
        elif self.action == 'NAME_ISOLATE':
            state.isolate_names = not state.isolate_names
        elif self.action == 'NEW_CURRENT':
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
    op = row.operator('outliner.axismeld_layer_row', translate=False, **kwargs)
    op.source, op.action, op.token = source, action, token
    return op


def _toggle_local_eye(context, token):
    # object.hide_collection falls back to global isolation outside a local
    # View3D. Never pass a stale row index or run it in the Properties area.
    if not is_common(context.area):
        return {'CANCELLED'}
    parent, child = _row(context, token)
    if not child:
        return {'CANCELLED'}
    layer = context.view_layer
    with _source_view(context) as area:
        if (not area or context.view_layer != layer or not context.space_data.use_local_collections or
                not parent.visible_get() or not bpy.ops.object.hide_collection.poll()):
            return {'CANCELLED'}
        index = _native_index(layer.layer_collection, child)
        if index is None:
            return {'CANCELLED'}
        return bpy.ops.object.hide_collection('EXEC_DEFAULT', True, collection_index=index, toggle=True)


def draw_local_eye(eye, parent, child):
    context = bpy.context
    layer = context.view_layer
    with _source_view(context) as area:
        valid = bool(area and context.view_layer == layer and context.space_data.use_local_collections)
        enabled = valid and parent.visible_get()
        visible = valid and child.visible_get()
    eye.enabled = enabled
    _button(eye, repr(_source(context)), 'LOCAL_EYE', _identity(child), text='',
            icon='HIDE_OFF' if visible else 'HIDE_ON', emboss=False)


def name_control(context):
    state = _display(context)
    common = is_common(context.area)
    if state.isolate_names:
        return None
    source = repr((_source(context), context.workspace.session_uid))
    delete_source = None

    def draw(row, child, icon):
        nonlocal delete_source
        token = _identity(child)
        if common:
            # A context string survives into later buttons. Explicitly clear
            # it on unselected names, including the active collection.
            selected_row = token in state.selected
            if selected_row and delete_source is None:
                delete_source = membership._source(context, 'DELETE') if _can_choose(context) else ''
            row.context_string_set('axismeld_delete_selection', delete_source if selected_row else '')
        if not common and not state.alphabetical:
            row.context_string_set('axismeld_order_kind', 'LAYER')
            row.context_string_set('axismeld_order_key', token)
        old = row.operator_context
        row.operator_context = 'INVOKE_DEFAULT'
        selected = not common and token in state.selected
        op = row.operator('outliner.axismeld_layer_name', text=child.name, icon=icon, translate=False,
                          emboss=selected, depress=selected)
        op.source, op.token, op.title = source, token, child.name
        row.operator_context = old

    return draw


def collection_controls(context, draw_members):
    state = _display(context)
    source = repr(_source(context))
    stamp = ''

    def order(parent, entries):
        nonlocal stamp
        ordered = state.ordered(parent, entries)
        if state.alphabetical or state.isolate_names:
            return ordered
        # The dock builds a fresh pair of callbacks for every parent, including leaves.
        # Snapshot only this group, once, in the exact display order used for the names.
        ordered = list(ordered)
        if sum(not child.exclude and not child.collection.hide_viewport for _, child in ordered) > 1:
            stamp = _order_stamp(context, state, parent, (child for _, child in ordered))
        return ordered

    def set_row_context(row, child):
        token = _identity(child)
        row.context_string_set('axismeld_layer_origin', source)
        row.context_string_set('axismeld_layer_occurrence', token)
        row.context_string_set('axismeld_layer_title', child.name)
        return token

    def members(row, child, icon):
        if draw_members is None:
            if child.collection.library:
                return 'LIBRARY_DATA_INDIRECT' if child.collection.is_library_indirect else 'LIBRARY_DATA_DIRECT'
            return 'NONE'
        token = set_row_context(row, child)
        previous = row.operator_context
        row.operator_context = 'INVOKE_DEFAULT'
        _button(row, source, 'FOCUS', token, text='', emboss=False,
                icon='RADIOBUT_ON' if token in state.selected else 'RADIOBUT_OFF')
        row.operator_context = previous
        mark = draw_members(row, child, icon)
        if stamp:
            # Only the following name button receives the drag context.
            row.context_string_set('axismeld_order_stamp', stamp)
        if mark != 'NONE':
            return mark
        # Keep layer names aligned when the active destination changes.
        return 'CHECKMARK' if child == context.view_layer.active_layer_collection else 'BLANK1'

    def prepare_row(row, child):
        # A block inherits the last context. Replace the entire row identity
        # before creating any buttons, including those without a drag target.
        token = set_row_context(row, child)
        status = 'SELECTED' if token in state.selected else 'NORMAL'
        if child == context.view_layer.active_layer_collection:
            status = 'ACTIVE'
        row.context_string_set('axismeld_collection_row', status)
        row.context_string_set('axismeld_order_kind', 'LAYER')
        row.context_string_set('axismeld_order_key', token)
        row.context_string_set('axismeld_order_stamp', stamp)

    def grip(row):
        row.enabled = bool(stamp)
        icon = 'SORTALPHA' if state.alphabetical else 'GRIP'
        op = row.operator('outliner.axismeld_row_reorder', text='', icon=icon, emboss=False)
        op.kind = 'LAYER'
        op.hint = 'ALPHA' if state.alphabetical else ('' if stamp else 'SINGLE')

    return members, order, grip, prepare_row


def _menu_row(state):
    # RNA reads an empty context string as None. Require an explicit no-row marker
    # distinct from a missing or expired source and from real pointer:UID pairs.
    return ('multi:' + state.revision) if state.revision else (state.row or '-')


def _menu_target(context):
    if not _layer_host(context):
        return None
    state = _display(context)
    if (getattr(context, 'axismeld_display_source', '') != repr(_source(context)) or
            getattr(context, 'axismeld_display_row', '') != _menu_row(state)):
        return None
    return state


def _tools(layout, context, state, *, labels=False):
    source = repr(_source(context))
    if labels:
        layout.operator_context = 'INVOKE_DEFAULT'
    if not is_common(context.area):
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
            view = view_space(context)
            button.enabled = view is not None and not (view.local_view or view.use_local_collections)
        op = button.operator('outliner.axismeld_layer_create', text=_t(context, en, zh) if labels else '',
                             translate=False, icon=icon)
        op.include_selected = include


def _request(context, layer):
    # Only built when opening or executing a context action. A layer can occur
    # in more than one branch and the circle may be on an unrelated row.
    from hashlib import sha256
    selected = sorted(obj.session_uid for obj in _selected(context))
    signature = repr((_source(context), context.workspace.session_uid, context.mode, layer.name, selected))
    return _identity(layer) + '|' + sha256(signature.encode()).hexdigest()


def requested_layer(context, token, request):
    if not _layer_host(context):
        return None
    _, layer = _row(context, request.partition('|')[0])
    if layer and str(layer.collection.session_uid) == token and _request(context, layer) == request:
        return layer
    return None


def _draw_members(layout, context, layer, request=''):
    if not request:
        layout.label(text=layer.name, translate=False, icon='OUTLINER_COLLECTION')
    token = str(layer.collection.session_uid)
    row = layout.column()
    with _source_view(context) as area:
        row.enabled = area is not None and layer.visible_get()
    row.operator_context = 'INVOKE_DEFAULT'
    if not request:
        row.context_pointer_set('layer_collection', layer)
    op = row.operator('outliner.axismeld_layer_members', icon='RESTRICT_SELECT_OFF',
                      text=_t(context, 'Select Objects in Collection', '选择集合内物体'), translate=False)
    op.token, op.row_request = token, request
    if is_common(context.area):
        op = row.operator('outliner.axismeld_layer_members', icon='ADD',
                          text=_t(context, 'Add to Current Selection', '追加到当前选择'), translate=False)
        op.token, op.row_request, op.extend_selection = token, request, True
    return token


def _member_batch(context, state):
    """Include only members reachable down a visible, selectable occurrence."""
    if (context.mode != 'OBJECT' or not _layer_host(context) or
            len(state.selected) < 2 or not state.revision):
        return None
    origin = _source(context)
    with _source_view(context) as area:
        return _view_member_batch(context, state, origin) if area else None


def _view_member_batch(context, state, origin):
    from hashlib import sha256

    members, rows = set(), []
    pending = [(context.view_layer.layer_collection, True, False)]
    while pending:
        parent, visible, inherited = pending.pop()
        for layer in parent.children:
            collection = layer.collection
            if layer.exclude or collection.hide_viewport:
                continue
            token = _identity(layer)
            allowed = visible and not collection.hide_select and layer.visible_get()
            included = inherited or token in state.selected
            if token in state.selected:
                rows.append((token, _identity(parent), layer.name, allowed))
            if allowed and included:
                members.update(collection.objects)
            if layer.children:
                pending.append((layer, allowed, included))
    if len(rows) != len(state.selected) or not members:
        return None

    from axismeld import context_view
    selected = set(context.selected_objects)
    candidates = [obj for obj in context.selectable_objects
                  if (obj in members or obj in selected) and obj.mode == 'OBJECT']
    # Sidebar and popup regions have no RegionView3D. Respect every camera in this area.
    windows = [region for region in context.area.regions if region.type == 'WINDOW']
    if not windows:
        return None
    for region in windows:
        with context.temp_override(region=region):
            hidden = context_view.pick_filter(context)
            if hidden:
                candidates = [obj for obj in candidates if not hidden(obj)]
    targets = [obj for obj in candidates if obj in members]
    if not targets:
        return None
    active = context.view_layer.objects.active
    removable = selected.intersection(candidates).difference(targets)
    stamp = (origin, context.workspace.session_uid, state.revision, rows,
             active.session_uid if active else 0, sorted(obj.session_uid for obj in selected),
             tuple(obj.session_uid for obj in targets), sorted(obj.session_uid for obj in removable))
    return sha256(repr(stamp).encode()).hexdigest(), targets, selected, removable


class OUTLINER_OT_axismeld_layer_selected_members(Operator):
    bl_idname = 'outliner.axismeld_layer_selected_members'
    bl_label = 'Select Objects in Selected Layers'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'Select visible members, including child layers. Shift-click to add',
                  '选择所选层和子层中可见且允许选择的物体。Shift 单击追加选择')

    @classmethod
    def poll(cls, context):
        return _layer_host(context) and context.mode == 'OBJECT'

    def invoke(self, context, event):
        batch = _member_batch(context, _display(context))
        if not batch or batch[0] != self.source:
            return {'CANCELLED'}
        _, targets, selected, removable = batch
        layer = context.view_layer
        active = layer.objects.active
        keep_active = active in targets or (event.shift and active in selected and active in removable)
        changed = set(targets).difference(selected)
        if not event.shift:
            changed.update(removable)
        if not changed and keep_active:
            return {'CANCELLED'}
        touched = []
        try:
            for obj in changed:
                touched.append(obj)
                desired = obj not in selected
                obj.select_set(desired, view_layer=layer)
                if obj.select_get(view_layer=layer) != desired:
                    raise RuntimeError
            if not keep_active:
                layer.objects.active = targets[0]
                if layer.objects.active != targets[0]:
                    raise RuntimeError
        except (ReferenceError, RuntimeError, TypeError, ValueError):
            restored = True
            for obj in reversed(touched):
                try:
                    obj.select_set(obj in selected, view_layer=layer)
                    restored &= obj.select_get(view_layer=layer) == (obj in selected)
                except (ReferenceError, RuntimeError, TypeError, ValueError):
                    restored = False
            try:
                if layer.objects.active != active:
                    layer.objects.active = active
                restored &= layer.objects.active == active
            except (ReferenceError, RuntimeError, TypeError, ValueError):
                restored = False
            if restored:
                return {'CANCELLED'}
            self.report({'WARNING'}, _t(context, 'Selection restoration incomplete. Undo this action.',
                                       '未能完整恢复选择，请撤销本次操作。'))
        return {'FINISHED'}


def _draw_member_batch(layout, context, state):
    batch = _member_batch(context, state)
    row = layout.row()
    row.operator_context = 'INVOKE_DEFAULT'
    row.enabled = bool(batch)
    op = row.operator('outliner.axismeld_layer_selected_members', translate=False, icon='RESTRICT_SELECT_OFF',
                      text=_t(context, 'Select Objects in Selected Layers', '选择所选显示层内物体'))
    op.source = batch[0] if batch else ''


class AXISMELD_UL_layer_members(UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.label(text=item.name, translate=False, icon_value=icon)
        if item.library:
            row.label(text=item.library.name, translate=False, icon='LINKED')


class OUTLINER_OT_axismeld_browse_layer_members(Operator):
    bl_idname = 'outliner.axismeld_browse_layer_members'
    bl_label = 'Browse Direct Members'
    bl_options = {'INTERNAL'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    index: IntProperty(default=0, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return _t(context, 'List direct members including hidden objects without changing selection',
                  '列出直属成员，包含隐藏物体，不改变选择')

    def invoke(self, context, event):
        layer = requested_layer(context, self.token, self.request)
        if layer is None:
            return {'CANCELLED'}
        self._origin = (_source(context), context.workspace.session_uid, layer.name)
        return context.window_manager.invoke_popup(self, width=390)

    def draw(self, context):
        layout = self.layout
        if not _layer_host(context):
            return
        _, layer = _row(context, self.request.partition('|')[0])
        if not layer or self._origin != (_source(context), context.workspace.session_uid, layer.name):
            layout.label(text=_t(context, 'Reopen the layer menu', '请重新打开层菜单'),
                         translate=False, icon='INFO')
            return
        collection = layer.collection
        layout.label(text=layer.name, icon='OUTLINER_COLLECTION', translate=False)
        total = len(collection.objects)
        if not total:
            layout.label(text=_t(context, 'No direct members', '没有直属成员'), translate=False)
            return
        title = _t(context, 'Direct members including hidden objects', '直属成员（含隐藏物体）')
        layout.label(text=f'{title} · {total}', translate=False)
        # Native list filtering and scrolling. The index belongs solely to this popup.
        layout.template_list('AXISMELD_UL_layer_members', '', collection, 'objects',
                             self, 'index', rows=min(8, total))


class VIEW3D_MT_axismeld_layer_row_context(Menu):
    bl_label = 'Display Layer'

    def draw(self, context):
        from .space_axismeld_layer_edit import draw_edit_actions
        if (not _layer_host(context) or
                getattr(context, 'axismeld_layer_origin', '') != repr(_source(context))):
            return
        _, layer = _row(context, getattr(context, 'axismeld_layer_occurrence', ''))
        if not layer or layer.name != getattr(context, 'axismeld_layer_title', ''):
            return
        request = _request(context, layer)
        layout = self.layout
        _draw_members(layout, context, layer, request)
        browse = layout.row()
        browse.operator_context = 'INVOKE_DEFAULT'
        op = browse.operator('outliner.axismeld_browse_layer_members', icon='VIEWZOOM',
                             text=_t(context, 'Browse Direct Members...', '浏览直属成员…'), translate=False)
        op.token, op.request = str(layer.collection.session_uid), request
        state = _display(context)
        if len(state.selected) > 1 and _identity(layer) in state.selected:
            _draw_member_batch(layout, context, state)
        if _identity(layer) in state.selected:
            _draw_branches(layout, context, state)
        _draw_current(layout, context, layer)
        if _writable(layer.collection) and bpy.ops.outliner.axismeld_layer_edit.poll():
            draw_edit_actions(layout, context, layer.collection, request)
            membership.draw(layout, context, layer=layer, request=request)
        elif is_common(context.area):
            if not _writable(layer.collection):
                layout.label(text=_t(context, 'Read-only collection', '集合只读'), icon='INFO', translate=False)
            else:
                membership.draw(layout, context, layer=layer, request=request)
        layout.separator()


def _visibility_rows(context, state):
    """Resolve selected occurrences in this view layer, without expanding an unselected parent."""
    from hashlib import sha256

    if len(state.selected) < 2 or not _can_choose(context):
        return None
    view_layer = context.view_layer
    rows = []
    signature = []
    pending = [(view_layer.layer_collection, ())]
    while pending:
        parent, path = pending.pop()
        for layer in parent.children:
            if layer.exclude or layer.collection.hide_viewport:
                continue
            token = _identity(layer)
            branch = path + (token,)
            if token in state.selected:
                if not _writable(layer.collection) or layer.is_property_readonly('hide_viewport'):
                    return None
                rows.append((layer, layer.hide_viewport))
                signature.append((branch, layer.name, layer.hide_viewport))
            elif layer.hide_viewport:
                continue
            if layer.children:
                pending.append((layer, branch))
    if len(rows) != len(state.selected):
        return None
    source = (_source(context), context.workspace.session_uid, state.revision,
              _identity(view_layer.active_layer_collection), signature)
    return sha256(repr(source).encode()).hexdigest(), rows


def _branch_plans(context, state, *, include_all=False):
    """Compute branch actions once when a menu opens. Never retain an RNA reference."""
    from hashlib import sha256

    if not _can_choose(context):
        return {}
    view_layer = context.view_layer
    owner = context.scene.session_uid, view_layer.as_pointer()
    saved = _eye_history.get(owner)
    if not include_all and not state.selected and not saved:
        return {}
    rows = {}
    chosen = set()
    below_selected = set()
    stack = [(view_layer.layer_collection, (), False)]
    while stack:
        parent, path, inherited = stack.pop()
        for child in parent.children:
            if child.exclude or child.collection.hide_viewport:
                continue
            branch = (*path, child.collection.session_uid)
            rows[branch] = child
            if inherited:
                below_selected.add(branch)
            if _identity(child) in state.selected:
                chosen.add(branch)
            if child.children:
                stack.append((child, branch, inherited or branch in chosen))

    live = {path: row.hide_viewport for path, row in rows.items()}
    base = live.copy()
    restore = (saved and saved[0] == rows.keys() and
               all(live[path] == pair[1] for path, pair in saved[1].items()))
    if restore:
        for path, pair in saved[1].items():
            base[path] = pair[0]
    plans = {}
    # A duplicate link under another parent is a distinct LayerCollection occurrence.
    # Never alter a whole Collection or the eye flags of unselected descendants.
    def plan(action, desired):
        changes = []
        before = {}
        for path, value in desired.items():
            layer = rows[path]
            if value != live[path]:
                if not _writable(layer.collection) or layer.is_property_readonly('hide_viewport'):
                    return
                changes.append((layer, live[path], value))
            if value != base[path]:
                before[path] = base[path], value
        if not changes:
            return
        stamp = (owner, _source(context), context.workspace.session_uid, action,
                 _menu_row(state) if action == 'ONLY' else '', _identity(view_layer.active_layer_collection),
                 tuple((path, live[path], base[path], desired[path]) for path in rows))
        token = sha256(repr(stamp).encode()).hexdigest()
        record = (frozenset(rows), before) if before else None
        plans[action] = token, changes, owner, record

    if restore:
        plan('RESTORE', base)
    if include_all and any(live.values()):
        # Keep the first isolation baseline, including hidden eyes under hidden parents.
        # Parents precede their children. A closed read-only branch cannot be made visible.
        desired = live.copy()
        blocked = set()
        for path, row in rows.items():
            if path[:-1] in blocked or (live[path] and (
                    not _writable(row.collection) or row.is_property_readonly('hide_viewport'))):
                blocked.add(path)
            else:
                desired[path] = False
        plan('SHOW_ALL', desired)
    if chosen and len(chosen) == len(state.selected):
        required = {path[:size] for path in chosen for size in range(len(path) + 1)}
        desired = base.copy()
        for path in rows:
            if path in required:
                desired[path] = False
            elif path not in below_selected and path[:-1] in required:
                desired[path] = True
        plan('ONLY', desired)
    return plans


def _draw_branches(layout, context, state, *, include_all=False):
    plans = _branch_plans(context, state, include_all=include_all)
    restores_all = ('SHOW_ALL' in plans and 'RESTORE' in plans and
                    plans['SHOW_ALL'][1] == plans['RESTORE'][1])
    for action, icon, en, zh in (
            ('SHOW_ALL', 'HIDE_OFF', 'Show All Layers (View Layer)', '显示所有层（当前视图层）'),
            ('ONLY', 'SOLO_ON', 'Show Only Selected Layers (View Layer)', '仅显示所选层（当前视图层）'),
            ('RESTORE', 'LOOP_BACK', 'Restore Layer Visibility', '恢复原来的层显隐')):
        if action not in plans or (restores_all and action == 'SHOW_ALL'):
            continue
        if restores_all and action == 'RESTORE':
            en, zh = 'Restore Layer Visibility (Show All)', '恢复原来的层显隐（显示所有层）'
        op = layout.operator('outliner.axismeld_layer_visibility', text=_t(context, en, zh), icon=icon, translate=False)
        op.action, op.source = action, plans[action][0]


class OUTLINER_OT_axismeld_layer_visibility(Operator):
    bl_idname = 'outliner.axismeld_layer_visibility'
    bl_label = 'Selected Row Visibility'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: EnumProperty(items=(('SHOW', 'Show', ''), ('HIDE', 'Hide', ''),
                                ('ONLY', 'Show Only Selected Layers', ''), ('RESTORE', 'Restore Layer Visibility', ''),
                                ('SHOW_ALL', 'Show All Layers', '')),
                         options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _layer_host(context) and _can_choose(context)

    @classmethod
    def description(cls, context, properties):
        if properties.action == 'SHOW_ALL':
            return _t(context, 'Open all eligible collection eyes in this view layer, including nested rows. '
                      'Shared by its viewports and saved in the file. Hidden objects remain hidden',
                      '开启当前视图层所有可用集合和子集合的眼睛。共用此视图层的视口同步，随文件保存，保留物体自身隐藏')
        if properties.action == 'ONLY':
            return _t(context, 'Change the visibility in this view layer. Keep ancestor paths and existing child '
                      'visibility. This can affect other views and is saved in the file',
                      '仅显示选中分支，保留父级路径和子层原显隐。影响共用此视图层的视口，会随文件保存')
        if properties.action == 'RESTORE':
            return _t(context, 'Restore changed eyes to their state before the first isolation or Show All',
                      '恢复首次层独显或显示所有层之前的眼睛状态，仅处理由此功能改过的行')
        return _t(context, 'Set the selected eyes in this view layer. Children follow their parent. '
                  'Rendering is unchanged',
                  '切换当前视图层所选行的眼睛。子层跟随父层，不改变渲染')

    def execute(self, context):
        state = _display(context)
        branch = self.action in {'ONLY', 'RESTORE', 'SHOW_ALL'}
        if branch:
            plan = _branch_plans(context, state, include_all=self.action == 'SHOW_ALL').get(self.action)
            if not plan or plan[0] != self.source:
                return {'CANCELLED'}
            _, changes, owner, record = plan
        else:
            batch = _visibility_rows(context, state)
            if not batch or batch[0] != self.source:
                return {'CANCELLED'}
            hide = self.action == 'HIDE'
            changes = [(layer, old, hide) for layer, old in batch[1] if old != hide]
        if not changes:
            return {'CANCELLED'}
        if any(hide for _, _, hide in changes):
            view_layer = context.view_layer
            current = view_layer.active_layer_collection.collection
            # Blender may follow the first parent of a multi-linked collection on resync.
            for layer, _, hide in changes:
                if not hide:
                    continue
                if (current == layer.collection or
                        any(item == current for item in layer.collection.children_recursive)):
                    self.report({'WARNING'}, _t(context,
                                'Choose a current collection outside these rows before hiding them',
                                '请先将当前集合设在这些行及其子层之外'))
                    return {'CANCELLED'}
                if layer.has_selected_objects(view_layer):
                    self.report({'WARNING'}, _t(context,
                                'Deselect objects in these rows and their children before hiding them',
                                '请先取消选择这些行及其子层中的物体'))
                    return {'CANCELLED'}

        applied = []
        try:
            for layer, old, hide in changes:
                applied.append((layer, old))
                layer.hide_viewport = hide
                if layer.hide_viewport != hide:
                    raise RuntimeError
        except (ReferenceError, RuntimeError, TypeError, ValueError):
            restored = True
            for layer, old in reversed(applied):
                try:
                    if layer.hide_viewport != old:
                        layer.hide_viewport = old
                    restored &= layer.hide_viewport == old
                except (ReferenceError, RuntimeError, TypeError, ValueError):
                    restored = False
            if not restored:
                self.report({'WARNING'}, _t(context, 'Some rows changed. Use Undo to restore visibility',
                                            '部分行已改变，请撤销恢复显隐'))
                return {'FINISHED'}
            self.report({'WARNING'}, _t(context, 'Row visibility was not changed', '未更改行显隐'))
            return {'CANCELLED'}
        if branch:
            if record:
                _eye_history[owner] = record
            else:
                _eye_history.pop(owner, None)
        context.area.tag_redraw()
        return {'FINISHED'}


def _draw_visibility(layout, context, state):
    batch = _visibility_rows(context, state)
    if not batch:
        layout.label(text=_t(context, 'Choose editable rows with visible or selected parents',
                             '请选择可编辑行，父层须显示或一并选中') if _can_choose(context) else
                     _t(context, 'Requires Object Mode outside local views and local collections',
                        '需要物体模式，并退出局部视图及局部集合'),
                     translate=False, icon='INFO')
        return
    source, rows = batch
    for action, icon, en, zh in (
            ('SHOW', 'HIDE_OFF', 'Show Selected Rows (View Layer)', '显示所选行（当前视图层）'),
            ('HIDE', 'HIDE_ON', 'Hide Selected Rows (View Layer)', '隐藏所选行（当前视图层）')):
        row = layout.row()
        row.enabled = any(old != (action == 'HIDE') for _, old in rows)
        op = row.operator('outliner.axismeld_layer_visibility', text=_t(context, en, zh), icon=icon, translate=False)
        op.action, op.source = action, source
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
        from . import space_axismeld_layer_playback as playback
        _draw_current(layout, context, context.view_layer.layer_collection, root=True)
        playback.draw_menu(layout, context, state)
        from . import space_axismeld_layer_display as layer_type
        layer_type.draw_menu(layout, context, state)
        source = repr(_source(context))
        _, enabled, revision = _row_selection(context, state)
        for action, (en, zh, icon) in _ROW_SELECTION.items():
            row = layout.row()
            row.enabled = enabled[action]
            op = _button(row, source, action, text=_t(context, en, zh), icon=icon)
            op.revision = revision
        _button(layout, source, 'SELECT_EMPTY', _menu_row(state),
                text=_t(context, 'Select Empty Collection Rows', '选择空集合行'), icon='OUTLINER_COLLECTION')
        _draw_branches(layout, context, state, include_all=True)
        membership.draw(layout, context)
        layout.separator()
        if len(state.selected) > 1:
            _draw_member_batch(layout, context, state)
            _draw_visibility(layout, context, state)
            if not state.same_parent:
                layout.label(text=_t(context, 'Move rows under one parent only', '仅可移动同一父级下的行'),
                             translate=False, icon='INFO')
            layout.label(text=_t(context, 'Right-click a row to edit it', '右键单击一行进行编辑'),
                         translate=False, icon='RADIOBUT_ON')
            return
        _, layer = _row(context, state.row)
        if not layer:
            layout.label(text=_t(context, 'Select a collection row', '请选择集合行'),
                         translate=False, icon='OUTLINER_COLLECTION')
            return
        request = _request(context, layer)
        layout.label(text=layer.name, translate=False, icon='OUTLINER_COLLECTION')
        token = _draw_members(layout, context, layer, request)
        _draw_current(layout, context, layer)
        row = layout.row()
        row.enabled = _writable(layer.collection) and bpy.ops.outliner.axismeld_layer_edit.poll()
        row.context_string_set('axismeld_layer_token', token)
        row.context_string_set('axismeld_layer_edit_request', request)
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
        self.layout.prop(view_space(context), 'use_local_collections')
        if not is_common(context.area):
            _button(self.layout, source, 'NAME_ISOLATE', text=_t(context, *_ACTIONS['NAME_ISOLATE']),
                    icon='CHECKBOX_HLT' if state.isolate_names else 'CHECKBOX_DEHLT')
        _button(self.layout, source, 'NEW_CURRENT',
                text=_t(context, 'Make New Collections Current', '将新建集合设为当前'),
                icon='CHECKBOX_HLT' if state.make_current else 'CHECKBOX_DEHLT')


class VIEW3D_MT_axismeld_layer_help(Menu):
    bl_label = 'Help'

    def draw(self, context):
        common = is_common(context.area)
        if common:
            self.layout.label(text=_t(context, 'Delete over a selected name opens a review before deleting layers.',
                                      '在已选名称上按 Delete，确认后删除所选层'), translate=False, icon='TRASH')
        name_help = (
            (('HIDE_OFF', 'Click a name to isolate. Shift-click to extend.', '单击层名独显，Shift 单击扩展独显'),)
            if _display(context).isolate_names else (
                ('CHECKMARK', 'Click a name to select the row. Double-click to rename.',
                 '单击名称选行，双击改名'),
                ('SORTSIZE', 'Manual order: middle-drag a name or selected sibling rows above or below a sibling.',
                 '手动顺序下，中键拖动层名或所选同级行到同级目标的上方或下方'),
                ('HIDE_OFF', 'Alt-click a name to isolate.',
                 'Alt 单击独显')))
        for icon, en, zh in (
                (('GRIP', 'Drag the right handle to reorder siblings in this view.',
                  '拖动最右手柄调整本视图的同级顺序') if common else
                 ('RADIOBUT_ON', 'Circle selects a row. Arrows reorder this view only.', '圆点选行，箭头只调整本视图顺序')),
                ('RADIOBUT_ON', 'Shift selects a range. Ctrl toggles. Ctrl+Shift adds a range.',
                 'Shift 连选，Ctrl 增减，Ctrl＋Shift 追加区间'),
                ('LAYER_USED', 'Right-click the name for object selection and membership.', '右键名称可选择物体或编辑成员'),
                ('RESTRICT_SELECT_OFF', 'Right-click a selected row to select members of all selected layers.',
                 '右键单击已选行可选择所有选中层的成员'),
                (('OUTLINER_COLLECTION', 'The highlighted current collection receives new objects.',
                  '高亮的当前集合用于放置新建物体') if common else
                 ('CHECKMARK', 'Current collection for new objects in this view layer.', '该视图层中新建物体的默认集合')),
                *name_help,
                ('LOOP_BACK', 'Restore the previous eyes in Layers before saving.',
                 '如不保留当前显隐，请在保存前用层菜单恢复'),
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


def draw_bar(layout, context, *, popup=False, inline=False):
    width = context.region.width / context.preferences.system.ui_scale
    state = _display(context)
    compact = not popup and width < 175
    # The panel includes its horizontal margins. Reserve two creation buttons,
    # independent of the translated menu labels.
    strip = (layout.split(factor=1.0 - 40 / (width - 18), align=True)
             if inline and not compact else layout)
    row = strip.row(align=True)
    row.alignment = 'LEFT'
    row.context_string_set('axismeld_display_source', repr(_source(context)))
    row.context_string_set('axismeld_display_row', _menu_row(state))
    row.context_string_set('axismeld_display_compact', '1' if compact else '0')
    if not popup and width < (198 if inline else 222):
        row.menu('VIEW3D_MT_axismeld_layer_bar', text='' if compact else _t(context, 'Layers', '层'),
                 icon='NONE' if inline and not compact else 'DOWNARROW_HLT', translate=False)
    else:
        _titles(row, context)
    if not compact:
        controls = strip.row(align=True)
        controls.alignment = 'RIGHT'
        _tools(controls, context, state)


classes = (
    *membership.classes,
    OUTLINER_OT_axismeld_layer_name,
    OUTLINER_OT_axismeld_layer_row,
    OUTLINER_OT_axismeld_layer_visibility,
    OUTLINER_OT_axismeld_layer_selected_members,
    AXISMELD_UL_layer_members,
    OUTLINER_OT_axismeld_browse_layer_members,
    VIEW3D_MT_axismeld_layers,
    VIEW3D_MT_axismeld_layer_row_context,
    VIEW3D_MT_axismeld_layer_options,
    VIEW3D_MT_axismeld_layer_help,
    VIEW3D_MT_axismeld_layer_bar,
)
