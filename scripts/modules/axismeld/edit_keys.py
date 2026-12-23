# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Edit > Keys uses one Graph Editor for curves and the source viewport for visual baking."""

from math import floor
from struct import Struct

_FLOAT = Struct('f')
BAKE = 'edit.bake_simulation'
BAKE_OPTIONS = BAKE + '.options'
BAKING = {BAKE, BAKE_OPTIONS}
BAKE_LABEL = 'Bake Selected Visual Transforms…'
SCALE = 'edit.scale_keys'
SCALE_OPTIONS = SCALE + '.options'
SCALING = {SCALE, SCALE_OPTIONS}
SNAP = 'edit.snap_keys'
SNAP_OPTIONS = SNAP + '.options'
COPY = 'edit.copy_keys'
PASTE = 'edit.paste_keys'
CUT = 'edit.cut_keys'
DELETE = 'edit.delete_keys'
PARENT = 'maya.common.edit.keys'
PASTE_OPTIONS = PASTE + '.options'
PASTING = {PASTE, PASTE_OPTIONS}
RANGE_OPTIONS = {key: key + '.options' for key in (COPY, CUT, DELETE)}
RANGE_BODIES = {value: key for key, value in RANGE_OPTIONS.items()}
OPTIONS = {**RANGE_OPTIONS, PASTE: PASTE_OPTIONS, SNAP: SNAP_OPTIONS, SCALE: SCALE_OPTIONS, BAKE: BAKE_OPTIONS}
ROWS = {key: PARENT + '.' + key.split('.')[1] for key in OPTIONS}
ROWS.update({option: ROWS[key] + '.options' for key, option in OPTIONS.items()})
BINDINGS = {
    (ROWS[BAKE], 'BakeSimulation'): (BAKE, 'Confirm baking selected visual transforms to new actions without clearing parents or constraints'),
    (ROWS[SCALE], 'ScaleKeys'): (SCALE, 'Scale selected Graph Editor key times around the current frame'),
    (ROWS[PASTE], 'PasteKeys'): (PASTE, 'Paste one matching location or scale channel at the current frame without overwriting keys'),
    (ROWS[SNAP], 'SnapKeys'): (SNAP, 'Snap selected Graph Editor keys to the nearest whole frames'),
    (ROWS[COPY], 'CopyKeys'): (COPY, 'Copy selected keys from selected channels in the same window’s Graph Editor'),
    (ROWS[CUT], 'CutKeys'): (CUT, 'Confirm cutting selected keys in the same window’s Graph Editor'),
    (ROWS[DELETE], 'DeleteKeys'): (DELETE, 'Confirm deleting selected keys in the same window’s Graph Editor'),
}
_GRAPH = 'Open one Graph Editor in this window and select channels and keys'
_TARGET = 'Select keys on the active object only, with their channels selected'
_UNSAFE = 'Keep at least one key per channel and use an unshared editable action with Global Undo'


# Match snap_bezier_nearest's float addition before floorf, including half frames.
def nearest_frame(frame):
    return floor(_FLOAT.unpack(_FLOAT.pack(frame + 0.5))[0])


def _float32(value):
    return _FLOAT.unpack(_FLOAT.pack(value))[0]


def grid_frame(frame, step):
    # snap_bezier_nearestsec uses a float division, addition and product.
    if step == 1.0:
        return nearest_frame(frame)
    return _float32(nearest_frame(_float32(frame / step)) * step)


def _grid_issue(coords, flags, step):
    previous = float('-inf')
    for i, selected in enumerate(flags):
        frame = coords[2 * i]
        end = grid_frame(frame, step) if selected else frame
        if not -1048574 <= end <= 1048574:
            return 'Use keys within the supported frame range'
        if end - previous <= 0.01:
            return 'Snapping would merge or reorder keys, or keys are too close'
        previous = end
    return ''


