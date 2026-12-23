# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One-shot edits of native NLA track flags from the Anim tab."""

from hashlib import sha256

from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator

_COMMANDS = {
    'MUTE': ('mute', True, 'Mute Selected Tracks', '静音所选轨道', 'HIDE_ON'),
    'UNMUTE': ('mute', False, 'Unmute Selected Tracks', '取消所选轨道静音', 'HIDE_OFF'),
    'LOCK': ('lock', True, 'Lock Selected Tracks', '锁定所选轨道', 'LOCKED'),
    'UNLOCK': ('lock', False, 'Unlock Selected Tracks', '解锁所选轨道', 'UNLOCKED'),
    'SOLO_OFF': ('is_solo', False, 'Clear Solo', '关闭独奏', 'SOLO_OFF'),
}
_ERRORS = (AttributeError, IndexError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def _action_owners(data):
    yield data
    pending = [strip for track in data.nla_tracks for strip in track.strips]
    while pending:
        strip = pending.pop()
        if strip.type == 'META':
            pending.extend(strip.strips)
        elif strip.type == 'CLIP':
            yield strip


def _paths(data):
    """Do not walk unrelated actions or create a missing channel bag."""
    yield from (curve.data_path for curve in data.drivers)
    seen = set()
    for owner in _action_owners(data):
        action = owner.action
        if not action or not action.layers:
            continue
        slot = owner.action_slot
        if not slot:
            raise ValueError
        key = action.session_uid, slot.handle
        if key in seen:
            continue
        seen.add(key)
        for layer in action.layers:
            for strip in layer.strips:
                if strip.type != 'KEYFRAME':
                    raise ValueError
                bag = strip.channelbag(slot)
                if bag:
                    yield from (curve.data_path for curve in bag.fcurves)


def _controlled(obj, data):
    result = set()
    for path in _paths(data):
        if not path.startswith('animation_data.nla_tracks['):
            continue
        owner, _, field = path.rpartition('.')
        if field not in {'is_solo', 'mute', 'lock'}:
            continue
        # A strip can have its own mute curve. Resolve names and indices to the
        # actual track, not by substring matching (names may contain dots).
        target = obj.path_resolve(owner)
        if target.bl_rna.identifier == 'NlaTrack':
            result.add((target.as_pointer(), field))
    return result


def _snapshot(context):
    from . import space_axismeld_dock as dock
    from .space_axismeld_track_bar import visible_indices

    source = dock._animation_track_source(context)
    if (not source or dock._attribute_view(context) not in dock._anim_views or
            dock._current(context.area) != dock._CHANNEL or context.screen.is_animation_playing or
            context.window_manager.is_interface_locked or not context.preferences.edit.use_global_undo or
            not context.preferences.edit.undo_steps):
        return None
    obj = context.active_object
    data = obj.animation_data
    if not data or not data.use_nla or not data.nla_tracks:
        return None
    tracks = tuple(data.nla_tracks)
    visible = tuple(visible_indices(context))
    if len(set(visible)) != len(visible) or any(i < 0 or i >= len(tracks) for i in visible):
        return None
    selected = tuple(tracks[i] for i in visible if tracks[i].select)
    solo = tuple(t for t in tracks if t.is_solo)
    flags = tuple((dock._animation_track_token(source, i, t), t.active, t.select,
                   t.mute, t.lock, t.is_solo) for i, t in enumerate(tracks))
    token = sha256(repr((obj.name_full, visible, flags)).encode()).hexdigest()
    protected = _controlled(obj, data)
    plans = {}
    for action, (field, value, *_) in _COMMANDS.items():
        if field == 'is_solo':
            # The native setter affects the entire owner's solo state.
            if len(solo) != 1 or any(prop == field for _, prop in protected):
                continue
            targets = solo
        else:
            targets = selected
        changes = tuple(t for t in targets if getattr(t, field) != value)
        if changes and not any(t.is_property_readonly(field) or (t.as_pointer(), field) in protected
                               for t in changes):
            plans[action] = changes
    return token, len(selected), solo, plans


def draw_options(layout, context):
    from .space_axismeld_layout import _t

    try:
        state = _snapshot(context)
    except _ERRORS:
        state = None
    if state is None:
        layout.label(text=_t(context, 'Track controls unavailable', '当前无法调整轨道'),
                     icon='INFO', translate=False)
        return
    token, count, solo, plans = state
    layout.label(text=_t(context, f'Visible selected tracks: {count}', f'可见的已选轨道：{count}'),
                 translate=False)
    for action, (_, _, en, zh, icon) in _COMMANDS.items():
        label = _t(context, en, zh)
        if action == 'SOLO_OFF':
            layout.separator()
            if len(solo) == 1:
                label += f' · {context.active_object.name} / {solo[0].name}'
        row = layout.row()
        row.enabled = action in plans
        op = row.operator('anim.axismeld_track_batch', text=label, translate=False, icon=icon)
        op.action, op.token = action, token


class ANIM_OT_axismeld_track_batch(Operator):
    bl_idname = 'anim.axismeld_track_batch'
    bl_label = 'NLA Track Options'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((key, row[2], '') for key, row in _COMMANDS.items()),
                         options={'HIDDEN', 'SKIP_SAVE'})
    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        from .space_axismeld_layout import _t

        if properties.action == 'SOLO_OFF':
            return _t(context, 'Clear the active object’s only solo track, even if filtered out',
                      '关闭活动物体唯一的独奏轨道，即使该行已被筛选隐藏')
        return _t(context, 'Affect only visible selected NLA tracks on the active object',
                  '只调整活动物体上当前可见且已选中的 NLA 轨道')

    def execute(self, context):
        from .space_axismeld_layout import _t

        try:
            state = _snapshot(context)
        except _ERRORS:
            state = None
        if not state or state[0] != self.token or self.action not in state[3]:
            self.report({'WARNING'}, _t(context, 'Track state changed or is protected. Reopen Options.',
                                        '轨道状态已变化或受保护，请重新打开选项'))
            return {'CANCELLED'}
        field, value = _COMMANDS[self.action][:2]
        before = [(track, getattr(track, field)) for track in state[3][self.action]]
        try:
            for track, _ in before:
                setattr(track, field, value)
            if any(getattr(track, field) != value for track, _ in before):
                raise RuntimeError
        except _ERRORS:
            failed = False
            for track, old in reversed(before):
                try:
                    if getattr(track, field) != old:
                        setattr(track, field, old)
                    failed |= getattr(track, field) != old
                except _ERRORS:
                    failed = True
            if failed:
                self.report({'ERROR'}, _t(context, 'Could not restore every track. Undo this operation.',
                                          '未能恢复所有轨道，请撤销本次操作'))
                return {'FINISHED'}
            self.report({'WARNING'}, _t(context, 'Track changes cancelled', '已取消轨道修改'))
            return {'CANCELLED'}
        context.area.tag_redraw()
        return {'FINISHED'}


classes = (ANIM_OT_axismeld_track_batch,)
