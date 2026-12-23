# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create and look through one new camera without assigning Scene.camera."""

from math import isfinite, sqrt

import bpy
from mathutils import Quaternion, Vector

from . import camera_views, create_camera, view_bookmarks
from .panel_camera_entries import HINTS, ROWS
from .translations import iface, tip


# Inverse of the zero-roll axis view quaternions in view3d_utils.cc.
_HALF = sqrt(0.5)
_ROTATIONS = {
    'panel.new_front': (_HALF, _HALF, 0, 0),
    'panel.new_back': (0, 0, _HALF, _HALF),
    'panel.new_right': (0.5, 0.5, 0.5, 0.5),
    'panel.new_left': (0.5, 0.5, -0.5, -0.5),
    'panel.new_top': (1, 0, 0, 0),
    'panel.new_bottom': (0, 1, 0, 0),
}
_REASON = 'Requires an unlocked 3D view and a visible, writable camera collection in Object Mode'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ArithmeticError, ValueError)


def _allowed(context, command):
    from bl_ui.space_axismeld_layout import is_maya_panel

    if (command not in ROWS or not is_maya_panel(context) or
            context.window.scene != context.scene or context.window.view_layer != context.view_layer or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing or
            not create_camera._allowed(context, False) or not camera_views.can_create(context)):
        return False
    view, rv = context.space_data, context.region_data
    if (context.area.spaces.active != view or context.region.width <= 1 or context.region.height <= 1 or
            not context.view_layer.active_layer_collection.visible_get() or
            camera_views._framing_zoom(context) is None or
            (command in _ROTATIONS and rv.view_distance <= 0)):
        return False
    if rv.view_perspective == 'CAMERA':
        if min(view.camera.scale) <= 0 or view.camera.matrix_world.determinant() <= 0:
            return False
    return True


def available(context, command):
    try:
        if _allowed(context, command):
            return True, ''
    except _ERRORS:
        pass
    return False, _REASON


def run(context, command):
    from bl_ui.space_axismeld_view import _view_origin
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.view3d.axismeld_panel_camera_create('EXEC_DEFAULT', True, command=command,
                                                source=_view_origin(context))


def _align(context, obj, source, command):
    view, rv = context.space_data, context.region_data
    if source is None:
        # Store the previous free view and finish any in-flight smooth navigation.
        if 'FINISHED' not in bpy.ops.view3d.camera_to_view('EXEC_DEFAULT', False):
            raise RuntimeError
        center = rv.view_location.copy()
    else:
        matrix = source.matrix_world
        rotation = matrix.to_quaternion()
        obj.location = matrix.translation
        obj.rotation_euler = rotation.to_euler()
        center = matrix.translation - rotation @ Vector((0, 0, rv.view_distance))

    data = obj.data
    original = source.data if source else view
    data.lens = original.lens
    data.clip_start, data.clip_end = original.clip_start, original.clip_end
    if command in _ROTATIONS:
        distance = rv.view_distance
        if not data.clip_start < distance < data.clip_end:
            raise ValueError
        rotation = Quaternion(_ROTATIONS[command])
        obj.rotation_euler = rotation.to_euler()
        obj.location = center + rotation @ Vector((0, 0, distance))
        data.type = 'ORTHO'
        data.ortho_scale = (source.data.ortho_scale if source and source.data.type == 'ORTHO'
                            else distance * data.sensor_width / data.lens)
    if (not all(isfinite(value) for row in obj.matrix_basis for value in row) or
            not data.clip_start < data.clip_end or not isfinite(data.ortho_scale)):
        raise ValueError
    rv.view_camera_zoom = camera_views._framing_zoom(context)
    rv.view_camera_offset = (0.0, 0.0)
    rv.view_camera_roll = 0.0


class VIEW3D_OT_axismeld_panel_camera_create(bpy.types.Operator):
    bl_idname = 'view3d.axismeld_panel_camera_create'
    bl_label = 'Create Camera in This Panel'
    bl_options = {'INTERNAL', 'UNDO'}

    command: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    source: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return tip(HINTS.get(properties.command, cls.bl_label))

    def execute(self, context):
        from bl_ui.space_axismeld_view import _view_origin
        if not self.source or self.source != _view_origin(context) or not available(context, self.command)[0]:
            return {'CANCELLED'}
        view, rv = context.space_data, context.region_data
        layer, collection = context.view_layer, context.collection
        previous = view.use_local_camera, view.camera, rv.view_perspective
        source = view.camera if rv.view_perspective == 'CAMERA' else None
        framing = rv.view_camera_zoom, tuple(rv.view_camera_offset), rv.view_camera_roll
        obj = data = None
        assigned = False
        try:
            name = self.command.removeprefix('panel.new_').title() + ' Camera'
            data = bpy.data.cameras.new(name)
            obj = bpy.data.objects.new(name, data)
            collection.objects.link(obj)
            layer.update()
            if (self.source != _view_origin(context) or not available(context, self.command)[0] or
                    collection != context.collection or
                    layer != context.view_layer or context.space_data != view or
                    (view.use_local_camera, view.camera, rv.view_perspective) != previous or
                    not obj.visible_get(view_layer=layer, viewport=view)):
                raise RuntimeError

            # Assigning the camera while scene-locked would update every locked view.
            view.use_local_camera = True
            assigned = True
            if not view.use_local_camera:
                raise RuntimeError
            view.camera = obj
            if view.camera != obj:
                raise RuntimeError
            _align(context, obj, source, self.command)
            layer.update()
            if not view.use_local_camera or view.camera != obj or rv.view_perspective != 'CAMERA':
                raise RuntimeError
            view_bookmarks.forget_camera_frame(view)
            context.area.tag_redraw()
            return {'FINISHED'}
        except _ERRORS:
            try:
                if assigned:
                    camera_views._restore(context, previous)
                    rv.view_camera_zoom, rv.view_camera_offset, rv.view_camera_roll = framing
                if obj:
                    bpy.data.objects.remove(obj, do_unlink=True)
                if data and not data.users:
                    bpy.data.cameras.remove(data)
            except _ERRORS:
                self.report({'WARNING'}, iface('Could not restore all changes. Use Undo.'))
                return {'FINISHED'}
            self.report({'WARNING'}, iface('Cannot create a camera in this view'))
            return {'CANCELLED'}


classes = (VIEW3D_OT_axismeld_panel_camera_create,)