def _snap_check(fc, flags, snapshot, grids=None):
    from array import array
    keys = fc.keyframe_points
    handles = bytearray(len(keys))
    for side in ('select_left_handle', 'select_right_handle'):
        keys.foreach_get(side, memoryview(handles).cast('?'))
        if grids is not None and snapshot is not None:
            snapshot.append((fc.as_pointer(), side, bytes(handles)))
        if any(handle and not center for handle, center in zip(handles, flags)):
            return 'Select keyframe control points instead of handles alone'
    coords = array('f', [0.0]) * (2 * len(keys))
    keys.foreach_get('co', coords)
    previous = float('-inf')
    for frame in coords[::2]:
        if not -1048574 <= frame <= 1048574:
            return 'Use keys within the supported frame range'
        if frame - previous <= 0.01:
            return 'Snapping would merge or reorder keys, or keys are too close'
        previous = frame
    # BKE_fcurve_merge_duplicate_keys may delete an unselected neighbour.
    if grids is None:
        issue = _grid_issue(coords, flags, 1.0)
        if issue:
            return issue
    else:
        for mode, (step, issue) in grids.items():
            if not issue:
                grids[mode] = step, _grid_issue(coords, flags, step)
        if all(issue for step, issue in grids.values()):
            return grids['NEAREST_FRAME'][1]
    if snapshot is not None:
        if grids is not None:
            # Match an open dialog to the original handles as well as the key centers.
            # Native snapping recalculates handles on every visible editable curve.
            for prop in ('handle_left', 'handle_right'):
                handles_xy = array('f', [0.0]) * len(coords)
                keys.foreach_get(prop, handles_xy)
                snapshot.append((fc.as_pointer(), prop, handles_xy.tobytes()))
            snapshot.append((fc.as_pointer(), 'centers', coords.tobytes(), bytes(flags)))
        else:
            snapshot.append((fc.as_pointer(), coords.tobytes(), bytes(flags)))
    return ''


def _paste_target(context, obj, action, data, bag, snapshot, command):
    import bpy

    area = context.area
    graph = area.spaces.active
    scene = context.scene
    selected = tuple(context.selected_visible_fcurves)
    if (len(selected) != 1 or tuple(context.selected_editable_fcurves) != selected or
            scene.frame_subframe or graph.use_normalization):
        return None, 'Select one editable location or scale channel at a whole frame without normalization'
    fc = selected[0]
    revision, count = graph.axismeld_paste_token
    if (not revision or fc.hide or fc.lock or fc.mute or not fc.is_valid or
            fc not in set(bag.fcurves) or fc.data_path not in {'location', 'scale'} or
            any(d.data_path == fc.data_path and d.array_index == fc.array_index for d in data.drivers) or
            not bpy.ops.graph.axismeld_paste_keys.poll()):
        return None, 'Copy one matching axis in the Graph Editor and leave the destination interval empty'
    query = getattr(graph, 'axismeld_paste_available', None)
    if command == PASTE_OPTIONS:
        if not query:
            return None, 'Choosing a paste frame requires an updated application'
        if not query():
            return None, 'Copy one matching axis in the Graph Editor'
    elif query and not query(start_frame=scene.frame_current):
        return None, 'Copy one matching axis in the Graph Editor and leave the destination interval empty'
    points = ()
    if snapshot:
        points = tuple((tuple(p.co), tuple(p.handle_left), tuple(p.handle_right),
                        p.handle_left_type, p.handle_right_type, p.interpolation,
                        p.select_control_point, p.select_left_handle, p.select_right_handle)
                       for p in fc.keyframe_points)
    signature = (command, context.screen.session_uid, context.workspace.session_uid,
                 scene.session_uid, context.view_layer.as_pointer(), area.as_pointer(),
                 graph.as_pointer(), context.region.as_pointer(), obj.session_uid,
                 action.session_uid, data.action_slot.as_pointer(), fc.as_pointer(), points,
                 revision, count, scene.frame_current, obj.name, action.name, fc.data_path, fc.array_index)
    return (signature, area, context.region), ''


