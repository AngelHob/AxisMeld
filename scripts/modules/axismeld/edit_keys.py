# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Edit > Keys delegates only to an unambiguous, already open Graph Editor."""

COPY = 'edit.copy_keys'
CUT = 'edit.cut_keys'
DELETE = 'edit.delete_keys'
PARENT = 'maya.common.edit.keys'
ROWS = {key: PARENT + '.' + key.split('.')[1] for key in (COPY, CUT, DELETE)}
BINDINGS = {
    (ROWS[COPY], 'CopyKeys'): (COPY, 'Copy selected keys from selected channels in the same window’s Graph Editor'),
    (ROWS[CUT], 'CutKeys'): (CUT, 'Confirm cutting selected keys in the same window’s Graph Editor'),
    (ROWS[DELETE], 'DeleteKeys'): (DELETE, 'Confirm deleting selected keys in the same window’s Graph Editor'),
}
_GRAPH = 'Open one Graph Editor in this window and select channels and keys'
_TARGET = 'Select keys on the active object only, with their channels selected'
_UNSAFE = 'Keep at least one key per channel and use an unshared editable action with Global Undo'


def _inspect(context, command, snapshot):
    import bpy
    from bpy_extras.anim_utils import action_get_channelbag_for_slot

    if (command not in ROWS or context.mode != 'OBJECT' or context.area.type != 'VIEW_3D' or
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
    writing = command != COPY
    undo = context.preferences.edit
    if writing and (not undo.use_global_undo or not undo.undo_steps or data.nla_tracks or
                    action.users - int(action.use_fake_user) != 1 or len(obj.users_scene) != 1 or
                    any(x.library or x.override_library or not x.is_editable for x in (obj, action))):
        return None, _UNSAFE

    with context.temp_override(area=area, region=regions[0]):
        if ((command != DELETE and not bpy.ops.graph.copy.poll()) or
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
            if writing and fc in editable and not keys:
                return None, _UNSAFE
            flags = bytearray(len(keys))
            if flags:
                keys.foreach_get('select_control_point', memoryview(flags).cast('?'))
            if not any(flags):
                continue
            if fc not in owned or fc not in selected or (writing and fc not in editable):
                return None, _TARGET
            if writing and all(flags):
                return None, _UNSAFE
            points = ()
            if snapshot:
                points = tuple((i, tuple(p.co), tuple(p.handle_left), tuple(p.handle_right), p.interpolation)
                               for i, p in enumerate(keys) if flags[i])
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
    return (signature, area, regions[0]), ''


def targets(context, command, *, snapshot=True):
    try:
        return _inspect(context, command, snapshot)
    except (AttributeError, RuntimeError, ReferenceError, ValueError, TypeError):
        return None, _GRAPH


def available(context, command):
    target, reason = targets(context, command, snapshot=False)
    return bool(target), reason


def run(context, command):
    import bpy
    target, _reason = targets(context, command, snapshot=False)
    if not target:
        return {'CANCELLED'}
    if command == COPY:
        with context.temp_override(area=target[1], region=target[2]):
            return bpy.ops.graph.copy('EXEC_DEFAULT', False)
    return bpy.ops.axismeld.edit_keys('INVOKE_DEFAULT', True, command=command)


def hotbox(context, command):
    from bl_ui import space_axismeld_dock as dock
    target, _reason = targets(context, command)
    if not target or not dock.hotbox_editor_available(context):
        return {'CANCELLED'}
    original = target[0]

    def after_release(ctx, _token):
        current, _reason = targets(ctx, command)
        if current and current[0] == original:
            return run(ctx, command)
        return {'CANCELLED'}

    return dock._after_hotbox_release(context, after_release, defer=True)
