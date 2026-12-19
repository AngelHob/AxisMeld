# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exact, selected-object transform channels only. Never clean a graph by tolerance."""

from . import scale_keys
from .translations import iface

_LOCKS = {'location': 'lock_location', 'rotation_euler': 'lock_rotation', 'scale': 'lock_scale'}
EMPTY = 'No eligible constant transform channels on selected objects'


def _bag(obj):
    ad = obj.animation_data
    if (obj.type not in {'MESH', 'CURVE', 'EMPTY'} or obj.parent or obj.constraints or
            obj.rigid_body or obj.rigid_body_constraint or not ad or ad.use_tweak_mode or
            ad.drivers or ad.nla_tracks or ad.action_influence != 1.0 or
            ad.action_blend_type != 'REPLACE' or ad.action_extrapolation != 'HOLD'):
        return None
    action = ad.action
    if (not action or action.library or action.override_library or not action.is_editable or
            action.asset_data or action.use_cyclic or action.users - int(action.use_fake_user) != 1 or
            len(action.slots) != 1 or action.slots[0] != ad.action_slot or len(action.layers) != 1):
        return None
    strips = action.layers[0].strips
    if len(strips) != 1 or strips[0].type != 'KEYFRAME' or len(strips[0].channelbags) != 1:
        return None
    bag = strips[0].channelbags[0]
    if bag.slot_handle != ad.action_slot.handle or not 1 <= len(bag.fcurves) <= 9:
        return None
    return bag


def selection(selected):
    if len(selected) > 32:
        return (), 'Select at most 32 objects for static channel cleanup'
    if not any(_bag(obj) for obj in selected):
        return (), EMPTY
    return selected, ''


def _eligible(obj, evaluated, fc):
    path, index = fc.data_path, fc.array_index
    if (getattr(obj, _LOCKS[path])[index] or obj.is_property_readonly(path) or
            fc.extrapolation != 'CONSTANT'):
        return None
    value = getattr(obj, path)[index]
    if value != getattr(evaluated, path)[index]:
        return None
    row, _reason = scale_keys.channel(fc, obj.animation_data, bytes(len(fc.keyframe_points)), True)
    if not row:
        return None
    for co, left, right, _, _, _, interpolation, *_ in row.points:
        if (interpolation not in {'LINEAR', 'CONSTANT', 'BEZIER'} or
                not left[1] == co[1] == right[1] == value):
            return None
    group = fc.group
    return row, (group.as_pointer(), group.name) if group else None


def _inspect(obj, bag, depsgraph):
    curves = tuple(bag.fcurves)
    addresses = {(fc.data_path, fc.array_index) for fc in curves}
    if (len(addresses) != len(curves) or len(obj.users_scene) != 1 or
            any(path not in _LOCKS or index not in range(3) or
                (path == 'rotation_euler' and obj.rotation_mode in {'QUATERNION', 'AXIS_ANGLE'})
                for path, index in addresses) or
            any(fc.driver or fc.modifiers or fc.sampled_points or not fc.is_valid or
                not 1 <= len(fc.keyframe_points) <= 4096 for fc in curves) or
            sum(len(fc.keyframe_points) for fc in curves) > 8192):
        return None
    evaluated = obj.evaluated_get(depsgraph)
    candidates = []
    rows = []
    for fc in curves:
        row = _eligible(obj, evaluated, fc)
        if row:
            candidates.append(fc)
            rows.append(row)
    if not candidates:
        return None
    groups = {fc.group for fc in candidates if fc.group}
    groups.difference_update(fc.group for fc in curves if fc not in candidates)
    action = obj.animation_data.action
    stamp = (obj.rotation_mode, action.session_uid, action.name, action.as_pointer(),
             bag.as_pointer(), bag.slot_handle, len(groups), tuple(rows))
    return stamp, (bag, tuple(candidates), len(groups))


def targets(context, selected):
    depsgraph = context.evaluated_depsgraph_get()
    records, affected = [], []
    for obj in selected:
        bag = _bag(obj)
        result = _inspect(obj, bag, depsgraph) if bag else None
        records.append((obj.session_uid, obj.name, result[0] if result else None))
        if result:
            affected.append(result[1])
    scene = context.scene
    signature = ('static', context.workspace.session_uid, context.screen.session_uid,
                 scene.session_uid, context.view_layer.as_pointer(), context.active_object.session_uid,
                 scene.frame_current, scene.frame_subframe, tuple(records))
    return signature, affected


def clear(operator, affected):
    removed = 0
    try:
        for bag, curves, _ in affected:
            for fc in reversed(curves):
                bag.fcurves.remove(fc)
                removed += 1
    except (ReferenceError, RuntimeError, TypeError, ValueError):
        if not removed:
            operator.report({'WARNING'}, iface(EMPTY))
            return {'CANCELLED'}
        # Retain the outer operator's undo step if native removal was interrupted.
        operator.report({'WARNING'}, iface('Static channel cleanup interrupted. Undo to restore changes.'))
    return {'FINISHED'}
