# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""NLA controls for the stationary animation tab and its popover."""

from dataclasses import dataclass
from hashlib import blake2s

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Menu, Operator

from .space_axismeld_layout import _t
from . import space_axismeld_row_order as row_order
from . import space_axismeld_track_batch as batch, space_axismeld_track_mix as mix, space_axismeld_track_ops as ops

_FILTERS = (
    ('ALL', 'All Tracks', '全部轨道'),
    ('ACTIVE', 'Active', '活动轨道'),
    ('SELECTED', 'Selected', '选中的轨道'),
    ('BOTH', 'Active and Selected', '活动及选中的轨道'),
)
_OPTIONS = (
    ('REVERSE', 'Reverse Layer Stack', '反向显示层堆栈'),
    ('RIGHT', 'Buttons on Right', '按钮靠右'),
)
_ACTIONS = (*_FILTERS, *_OPTIONS, ('NAME', 'Filter by Name…', '按名称筛选…'), ('CLEAR', 'Show All', '显示全部'))
_ERRORS = (AttributeError, IndexError, ReferenceError, RuntimeError, TypeError, ValueError)
_views = {}


@dataclass
class _State:
    show: str = 'ALL'
    name: str = ''
    reverse: bool = False
    right: bool = True
    anchor: tuple = ()


def reset():
    _views.clear()


def _key(context):
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.space_data.as_pointer(), context.scene.session_uid, context.view_layer.as_pointer())


def _state(context, *, write=False):
    key = _key(context)
    state = _views.get(key)
    if state is None:
        state = _State()
        if write:
            live = {(w.as_pointer(), w.screen.session_uid, area.as_pointer(), space.as_pointer(),
                     w.scene.session_uid, w.view_layer.as_pointer())
                    for w in context.window_manager.windows for area in w.screen.areas
                    for space in area.spaces if space.type in {'VIEW_3D', 'PROPERTIES'}}
            for stale in _views.keys() - live:
                del _views[stale]
            _views[key] = state
    return state


def _target(context):
    from .space_axismeld_dock import _anim_views, _attribute_view
    obj = context.active_object
    return repr((_key(context), context.workspace.session_uid, context.mode,
                 obj.session_uid if obj else 0, _attribute_view(context) in _anim_views))


def _valid(context, source):
    from .space_axismeld_layout import is_maya
    from .space_axismeld_channel_host import is_host
    return bool(is_host(context) and is_maya(context) and
                context.area.spaces.active == context.space_data and source and source == _target(context))


def _visible(state, tracks):
    needle = state.name.casefold()
    indices = range(len(tracks))
    if not state.reverse:
        indices = reversed(indices)
    return tuple(i for i in indices if
                 (not needle or needle in tracks[i].name.casefold()) and
                 (state.show == 'ALL' or
                  (state.show in {'BOTH', 'ACTIVE'} and tracks[i].active) or
                  (state.show in {'BOTH', 'SELECTED'} and tracks[i].select)))


def visible_indices(context):
    obj = context.active_object
    data = obj and obj.animation_data
    return _visible(_state(context), data.nla_tracks[:]) if data else ()


def _stamp(tracks, indices):
    # A single shared stamp for all buttons, computed once for each list draw.
    selected = tuple((t.as_pointer(), t.active, t.select) for t in tracks)
    return blake2s(repr((selected, indices)).encode(), digest_size=16).hexdigest()


