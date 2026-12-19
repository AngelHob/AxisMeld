# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Edit existing object transform keys only. The marking-menu operator owns undo."""

from array import array

from . import channel_actions, channel_mute, keyframe_records as records


_AUTO = {'SPLINE': 'AUTO', 'CLAMPED': 'AUTO_CLAMPED'}
_OUT = {'LINEAR': 'LINEAR', 'STEP': 'CONSTANT'}
_TYPES = {'KEYFRAME', 'BREAKDOWN'}
_ACTIONS = (*_AUTO, *_OUT, 'FLAT', 'FIXED', *_TYPES)
_DISABLED = {
    'STEP_NEXT': 'Blender constant interpolation holds the current value, not the next value.',
    'PLATEAU': 'Blender has no separate Maya Plateau outgoing tangent.',
}
_EMPTY = 'Select editable object transform keys in the Graph Editor or at the current frame in the 3D View.'
_UNSAFE = 'Use local unshared transform curves without drivers, NLA, modifiers or time remapping.'
_LIMIT = 'Limit the selection to 64 objects and 131072 keys.'
_ERRORS = (AttributeError, IndexError, KeyError, OverflowError, ReferenceError, RuntimeError, TypeError, ValueError)


def _owners(context, graph):
    if not graph:
        visible = set(context.selectable_objects or ())
        return {obj: None for obj in context.selected_editable_objects or () if obj in visible}

    # In a Graph Editor a selected channel can belong to a non-active object.
    result = {}
    channels = {}
    for fc in context.editable_fcurves or ():
        act = fc.id_data
        if not fc.keyframe_points:
            continue
        if act and act.id_type == 'ACTION' and len(act.slots) == 1:
            channels.setdefault(act, set()).add(fc.as_pointer())
    for act, pointers in channels.items():
        users = tuple(act.slots[0].users())
        if len(users) != 1 or users[0].id_type != 'OBJECT':
            continue
        obj = users[0]
        if (not obj.animation_data or obj.animation_data.action != act or
                context.view_layer.objects.get(obj.name) != obj):
            continue
        result[obj] = pointers
    return result


def _curves(context, obj, selected):
    ad = obj.animation_data
    if (not ad or not ad.action or obj.is_evaluated or obj.hide_select or
            not obj.visible_get(view_layer=context.view_layer) or ad.drivers or
            ad.action_influence != 1.0 or ad.action_blend_type != 'REPLACE' or
            ad.action_extrapolation != 'HOLD' or ad.action.asset_data or ad.action.use_cyclic or
            len(ad.action.slots) != 1):
        return
    bag = channel_mute._active_action(obj, context.scene)
    if not bag or len(ad.action.layers[0].strips[0].channelbags) != 1:
        return
    fields = set(channel_actions.rows(obj))
    seen = set()
    for fc in bag.fcurves:
        field = fc.data_path, fc.array_index
        if field not in fields:
            continue
        if field in seen:
            raise ValueError(_UNSAFE)
        seen.add(field)
        if selected is not None and fc.as_pointer() not in selected:
            continue
        if (fc.hide or fc.lock or fc.mute or not fc.is_valid or fc.driver or fc.modifiers or
                fc.sampled_points or (fc.group and (fc.group.lock or fc.group.mute)) or
                channel_actions._readonly(obj, *field)):
            continue
        lock, index = channel_actions.lock_field(*field)
        locked = getattr(obj, lock)
        if (locked if index is None else locked[index]):
            continue
        if (field[0] in {'rotation_axis_angle', 'rotation_quaternion'} and
                not obj.lock_rotations_4d and any(obj.lock_rotation)):
            continue
        yield fc


def _targets(context):
    import bpy
    scene, area, region = context.scene, context.area, context.region
    graph = area and area.type == 'GRAPH_EDITOR'
    if (not area or not region or region.type != 'WINDOW' or
            (graph and context.space_data.mode != 'FCURVES') or
            (not graph and (area.type != 'VIEW_3D' or context.mode != 'OBJECT'))):
        return (), _EMPTY
    if (context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            context.screen.is_scrubbing or bpy.app.is_job_running('RENDER') or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps):
        return (), 'Stop playback and rendering and enable Global Undo.'
    if (not scene.is_editable or scene.is_nla_tweakmode or
            scene.render.frame_map_old != scene.render.frame_map_new or
            (not graph and (scene.frame_subframe or scene.frame_current_final != scene.frame_current))):
        return (), _UNSAFE
    owners = _owners(context, graph)
    if len(owners) > 64:
        return (), _LIMIT
    result = []
    total = 0
    for obj, selected in owners.items():
        for fc in _curves(context, obj, selected):
            keys = fc.keyframe_points
            count = len(keys)
            if not count:
                continue
            total += count
            if total > 131072:
                return (), _LIMIT
            coords = array('f', [0.0]) * (2 * count)
            keys.foreach_get('co', coords)
            times = coords[::2]
            if (any(not -1048574 <= t <= 1048574 for t in times) or
                    any(b - a <= 0.01 for a, b in zip(times, times[1:]))):
                return (), _UNSAFE
            if graph:
                flags = bytearray(count)
                keys.foreach_get('select_control_point', memoryview(flags).cast('?'))
                indices = tuple(i for i, flag in enumerate(flags) if flag)
            else:
                indices = tuple(i for i, t in enumerate(times) if t == scene.frame_current)
            if indices:
                result.append((obj, fc, indices))
    return result, '' if result else _EMPTY


