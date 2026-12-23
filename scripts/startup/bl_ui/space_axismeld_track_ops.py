# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Layer menu actions for the active object's native NLA tracks."""

from hashlib import sha256

import bpy
from bpy.props import EnumProperty, IntProperty, StringProperty
from bpy.types import Operator

from .space_axismeld_layout import _t


_ACTIONS = (
    ('UP', 'Activate Track Above', '激活上方轨道', 'TRIA_UP'),
    ('DOWN', 'Activate Track Below', '激活下方轨道', 'TRIA_DOWN'),
    ('SELECT', 'Select Listed Tracks', '选中所列轨道', 'RESTRICT_SELECT_OFF'),
    ('DELETE', 'Delete Active Empty Track…', '删除当前空轨道…', 'TRASH'),
    ('CLEAN', 'Clean Listed Empty Tracks…', '清理所列空轨道…', 'BRUSH_DATA'),
    ('DESELECT', 'Deselect Listed Tracks', '取消选择所列轨道', 'SELECT_SUBTRACT'),
    ('INVERT', 'Invert Listed Track Selection', '反选所列轨道', 'SELECT_DIFFERENCE'),
)
# Preserve existing RNA enum values while grouping the selection commands in the menu.
_DELETE = {'DELETE', 'CLEAN'}
_SELECTION = {'SELECT', 'DESELECT', 'INVERT'}
_ERRORS = (AttributeError, RuntimeError, ReferenceError, TypeError, ValueError, LookupError)
_PAGE = 8


def _snapshot(context):
    from . import space_axismeld_dock as dock
    from .space_axismeld_track_bar import visible_indices

    source = dock._animation_track_source(context)
    if not source or context.window_manager.is_interface_locked:
        return None
    obj = context.active_object
    data = obj.animation_data
    tracks = data.nla_tracks[:] if data else []
    order = tuple(visible_indices(context)) if tracks else ()
    if len(set(order)) != len(order) or any(i < 0 or i >= len(tracks) for i in order):
        return None
    rows = tuple((dock._animation_track_token(source, i, track), track.active, track.select,
                  track.lock, track.is_solo, track.mute, len(track.strips))
                 for i, track in enumerate(tracks))
    stamp = (source, dock._current(context.area), obj.name, order, rows)
    token = sha256(repr(stamp).encode('utf-8')).hexdigest()
    active = next((i for i in order if tracks[i].active), None)
    empty = tuple(i for i in order if not (tracks[i].strips or tracks[i].lock or tracks[i].is_solo))
    selected = tuple(i for i in order if tracks[i].select)
    choices = {'UP': (), 'DOWN': (), 'SELECT': tuple(i for i in order if not tracks[i].select),
               'DESELECT': selected, 'INVERT': order if 0 < len(selected) < len(order) else (),
               'DELETE': (active,) if active in empty else (), 'CLEAN': empty}
    if active is not None:
        pos = order.index(active)
        if pos:
            choices['UP'] = (order[pos - 1],)
        if pos + 1 < len(order):
            choices['DOWN'] = (order[pos + 1],)
    return source, token, tracks, choices


def _referenced(obj):
    """Deleting even an empty track may shift numeric RNA paths on other tracks."""
    users = bpy.data.user_map(subset={obj}).get(obj, set())
    owners = {obj, *users, *obj.users_scene}
    owners.update(tree for user in users if (tree := getattr(user, 'node_tree', None)) is not None)
    actions = set()
    for owner in owners:
        data = getattr(owner, 'animation_data', None)
        if not data:
            continue
        if data.action:
            actions.add(data.action)
        pending = [strip for track in data.nla_tracks for strip in track.strips]
        while pending:
            strip = pending.pop()
            if strip.action:
                actions.add(strip.action)
            if any('nla_tracks' in curve.data_path for curve in strip.fcurves):
                return True
            pending.extend(strip.strips)
        for curve in data.drivers:
            driver = curve.driver
            if ('nla_tracks' in curve.data_path or 'nla_tracks' in driver.expression or
                    any('nla_tracks' in target.data_path for var in driver.variables for target in var.targets)):
                return True
    return any('nla_tracks' in curve.data_path for action in actions for layer in action.layers
               for strip in layer.strips for bag in strip.channelbags for curve in bag.fcurves)


