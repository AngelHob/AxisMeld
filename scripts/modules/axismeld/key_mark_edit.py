# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Point edits for the key marking menu. The calling operator owns Undo."""

from typing import NamedTuple

from . import channel_actions, channel_key_insert as timeline, context_view, keyframe_records as records

_ACTIONS = ('CUT', 'COPY', 'PASTE', 'DELETE', 'REMOVE_INBETWEEN', 'ADD_INBETWEEN')
_NUDGE = {'FORWARD': 1, 'BACKWARD': -1}
_STEPS = {'REMOVE_INBETWEEN': -1, 'ADD_INBETWEEN': 1}
_CONTEXT = 'Use Object Mode in a 3D View or Graph Editor at a whole frame with playback stopped'
_UNSAFE = 'Use local, unshared actions without NLA tracks, blending or time remapping'
_CHANNEL = 'Use editable location, Euler rotation or scale curves without drivers, locks or modifiers'
_LIMIT = 'Limit the scope to 256 curves and 50000 keys'
_SELECTION = 'Select visible transform keys or use selected objects keyed at the current frame'
_PASTE = 'Copy keys in this menu and target the same objects, actions and channels'
_FAILED = 'Key data changed or could not be read'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, IndexError, KeyError, TypeError, ArithmeticError)
_clip = None


def reset(*_args):
    global _clip
    _clip = None


class _Row(NamedTuple):
    owner: object
    curve: object
    field: tuple
    before: tuple
    times: tuple
    selected: frozenset
    editable: bool
    channel_selected: bool


def _graph_owner(context, fc):
    # Resolve only a single actual user, including in a pinned Graph Editor.
    import bpy
    action = fc.id_data
    if not isinstance(action, bpy.types.Action) or len(action.slots) != 1:
        raise ValueError(_UNSAFE)
    users = tuple(action.slots[0].users())
    if (len(users) != 1 or not isinstance(users[0], bpy.types.Object) or
            users[0].mode != 'OBJECT' or not users[0].visible_get(view_layer=context.view_layer)):
        raise ValueError(_UNSAFE)
    return users[0]


def _bag(context, owner):
    from . import channel_key_clipboard as clipboard
    try:
        bag, _ = clipboard._slot(context, owner)
    except clipboard.Refused:
        raise ValueError(_UNSAFE) from None
    if not bag or len(owner.animation_data.action.slots) != 1:
        raise ValueError(_UNSAFE)
    return bag


