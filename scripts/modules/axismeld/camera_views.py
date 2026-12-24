# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Operate on the captured viewport without assigning the scene's render camera."""
from math import sqrt

from . import view_bookmarks

_ERRORS = (AttributeError, ReferenceError, TypeError, RuntimeError, ValueError, OverflowError)


def _usable(context):
    view = getattr(context, 'space_data', None)
    return (getattr(context, 'mode', None) == 'OBJECT' and
            getattr(getattr(context, 'area', None), 'type', None) == 'VIEW_3D' and
            getattr(getattr(context, 'region', None), 'type', None) == 'WINDOW' and
            view_bookmarks.available(view) and view.region_3d == context.region_data and
            view.local_view is None and not getattr(view, 'mirror_xr_session', False))


def next_camera(context):
    if not _usable(context):
        return None
    view = context.space_data
    current = view.camera if context.region_data.view_perspective == 'CAMERA' else None
    first = None
    found = False
    for obj in context.visible_objects:
        if obj.type != 'CAMERA' or not obj.data:
            continue
        if current is None or found:
            return obj
        if first is None:
            first = obj
        found = obj == current
    return first if first != current else None


def cycle(context):
    target = next_camera(context)
    return _look_through(context, target) if target is not None else {'CANCELLED'}


def panel_targets(context):
    for obj in context.visible_objects:
        if obj.type == 'CAMERA' and obj.data and obj.data.type in {'PERSP', 'ORTHO'}:
            yield obj


def panel_identity(obj):
    return f'{obj.session_uid}:{obj.data.session_uid}:{obj.data.type}:{obj.name_full}'


def choose(context, identity):
    if not _usable(context) or not identity:
        return {'CANCELLED'}
    target = next((o for o in panel_targets(context) if panel_identity(o) == identity), None)
    if target is None:
        return {'CANCELLED'}
    if context.space_data.camera == target and context.region_data.view_perspective == 'CAMERA':
        return {'FINISHED'}
    return _look_through(context, target)


def toolbar_targets(scene):
    """Include hidden cameras. Switching views never selects or unhides a camera."""
    return sorted((ob for ob in scene.objects if ob.type == 'CAMERA' and ob.data),
                  key=lambda ob: (ob.name.casefold(), ob.name_full))


def toolbar_available(view):
    # Quad regions share one SpaceView3D.camera and one lock. Do not retarget siblings.
    return (getattr(view, 'type', None) == 'VIEW_3D' and view.region_3d is not None and
            not view.region_quadviews and not view.local_view and not view.mirror_xr_session and
            not view.lock_cursor and view.lock_object is None)


def toolbar_current(view):
    if view.region_3d and view.region_3d.view_perspective == 'CAMERA':
        return view.camera
    return None


def toolbar_choose(context, identity):
    view, rv = context.space_data, context.region_data
    if not toolbar_available(view) or rv != view.region_3d:
        return {'CANCELLED'}
    target = None
    if identity:
        target = next((obj for obj in toolbar_targets(context.scene) if panel_identity(obj) == identity), None)
        if target is None:
            return {'CANCELLED'}
    previous = view.use_local_camera, view.camera, rv.view_perspective
    locks = view.lock_camera, rv.lock_rotation
    try:
        view.lock_camera = False
        if target is None:
            if rv.view_perspective == 'CAMERA':
                rv.view_perspective = 'PERSP'
        else:
            # A hotbox axis may still have its rotation lock. Release it before entering
            # camera view so native pan, orbit and dolly all follow this local camera.
            rv.lock_rotation = False
            view.use_local_camera = True
            if not view.use_local_camera:
                raise RuntimeError('Local camera unavailable')
            view.camera = target
            if view.camera != target:
                raise RuntimeError('Camera assignment failed')
            rv.view_perspective = 'CAMERA'
            view.lock_camera = True
        view_bookmarks.forget_camera_frame(view)
        context.area.tag_redraw()
        return {'FINISHED'}
    except _ERRORS:
        _restore(context, previous)
        view.lock_camera, rv.lock_rotation = locks
        return {'CANCELLED'}


def _select_camera(context):
    import bpy
    camera = context.space_data.camera
    # Native Select Camera respects use_local_camera, but clears selection before
    # checking selectability. Reject hidden, excluded or protected targets first.
    if (not camera or camera.type != 'CAMERA' or camera not in context.selectable_objects or
            not bpy.ops.object.select_camera.poll()):
        return {'CANCELLED'}
    return bpy.ops.object.select_camera('EXEC_DEFAULT', False, extend=False)


def toolbar_button(context, operator):
    view, rv = context.space_data, context.region_data
    if context.mode != 'OBJECT' or not toolbar_available(view) or rv != view.region_3d:
        return {'CANCELLED'}
    if rv.view_perspective == 'CAMERA':
        return _select_camera(context)
    locks = view.lock_camera, rv.lock_rotation
    view.lock_camera = rv.lock_rotation = False
    result = create(context, operator, select_and_lock=True)
    if 'FINISHED' not in result:
        view.lock_camera, rv.lock_rotation = locks
    return result


