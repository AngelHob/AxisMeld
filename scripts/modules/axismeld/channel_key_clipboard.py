# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Whole transform rows in the Channel Box. The Graph Editor's point selection is independent."""

from dataclasses import dataclass, field
from itertools import count
from hashlib import sha256
from math import isfinite

import bpy
from bpy_extras.anim_utils import action_ensure_channelbag_for_slot

from . import channel_actions, channel_key_insert as timeline, channel_mute, keyframe_records
from .custom_axis import text

# Use the same edit budget as vertex_key_curves, including the keys that may need restoring.
_MAX_KEYS = 131072
_clip = None
_serial = count(1)


@dataclass(frozen=True)
class _Clip:
    rows: tuple
    span: tuple
    rotation: str
    source: str
    serial: int = field(default_factory=lambda: next(_serial))


@dataclass
class Plan:
    operation: str
    signature: str
    clip: _Clip
    edits: list
    frame: float
    objects: int
    labels: tuple
    count: int
    shifted: int
    new_actions: int


class Refused(ValueError):
    pass


class PartialRestore(RuntimeError):
    pass


def reset():
    global _clip
    _clip = None


def has_clip():
    return _clip is not None


def _reject(context, en, zh):
    raise Refused(text(context, en, zh))


def _slot(context, owner):
    # Only a genuinely unanimated local ID may receive a new action.
    ad = owner.animation_data
    if (not owner.is_editable or owner.library or owner.override_library or owner.is_evaluated or
            tuple(owner.users_scene) != (context.scene,) or
            (owner.type == 'ARMATURE' and (owner.data.library or owner.data.override_library)) or
            (ad and (ad.nla_tracks or ad.use_tweak_mode or ad.action_influence != 1 or
                     ad.action_blend_type != 'REPLACE' or ad.action_extrapolation != 'HOLD'))):
        _reject(context, 'Use local objects without NLA or action blending.',
                '请使用本地物体，且不含非线性动画轨道或动作混合。')
    if not ad or not ad.action:
        return None, (ad.as_pointer(), ad.last_slot_identifier) if ad else ()
    bag = channel_mute._active_action(owner, context.scene)
    action = ad.action
    if not bag or action.asset_data or action.use_cyclic or not ad.action_slot:
        _reject(context, 'Use an unshared, editable, non-cyclic action with one keyframe strip.',
                '请使用未共享、可编辑、非循环且只有一个关键帧片段的动作。')
    return bag, (action.session_uid, ad.action_slot.as_pointer(), bag.as_pointer())


def _eligible(context, target, field, fc, group):
    path, axis = field
    lock, index = channel_actions.lock_field(*field)
    if (getattr(target, lock)[index] or channel_actions._readonly(target, path, axis) or
            (path == 'location' and hasattr(target, 'bone') and target.bone.use_connect) or
            (group and (group.lock or group.mute)) or
            (fc and (fc.lock or fc.mute or not fc.is_valid or fc.sampled_points or fc.modifiers))):
        _reject(context, 'A channel is locked, driven, muted, sampled, invalid or modified.',
                '存在锁定、驱动、静音、已采样、无效或含修改器的通道。')


def _targets(context, active, paste):
    if (context.mode not in {'OBJECT', 'POSE'} or not active or context.screen.is_animation_playing or
            context.window_manager.is_interface_locked or bpy.app.is_job_running('RENDER') or
            not context.scene.is_editable or context.scene.is_nla_tweakmode or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps):
        _reject(context, 'Stop playback and rendering, enable Global Undo, and select an object or pose bone.',
                '请停止播放和渲染，启用全局撤销并选择物体或姿态骨骼。')
    if context.mode == 'POSE':
        targets = tuple(context.selected_pose_bones or ())
        if any(t.id_data != context.active_object for t in targets):
            _reject(context, 'Use selected bones in one armature.', '请选择同一骨架中的骨骼。')
    else:
        targets = tuple(context.selected_objects or ())
    if active not in targets:
        _reject(context, 'Select the active item.', '请选中活动项。')
    if not paste:
        return (active,)
    return tuple(sorted(targets, key=lambda t: (channel_actions._owner(t).session_uid, t.name)))


