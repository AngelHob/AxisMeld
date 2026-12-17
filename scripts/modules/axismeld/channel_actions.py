# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object transform rows for the AxisMeld Channel Box. No scene state is cached."""

from dataclasses import dataclass


@dataclass
class Result:
    changed: int = 0
    skipped: int = 0
    failed_keys: int = 0
    unsupported_locks: int = 0
    grouped_rotation: int = 0
    unkeyable: int = 0
    shared_nla: int = 0


def rotation_path(obj):
    return {'QUATERNION': 'rotation_quaternion', 'AXIS_ANGLE': 'rotation_axis_angle'}.get(
        obj.rotation_mode, 'rotation_euler')


def rows(obj):
    rotation = rotation_path(obj)
    size = 3 if rotation == 'rotation_euler' else 4
    return tuple((path, index)
                 for path, length in (('location', 3), (rotation, size), ('scale', 3))
                 for index in range(length))


def select(mask, anchor, row, *, shift=False, ctrl=False):
    """Return a mask of selected rows and the anchor for the next range."""
    bit = 1 << row
    if shift and anchor >= 0:
        first, last = sorted((anchor, row))
        span = (1 << (last + 1)) - (1 << first)
        return (mask | span if ctrl else span), anchor
    new_mask = mask ^ bit if ctrl else bit
    return new_mask, row if new_mask else -1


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


def _readonly(obj, path, index):
    # Check drivers directly. An Action can hide a driver in a regular F-curve lookup.
    data = obj.animation_data
    return (obj.is_property_readonly(path) or
            bool(data and data.drivers.find(path, index=index or 0)))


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


def _protected_curves(obj, keying):
    """Return protected channels and additional channels that cannot accept keys."""
    data = obj.animation_data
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
    group = bag.groups.get('Object Transforms') if keying else None
    missing = set(rows(obj)) if group and group.lock else set()
    for fc in bag.fcurves:
        field = fc.data_path, fc.array_index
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
    data = obj.animation_data
    if not (obj.rotation_mode == 'QUATERNION' and data and data.use_nla and data.nla_tracks):
        return False
    if not (data.use_tweak_mode or data.action_blend_type == 'COMBINE' or
            (data.action_blend_type == 'REPLACE' and data.action_influence != 1.0)):
        return False
    path = 'rotation_quaternion'
    return (obj.lock_rotation_w or any(obj.lock_rotation) or
            any((path, i) not in channels or (path, i) in protected or _readonly(obj, path, i) for i in range(4)))


def apply_selected(context, operation, channels):
    """Apply the object menu's keying policy. None means an incompatible active keying set."""
    from bpy_extras.anim_utils import AutoKeying
    if context.mode != 'OBJECT':
        return Result()
    options = None
    if operation == 'KEY':
        options = AutoKeying.keying_options(context)
    elif operation in {'PASTE', 'RESET'}:
        try:
            options = AutoKeying.autokeying_options(context)
        except RuntimeError:
            return None
    return apply(context.selected_editable_objects, operation, channels, options=options,
                 frame=context.scene.frame_current + context.scene.frame_subframe)


def apply(objects, operation, channels, *, frame=0, options=None):
    """Apply one undoable UI action. Return counts of changes and protected/failed fields.

    Paste channels map (property, component) to scalar values, the other operations
    consume an iterable of fields. Only transform fields visible on each object are used.
    """
    if operation not in {'KEY', 'RESET', 'PASTE', 'LOCK', 'UNLOCK'}:
        raise ValueError(operation)
    result = Result()
    locking = operation in {'LOCK', 'UNLOCK'}
    for obj in objects:
        if not obj.is_editable:
            result.skipped += len(channels)
            continue
        available = rows(obj)
        keying = not locking and (operation == 'KEY' or options is not None)
        if keying and _shared_nla_slot(obj.animation_data):
            result.shared_nla += len(channels)
            continue
        protected, unkeyable = (set(), set()) if locking else _protected_curves(obj, keying)
        if protected is None:
            result.skipped += len(channels)
            continue
        partial_rotation = keying and _partial_nla_rotation(obj, channels, protected | unkeyable)
        for path, index in channels:
            if (path, index) not in available or (path, index) in protected:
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
                if operation != 'KEY':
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
                    inserted = obj.keyframe_insert(data_path=path, index=index, frame=frame, options=options or set())
                except (AttributeError, ValueError, TypeError, RuntimeError):
                    inserted = False
                if not inserted:
                    result.failed_keys += 1
                elif operation == 'KEY':
                    result.changed += 1
    return result