def _inspect(context, command, snapshot, *, range_filter=False):
    import bpy
    from bpy_extras.anim_utils import action_get_channelbag_for_slot

    if (command not in ROWS or command in BAKING or command in RANGE_BODIES or
            (range_filter and command not in RANGE_OPTIONS) or
            context.mode != 'OBJECT' or context.area.type != 'VIEW_3D' or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing):
        return None, _GRAPH
    areas = [area for area in context.screen.areas if area.type == 'GRAPH_EDITOR']
    if len(areas) != 1 or areas[0].spaces.active.mode != 'FCURVES':
        return None, _GRAPH
    area = areas[0]
    regions = [r for r in area.regions if r.type == 'WINDOW' and r.width > 1 and r.height > 1]
    if len(regions) != 1:
        return None, _GRAPH
    obj = context.active_object
    if not obj or tuple(context.selected_objects) != (obj,):
        return None, _TARGET
    data = obj.animation_data
    if not data or data.use_tweak_mode or not data.action or not data.action_slot:
        return None, _TARGET
    action = data.action
    bag = action_get_channelbag_for_slot(action, data.action_slot)
    if not bag:
        return None, _TARGET
    grids = None
    if command == SNAP_OPTIONS:
        render = context.scene.render
        rate = render.fps, render.fps_base
        if not (rate[0] > 0 and 0 < rate[1] < float('inf')):
            return None, _GRAPH
        grids = {'NEAREST_FRAME': (1.0, ''), 'NEAREST_SECOND': (_float32(rate[0] / rate[1]), '')}
    scaling = command in SCALING
    if scaling:
        from . import scale_keys
    snapping = command in {SNAP, SNAP_OPTIONS}
    snap_state = [] if snapping and snapshot else None
    writing = command != COPY
    undo = context.preferences.edit
    if writing and (not undo.use_global_undo or not undo.undo_steps or data.nla_tracks or
                    action.users - int(action.use_fake_user) != 1 or len(obj.users_scene) != 1 or
                    any(x.library or x.override_library or not x.is_editable for x in (obj, action))):
        return None, ('Use an unshared editable action with Global Undo and no NLA tracks'
                      if snapping or scaling or command in PASTING else _UNSAFE)

    with context.temp_override(area=area, region=regions[0]):
        if command in PASTING:
            return _paste_target(context, obj, action, data, bag, snapshot, command)
        if scaling:
            # No native Graph transform: user pivot, proportional editing and auto-merge
            # must not silently change the selected domain or delete neighbours.
            if not context.selected_editable_fcurves:
                return None, _TARGET
        elif snapping:
            if not bpy.ops.graph.snap.poll():
                return None, _GRAPH
        elif ((command != DELETE and not bpy.ops.graph.copy.poll()) or
              (writing and not bpy.ops.graph.delete.poll())):
            return None, _GRAPH
        selected = set(context.selected_visible_fcurves)
        if not selected:
            return None, _TARGET
        editable = set(context.editable_fcurves) if writing else set()
        # Delete visits every editable visible F-Curve, even an unselected empty one.
        curves = editable | selected if writing else selected
        if len(curves) > 256 or sum(len(fc.keyframe_points) for fc in curves) > 50000:
            return None, 'Filter the Graph Editor to fewer channels and keys'
        owned = set(bag.fcurves)
        rows = []
        for fc in curves:
            keys = fc.keyframe_points
            if snapping and fc in editable and (
                    fc not in owned or fc.hide or not keys or len(keys) > 4096):
                return None, 'Isolate editable curves of this object with 1 to 4096 keys per channel'
            if writing and not scaling and fc in editable and not keys:
                return None, _UNSAFE
            flags = bytearray(len(keys))
            if flags:
                keys.foreach_get('select_control_point', memoryview(flags).cast('?'))
            if snapping and fc in editable:
                problem = _snap_check(fc, flags, snap_state, grids)
                if problem:
                    return None, problem
            if scaling and flags and scale_keys.isolated_handle(keys, flags):
                return None, 'Select keyframe control points instead of handles alone'
            if not any(flags):
                continue
            if fc not in owned or fc not in selected or (writing and fc not in editable):
                return None, _TARGET
            if scaling:
                row, reason = scale_keys.channel(fc, data, flags, snapshot)
                if not row:
                    return None, reason
                rows.append(row)
                continue
            if writing and not snapping and all(flags) and not range_filter:
                return None, _UNSAFE
            points = ()
            if snapshot:
                points = tuple((i, tuple(p.co), tuple(p.handle_left), tuple(p.handle_right), p.interpolation)
                               for i, p in enumerate(keys) if flags[i])
                if grids is not None:
                    snap_state.append((fc.as_pointer(), 'types', tuple(
                        (keys[i].handle_left_type, keys[i].handle_right_type) for i, *_ in points)))
            rows.append((fc.data_path, fc.array_index, fc.as_pointer(), len(keys), points))
        if not rows:
            return None, _TARGET
        if writing and len(rows) > 12:
            return None, 'Filter the Graph Editor to fewer channels and keys'
    signature = (command, context.screen.session_uid, context.workspace.session_uid,
                 context.scene.session_uid, context.view_layer.as_pointer(), area.as_pointer(),
                 area.spaces.active.as_pointer(), regions[0].as_pointer(),
                 obj.session_uid, action.session_uid, data.action_slot.as_pointer(),
                 obj.name, action.name, tuple(sorted(rows)))
    if scaling:
        frame = context.scene.frame_current + context.scene.frame_subframe
        signature = (*signature[:-3], frame, *signature[-3:])
    if snap_state is not None:
        signature = (*signature[:-3], tuple(sorted(snap_state)), *signature[-3:])
    if grids is not None:
        signature = (*signature[:-3], rate, tuple(grids.items()), *signature[-3:])
    return (signature, area, regions[0]), ''