def _stamp(h, value):
    h.update(repr(value).encode('utf-8'))
    h.update(b'\0')


def _extent(context, records):
    try:
        return timeline.bounds(records)
    except ValueError:
        _reject(context, 'Check key ranges, values and the spacing between keys.',
                '请检查关键帧的范围、数值和相邻时间间隔。')


def _insert(context, source, before, frame, value, connect):
    try:
        return timeline.insert(source, before, _clip.span, frame, value, connect=connect)
    except ValueError as error:
        if str(error) == 'Pasting would merge or reorder keyframes':
            _reject(context, 'A key occupies the insertion time or would overlap. Choose another frame.',
                    '粘贴位置已有关键帧或会造成重叠，请换一帧。')
        _reject(context, 'A shifted key or handle would be out of range.',
                '平移后的关键帧或手柄超出范围。')


def plan(context, active, mask, operation, *, connect=True):
    """Transient RNA references are valid only during the current invoke or execute."""
    paste = operation == 'PASTE'
    if operation not in {'COPY', 'CUT', 'DELETE', 'PASTE'} or not mask or (paste and not _clip):
        _reject(context, 'Select channels and copy keys before pasting.', '请先选择通道，粘贴前需复制关键帧。')
    targets = _targets(context, active, paste)
    fields = channel_actions.fields(active, mask)
    if any(path not in {'location', 'rotation_euler', 'scale'} for path, _ in fields):
        _reject(context, 'Choose translation, Euler rotation or scale rows.', '请选择平移、欧拉旋转或缩放行。')
    rotation = active.rotation_mode if any(p == 'rotation_euler' for p, _ in fields) else ''
    copied = dict(_clip.rows) if paste else {}
    if paste and (any(f not in copied for f in fields) or (rotation and rotation != _clip.rotation)):
        _reject(context, 'Match the copied channels, axes and Euler order.',
                '请选择与已复制通道相同的属性、轴和欧拉顺序。')
    frame = context.scene.frame_current + context.scene.frame_subframe
    digest = sha256()
    _stamp(digest, (operation, fields, frame, rotation, _clip.serial if paste else None))
    edits, rows, limits = [], [], []
    owners, new = {}, set()
    total = count = shifted = 0
    for target in targets:
        owner = channel_actions._owner(target)
        if rotation and target.rotation_mode != rotation:
            _reject(context, 'Match Euler rotation orders on all targets.', '所有目标须使用相同的欧拉旋转顺序。')
        if owner not in owners:
            bag, stamp = _slot(context, owner)
            owners[owner] = bag
            _stamp(digest, (owner.session_uid, owner.name, stamp))
        bag = owners[owner]
        _stamp(digest, (target.name, target.as_pointer(), target.rotation_mode))
        for field in fields:
            path, axis = field
            address = target.path_from_id(path) if owner != target else path
            fc = bag.fcurves.find(address, index=axis) if bag else None
            if not paste and not (fc and (fc.keyframe_points or fc.sampled_points or fc.modifiers)):
                continue
            group_name = target.name if target != owner else 'Object Transforms'
            group = fc.group if fc else (bag.groups.get(group_name) if bag else None)
            _eligible(context, target, field, fc, group)
            total += (len(fc.keyframe_points) if fc else 0) + (len(copied[field][0]) if paste else 0)
            if total > _MAX_KEYS:
                _reject(context, 'Edit fewer channels at once (131072 keys including the destination).',
                        '请分批编辑，含目标在内每次最多 131072 个关键帧。')
            try:
                before = keyframe_records.read(fc) if fc else ()
            except keyframe_records.NonFiniteKey:
                _reject(context, 'A key or handle is not finite.', '存在非有限的关键帧或手柄数值。')
            _stamp(digest, (field, address, group.name if group else None,
                            (fc.as_pointer(), fc.extrapolation, fc.auto_smoothing) if fc else None))
            for raw, style in before:
                digest.update(raw)
                _stamp(digest, style)
            if paste:
                source, extrapolation, smoothing = copied[field]
                value = fc.evaluate(frame) if before else getattr(target, path)[axis]
                if not isfinite(value):
                    _reject(context, 'Invalid destination channel value.', '目标通道值无效。')
                _stamp(digest, value)
                after = _insert(context, source, before, frame, value, connect)
                count += len(source)
                if _clip.span[1] > _clip.span[0]:
                    shifted += sum(keyframe_records.COORDS.unpack(raw)[0] > frame for raw, _ in before)
                if bag is None:
                    new.add(owner)
            else:
                extrapolation, smoothing = fc.extrapolation, fc.auto_smoothing
                limits.append(_extent(context, before))
                rows.append((field, (before, extrapolation, smoothing)))
                count += len(before)
                after = ()
            edits.append((owner, bag, address, axis, group_name if group or not bag else '',
                          fc, before, after, extrapolation, smoothing))
    if not edits:
        _reject(context, 'The selected rows have no keys on the active item.', '活动项的所选通道没有关键帧。')
    if paste:
        clip, labels = _clip, fields
    else:
        span = min(v[0] for v in limits), max(v[1] for v in limits)
        clip = _Clip(tuple(rows), span, rotation, active.name)
        labels = tuple(row[0] for row in rows)
    return Plan(operation, digest.hexdigest(), clip, edits, frame, len(targets), labels,
                count, shifted, len(new))