def _look_through(context, target):
    import bpy
    view = context.space_data
    previous = view.use_local_camera, view.camera, context.region_data.view_perspective
    try:
        # This operator reads CTX_data_active_object. Do not touch the real active Base.
        with context.temp_override(active_object=target):
            view.use_local_camera = True
            if (view.use_local_camera and bpy.ops.view3d.object_as_camera.poll() and
                    'FINISHED' in bpy.ops.view3d.object_as_camera('EXEC_DEFAULT', False) and
                    view.camera == target):
                view_bookmarks.forget_camera_frame(view)
                return {'FINISHED'}
    except _ERRORS:
        pass
    _restore(context, previous)
    return {'CANCELLED'}


def _restore(context, previous):
    local, camera, projection = previous
    view = context.space_data
    if view.use_local_camera:
        if local:
            view.camera = camera
        else:
            view.use_local_camera = False
    context.region_data.view_perspective = projection


def _local(item):
    return item and item.is_editable and not item.library and not item.override_library


def _framing_zoom(context):
    # camera.cc fits the render gate inside the region while the free view fills
    # the region. BKE_screen_view3d_zoom_from_fac inverts this local zoom only.
    render = context.scene.render
    aspect = (render.resolution_y * render.pixel_aspect_y) / (render.resolution_x * render.pixel_aspect_x)
    w, h = context.region.width, context.region.height
    if not w or not h:
        return None
    gate = min(w, h / aspect) * max(1.0, aspect)
    zoom = 50.0 * (sqrt(2.0 * max(w, h) / gate) - sqrt(2.0))
    return zoom if zoom <= 600 else None


def can_create(context):
    if not _usable(context):
        return False
    layer = context.view_layer.active_layer_collection
    if not _local(context.scene) or not layer.is_visible or not _local(layer.collection):
        return False
    rv = context.region_data
    if rv.view_perspective != 'CAMERA':
        return (rv.view_perspective == 'PERSP' or rv.view_distance > 0.0) and _framing_zoom(context) is not None
    camera = context.space_data.camera
    return bool(_local(camera) and camera.type == 'CAMERA' and _local(camera.data) and
                camera.data.type in {'PERSP', 'ORTHO'} and not camera.animation_data and
                not camera.data.animation_data and not camera.constraints and not camera.parent and
                camera.visible_get(view_layer=context.view_layer, viewport=context.space_data))


def create(context, operator, *, select_and_lock=False):
    import bpy
    if not can_create(context):
        return {'CANCELLED'}
    view, rv = context.space_data, context.region_data
    previous = view.use_local_camera, view.camera, rv.view_perspective
    source = view.camera if rv.view_perspective == 'CAMERA' else None
    data = obj = None
    try:
        if source:
            data = source.data.copy()
            obj = source.copy()
            obj.data = data
        else:
            data = bpy.data.cameras.new('Camera')
            data.lens = view.lens
            data.clip_start, data.clip_end = view.clip_start, view.clip_end
            if rv.view_perspective == 'ORTHO':
                data.type = 'ORTHO'
                # BKE_camera_params_from_view3d uses the default horizontal sensor in free views.
                data.ortho_scale = rv.view_distance * data.sensor_width / view.lens
            obj = bpy.data.objects.new('Camera', data)
        context.view_layer.active_layer_collection.collection.objects.link(obj)
        context.view_layer.update()
        # SpaceView3D.camera writes Scene.camera unless local mode was set first.
        view.use_local_camera = True
        if not view.use_local_camera:
            raise RuntimeError('Local camera unavailable')
        view.camera = obj
        if view.camera != obj:
            raise RuntimeError('Camera assignment failed')
        if not source:
            if 'FINISHED' not in bpy.ops.view3d.camera_to_view('EXEC_DEFAULT', False):
                raise RuntimeError('Align camera to view failed')
            rv.view_camera_zoom = _framing_zoom(context)
            rv.view_camera_offset = (0.0, 0.0)
        if select_and_lock:
            if 'FINISHED' not in _select_camera(context):
                raise RuntimeError('Cannot select the new camera')
            view.lock_camera = True
        context.area.tag_redraw()
        view_bookmarks.forget_camera_frame(view)
        return {'FINISHED'}
    except _ERRORS:
        from .translations import iface
        try:
            _restore(context, previous)
            if obj:
                bpy.data.objects.remove(obj, do_unlink=True)
            if data and not data.users:
                bpy.data.cameras.remove(data)
        except _ERRORS:
            operator.report({'WARNING'}, iface('Could not restore all changes. Use Undo.'))
            return {'FINISHED'}
        operator.report({'WARNING'}, iface('Cannot create a camera in this view'))
        return {'CANCELLED'}