def _signature(rows):
    return str(hash(tuple((obj.session_uid, fc.id_data.session_uid, fc.as_pointer(), fc.data_path,
                           fc.array_index, len(fc.keyframe_points), indices,
                           tuple(fc.keyframe_points[i].co.x for i in indices))
                          for obj, fc, indices in rows)))


def menu_state(context):
    """One read for the complete submenu. Never cache RNA across events."""
    try:
        rows, reason = _targets(context)
    except _ERRORS:
        rows, reason = (), _UNSAFE
    result = dict.fromkeys(_ACTIONS, (bool(rows), reason))
    result.update({name: (False, text) for name, text in _DISABLED.items()})
    return result, _signature(rows)


def availability(context):
    return menu_state(context)[0]


def available(context, action):
    if action not in _ACTIONS:
        return False, _DISABLED.get(action, 'Unknown tangent action.')
    return availability(context)[action]

def _change(record, action):
    raw, style = record
    fields = dict(zip(records.FIELDS, style, strict=True))
    if action in _TYPES:
        fields['type'] = action
    elif action in _OUT:
        fields['interpolation'] = _OUT[action]
    else:
        mode = _AUTO.get(action, 'ALIGNED' if action == 'FLAT' else 'FREE')
        fields['handle_left_type'] = fields['handle_right_type'] = mode
        # Fixed frees the existing handles without replacing an unrelated outgoing segment.
        if action != 'FIXED':
            fields['interpolation'] = 'BEZIER'
        if action == 'FLAT':
            x, y, lx, _, rx, _ = records.COORDS.unpack(raw)
            raw = records.COORDS.pack(x, y, lx if lx < x else x - 1, y, rx if rx > x else x + 1, y)
    return raw, tuple(fields.values())


def _write(fc, data):
    if len(fc.keyframe_points) != len(data):
        raise ValueError(_UNSAFE)
    records.write(fc, data)


def _apply(fc, before, indices, action):
    expected = list(before)
    for i in indices:
        expected[i] = _change(before[i], action)
    _write(fc, expected)
    if action in _AUTO:
        # RNA handles_recalc also touches neighbours. Keep only the requested handle pairs,
        # including neither key coordinates nor implicit edits to another point's handles.
        keys = fc.keyframe_points
        keys.handles_recalc()
        for i in indices:
            raw, fields = expected[i]
            x, y = records.COORDS.unpack(raw)[:2]
            p = keys[i]
            expected[i] = records.COORDS.pack(x, y, *p.handle_left, *p.handle_right), fields
        _write(fc, expected)
    if records.read(fc) != tuple(expected):
        raise ValueError(_UNSAFE)
    return any(expected[i] != before[i] for i in indices)


def _notify(context, touched):
    for obj in {row[0] for row in touched}:
        obj.animation_data.action.update_tag()
        obj.update_tag(refresh={'OBJECT', 'TIME'})
    context.area.tag_redraw()


def run(context, action, *, expected=None):
    """Return (keep_undo, message); an incomplete rollback must retain an undo step."""
    if action not in _ACTIONS:
        return False, _DISABLED.get(action, 'Unknown tangent action.')
    touched = []
    try:
        rows, reason = _targets(context)
        if not rows:
            return False, reason
        if expected is not None and expected != _signature(rows):
            return False, 'Key selection changed. Open the menu again.'
        plan = [(obj, fc, records.read(fc), indices) for obj, fc, indices in rows]
        changed = False
        for obj, fc, before, indices in plan:
            touched.append((obj, fc, before))
            changed |= _apply(fc, before, indices, action)
        if not changed:
            return False, 'The eligible keys already use this setting.'
        _notify(context, touched)
        return True, ''
    except _ERRORS:
        incomplete = False
        for _, fc, before in reversed(touched):
            try:
                _write(fc, before)
                incomplete |= records.read(fc) != before
            except _ERRORS:
                incomplete = True
        if touched:
            try:
                _notify(context, touched)
            except _ERRORS:
                incomplete = True
        if incomplete:
            return True, 'Some keys could not be restored. Undo this operation.'
        return False, 'Could not edit the selected keys. No changes were kept.'