def targets(context, command, *, snapshot=True, range_filter=False):
    try:
        return _inspect(context, command, snapshot, range_filter=range_filter)
    except (AttributeError, RuntimeError, ReferenceError, ValueError, TypeError):
        return None, _GRAPH


def available(context, command):
    if command in BAKING:
        from . import key_bake
        return key_bake.available(context, command)
    if command in RANGE_BODIES:
        from . import key_range_options
        return key_range_options.available(context, command)
    target, reason = targets(context, command, snapshot=False)
    return bool(target), reason


def run(context, command):
    import bpy
    if command in BAKING:
        from . import key_bake
        return key_bake.run(context, command)
    if command in RANGE_BODIES:
        from . import key_range_options
        return key_range_options.run(context, command)
    target, _reason = targets(context, command, snapshot=False)
    if not target:
        return {'CANCELLED'}
    if command == COPY:
        with context.temp_override(area=target[1], region=target[2]):
            return bpy.ops.graph.copy('EXEC_DEFAULT', False)
    return bpy.ops.anim.axismeld_edit_keys('INVOKE_DEFAULT', True, command=command)


def hotbox(context, command):
    from bl_ui import space_axismeld_dock as dock
    def source(ctx):
        if command in BAKING:
            from . import key_bake
            return key_bake.target(ctx, command)
        ranged = command in RANGE_BODIES
        target, _reason = targets(ctx, RANGE_BODIES.get(command, command), range_filter=ranged)
        if not target:
            return None
        if ranged:
            return target[0], ctx.scene.frame_current, ctx.scene.frame_subframe
        return target[0]

    original = source(context)
    if not original or not dock.hotbox_editor_available(context):
        return {'CANCELLED'}

    def after_release(ctx, _token):
        if source(ctx) == original:
            return run(ctx, command)
        return {'CANCELLED'}

    return dock._after_hotbox_release(context, after_release, defer=True)