def _uncreate(owner, action, state):
    ad = owner.animation_data
    if ad and ad.action == action:
        ad.action = None
    if ad and not ad.action:
        if state is not None:
            ad.last_slot_identifier = state
        elif not ad.drivers and not ad.nla_tracks:
            owner.animation_data_clear()
    if action.users:
        raise RuntimeError('Action acquired another user')
    bpy.data.actions.remove(action, do_unlink=False)


def _restore(curve, records, selected):
    keyframe_records.write(curve, records)
    if keyframe_records.read(curve) != records:
        raise RuntimeError('Channel could not be restored')
    if curve.select != selected:
        curve.select = selected


def _tag(owners):
    for owner in owners:
        ad = owner.animation_data
        if ad and ad.action:
            ad.action.update_tag()
        owner.update_tag(refresh={'OBJECT', 'TIME'})


def apply(plan):
    """Commit after the final confirmation. Keep the previous clipboard on any failure."""
    global _clip
    if plan.operation == 'COPY':
        _clip = plan.clip
        return
    rollback, created, owners = [], {}, set()
    try:
        for owner, bag, address, axis, group_name, fc, before, after, ext, smoothing in plan.edits:
            owners.add(owner)
            if bag is None:
                if owner not in created:
                    ad = owner.animation_data
                    old = ad.last_slot_identifier if ad else None
                    action = bpy.data.actions.new(owner.name + 'Action')
                    rollback.append((_uncreate, (owner, action, old)))
                    slot = action.slots.new(owner.id_type, owner.name)
                    created[owner] = action_ensure_channelbag_for_slot(action, slot)
                    ad = owner.animation_data_create()
                    ad.action = action
                    ad.action_slot = slot
                bag = created[owner]
            if fc is None:
                fc = bag.fcurves.new(address, index=axis, group_name=group_name)
                if owner not in created:
                    rollback.append((bag.fcurves.remove, (fc,)))
                fc.extrapolation, fc.auto_smoothing = ext, smoothing
                fc.select = False
            else:
                rollback.append((_restore, (fc, before, fc.select)))
            keyframe_records.write(fc, after)
            if keyframe_records.read(fc) != after:
                raise RuntimeError('Channel could not be stored exactly')
        _tag(owners)
    except Exception as error:
        complete = True
        for callback, args in reversed(rollback):
            try:
                callback(*args)
            except Exception:
                complete = False
        try:
            _tag(owners)
        except Exception:
            complete = False
        if not complete:
            raise PartialRestore from error
        raise
    if plan.operation == 'CUT':
        _clip = plan.clip
