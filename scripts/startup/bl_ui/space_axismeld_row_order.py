# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Route a local row drop to the display order or to one native NLA move."""

from hashlib import blake2s

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator

from .space_axismeld_layout import _t, is_maya_panel
from .space_axismeld_channel_host import is_common


def _anim_page(context):
    from .space_axismeld_dock import _anim_views, _attribute_view
    return _attribute_view(context) in _anim_views


def track_stamp(context, source, state, tracks, data):
    # A hidden row can change the blend stack too. Do not offer moving through a filter.
    if (not source or len(tracks) < 2 or not data.use_nla or state.show != 'ALL' or state.name or
            context.screen.is_animation_playing or context.window_manager.is_interface_locked or
            not _anim_page(context)):
        return ''
    rows = tuple((t.as_pointer(), t.name, t.lock, t.active, t.select, t.mute, t.is_solo)
                 for t in tracks)
    signature = (source, context.active_object.session_uid, state.reverse, state.right, rows)
    return blake2s(repr(signature).encode(), digest_size=16).hexdigest()


def _tracks(context):
    from .space_axismeld_dock import _animation_track_source
    from .space_axismeld_track_bar import _state
    source = _animation_track_source(context)
    data = context.active_object.animation_data if source else None
    if not data:
        return '', (), False
    tracks = data.nla_tracks[:]
    state = _state(context)
    return track_stamp(context, source, state, tracks, data), tracks, state.reverse


def _index(key, size):
    if key and len(key) <= 10 and key.isascii() and key.isdecimal():
        value = int(key)
        if 0 <= value < size and str(value) == key:
            return value
    return -1


def _move_track(operator, context):
    stamp, tracks, reverse = _tracks(context)
    if not stamp or stamp != operator.stamp:
        return {'CANCELLED'}
    i = _index(operator.source, len(tracks))
    j = _index(operator.target, len(tracks))
    if min(i, j) < 0 or i == j:
        return {'CANCELLED'}
    if any(tracks[k].lock for k in range(min(i, j), max(i, j) + 1)):
        operator.report({'WARNING'}, _t(context, 'Cannot move across a locked track', '不能跨过锁定的轨道'))
        return {'CANCELLED'}
    move = bpy.ops.anim.axismeld_track_move
    if not move.poll():
        return {'CANCELLED'}
    # Top-to-bottom is last-to-first by default. Pass original list indices.
    return move('EXEC_DEFAULT', True, obj_uid=str(context.active_object.session_uid),
                source_index=i, target_index=j, after=operator.before != reverse,
                source_name=tracks[i].name, target_name=tracks[j].name)


class OUTLINER_OT_axismeld_row_reorder(Operator):
    bl_idname = 'outliner.axismeld_row_reorder'
    bl_label = 'Move Layer'
    # Display changes are view-only. Native ANIM_OT_axismeld_track_move owns the undo step.
    bl_options = {'INTERNAL'}

    kind: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    hint: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    before: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        if properties.kind == 'TRACK':
            return _t(context, 'Change NLA blending order. Middle-drag a track name to reorder',
                      '改变 NLA 混合顺序。也可以中键拖动轨道名称')
        if properties.hint == 'ALPHA':
            return _t(context, 'Alphabetical sorting is on. Choose Options → Manual Order to drag',
                      '当前按名称排序。请选择选项 → 手动顺序后拖动')
        if properties.hint == 'SINGLE':
            return _t(context, 'Drag requires two visible sibling rows', '至少需要两个可见的同级集合行才能拖动')
        return _t(context, 'Left- or middle-drag onto a sibling row to change display order in this view',
                  '用左键或中键拖到同级集合行，仅更改本视图的显示顺序')

    @classmethod
    def poll(cls, context):
        if not context.area or not context.region or context.window_manager.is_interface_locked:
            return False
        return is_maya_panel(context) and (
            (context.area.type == 'VIEW_3D' and context.region.type == 'UI') or
            (is_common(context.area) and context.region.type == 'WINDOW'))

    def execute(self, context):
        if (not self.stamp or self.source == self.target or
                not self.properties.is_property_set('before')):
            return {'CANCELLED'}
        animation = _anim_page(context)
        if self.kind == 'TRACK' and animation and not is_common(context.area):
            return _move_track(self, context)
        if self.kind == 'LAYER' and not animation:
            from .space_axismeld_layer_bar import reorder
            return reorder(context, self.source, self.target, self.stamp, self.before)
        return {'CANCELLED'}


def draw_moves(layout, context):
    stamp, tracks, reverse = _tracks(context)
    current = next((i for i, t in enumerate(tracks) if t.active), -1)
    layout.separator()
    for up, en, zh, icon in ((True, 'Move Active Track Up', '上移当前轨道', 'TRIA_UP'),
                             (False, 'Move Active Track Down', '下移当前轨道', 'TRIA_DOWN')):
        target = current + (1 if up != reverse else -1)
        row = layout.row()
        row.enabled = bool(stamp and current >= 0 and 0 <= target < len(tracks) and
                           not tracks[current].lock and not tracks[target].lock)
        row.operator_context = 'EXEC_DEFAULT'
        op = row.operator('outliner.axismeld_row_reorder', text=_t(context, en, zh), translate=False, icon=icon)
        op.kind, op.source, op.target = 'TRACK', str(current), str(target)
        op.before, op.stamp = up, stamp


classes = (OUTLINER_OT_axismeld_row_reorder,)
