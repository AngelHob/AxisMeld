# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native RGBA curves for an owner-checked vertex color node group.

The caller owns the group/action provenance token, scene time and undo boundary.
Only the four default_value channels of each supplied socket may exist.
"""

from functools import wraps
from math import isfinite
from struct import Struct
from typing import NamedTuple

import bpy
from bpy_extras.anim_utils import action_ensure_channelbag_for_slot


MAX_SOCKETS = 128
MAX_FRAMES = 4096
MAX_KEYS = 131072
_RGBA = Struct('=4f')
_COORDS = Struct('=6f')
_KEY_FIELDS = ('interpolation', 'easing', 'type', 'handle_left_type', 'handle_right_type',
               'back', 'amplitude', 'period', 'select_control_point', 'select_left_handle',
               'select_right_handle')


class Snapshot(NamedTuple):
    frames: tuple
    stamp: tuple


class _Error(ValueError):
    rollback_incomplete = False


def _error(en, zh):
    view = bpy.context.preferences.view
    return _Error(zh if view.use_translate_interface and view.language.startswith('zh') else en)


def _public(func):
    @wraps(func)
    def guarded(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except _Error:
            raise
        except Exception as exc:
            raise _error('Vertex color animation or its source is unavailable',
                         '顶点色动画或来源已失效') from exc
    return guarded


def capacity(socket_count):
    if type(socket_count) is not int or not 1 <= socket_count <= MAX_SOCKETS:
        raise _error('Use 1 to 128 color inputs', '颜色输入数须为 1 到 128')
    return min(MAX_FRAMES, MAX_KEYS // (4 * socket_count))


def _frame(value):
    if (type(value) not in {float, int} or not -1048574 <= value <= 1048574 or
            value != int(value)):
        raise _error('Use whole frames in the supported range', '请使用可用范围内的整数帧')
    return int(value)


def _rgba(value):
    if len(value) != 4 or not all(type(v) in {int, float} and isfinite(v) for v in value):
        raise _error('Expected finite RGBA values', '颜色须包含四个有限的 RGBA 数值')
    return _RGBA.unpack(_RGBA.pack(*value))


def _local(data):
    return (data.is_editable and not data.library and not data.override_library and
            not data.is_evaluated and not data.asset_data)


def _inputs(tree, sockets):
    capacity(len(sockets))
    if tree.bl_idname != 'GeometryNodeTree' or not _local(tree) or (
            tree.users - int(tree.use_fake_user) > 1):
        raise _error('Use an unshared local editable geometry node group', '请使用独占的本地可编辑几何节点组')
    paths = []
    for socket in sockets:
        if (socket.id_data != tree or socket.node.bl_idname != 'GeometryNodeIndexSwitch' or
                socket.bl_idname != 'NodeSocketColor' or socket.is_output or socket.is_linked or
                not socket.enabled or socket.is_property_readonly('default_value') or
                tree.path_resolve(socket.path_from_id()) != socket):
            raise _error('Expected unlinked Index Switch color inputs', '需要未连接的索引切换颜色输入')
        paths.append(socket.path_from_id('default_value'))
    if len(set(paths)) != len(paths):
        raise _error('Duplicate color input', '颜色输入重复')
    return tuple((path, i) for path in paths for i in range(4))


def _curves(tree, addresses):
    ad = tree.animation_data
    if not ad:
        return (), ()
    if (ad.drivers or ad.nla_tracks or ad.use_tweak_mode or ad.action_influence != 1.0 or
            ad.action_blend_type != 'REPLACE' or ad.action_extrapolation != 'HOLD'):
        raise _error('Unexpected drivers, NLA or action settings', '存在额外驱动、非线性动画或异常动作设置')
    action = ad.action
    if not action:
        return (ad.last_slot_identifier,), ()
    if (not _local(action) or action.users - int(action.use_fake_user) != 1 or
            len(action.slots) != 1 or action.slots[0] != ad.action_slot or
            ad.action_slot.target_id_type != tree.id_type or len(action.layers) != 1 or
            action.use_cyclic):
        raise _error('Expected an unshared local action with one slot', '需要独占、单槽的本地动作')
    layer = action.layers[0]
    strips = layer.strips
    if len(strips) != 1 or strips[0].type != 'KEYFRAME' or len(strips[0].channelbags) != 1:
        raise _error('Unexpected action strips', '动作片段结构不符')
    bag = strips[0].channelbags[0]
    if bag.slot_handle != ad.action_slot.handle or len(bag.fcurves) != len(addresses):
        raise _error('Missing or extra color channels', '颜色动画通道缺失或有多余通道')
    mapping = {(fc.data_path, fc.array_index): fc for fc in bag.fcurves}
    if mapping.keys() != set(addresses):
        raise _error('Unexpected color channel paths', '颜色动画路径不符')
    identity = (action.session_uid, action.as_pointer(), action.name, ad.action_slot.identifier,
                bag.slot_handle, bag.as_pointer(), layer.as_pointer(), strips[0].as_pointer())
    return identity, tuple(mapping[address] for address in addresses)


def _point(point, styles):
    co, left, right = tuple(point.co), tuple(point.handle_left), tuple(point.handle_right)
    if not all(map(isfinite, co + left + right + (point.back, point.amplitude, point.period))):
        raise _error('Non-finite key or handle', '关键帧或手柄数值无效')
    style = tuple(getattr(point, name) for name in _KEY_FIELDS)
    return _COORDS.pack(*co, *left, *right), styles.setdefault(style, style)


def _read(tree, sockets, frame):
    addresses = _inputs(tree, sockets)
    identity, curves = _curves(tree, addresses)
    frames = ()
    rows = []
    styles = {}
    limit = capacity(len(sockets))
    for fc in curves:
        group = fc.group
        if (fc.hide or fc.lock or fc.mute or not fc.is_valid or fc.driver or fc.sampled_points or
                fc.modifiers or (group and (group.lock or group.mute))):
            raise _error('A color curve is protected or has unsupported animation',
                         '颜色曲线已受保护或包含不支持的动画')
        if not 1 <= len(fc.keyframe_points) <= limit:
            raise _error('Empty color curve or key limit exceeded', '颜色曲线为空或超出关键帧容量')
        times = tuple(_frame(p.co[0]) for p in fc.keyframe_points)
        if (not frames and tuple(sorted(set(times))) != times) or (frames and frames != times):
            raise _error('All RGBA components must have matching distinct frames',
                         '所有 RGBA 分量必须具有相同且不重复的帧')
        frames = times
        rows.append((fc.as_pointer(), fc.data_path, fc.array_index, fc.extrapolation,
                     fc.auto_smoothing, fc.select, (group.as_pointer(), group.name) if group else None,
                     tuple(_point(p, styles) for p in fc.keyframe_points)))
    inputs = tuple((s.as_pointer(), s.identifier, s.path_from_id(), _rgba(s.default_value)) for s in sockets)
    stamp = (tree.session_uid, tree.as_pointer(), frame, inputs, identity, tuple(rows))
    return Snapshot(frames, stamp), addresses, curves


@_public
def inspect(tree, sockets, frame):
    """Read-only. The result holds no RNA references."""
    return _read(tree, tuple(sockets), _frame(frame))[0]


def _initialize(tree, action, addresses, values, frame):
    slot = action.slots.new(tree.id_type, tree.name)
    bag = action_ensure_channelbag_for_slot(action, slot)
    for (path, index), value in zip(addresses, values, strict=True):
        fc = bag.fcurves.new(path, index=index)
        fc.keyframe_points.insert(frame, value)
    ad = tree.animation_data_create()
    ad.action = action
    ad.action_slot = slot


def _restore_curve(fc, row):
    points = fc.keyframe_points
    saved = row[-1]
    if len(points) < len(saved):
        points.add(len(saved) - len(points))
    while len(points) > len(saved):
        points.remove(points[-1], fast=True)
    for point, (raw, fields) in zip(points, saved, strict=True):
        coords = _COORDS.unpack(raw)
        co, left, right = coords[:2], coords[2:4], coords[4:]
        for name, value in zip(_KEY_FIELDS, fields, strict=True):
            if getattr(point, name) != value:
                setattr(point, name, value)
        if tuple(point.co) != co:
            point.co = co
        if tuple(point.handle_left) != left:
            point.handle_left = left
        if tuple(point.handle_right) != right:
            point.handle_right = right
    if fc.select != row[5]:
        fc.select = row[5]
    # The saved coordinates are already ordered. update() would recompute handles.


def _rollback(tree, sockets, frame, before, touched, created):
    complete = True
    if created is not None:
        try:
            ad = tree.animation_data
            previous = before.stamp[4]
            if ad and ad.action == created:
                ad.action = None
            if ad and not ad.action:
                if previous:
                    ad.last_slot_identifier = previous[0]
                elif not ad.drivers and not ad.nla_tracks:
                    tree.animation_data_clear()
            if not created.users:
                bpy.data.actions.remove(created, do_unlink=False)
            else:
                complete = False
        except Exception:
            complete = False
    for fc, row in reversed(touched):
        try:
            _restore_curve(fc, row)
        except Exception:
            complete = False
    for socket, (_, _, _, rgba) in zip(sockets, before.stamp[3]):
        try:
            if tuple(socket.default_value) != rgba:
                socket.default_value = rgba
        except Exception:
            complete = False
    try:
        tree.update_tag()
        return complete and inspect(tree, sockets, frame) == before
    except Exception:
        return False


def _edit(tree, sockets, frame, colors):
    before, addresses, curves = _read(tree, sockets, frame)
    frames = before.frames
    index = frames.index(frame) if frame in frames else None
    deleting = colors is None
    if deleting:
        if index is None or len(frames) < 2:
            raise _error('Select a keyed frame and keep at least one frame',
                         '请选择有键的帧，并保留至少一帧')
        expected = frames[:index] + frames[index + 1:]
    else:
        if len(colors) != len(sockets):
            raise _error('Supply one RGBA color per input', '每个输入需要一个 RGBA 颜色')
        if index is None and len(frames) >= capacity(len(sockets)):
            raise _error('No capacity for another color frame', '已达到颜色动画帧容量上限')
        values = tuple(v for rgba in colors for v in _rgba(rgba))
        expected = frames if index is not None else tuple(sorted((*frames, frame)))

    created = None
    touched = []
    try:
        if not curves:
            created = bpy.data.actions.new('Vertex Colors')
            _initialize(tree, created, addresses, values, frame)
        else:
            for component, fc in enumerate(curves):
                touched.append((fc, before.stamp[-1][component]))
                points = fc.keyframe_points
                if deleting:
                    points.remove(points[index])
                elif index is None:
                    points.insert(frame, values[component])
                elif points[index].co[1] != values[component]:
                    # co_ui moves both existing handles with the point and keeps its key type.
                    points[index].co_ui = (frame, values[component])
                    fc.update()
            if deleting:
                values = tuple(fc.evaluate(frame) for fc in curves)
        for i, socket in enumerate(sockets):
            rgba = _rgba(values[i * 4:i * 4 + 4])
            if tuple(socket.default_value) != rgba:
                socket.default_value = rgba
            if tuple(socket.default_value) != rgba:
                raise _error('Cannot store this color', '无法保存此颜色')
        tree.update_tag()
        after = inspect(tree, sockets, frame)
        position = None if deleting else expected.index(frame)
        if after.frames != expected or (not deleting and any(
                _COORDS.unpack(row[-1][position][0])[1] != value
                for row, value in zip(after.stamp[-1], values, strict=True))):
            raise _error('Color key update was incomplete', '颜色关键帧更新不完整')
        return after
    except Exception as exc:
        if not _rollback(tree, sockets, frame, before, touched, created):
            error = _error('Color key rollback was incomplete. Undo this change.',
                           '颜色关键帧未能完整恢复，请撤销本次操作。')
            error.rollback_incomplete = True
            raise error from exc
        if isinstance(exc, _Error):
            raise
        raise _error('Unable to update color keys. Previous values restored.',
                     '无法更新颜色关键帧，已恢复原值。') from exc


@_public
def put(tree, sockets, frame, colors):
    """Insert or replace every component at one integer frame."""
    return _edit(tree, tuple(sockets), _frame(frame), tuple(colors))


@_public
def remove(tree, sockets, frame):
    """Remove one complete frame, keeping the existing action and slot."""
    return _edit(tree, tuple(sockets), _frame(frame), None)
