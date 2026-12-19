# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Open the registered Blender Pose Library shelf without changing the workspace."""

KEY = 'window.pose_assets'
_SHELF = 'VIEW3D_AST_pose_library'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def target(context, key=KEY):
    try:
        if (key != KEY or context.mode != 'POSE' or context.area.type != 'VIEW_3D' or
                context.region.type != 'WINDOW' or not context.region_data or
                context.window.screen != context.screen or context.window.scene != context.scene or
                context.window.view_layer != context.view_layer or
                context.area.spaces.active != context.space_data):
            return None
        obj = context.active_object
        if (not obj or obj.type != 'ARMATURE' or obj.mode != 'POSE' or
                obj != context.view_layer.objects.active or not obj.pose):
            return None
        return (key, context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
                context.area.as_pointer(), context.space_data.as_pointer(), context.region.as_pointer(),
                context.scene.session_uid, context.view_layer.as_pointer(), obj.session_uid, obj.data.session_uid)
    except _ERRORS:
        return None


def available(context, key=KEY):
    import bpy

    if not target(context, key):
        return False, 'Use an active armature in Pose Mode in a 3D Viewport'
    try:
        if context.window_manager.is_interface_locked:
            return False, 'Source window is unavailable'
        shelf = getattr(bpy.types, _SHELF, None)
        if not shelf:
            return False, 'The Blender Pose Library asset shelf is not enabled'
        if shelf.poll(context) and bpy.ops.wm.call_asset_shelf_popover.poll():
            return True, ''
    except _ERRORS:
        pass
    return False, 'The Pose Library is unavailable in this viewport'


def run(context, key=KEY):
    import bpy

    if not available(context, key)[0]:
        return {'CANCELLED'}
    try:
        result = bpy.ops.wm.call_asset_shelf_popover('INVOKE_DEFAULT', False, name=_SHELF)
    except _ERRORS:
        return {'CANCELLED'}
    return {'FINISHED'} if result.intersection({'INTERFACE', 'FINISHED'}) else {'CANCELLED'}