def _sources(context, graph):
    if graph:
        visible = tuple(context.visible_fcurves or ())
        if len(visible) > 256 or sum(len(fc.keyframe_points) for fc in visible) > 50000:
            raise ValueError(_LIMIT)
        editable = set(context.editable_fcurves or ())
        selected = set(context.selected_visible_fcurves or ())
        bags = {}
        for fc in visible:
            if fc not in selected and not any(
                    p.select_control_point or p.select_left_handle or p.select_right_handle
                    for p in fc.keyframe_points):
                continue
            action = fc.id_data
            if action not in bags:
                owner = _graph_owner(context, fc)
                bags[action] = owner, _bag(context, owner)
            owner, bag = bags[action]
            if bag.fcurves.find(fc.data_path, index=fc.array_index) != fc:
                raise ValueError(_UNSAFE)
            yield owner, fc, fc in editable, fc in selected
        return

    selectable = context_view.selectable(context)
    for owner in context.selected_objects:
        if (owner not in selectable or not owner.animation_data or not owner.animation_data.action or
                not owner.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            continue
        bag = _bag(context, owner)
        for path, index in channel_actions.rows(owner):
            fc = bag.fcurves.find(path, index=index)
            if fc:
                yield owner, fc, True, True


def _snapshot(context):
    import bpy
    from . import channel_key_clipboard as clipboard

    scene = context.scene
    if (not context.area or not context.region or context.region.type != 'WINDOW' or
            not scene.is_editable or context.window.screen != context.screen or
            context.window.view_layer != context.view_layer or
            context.area.type not in {'VIEW_3D', 'GRAPH_EDITOR'} or context.mode != 'OBJECT' or
            context.space_data != context.area.spaces.active or context.window.scene != scene or
            context.screen.is_animation_playing or context.screen.is_scrubbing or scene.frame_subframe or
            scene.is_nla_tweakmode or scene.render.frame_map_old != scene.render.frame_map_new or
            scene.frame_current_final != scene.frame_current or
            context.window_manager.is_interface_locked or bpy.app.is_job_running('RENDER')):
        raise ValueError(_CONTEXT)
    graph = context.area.type == 'GRAPH_EDITOR'
    if graph and context.space_data.mode != 'FCURVES':
        raise ValueError(_CONTEXT)
    frame = scene.frame_current
    rows = []
    count = 0
    for owner, fc, editable, channel_selected in _sources(context, graph):
        count += len(fc.keyframe_points)
        if len(rows) >= 256 or count > 50000:
            raise ValueError(_LIMIT)
        field = fc.data_path, fc.array_index
        editable = (editable and field in channel_actions.rows(owner) and
                    field[0] in {'location', 'rotation_euler', 'scale'} and not fc.hide)
        if editable:
            try:
                clipboard._eligible(context, owner, field, fc, fc.group)
            except clipboard.Refused:
                editable = False
        before = records.read(fc)
        if not before:
            continue
        times = tuple(records.COORDS.unpack(raw)[0] for raw, _ in before)
        if graph:
            if any(not style[-3] and any(style[-2:]) for _, style in before):
                raise ValueError('Select key centers instead of isolated handles')
            selected = frozenset(i for i, (_, style) in enumerate(before) if style[-3])
        else:
            selected = frozenset(i for i, time in enumerate(times) if time == frame)
        rows.append(_Row(owner, fc, field, before, times, selected, editable, channel_selected))
    return graph, frame, rows


def _checked(row):
    if not row.editable:
        raise ValueError(_CHANNEL)
    timeline.bounds(row.before)


def _shift(record, delta):
    raw, style = record
    x, y, lx, ly, rx, ry = records.COORDS.unpack(raw)
    return records.COORDS.pack(x + delta, y, lx + delta, ly, rx + delta, ry), style


def _address(row):
    data = row.owner.animation_data
    return row.owner.session_uid, data.action.session_uid, data.action_slot.handle


def _copy(scene, rows):
    from .channel_key_clipboard import _Clip

    grouped = {}
    times = []
    for row in rows:
        if not row.selected:
            continue
        source = tuple(record for i, record in enumerate(row.before) if i in row.selected)
        times.extend(timeline.bounds(source))
        grouped.setdefault(_address(row), []).append(
            (row.field, (source, row.curve.extrapolation, row.curve.auto_smoothing)))
    span = min(times), max(times)
    clips = {}
    for row in rows:
        if row.selected:
            key = _address(row)
            if key not in clips:
                clips[key] = _Clip(tuple(grouped[key]), span, row.owner.rotation_mode, row.owner.name)
    return scene.session_uid, clips


def _paste(scene, rows, graph, frame):
    if not _clip or _clip[0] != scene.session_uid:
        raise ValueError(_PASTE)
    clips = _clip[1]
    targets = {(_address(row), row.field): row for row in rows if row.channel_selected}
    required = {(key, field) for key, clip in clips.items() for field, _ in clip.rows}
    if (not required.issubset(targets) or (graph and required != targets.keys()) or
            (not graph and set(clips) != {key for key, _ in targets})):
        raise ValueError(_PASTE)
    for key, clip in clips.items():
        start, end = clip.span
        delta = frame - start
        for field, (source, _, _) in clip.rows:
            row = targets[key, field]
            _checked(row)
            if field[0] == 'rotation_euler' and row.owner.rotation_mode != clip.rotation:
                raise ValueError(_PASTE)
            if any(frame <= t <= end + delta for t in row.times):
                raise ValueError('Choose an empty destination interval without overlapping keys')
            first = sum(t < frame for t in row.times)
            pasted = tuple(_shift(item, delta) for item in source)
            yield row, row.before[:first] + pasted + row.before[first:]


def _changes(action, graph, frame, rows):
    delta = _STEPS.get(action)
    if action in _NUDGE and not graph:
        raise ValueError(_CONTEXT)
    found = False
    for row in rows:
        indices = row.selected
        if delta:
            if graph and not indices:
                continue
            suffix = frozenset(i for i, t in enumerate(row.times) if t >= frame)
            if graph and indices != suffix:
                raise ValueError('Select all keys from the current frame onward on each affected curve')
            indices = suffix
        if not indices:
            continue
        found = True
        _checked(row)
        if delta or action in _NUDGE:
            step = delta or _NUDGE[action]
            yield row, tuple(_shift(item, step) if i in indices else item
                             for i, item in enumerate(row.before))
        elif action != 'COPY':
            if len(indices) == len(row.before):
                raise ValueError('Keep at least one key on each edited curve')
            yield row, tuple(item for i, item in enumerate(row.before) if i not in indices)
    if not found:
        raise ValueError('No keys at or after the current frame' if delta else _SELECTION)


def _plan(context, action, snapshot):
    if action not in _ACTIONS and action not in _NUDGE:
        raise ValueError(_CONTEXT)
    undo = context.preferences.edit
    if action != 'COPY' and (not undo.use_global_undo or not undo.undo_steps):
        raise ValueError('Enable Global Undo to edit keys')
    graph, frame, rows = snapshot
    changes = (_paste(context.scene, rows, graph, frame) if action == 'PASTE' else
               _changes(action, graph, frame, rows))
    edits = []
    for row, after in changes:
        try:
            timeline.bounds(after)
        except ValueError:
            raise ValueError('Keys would overlap, cross or exceed the supported frame range') from None
        edits.append((row, after))
    return edits


def _reason(context, action, snapshot):
    try:
        _plan(context, action, snapshot)
    except ValueError as error:
        return False, str(error)
    except _ERRORS:
        return False, _FAILED
    return True, ''


def _signature(snapshot):
    graph, frame, rows = snapshot
    return str(hash((graph, frame, id(_clip), tuple(
        (_address(row), row.curve.as_pointer(), row.field, row.before, row.editable, row.channel_selected)
        for row in rows))))


def menu_state(context):
    """Read RNA only for this menu. Never retain the live curves between events."""
    try:
        snapshot = _snapshot(context)
    except ValueError as error:
        return {action: (False, str(error)) for action in _ACTIONS}, ''
    except _ERRORS:
        return {action: (False, _FAILED) for action in _ACTIONS}, ''
    return {action: _reason(context, action, snapshot) for action in _ACTIONS}, _signature(snapshot)


def availability(context):
    return menu_state(context)[0]


def available(context, action):
    try:
        return _reason(context, action, _snapshot(context))
    except ValueError as error:
        return False, str(error)
    except _ERRORS:
        return False, _FAILED


def run(context, action, *, expected=None):
    global _clip
    from . import channel_key_clipboard as clipboard

    try:
        snapshot = _snapshot(context)
        if expected is not None and expected != _signature(snapshot):
            return False, 'Key selection changed. Open the menu again.'
        edits = _plan(context, action, snapshot)
        clip = _copy(context.scene, snapshot[2]) if action in {'CUT', 'COPY'} else None
    except ValueError as error:
        return False, str(error)
    except _ERRORS:
        return False, _FAILED

    rollback = []
    owners = set()
    try:
        for row, after in edits:
            owners.add(row.owner)
            rollback.append((row.curve, row.before, row.curve.select))
            clipboard._restore(row.curve, after, row.curve.select)
        clipboard._tag(owners)
    except Exception:
        complete = True
        for args in reversed(rollback):
            try:
                clipboard._restore(*args)
            except Exception:
                complete = False
        try:
            clipboard._tag(owners)
        except Exception:
            complete = False
        if not complete:
            return True, 'Incomplete recovery. Use Undo.'
        return False, _FAILED
    if clip is not None:
        _clip = clip
    return True, ''
