# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Follow Blender's scene camera in one viewport, leaving camera cuts to Blender."""

from . import camera_views, view_bookmarks

KEY = 'view.sequence_time'
CUT_MENU = 'panel.view.camera_cuts'
CUTS = {
    'view.previous_camera_cut': (-1, 'Previous Camera Cut', '上一切镜'),
    'view.next_camera_cut': (1, 'Next Camera Cut', '下一切镜'),
    'view.find_camera_cut': (0, 'Find Camera Cut...', '查找切镜…'),
}
CUT_HINT = 'Jump to a camera segment in the playback range. This changes the scene frame and can switch the render camera.'
_saved = {}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError)


def clear():
    _saved.clear()


def _camera(context, obj):
    return bool(obj and obj.type == 'CAMERA' and obj.data and
                obj.visible_get(view_layer=context.view_layer, viewport=context.space_data))


def _identity(obj):
    return (obj.session_uid, obj.data.session_uid) if obj else None


def _origin(context):
    view, rv = context.space_data, context.region_data
    return (context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
            context.scene.session_uid, context.view_layer.as_pointer(), context.area.as_pointer(),
            context.region.as_pointer(), rv.as_pointer(), view.lens, rv.view_camera_zoom,
            tuple(rv.view_camera_offset), rv.view_camera_roll, rv.use_view_flip_x)


def _following(context):
    view = context.space_data
    return (context.region_data.view_perspective == 'CAMERA' and
            not view.use_local_camera and view.camera == context.scene.camera)


def checked(context):
    try:
        return bool(_following(context) and _camera(context, context.scene.camera))
    except _ERRORS:
        return False


def available(context):
    from bl_ui.space_axismeld_layout import is_maya
    from .commands import PRESET_NAME

    reason = 'Use a single unlocked 3D viewport in Object Mode with the Maya layout and keymap'
    try:
        view = context.space_data
        if (not camera_views._usable(context) or context.area.spaces.active != view or
                context.window.screen != context.screen or context.window.scene != context.scene or
                context.window.view_layer != context.view_layer or context.screen.show_fullscreen or
                context.region_data.use_clip_planes or not is_maya(context) or
                context.window_manager.keyconfigs.active.name != PRESET_NAME or
                view.is_property_readonly('use_local_camera') or view.is_property_readonly('camera') or
                context.region_data.is_property_readonly('view_perspective')):
            return False, reason
        key = view.as_pointer()
        if key in _saved and (not _following(context) or _saved[key][0] != _origin(context)):
            _saved.pop(key)
        if not _camera(context, context.scene.camera):
            return False, 'Use a scene camera visible in this viewport'
        if view.use_local_camera:
            if view.camera is None and context.region_data.view_perspective != 'CAMERA':
                return True, ''
            if not _camera(context, view.camera):
                return False, 'Use a local camera visible in this viewport'
        elif view.camera != context.scene.camera:
            return False, 'Wait for the viewport to synchronize with the scene camera'
        return True, ''
    except _ERRORS:
        return False, reason


def _pose(rv):
    return tuple(rv.view_location), tuple(rv.view_rotation), rv.view_distance


def _apply(context, local, camera, mode, pose):
    view, rv = context.space_data, context.region_data
    view.use_local_camera = local
    if view.use_local_camera != local:
        raise RuntimeError('Camera scope did not change')
    # Writing a scene-locked viewport camera would also change the render camera.
    if local and view.camera != camera:
        view.camera = camera
    if view.camera != camera:
        raise RuntimeError('Camera changed')
    if mode != 'CAMERA' and _pose(rv) != pose:
        rv.view_location, rv.view_rotation, rv.view_distance = pose
    rv.view_perspective = mode
    if rv.view_perspective != mode:
        raise RuntimeError('View projection did not change')


def _destination(context, saved):
    if not _following(context):
        return False, context.scene.camera, 'CAMERA', None
    if saved and saved[0] == _origin(context):
        _, local, identity, mode, pose = saved
        if not local:
            # The free viewport should keep tracking the *new* scene camera.
            return False, context.scene.camera, mode, pose
        if identity is None and mode != 'CAMERA':
            return True, None, mode, pose
        for obj in context.view_layer.objects:
            if obj.session_uid == identity[0]:
                if _camera(context, obj) and _identity(obj) == identity:
                    return True, obj, mode, pose
                break
    # A pre-existing scene camera view or an obsolete return target.
    return True, context.scene.camera, 'CAMERA', None


def execute(context):
    if not available(context)[0]:
        return {'CANCELLED'}
    view, rv = context.space_data, context.region_data
    key = view.as_pointer()
    before = view.use_local_camera, view.camera, rv.view_perspective, _pose(rv)
    try:
        save = None if _following(context) else (
            _origin(context), before[0], _identity(before[1]) if before[0] else None, before[2], before[3])
        destination = _destination(context, _saved.get(key))
        _apply(context, *destination)
    except _ERRORS:
        try:
            _apply(context, *before)
        except _ERRORS:
            _saved.pop(key, None)
        return {'CANCELLED'}
    _saved.pop(key, None)
    if save:
        if len(_saved) >= 64:
            _saved.pop(next(iter(_saved)))
        _saved[key] = save
    view_bookmarks.forget_camera_frame(view)
    context.area.tag_redraw()
    return {'FINISHED'}