def choose(operator, context, event):
    """Keep filtered-out selections and distinguish the active row from selected rows."""
    from .space_axismeld_dock import _animation_track_source, _animation_track_token
    source = _animation_track_source(context)
    data = context.active_object.animation_data if source else None
    if not data:
        return {'CANCELLED'}
    tracks = data.nla_tracks[:]
    state = _state(context, write=True)
    order = _visible(state, tracks)
    i = operator.index
    if (i not in order or _animation_track_token(source, i, tracks[i]) != operator.token or
            operator.selection_stamp != _stamp(tracks, order)):
        return {'CANCELLED'}
    old_active = data.nla_tracks.active
    previous = {j for j in order if tracks[j].select}
    indices = {i}
    uid = context.active_object.session_uid
    if event.shift:
        start = next((j for j in order if state.anchor == (uid, tracks[j].as_pointer())), None)
        if start is None:
            start = next((j for j in order if tracks[j].active), i)
        lo, hi = sorted((order.index(start), order.index(i)))
        indices = set(order[lo:hi + 1])
        if event.ctrl:
            indices |= previous
    elif event.ctrl:
        indices ^= previous
    focus = tracks[i] if i in indices else old_active
    if previous != indices or focus != old_active:
        try:
            if focus != old_active:
                data.nla_tracks.active = focus
            for j in previous ^ indices:
                tracks[j].select = j in indices
        except _ERRORS as exc:
            try:
                if data.nla_tracks.active != old_active:
                    data.nla_tracks.active = old_active
                for j in previous ^ indices:
                    tracks[j].select = j in previous
            except _ERRORS:
                operator.report({'WARNING'}, _t(context, 'Selection changed. Undo this step.',
                                                '轨道选择未能完整恢复，请撤销此步。'))
                return {'FINISHED'}
            operator.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
    if not event.shift or not state.anchor:
        state.anchor = uid, tracks[i].as_pointer()
    context.area.tag_redraw()
    return {'FINISHED'} if previous != indices or focus != old_active else {'CANCELLED'}


class ANIM_OT_axismeld_track_display(Operator):
    bl_idname = 'anim.axismeld_track_display'
    bl_label = 'NLA Track Display'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: EnumProperty(items=tuple((a, en, '') for a, en, _ in _ACTIONS), options={'SKIP_SAVE'})
    query: StringProperty(maxlen=255, options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        if not _valid(context, self.source):
            return {'CANCELLED'}
        if self.action != 'NAME':
            return self.execute(context)
        self.query = _state(context).name
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, 'Filter NLA Tracks', '筛选 NLA 轨道'), width=280,
            confirm_text=_t(context, 'Filter', '筛选'))

    def draw(self, context):
        self.layout.prop(self, 'query', text=_t(context, 'Name Contains', '名称包含'), translate=False)

    def execute(self, context):
        if not _valid(context, self.source):
            return {'CANCELLED'}
        state = _state(context, write=True)
        if self.action == 'REVERSE':
            state.reverse = not state.reverse
        elif self.action == 'RIGHT':
            state.right = not state.right
        elif self.action == 'NAME':
            state.name = self.query.strip()
        elif self.action == 'CLEAR':
            state.name = ''
            state.show = 'ALL'
        else:
            state.show = self.action
        state.anchor = ()
        context.area.tag_redraw()
        return {'FINISHED'}


def _button(layout, context, action, label, checked=None, icon='NONE'):
    if checked is not None:
        icon = 'CHECKBOX_HLT' if checked else 'CHECKBOX_DEHLT'
    op = layout.operator('anim.axismeld_track_display', text=label, icon=icon, translate=False)
    op.source, op.action = _target(context), action


def _live(context):
    return _valid(context, getattr(context, 'axismeld_track_source', ''))


class VIEW3D_MT_axismeld_anim_layers(Menu):
    bl_label = 'Layers'

    def draw(self, context):
        if _live(context):
            ops.draw_layers(self.layout, context)
            row_order.draw_moves(self.layout, context)


class VIEW3D_MT_axismeld_anim_options(Menu):
    bl_label = 'Options'

    def draw(self, context):
        if not _live(context):
            return
        layout = self.layout
        layout.operator_context = 'INVOKE_DEFAULT'
        state = _state(context)
        for action, en, zh in _OPTIONS:
            _button(layout, context, action, _t(context, en, zh),
                    state.right if action == 'RIGHT' else state.reverse)
        layout.separator()
        batch.draw_options(layout, context)
        layout.separator()
        active = context.active_object
        data = active and active.animation_data
        selected = data and data.nla_tracks.active
        if selected and not any(t == selected and i in visible_indices(context)
                                for i, t in enumerate(data.nla_tracks)):
            layout.label(text=_t(context, 'The active track is filtered out', '活动轨道已被筛选隐藏'),
                         translate=False, icon='INFO')
        else:
            mix.draw_settings(layout, context)


