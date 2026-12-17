# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use native pose selection sets on the active rig. The caller owns undo."""
from collections import Counter
from hashlib import sha256

from . import set_management as sets, set_membership


_epoch = 0


def invalidate(*_args):
    global _epoch
    _epoch += 1


def _require(value, reason='MISSING'):
    if not value:
        raise sets.SetError(reason)


def _arm(context):
    arm = context.object
    _require(context.mode == 'POSE' and arm and arm.type == 'ARMATURE' and arm.mode == 'POSE')
    return arm


def multiple(context):
    """Native name-based selection can cross rigs only in multi-object pose mode."""
    return len(getattr(context, 'objects_in_mode', ()) or ()) > 1


def writable(context):
    arm = _arm(context)
    return all(sets.writable(owner) for owner in (context.scene, arm, arm.data))


def native_quick(context, *, create):
    """Keep the native shortcut where it respects the active rig and its lock flags."""
    if multiple(context):
        return False
    arm = getattr(context, 'object', None)
    if not arm:
        return True  # No pose owner. Let the native poll disable its entry.
    if not writable(context) or arm.data.users > 1:
        return False
    if create:
        return not any(pb.bone.hide_select for pb in context.selected_pose_bones_from_active_object or ())
    labels = set()
    for group in arm.selection_sets:
        if not group.name or group.name in labels:
            return False
        labels.add(group.name)
        names = group.bone_ids.keys()
        if len(set(names)) != len(names):
            return False
        for name in names:
            bone = arm.data.bones.get(name)
            if not bone or bone.hide_select:
                return False
    return True


def _digest(*parts):
    return sha256(repr(parts).encode('utf8')).hexdigest()


def signature(context):
    arm = _arm(context)
    return _digest(_epoch, context.scene.session_uid, context.view_layer.as_pointer(),
                   arm.session_uid, arm.data.session_uid)


def _token(source, index, group):
    return _digest(source, index, group.as_pointer(), group.name, tuple(group.bone_ids.keys()))


def rows(context):
    source = signature(context)
    groups = context.object.selection_sets
    counts = Counter(group.name for group in groups)
    reserved = set(counts)
    result = []
    for index, group in enumerate(groups):
        label = group.name or '(Unnamed)'
        if not group.name or counts[group.name] > 1:
            suffix = f'  ·  #{index + 1}'
            label += suffix
            while label in reserved:
                label += suffix
            reserved.add(label)
        result.append((_token(source, index, group), label, 'BONE'))
    return result


def _find(context, token):
    source = signature(context)
    for index, group in enumerate(context.object.selection_sets):
        if token == _token(source, index, group):
            return index, group
    raise sets.SetError('MISSING')


def raw_name(context, token):
    return _find(context, token)[1].name


def _visible(context):
    return {pb.name: pb for pb in context.visible_pose_bones or ()
            if pb.id_data == context.object and not pb.hide and not pb.bone.hide_select}


def _members(context, token, group, *, strict=True):
    names = group.bone_ids.keys()
    counts = Counter(names)
    bones = context.object.data.bones
    for name in names:
        bone = bones.get(name)
        if strict:
            _require(counts[name] == 1, 'AMBIGUOUS')
            _require(bone, 'INCOMPLETE')
        key = _digest(token, name, bone.as_pointer()) if bone and counts[name] == 1 else ''
        yield name, key


def details(context, token):
    _, group = _find(context, token)
    visible = _visible(context)
    return tuple((name, 'BONE', 1, int(not key or name not in visible), key)
                 for name, key in _members(context, token, group, strict=False))


def editable(context, token):
    try:
        _, group = _find(context, token)
        return writable(context) and all(key for _, key in _members(context, token, group))
    except sets.SetError:
        return False


def _member(names, member):
    _require(member)
    for name, key in names.items():
        if key == member:
            return name
    raise sets.SetError('MISSING')


def recall(context, token, *, member=''):
    """Add visible targets to the selection and return the skipped count."""
    import bpy
    index, group = _find(context, token)
    names = dict(_members(context, token, group))
    wanted = (_member(names, member),) if member else tuple(names)
    visible = _visible(context)
    targets = [visible[name] for name in wanted if name in visible]
    _require(targets, 'UNAVAILABLE')
    arm = context.object
    _require(0 <= arm.active_selection_set < len(arm.selection_sets))
    # The native operator matches by name across *all* pose objects by default.
    with context.temp_override(visible_pose_bones=targets):
        result = bpy.ops.pose.selection_set_select('EXEC_DEFAULT', False, selection_set_index=index)
        _require(result == {'FINISHED'}, 'UNAVAILABLE')
    return len(wanted) - len(targets)


def _selected(context):
    visible = _visible(context)
    return tuple(pb.name for pb in context.selected_pose_bones_from_active_object or ()
                 if pb.id_data == context.object and pb.name in visible)


def _append(group, names):
    entries = group.bone_ids
    start = len(entries)
    try:
        for name in names:
            entries.add().name = name
    except Exception:
        while len(entries) > start:
            entries.remove(len(entries) - 1)
        raise


def _create(context, name):
    import bpy
    arm = context.object
    groups = arm.selection_sets
    if name != '':
        name = sets.unique_name(enumerate(groups.keys()), name)
    chosen = _selected(context)
    _require(chosen or not context.selected_pose_bones, 'EMPTY')
    previous, index = arm.active_selection_set, len(groups)
    try:
        _require(bpy.ops.pose.selection_set_add('EXEC_DEFAULT', False) == {'FINISHED'}, 'UNAVAILABLE')
        group = groups[index]
        if name:
            group.name = name
        _append(group, chosen)
        return _token(signature(context), index, group)
    except Exception:
        if len(groups) == index + 1:
            groups.remove(index)
        raise
    finally:
        arm.active_selection_set = previous if index else 0


def edit(context, action, *, token='', name=''):
    """Return the current group token, unchanged on a no-op and empty after deletion."""
    _require(writable(context), 'READ_ONLY')
    if action == 'CREATE':
        return _create(context, name)
    index, group = _find(context, token)
    arm = context.object
    groups = arm.selection_sets
    if action == 'DELETE':
        previous = arm.active_selection_set
        groups.remove(index)
        arm.active_selection_set = max(0, min(previous - int(index < previous), len(groups) - 1))
        return ''
    if action == 'RENAME':
        name = sets.validate_name(name)
        if name == group.name:
            return token
        group.name = sets.unique_name(enumerate(groups.keys()), name)
    else:
        _require(action in {'ADD', 'REMOVE'}, 'DATA')
        names = dict(_members(context, token, group))
        chosen = _selected(context)
        _require(chosen, 'EMPTY')
        updated = sets.combine(names, chosen, action)
        if updated == tuple(names):
            return token
        _require(updated, 'LAST')
        if action == 'ADD':
            _append(group, updated[len(names):])
        else:
            keep = set(updated)
            for i, old in reversed(tuple(enumerate(names))):
                if old not in keep:
                    group.bone_ids.remove(i)
    return _token(signature(context), index, group)


def prepare(context, token, member):
    _, group = _find(context, token)
    name = _member(dict(_members(context, token, group)), member)
    return set_membership.prepare(context, group, context.object.data.bones[name], 'BONE')


def apply(context, token, member, plan):
    _require(prepare(context, token, member) == plan)
    index, group = _find(context, token)
    result = set_membership.apply(context, plan)
    return set_membership.Result(_token(signature(context), index, group), result.count, result.warning)
