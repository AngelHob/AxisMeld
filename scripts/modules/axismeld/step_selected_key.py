# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Step from one selected key time, independently of the playhead."""

from math import floor, isfinite

PREVIOUS = 'time.select_prev_key'
NEXT = 'time.select_next_key'

_VIEW = 'Use a Maya 3D View in Object Mode with playback stopped'
_EDITOR = 'Open one Graph Editor or Dope Sheet in this window'
_OWNER = 'Use one selected object with an unshared editable action, no NLA tracks and Global Undo'
_KEYS = 'Select keys at one time on selected editable channels of the active object'
_END = 'No more keyframes to jump to in this direction'
_LIMIT = 'Filter the Graph Editor or Dope Sheet to fewer channels and keys'
_RANGE = 'Use keys within the supported frame range'
_FLAGS = ('select_control_point', 'select_left_handle', 'select_right_handle')
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError)


def _editor(screen):
    # A Timeline has no individual channel rows. Do not infer a channel from its summary.
    candidates = [area for area in screen.areas if area.type == 'GRAPH_EDITOR' or
                  (area.type == 'DOPESHEET_EDITOR' and area.spaces.active.mode != 'TIMELINE')]
    if len(candidates) != 1:
        return None
    area = candidates[0]
    if area.spaces.active.mode not in {'FCURVES', 'DOPESHEET', 'ACTION'}:
        return None
    regions = [r for r in area.regions if r.type == 'WINDOW' and r.width > 1 and r.height > 1]
    return (area, regions[0]) if len(regions) == 1 else None


def _neighbors(context, bag, data, step):
    from . import scale_keys

    visible = tuple(context.visible_fcurves)
    if len(visible) > 256 or sum(len(fc.keyframe_points) for fc in visible) > 50000:
        return None, _LIMIT
    selected = set(context.selected_editable_fcurves)
    owned = set(bag.fcurves)
    origin = None
    rows = []
    times = []
    for fc in visible:
        points = fc.keyframe_points
        if not points:
            continue
        flags = bytearray(len(points))
        points.foreach_get('select_control_point', memoryview(flags).cast('?'))
        if scale_keys.isolated_handle(points, flags):
            return None, _KEYS
        count = flags.count(1)
        if not count:
            continue
        if count != 1 or fc not in selected or fc not in owned or fc.driver or fc.sampled_points:
            return None, _KEYS
        if len(rows) >= 12:
            return None, _LIMIT
        row, reason = scale_keys.channel(fc, data, flags, snapshot=True)
        if row is None:
            return None, reason
        index = flags.index(1)
        frame = row.points[index][0][0]
        if origin is not None and origin != frame:
            return None, _KEYS
        origin = frame
        neighbor = index + step
        if 0 <= neighbor < len(points):
            time = row.points[neighbor][0][0]
            times.append(time)
            rows.append((points[index], points[neighbor], time))
        else:
            rows.append((points[index], None, None))

    if not rows:
        return None, _KEYS
    if not times:
        return None, _END
    destination = min(times) if step > 0 else max(times)
    scene = context.scene
    prop = scene.bl_rna.properties['frame_current']
    if not isfinite(destination) or not prop.hard_min <= destination <= prop.hard_max:
        return None, _RANGE
    if scene.lock_frame_selection_to_range:
        limits = ((scene.frame_preview_start, scene.frame_preview_end) if scene.use_preview_range
                  else (scene.frame_start, scene.frame_end))
        if not limits[0] <= destination <= limits[1]:
            return None, _RANGE

    # Only change the selection bits of the source and destination keys.
    changes = [(old, False) for old, _, _ in rows]
    changes.extend((new, True) for _, new, time in rows if time == destination)
    return (destination, changes), ''


