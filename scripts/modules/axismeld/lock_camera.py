# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Toggle complete transform locks on the camera shown in one viewport."""
import bpy

from .translations import iface


_AXES = ('lock_location', 'lock_rotation', 'lock_scale')
_PROTECTED = frozenset((*_AXES, 'lock_rotation_w', 'lock_rotations_4d', 'rotation_mode'))
_ERRORS = (AttributeError, ReferenceError, TypeError, ValueError, RuntimeError)
_VIEW = 'Look through a visible camera in a single 3D view in Object Mode'
_EDIT = 'Requires an editable local camera object, stopped playback and global undo'
_MIXED = 'Camera channels are partially locked. Adjust them in the Transform panel.'
_FOUR = 'Enable four-dimensional rotation locking in the Transform panel first'
_ANIMATED = 'Camera lock settings or rotation mode are animated or driven'
_CHANGED = 'The camera view or its transform locks changed'


def _target(context):
    view = context.space_data
    if (context.mode != 'OBJECT' or getattr(view, 'type', None) != 'VIEW_3D' or
            context.area.spaces.active != view or view.region_quadviews or
            context.region.type != 'WINDOW' or context.region_data != view.region_3d or
            context.region_data.view_perspective != 'CAMERA' or context.scene.render.use_multiview or
            context.window.scene != context.scene or context.window.view_layer != context.view_layer or
            context.window.screen != context.screen or getattr(view, 'mirror_xr_session', False)):
        return None
    camera = view.camera if view.use_local_camera else context.scene.camera
    if (not camera or camera != view.camera or camera.type != 'CAMERA' or not camera.data or
            context.view_layer.objects.get(camera.name) != camera or
            not camera.visible_get(view_layer=context.view_layer, viewport=view)):
        return None
    return camera


def _four(camera):
    return camera.rotation_mode in {'QUATERNION', 'AXIS_ANGLE'}


def _locks(camera):
    values = {name: tuple(getattr(camera, name)) for name in _AXES}
    if _four(camera):
        values['lock_rotation_w'] = camera.lock_rotation_w
    return values


def _uniform(camera, locked):
    values = dict.fromkeys(_AXES, (locked,) * 3)
    if _four(camera):
        values['lock_rotation_w'] = locked
    return values


def _controlled(camera):
    data = camera.animation_data
    if not data:
        return False
    if data.use_tweak_mode or any(fc.data_path in _PROTECTED for fc in data.drivers):
        return True

    def action_controls(owner):
        if not owner.action:
            return False
        if not owner.action_slot:
            return True
        for layer in owner.action.layers:
            for strip in layer.strips:
                if strip.type != 'KEYFRAME':
                    return True
                bag = strip.channelbag(owner.action_slot)
                if bag and any(fc.data_path in _PROTECTED for fc in bag.fcurves):
                    return True
        return False

    def clips(strips):
        for strip in strips:
            if strip.type == 'META':
                yield from clips(strip.strips)
            elif strip.type == 'CLIP':
                yield strip

    return action_controls(data) or any(action_controls(clip) for track in data.nla_tracks
                                        for clip in clips(track.strips))


def _reason(context, camera):
    if not camera:
        return _VIEW
    edit = context.preferences.edit
    if (not camera.is_editable or camera.library or camera.override_library or
            not context.scene.is_editable or context.window_manager.is_interface_locked or
            context.screen.is_animation_playing or not edit.use_global_undo or not edit.undo_steps):
        return _EDIT
    if _four(camera) and not camera.lock_rotations_4d:
        return _FOUR
    values = _locks(camera)
    if values not in (_uniform(camera, True), _uniform(camera, False)):
        return _MIXED
    if any(camera.is_property_readonly(name) for name in values):
        return _EDIT
    if _controlled(camera):
        return _ANIMATED
    return ''


def available(context):
    try:
        reason = _reason(context, _target(context))
        return not reason, reason
    except _ERRORS:
        return False, _VIEW


def state(context):
    try:
        camera = _target(context)
        return bool(camera and (not _four(camera) or camera.lock_rotations_4d) and
                    _locks(camera) == _uniform(camera, True))
    except _ERRORS:
        return False


def _identity(context, camera):
    from bl_ui.space_axismeld_view import _view_origin
    origin = _view_origin(context)
    if not origin or not camera:
        return ''
    return (f'{origin}:{context.space_data.use_local_camera}:{camera.session_uid}:'
            f'{camera.data.session_uid}:{camera.rotation_mode}:{camera.lock_rotations_4d}:'
            f'{tuple(_locks(camera).values())}')


def snapshot(context):
    try:
        return _identity(context, _target(context))
    except _ERRORS:
        return ''


def run(context):
    source = snapshot(context)
    if not source:
        return {'CANCELLED'}
    return bpy.ops.view3d.axismeld_lock_camera('EXEC_DEFAULT', True, source=source)


class VIEW3D_OT_axismeld_lock_camera(bpy.types.Operator):
    """Lock or unlock all transform channels of the camera object in every view and scene that uses it. Animation, constraints and parent motion still apply."""
    bl_idname = 'view3d.axismeld_lock_camera'
    bl_label = 'Lock Camera Transforms'
    bl_options = {'INTERNAL', 'UNDO'}

    source: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        try:
            camera = _target(context)
            if not self.source or self.source != _identity(context, camera):
                return {'CANCELLED'}
            reason = _reason(context, camera)
            if reason:
                self.report({'WARNING'}, iface(reason))
                return {'CANCELLED'}
            before = _locks(camera)
            after = _uniform(camera, not before['lock_location'][0])
        except _ERRORS:
            return {'CANCELLED'}
        try:
            for name, value in after.items():
                setattr(camera, name, value)
            if _locks(camera) != after:
                raise RuntimeError
        except _ERRORS:
            for name, value in before.items():
                try:
                    if _locks(camera).get(name) != value:
                        setattr(camera, name, value)
                except _ERRORS:
                    continue
            if _locks(camera) != before:
                self.report({'ERROR'}, iface('Could not restore all camera locks. Use Undo.'))
                return {'FINISHED'}
            self.report({'WARNING'}, iface(_CHANGED))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (VIEW3D_OT_axismeld_lock_camera,)
