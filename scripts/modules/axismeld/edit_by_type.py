# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only menu bindings and selection checks for confirmed object cleanup."""

CONSTRAINTS = 'edit.clear_object_constraints'
PATHS = 'edit.clear_motion_paths'
STATIC = 'edit.clear_static_channels'
STATIC_OPTIONS = STATIC + '.options'
STATIC_COMMANDS = frozenset((STATIC, STATIC_OPTIONS))
BINDINGS = {
    ('maya.common.edit.delete_by_type.static_channels', 'DeleteStaticChannels'): (
        STATIC, 'Confirm removing constant XYZ transform curves from unshared actions on selected objects'),
    ('maya.common.edit.delete_by_type.constraints', 'DeleteConstraints'): (
        CONSTRAINTS, 'Confirm clearing all object constraints on selected objects, including Follow Path'),
    ('maya.common.edit.delete_by_type.motion_paths', 'DeleteMotionPaths'): (
        PATHS, 'Confirm clearing selected object motion path caches without removing animation'),
}
ROWS = {value[0]: row for (row, _), value in BINDINGS.items()}
ROWS[STATIC_OPTIONS] = ROWS[STATIC] + '.options'
COMMANDS = frozenset(ROWS)
LABELS = {STATIC: 'Static Transform Channels...',
          CONSTRAINTS: 'Object Constraints...', PATHS: 'Object Motion Path Caches...'}
ICONS = {STATIC: 'FCURVE', CONSTRAINTS: 'CONSTRAINT', PATHS: 'TRACKING'}


def _selection(context, command):
    if command not in COMMANDS:
        return (), 'Unknown object cleanup command'
    if (context.mode != 'OBJECT' or context.area.type != 'VIEW_3D' or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing):
        return (), 'Requires an idle 3D Viewport in Object Mode'
    undo = context.preferences.edit
    if not undo.use_global_undo or not undo.undo_steps:
        return (), 'Enable Global Undo before clearing object data'
    selected = tuple(context.selected_objects)
    if not selected or context.active_object not in selected:
        return (), 'Select the active object'
    if (any(obj.library or obj.override_library or not obj.is_editable or obj.mode != 'OBJECT' or
            not obj.select_get(view_layer=context.view_layer) for obj in selected) or
            set(selected) != set(context.selected_editable_objects)):
        return (), 'Select only editable local objects'
    if command in STATIC_COMMANDS:
        if any(not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)
               for obj in selected):
            return (), 'Source selection is unavailable'
        from . import static_channels
        return static_channels.selection(selected)
    import bpy
    if command == CONSTRAINTS:
        if not any(obj.constraints for obj in selected):
            return (), 'Selected objects have no object constraints'
        op = bpy.ops.object.constraints_clear
    else:
        if not any(obj.motion_path for obj in selected):
            return (), 'Selected objects have no cached object motion paths'
        op = bpy.ops.object.paths_clear
    if not op.poll():
        return (), 'Object cleanup is unavailable in this context'
    return selected, ''


def available(context, command):
    try:
        selected, reason = _selection(context, command)
        return bool(selected), reason
    except (AttributeError, ReferenceError, RuntimeError, TypeError):
        return False, 'Source selection is unavailable'


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    import bpy
    return bpy.ops.axismeld.edit_by_type('INVOKE_DEFAULT', True, command=command)


def hotbox(context, command):
    from bl_ui import space_axismeld_dock as dock
    from .edit_by_type_ui import _targets
    if not available(context, command)[0] or not dock.hotbox_editor_available(context):
        return {'CANCELLED'}
    source = _targets(context, command)[0]

    def after_release(ctx, _token):
        if not source or source != _targets(ctx, command)[0]:
            return {'CANCELLED'}
        return run(ctx, command)

    return dock._after_hotbox_release(context, after_release, defer=True)