def _inspect(context, key):
    from bpy_extras.anim_utils import action_get_channelbag_for_slot
    from bl_ui.space_axismeld_layout import is_maya_panel
    from . import context_view
    from .commands import PRESET_NAME

    win = context.window
    if (key not in {PREVIOUS, NEXT} or not win or context.mode != 'OBJECT' or
            context.area.type != 'VIEW_3D' or context.region.type != 'WINDOW' or
            context.space_data != context.area.spaces.active or win.screen != context.screen or
            win.scene != context.scene or win.view_layer != context.view_layer or
            context.screen.is_animation_playing or context.window_manager.is_interface_locked or
            context.window_manager.keyconfigs.active.name != PRESET_NAME or not is_maya_panel(context)):
        return None, _VIEW
    editor = _editor(context.screen)
    if not editor:
        return None, _EDITOR
    obj = context.active_object
    undo = context.preferences.edit
    if (not obj or obj != context.view_layer.objects.active or tuple(context.selected_objects) != (obj,) or
            context_view.camera_hidden(context, obj) or not undo.use_global_undo or not undo.undo_steps):
        return None, _OWNER
    data = obj.animation_data
    if not data or data.use_tweak_mode or data.nla_tracks or not data.action or not data.action_slot:
        return None, _OWNER
    action = data.action
    if (action.users - int(action.use_fake_user) != 1 or len(obj.users_scene) != 1 or
            any(x.library or x.override_library or not x.is_editable for x in (context.scene, obj, action)) or
            len(action.layers) != 1 or len(action.layers[0].strips) != 1):
        return None, _OWNER
    bag = action_get_channelbag_for_slot(action, data.action_slot)
    if not bag:
        return None, _OWNER
    area, region = editor
    with context.temp_override(area=area, region=region):
        return _neighbors(context, bag, data, 1 if key == NEXT else -1)


def available(context, key):
    try:
        plan, reason = _inspect(context, key)
        return plan is not None, reason
    except _ERRORS:
        return False, _EDITOR


def _apply(context, plan, operator):
    destination, changes = plan
    scene = context.scene
    original = scene.frame_current, scene.frame_subframe
    touched = []
    try:
        for point, desired in changes:
            for field in _FLAGS:
                old = getattr(point, field)
                if old != desired:
                    touched.append((point, field, old))
                    setattr(point, field, desired)
        frame = floor(destination)
        if original != (frame, destination - frame):
            scene.frame_set(frame, subframe=destination - frame)
    except _ERRORS:
        # Preserve one undo step if a handler invalidated data during the frame change.
        restored = True
        for point, field, old in reversed(touched):
            try:
                setattr(point, field, old)
            except _ERRORS:
                restored = False
        try:
            if original != (scene.frame_current, scene.frame_subframe):
                scene.frame_set(original[0], subframe=original[1])
        except _ERRORS:
            restored = False
        if not restored:
            operator.report({'WARNING'}, 'Key selection could not be fully restored. Use Undo')
            return {'FINISHED'}
        return {'CANCELLED'}
    return {'FINISHED'}


def run(context, key):
    if key not in {PREVIOUS, NEXT}:
        return {'CANCELLED'}
    import bpy
    return bpy.ops.anim.axismeld_step_selected_key('EXEC_DEFAULT', True, forward=key == NEXT)


# The command catalog is also imported outside Blender.
try:
    from bpy.props import BoolProperty
    from bpy.types import Operator
except ImportError:
    classes = ()
else:
    class ANIM_OT_axismeld_step_selected_key(Operator):
        bl_idname = 'anim.axismeld_step_selected_key'
        bl_label = 'Step Selected Keys'
        bl_options = {'INTERNAL', 'UNDO'}

        forward: BoolProperty(options={'SKIP_SAVE'})

        def execute(self, context):
            try:
                plan, reason = _inspect(context, NEXT if self.forward else PREVIOUS)
                if plan is None and reason:
                    from .translations import tip
                    self.report({'INFO'}, tip(reason))
            except _ERRORS:
                return {'CANCELLED'}
            return _apply(context, plan, self) if plan is not None else {'CANCELLED'}

    classes = (ANIM_OT_axismeld_step_selected_key,)
