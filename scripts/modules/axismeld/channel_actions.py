# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object and pose transform rows for the AxisMeld Channel Box. No scene state is cached."""

from dataclasses import dataclass


COMPONENT_MODES = frozenset({'EDIT_MESH', 'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_LATTICE'})


@dataclass
class Result:
    changed: int = 0
    skipped: int = 0
    failed_keys: int = 0
    untagged_keys: int = 0
    unsupported_locks: int = 0
    grouped_rotation: int = 0
    unkeyable: int = 0
    shared_nla: int = 0
    shared_constraint: int = 0


def rotation_path(obj):
    return {'QUATERNION': 'rotation_quaternion', 'AXIS_ANGLE': 'rotation_axis_angle'}.get(
        obj.rotation_mode, 'rotation_euler')


def rows(obj):
    rotation = rotation_path(obj)
    size = 3 if rotation == 'rotation_euler' else 4
    return tuple((path, index)
                 for path, length in (('location', 3), (rotation, size), ('scale', 3))
                 for index in range(length))


def deselect_rows(mask, anchor, removed):
    """Keep the next range anchored to a row that is still selected."""
    remaining = mask & ~removed
    if anchor < 0 or not remaining & (1 << anchor):
        anchor = (remaining & -remaining).bit_length() - 1
    return remaining, anchor


def select(mask, anchor, row, *, shift=False, ctrl=False):
    """Return a mask of selected rows and the anchor for the next range."""
    bit = 1 << row
    if shift and anchor >= 0:
        first, last = sorted((anchor, row))
        span = (1 << (last + 1)) - (1 << first)
        return (mask | span if ctrl else span), anchor
    if ctrl and mask & bit:
        return deselect_rows(mask, anchor, bit)
    return (mask | bit if ctrl else bit), row


def fields(obj, mask):
    return tuple(field for row, field in enumerate(rows(obj)) if mask & (1 << row))


def snapshot(obj, mask):
    return {(path, index): getattr(obj, path)[index] for path, index in fields(obj, mask)}


def lock_field(path, index):
    if path == 'location':
        return 'lock_location', index
    if path == 'scale':
        return 'lock_scale', index
    if path != 'rotation_euler':
        if index == 0:
            return 'lock_rotation_w', None
        index -= 1
    return 'lock_rotation', index


def _owner(obj):
    return obj.id_data if hasattr(obj, 'bone') else obj


def _readonly(obj, path, index):
    # Check drivers directly. An Action can hide a driver in a regular F-curve lookup.
    data = _owner(obj).animation_data
    if data and hasattr(obj, 'bone'):
        return obj.is_property_readonly(path) or bool(data.drivers.find(obj.path_from_id(path), index=index or 0))
    return (obj.is_property_readonly(path) or
            bool(data and data.drivers.find(path, index=index or 0)))


def _shared_constraint_slot(owner, data):
    # Slot.users() counts an armature only once, even if its unselected bones
    # also reference this slot. Muting a constraint does not drop the reference.
    def references_slot(target):
        return any(c.type == 'ACTION' and c.action == data.action and c.action_slot == data.action_slot
                   for c in getattr(target, 'constraints', ()))

    pose = getattr(owner, 'pose', None)
    return references_slot(owner) or bool(pose and any(references_slot(b) for b in pose.bones))


def _shared_nla_slot(data):
    # Slot.users() counts distinct IDs, not references from strips on the same ID.
    if not data or not data.action or not data.action_slot:
        return False
    # Tweak mode parks the main action outside the strip list until exit.
    if (data.use_tweak_mode and data.action_tweak_storage == data.action and
            data.action_slot_handle_tweak_storage == data.action_slot_handle):
        return True

    def clips(strips):
        for strip in strips:
            if strip.type == 'META':
                yield from clips(strip.strips)
            elif strip.type == 'CLIP':
                yield strip

    # In tweak mode the edited strip itself is expected to reference this slot.
    allowed = int(data.use_tweak_mode)
    for track in data.nla_tracks:
        for strip in clips(track.strips):
            if strip.action == data.action and strip.action_slot == data.action_slot:
                if not allowed:
                    return True
                allowed -= 1
    return False


