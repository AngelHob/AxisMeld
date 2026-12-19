# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Mute native transform curves. Never create an animation, driver or global channel filter."""

from hashlib import sha256

from . import channel_actions as actions


COMMANDS = ('MUTE', 'MUTE_ALL', 'UNMUTE', 'UNMUTE_ALL')
_ERRORS = (AttributeError, KeyError, RuntimeError, ReferenceError, TypeError, ValueError)


def _targets(context):
    if (context.screen.is_animation_playing or context.scene.is_nla_tweakmode or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps):
        return ()
    if context.mode == 'OBJECT':
        return tuple((obj, (obj,)) for obj in context.selected_editable_objects or ())
    if context.mode == 'POSE':
        bones = tuple(context.selected_pose_bones_from_active_object or ())
        if context.active_pose_bone in bones:
            return ((context.active_object, bones),)
    return ()


def _active_action(owner, scene):
    from bpy_extras.anim_utils import action_get_channelbag_for_slot
    data = owner.animation_data
    if (not data or data.use_tweak_mode or data.nla_tracks or not data.action or not data.action_slot or
            tuple(owner.users_scene) != (scene,) or
            (owner.type == 'ARMATURE' and (owner.data.library or owner.data.override_library))):
        return None
    action = data.action
    if (any(not x.is_editable or x.library or x.override_library for x in (owner, action)) or
            action.users - int(action.use_fake_user) != 1 or tuple(data.action_slot.users()) != (owner,) or
            actions._shared_constraint_slot(owner, data) or
            len(action.layers) != 1 or len(action.layers[0].strips) != 1):
        return None
    return action_get_channelbag_for_slot(action, data.action_slot)


def _collect(context, selected):
    for owner, targets in _targets(context):
        bag = _active_action(owner, context.scene)
        if not bag:
            continue
        data = owner.animation_data
        paths = {}
        for target in targets:
            for path, index in actions.rows(target):
                full = target.path_from_id(path) if target != owner else path
                paths[full, index] = (path, index) in selected
        driven = {(d.data_path, d.array_index) for d in data.drivers}
        for fc in bag.fcurves:
            field = fc.data_path, fc.array_index
            if (field not in paths or field in driven or fc.lock or fc.is_property_readonly('mute') or
                    (fc.group and (fc.group.mute or fc.group.lock)) or
                    not (fc.keyframe_points or fc.sampled_points)):
                continue
            stamp = (owner.session_uid, data.action.session_uid, data.action_slot.as_pointer(),
                     fc.as_pointer(), *field, fc.mute)
            yield stamp, paths[field], fc


def plans(context, active, mask, selection):
    """Collect only while opening/submitting a menu. Never keep channel references across events."""
    try:
        selected = set(actions.fields(active, mask))
        result = {cmd: [] for cmd in COMMANDS}
        for stamp, highlighted, fc in _collect(context, selected):
            key = 'UNMUTE' if fc.mute else 'MUTE'
            result[key + '_ALL'].append((stamp, fc))
            if highlighted:
                result[key].append((stamp, fc))
        plans = {}
        for key, rows in result.items():
            if not rows:
                continue
            signature = (selection, key, sorted(stamp for stamp, _ in rows))
            digest = sha256(repr(signature).encode('utf-8')).hexdigest()
            plans[key] = digest, tuple(fc for _, fc in rows)
        return plans
    except _ERRORS:
        return {}


def execute(operator, context, active, selection):
    from bl_ui.space_axismeld_layout import _t
    key = operator.operation
    plan = plans(context, active, operator.mask, selection).get(key)
    if not plan or operator.targets != plan[0]:
        operator.report({'WARNING'}, _t(context, 'Animation changed. Reopen the channel menu',
                                         '动画通道已改变，请重新打开菜单'))
        return {'CANCELLED'}
    mute = key in {'MUTE', 'MUTE_ALL'}
    touched = []
    try:
        for fc in plan[1]:
            fc.mute = mute
            touched.append(fc)
    except _ERRORS:
        # If Blender removes an RNA target during the edit, preserve undo for any survivors.
        undone = True
        for fc in reversed(touched):
            try:
                fc.mute = not mute
            except _ERRORS:
                undone = False
        operator.report({'ERROR'}, _t(context, 'Could not update the selected curves',
                                       '无法更新所选曲线'))
        return {'CANCELLED'} if undone else {'FINISHED'}
    context.area.tag_redraw()
    count = len(touched)
    if mute:
        message = _t(context, f'Muted {count} transform curves', f'已禁用 {count} 条变换曲线')
    else:
        message = _t(context, f'Unmuted {count} transform curves', f'已取消禁用 {count} 条变换曲线')
    operator.report({'INFO'}, message)
    return {'FINISHED'}