class VIEW3D_MT_axismeld_anim_show(Menu):
    bl_label = 'Show'

    def draw(self, context):
        if not _live(context):
            return
        layout = self.layout
        layout.operator_context = 'INVOKE_DEFAULT'
        state = _state(context)
        for action, en, zh in _FILTERS:
            _button(layout, context, action, _t(context, en, zh), state.show == action)
        layout.separator()
        _button(layout, context, 'NAME', _t(context, 'Filter by Name…', '按名称筛选…'), icon='VIEWZOOM')
        if state.name or state.show != 'ALL':
            _button(layout, context, 'CLEAR', _t(context, 'Clear Filters', '清空筛选'), icon='X')


def _menus(layout, context):
    layout.context_string_set('axismeld_track_source', _target(context))
    for name, en, zh in (('layers', 'Layers', '层'), ('options', 'Options', '选项'), ('show', 'Show', '显示')):
        layout.menu('VIEW3D_MT_axismeld_anim_' + name, text=_t(context, en, zh), translate=False)


class VIEW3D_MT_axismeld_anim_bar(Menu):
    bl_label = 'Animation Layers'

    def draw(self, context):
        if _live(context):
            _menus(self.layout, context)


def draw_bar(layout, context, *, popup=False):
    width = context.region.width / max(.5, context.preferences.system.ui_scale)
    row = layout.row(align=True)
    row.alignment = 'LEFT'
    if not popup and width < 222:
        row.context_string_set('axismeld_track_source', _target(context))
        row.menu('VIEW3D_MT_axismeld_anim_bar', text='' if width < 175 else _t(context, 'Layers', '层'),
                 icon='DOWNARROW_HLT', translate=False)
    else:
        _menus(row, context)


def draw_rows(layout, context, source, data):
    from .space_axismeld_dock import _animation_track_token
    items = data.nla_tracks[:]
    state = _state(context)
    indices = _visible(state, items)
    if state.name or state.show != 'ALL':
        header = layout.row(align=True)
        hint = next(_t(context, en, zh) for k, en, zh in _FILTERS if k == state.show)
        if state.name:
            hint += ' · ' + state.name
        header.label(text=f'{len(indices)}/{len(items)}  {hint}', translate=False, icon='FILTER')
        _button(header, context, 'CLEAR', '', icon='X')
    if not indices:
        layout.label(text=_t(context, 'No matching tracks', '没有匹配的轨道'), translate=False, icon='INFO')
        return
    stamp = _stamp(items, indices)
    order_stamp = row_order.track_stamp(context, source, state, items, data)

    def track_name(row, track, index):
        name = row.row(align=True)
        if order_stamp and not track.lock:
            name.context_string_set('axismeld_order_kind', 'TRACK')
            name.context_string_set('axismeld_order_key', str(index))
            name.context_string_set('axismeld_order_stamp', order_stamp)
        name.prop(track, 'name', text='', emboss=False)

    for index in indices:
        track = items[index]
        line = layout.row(align=True)
        choose_button = line.row(align=True)
        choose_button.enabled = bool(source)
        choose_button.operator_context = 'INVOKE_DEFAULT'
        op = choose_button.operator('anim.axismeld_animation_track', text='', depress=track.select,
                                    icon='RADIOBUT_ON' if track.active else 'RADIOBUT_OFF')
        op.index = index
        op.token = _animation_track_token(source, index, track)
        op.selection_stamp = stamp
        row = line.row(align=True)
        row.enabled = bool(source) and data.use_nla
        if state.right:
            track_name(row, track, index)
        row.prop(track, 'is_solo', text='', icon='SOLO_ON' if track.is_solo else 'SOLO_OFF', emboss=False)
        row.prop(track, 'mute', text='', icon='HIDE_ON' if track.mute else 'HIDE_OFF', emboss=False)
        row.prop(track, 'lock', text='', icon='LOCKED' if track.lock else 'UNLOCKED', emboss=False)
        if not state.right:
            track_name(row, track, index)


classes = (*ops.classes, *batch.classes, *mix.classes, *row_order.classes, ANIM_OT_axismeld_track_display,
           VIEW3D_MT_axismeld_anim_layers, VIEW3D_MT_axismeld_anim_options,
           VIEW3D_MT_axismeld_anim_show, VIEW3D_MT_axismeld_anim_bar)