def _protected_curves(obj, keying, pose_curves):
    """Return protected channels and additional channels that cannot accept keys."""
    data = _owner(obj).animation_data
    if not data or not data.action:
        return set(), set()
    if not data.action.is_editable or (data.action_slot and len(data.action_slot.users()) > 1):
        return None, set()
    from bpy_extras.anim_utils import action_get_channelbag_for_slot
    bag = action_get_channelbag_for_slot(data.action, data.action_slot)
    if not bag:
        return set(), set()
    protected = set()
    unkeyable = set()
    # default_channel_group_for_path() assigns new object transforms to this group.
    # A failed insert can otherwise leave an empty curve inside the locked group.
    pose = hasattr(obj, 'bone')
    group = bag.groups.get(obj.name if pose else 'Object Transforms') if keying else None
    missing = set(rows(obj)) if group and group.lock else set()
    if pose:
        # All selected bones share an action slot. Index once per command, splitting
        # at the final dot so quoted names containing dots remain intact.
        owner = obj.id_data
        if owner not in pose_curves:
            by_path = pose_curves[owner] = {}
            for fc in bag.fcurves:
                prefix, _, path = fc.data_path.rpartition('.')
                by_path.setdefault(prefix, []).append((path, fc))
        curves = pose_curves[owner].get(obj.path_from_id(), ())
    else:
        curves = ((fc.data_path, fc) for fc in bag.fcurves)
    for path, fc in curves:
        field = path, fc.array_index
        missing.discard(field)
        if fc.lock or (fc.group and fc.group.lock):
            protected.add(field)
        elif keying and fc.sampled_points:
            unkeyable.add(field)
    unkeyable.update(missing)
    return protected, unkeyable


def _partial_nla_rotation(obj, channels, protected):
    # BKE_animsys_nla_remap_keyframe_values can expand a single quaternion key
    # into four keys in tweak mode, Combine, and partial-influence Replace.
    data = _owner(obj).animation_data
    if not (obj.rotation_mode == 'QUATERNION' and data and data.use_nla and data.nla_tracks):
        return False
    if not (data.use_tweak_mode or data.action_blend_type == 'COMBINE' or
            (data.action_blend_type == 'REPLACE' and data.action_influence != 1.0)):
        return False
    path = 'rotation_quaternion'
    return (obj.lock_rotation_w or any(obj.lock_rotation) or
            any((path, i) not in channels or (path, i) in protected or _readonly(obj, path, i) for i in range(4)))


def _breakdown_target(obj, path, index, frame):
    """Return the existing same-frame key, or reject a nearby key that Blender would replace."""
    from bisect import bisect_left
    from struct import pack, unpack
    from bpy_extras.anim_utils import action_get_channelbag_for_slot

    owner = _owner(obj)
    data = owner.animation_data
    if not data:
        return True, None
    if data.use_tweak_mode or data.nla_tracks:
        return False, None
    if not data.action:
        return True, None
    action = data.action
    if (action.library or action.override_library or action.users - int(action.use_fake_user) != 1 or
            len(action.layers) > 1 or (action.layers and len(action.layers[0].strips) > 1)):
        return False, None
    bag = action_get_channelbag_for_slot(action, data.action_slot) if data.action_slot else None
    if not bag:
        return True, None
    key_path = obj.path_from_id(path) if owner != obj else path
    curve = bag.fcurves.find(key_path, index=index)
    if not curve:
        return True, None
    # The key insertion API works at single precision with BEZT_BINARYSEARCH_THRESH.
    t = unpack('f', pack('f', frame))[0]
    keys = curve.keyframe_points
    i = bisect_left(keys, t, key=lambda point: point.co[0])
    existing = None
    for j in range(max(0, i - 1), min(len(keys), i + 2)):
        x = keys[j].co[0]
        if x == t and existing is None:
            existing = j
        elif abs(x - t) <= 0.01:
            return False, None
    return True, (curve, existing) if existing is not None else None


def apply_selected(context, operation, channels, *, preview=None):
    """Apply the channel menu's keying policy. None means an incompatible active keying set."""
    from bpy_extras.anim_utils import AutoKeying
    if context.mode == 'POSE':
        targets = context.selected_pose_bones_from_active_object or ()
        if context.active_pose_bone not in targets:
            return Result()
    elif context.mode == 'OBJECT':
        targets = context.selected_editable_objects
    elif operation == 'OFFSET' and context.mode in COMPONENT_MODES:
        # The transform rows below Component Transform belong to the active object,
        # never to the other objects participating in a multi-object edit.
        active = context.active_object
        if not active or not active.is_editable or context.edit_object != active:
            return Result()
        targets = (active,)
    else:
        return Result()
    options = None
    if operation in {'KEY', 'KEY_ALL', 'BREAKDOWN', 'BREAKDOWN_ALL'}:
        options = AutoKeying.keying_options(context)
    elif operation in {'PASTE', 'RESET', 'OFFSET'}:
        try:
            options = AutoKeying.autokeying_options(context)
        except RuntimeError:
            return None
    return apply(targets, operation, channels, options=options, preview=preview,
                 frame=context.scene.frame_current + context.scene.frame_subframe)