class ANIM_OT_axismeld_track_ops(Operator):
    bl_idname = 'anim.axismeld_track_ops'
    bl_label = 'NLA Track Actions'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((key, en, '') for key, en, _zh, _icon in _ACTIONS),
                         options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.action in {'DESELECT', 'INVERT'}:
            return _t(context, 'Change only the listed track selection. Keep the active track and strip selections.',
                      '仅改变所列轨道的选择，保留活动轨道和条带选择。')
        if properties.action in _DELETE:
            return _t(context, 'Confirm removal of listed empty tracks. Keep locked and solo tracks.',
                      '确认后移除所列空轨道，保留锁定和独奏轨道。')
        return _t(context, 'Use the listed NLA tracks. Keep other selections.',
                  '仅操作所列 NLA 轨道，保留其他选择。')

    def _request(self, context):
        try:
            snapshot = _snapshot(context)
            if snapshot and snapshot[1] == self.token:
                source, _, tracks, choices = snapshot
                indices = choices[self.action]
                if indices:
                    if self.action in _DELETE and _referenced(context.active_object):
                        self.report({'WARNING'}, _t(context, 'Possible NLA track reference in animation or drivers',
                                                    '动画或驱动可能引用 NLA 轨道，已停止删除'))
                        return None
                    return source, tracks, indices
        except _ERRORS:
            pass
        self.report({'WARNING'}, _t(context, 'Track list unavailable or changed. Reopen the menu.',
                                    '轨道列表不可用或已变化，请重新打开菜单。'))
        return None

    def invoke(self, context, _event):
        if self.action not in _DELETE:
            return self.execute(context)
        request = self._request(context)
        if not request:
            return {'CANCELLED'}
        _, tracks, indices = request
        self._confirm = (self.token, self.action, indices)
        self._name = context.active_object.name
        self._rows = tuple(f'{i + 1}  {tracks[i].name}' for i in indices)
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=_t(context, 'Delete Empty NLA Tracks', '删除空 NLA 轨道'),
            confirm_text=_t(context, 'Delete', '删除'))

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._name, icon='OBJECT_DATA', translate=False)
        layout.label(text=_t(context, 'Delete these empty tracks', '将删除以下空轨道') +
                     f' ({len(self._rows)})', icon='ERROR', translate=False)
        pages = (len(self._rows) + _PAGE - 1) // _PAGE
        if pages > 1:
            layout.prop(self, 'page', text=_t(context, 'Page', '页码') + f' (1–{pages})', translate=False)
        start = (min(pages, self.page) - 1) * _PAGE
        for name in self._rows[start:start + _PAGE]:
            layout.label(text=name, translate=False)

    def execute(self, context):
        from .space_axismeld_dock import _animation_track_token

        request = self._request(context)
        if not request:
            return {'CANCELLED'}
        source, tracks, indices = request
        if self.action in {'UP', 'DOWN'}:
            index = indices[0]
            return bpy.ops.anim.axismeld_animation_track(
                'EXEC_DEFAULT', False, index=index, token=_animation_track_token(source, index, tracks[index]))
        if self.action in _DELETE and getattr(self, '_confirm', None) != (self.token, self.action, indices):
            return {'CANCELLED'}
        self._confirm = None
        if self.action in _SELECTION:
            # Each requested index differs from its desired state, including Select and Deselect.
            previous = []
            try:
                for i in indices:
                    track = tracks[i]
                    was_selected = track.select
                    track.select = not was_selected
                    previous.append((track, was_selected))
            except _ERRORS as exc:
                failed = False
                for track, selected in reversed(previous):
                    try:
                        track.select = selected
                    except _ERRORS:
                        failed = True
                if failed:
                    self.report({'WARNING'}, _t(context, 'Selection changed. Undo this step.',
                                                '轨道选择未能完整恢复，请撤销此步。'))
                    context.area.tag_redraw()
                    return {'FINISHED'}
                self.report({'WARNING'}, str(exc))
                return {'CANCELLED'}
            context.area.tag_redraw()
            return {'FINISHED'}
        if self.action not in _DELETE:
            return {'CANCELLED'}
        changed = False
        try:
            collection = context.active_object.animation_data.nla_tracks
            for i in sorted(indices, reverse=True):
                collection.remove(tracks[i])
                changed = True
        except _ERRORS:
            self.report({'WARNING'}, _t(context, 'Track operation interrupted. Undo any partial change.',
                                        '轨道操作中断，如已部分更改请撤销。'))
            if not changed:
                return {'CANCELLED'}
        context.area.tag_redraw()
        return {'FINISHED'}


def draw_layers(layout, context):
    try:
        snapshot = _snapshot(context)
    except _ERRORS:
        snapshot = None
    column = layout.column()
    column.operator_context = 'INVOKE_DEFAULT'
    column.enabled = bool(snapshot)
    source, token, _, choices = snapshot or ('', '', (), {})
    column.operator('anim.axismeld_animation_track', text=_t(context, 'New Empty NLA Track', '新建空 NLA 轨道'),
                    translate=False, icon='ADD').token = source
    for action, en, zh, icon in sorted(_ACTIONS, key=lambda entry: entry[0] in _DELETE):
        if action == 'DELETE':
            column.separator()
        row = column.row()
        row.enabled = bool(choices.get(action))
        op = row.operator('anim.axismeld_track_ops', text=_t(context, en, zh), translate=False, icon=icon)
        op.action, op.token = action, token


classes = (ANIM_OT_axismeld_track_ops,)