def apply(objects, operation, channels, *, frame=0, options=None, preview=None):
    """Apply one undoable UI action. Return counts of changes and protected/failed fields.

    Paste and offset channels map (property, component) to scalar values. For an
    offset preview, collect editable starting values without assigning or keying.
    """
    breakdown = operation in {'BREAKDOWN', 'BREAKDOWN_ALL'}
    all_transforms = operation in {'KEY_ALL', 'BREAKDOWN_ALL'}
    if breakdown:
        # Always allow tagging an existing same-time key, even with Only Insert Needed.
        options = (options or set()) - {'INSERTKEY_NEEDED', 'INSERTKEY_CYCLE_AWARE'}
        operation = 'KEY'
    if all_transforms:
        # Only key the requested frame. Cycle-aware insertion may also replace the
        # opposite endpoint of a perfect cycle. Keep the caller's options intact.
        options = (options or set()) - {'INSERTKEY_CYCLE_AWARE'}
        operation = 'KEY'
    if operation not in {'KEY', 'RESET', 'PASTE', 'LOCK', 'UNLOCK', 'OFFSET'}:
        raise ValueError(operation)
    if preview is not None and operation != 'OFFSET':
        raise ValueError(operation)
    result = Result()
    locking = operation in {'LOCK', 'UNLOCK'}
    pose_curves = {}
    constraint_slots = {}
    for obj in objects:
        if all_transforms:
            # Each target owns its rotation representation and component count.
            channels = rows(obj)
        owner = _owner(obj)
        pose = hasattr(obj, 'bone')
        data = owner.animation_data
        if not owner.is_editable or (pose and (
                owner.library or owner.override_library or owner.data.library or owner.data.override_library or
                (data and (data.use_tweak_mode or data.nla_tracks)))):
            result.skipped += len(channels)
            continue
        available = channels if all_transforms else rows(obj)
        keying = not locking and (operation == 'KEY' or options is not None)
        if keying and _shared_nla_slot(data):
            result.shared_nla += len(channels)
            continue
        if keying and data and data.action and data.action_slot:
            if owner not in constraint_slots:
                constraint_slots[owner] = _shared_constraint_slot(owner, data)
            if constraint_slots[owner]:
                result.shared_constraint += len(channels)
                continue
        protected, unkeyable = (set(), set()) if locking else _protected_curves(obj, keying, pose_curves)
        if protected is None:
            result.skipped += len(channels)
            continue
        partial_rotation = keying and _partial_nla_rotation(obj, channels, protected | unkeyable)
        for path, index in channels:
            if ((path, index) not in available or (path, index) in protected or
                    (pose and path == 'location' and obj.bone.use_connect)):
                result.skipped += 1
                continue
            if (path, index) in unkeyable:
                result.unkeyable += 1
                continue
            if partial_rotation and path == 'rotation_quaternion':
                result.grouped_rotation += 1
                continue
            lock, axis = lock_field(path, index)
            locked = getattr(obj, lock) if axis is None else getattr(obj, lock)[axis]
            if path in {'rotation_quaternion', 'rotation_axis_angle'} and not obj.lock_rotations_4d:
                if locking:
                    result.unsupported_locks += 1
                    continue
                # AutoKeying.get_4d_rotlock protects the entire orientation when XYZ are
                # locked. Also honor the explicit locks shown by the existing numeric fields.
                locked = locked or all(obj.lock_rotation)
            try:
                if locking:
                    value = operation == 'LOCK'
                    if locked == value:
                        continue
                    if _readonly(obj, lock, axis):
                        result.skipped += 1
                        continue
                    if axis is None:
                        setattr(obj, lock, value)
                    else:
                        getattr(obj, lock)[axis] = value
                    result.changed += 1
                    continue
                if locked or _readonly(obj, path, index):
                    result.skipped += 1
                    continue
                if operation == 'OFFSET':
                    original = getattr(obj, path)[index]
                    if preview is not None:
                        # Pose channels share an ID, but each selected bone has its own starting value.
                        target = (owner.session_uid, obj.name) if pose else owner.session_uid
                        preview[target, path, index] = original
                        continue
                    value = original + channels[path, index]
                    if original == value:
                        continue
                    getattr(obj, path)[index] = value
                    result.changed += 1
                elif operation != 'KEY':
                    value = (channels[path, index] if operation == 'PASTE' else
                             obj.bl_rna.properties[path].default_array[index])
                    if getattr(obj, path)[index] == value:
                        continue
                    getattr(obj, path)[index] = value
                    result.changed += 1
            except (AttributeError, ValueError, TypeError, RuntimeError):
                result.skipped += 1
                continue
            if keying:
                try:
                    if breakdown:
                        allowed, existing = _breakdown_target(obj, path, index, frame)
                        if not allowed:
                            result.skipped += 1
                            continue
                        inserted = obj.keyframe_insert(data_path=path, index=index, frame=frame,
                                                       options=options, keytype='BREAKDOWN')
                        if inserted and existing:
                            # Replacing a key updates its value and handles but retains its type.
                            curve, pos = existing
                            try:
                                curve.keyframe_points[pos].type = 'BREAKDOWN'
                            except (AttributeError, IndexError, ReferenceError, TypeError, RuntimeError, ValueError):
                                # The value was already written. Preserve the undo step.
                                result.untagged_keys += 1
                    else:
                        inserted = obj.keyframe_insert(data_path=path, index=index, frame=frame,
                                                       options=options or set())
                except (AttributeError, ValueError, TypeError, RuntimeError):
                    inserted = False
                if not inserted:
                    result.failed_keys += 1
                elif operation == 'KEY':
                    result.changed += 1
    return result
