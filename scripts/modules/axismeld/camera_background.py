# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Camera-view references. The file selector never owns a live camera pointer."""

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Menu, Operator

from . import menubar_runtime, viewport_actions as actions
from .commands import PRESET_NAME
from .translations import iface, tip
from .translations_maya import MENU_CONTEXT


def _token(camera):
    return f'{camera.session_uid}/{camera.data.session_uid}'


def _stamp(context, movie):
    camera = actions.background_target(context)
    source = menubar_runtime.source_token(context)
    active = getattr(context.window_manager.keyconfigs, 'active', None)
    if not camera or not source or getattr(active, 'name', '') != PRESET_NAME:
        return None
    return (_token(camera), source, context.workspace.session_uid, context.space_data.as_pointer(),
            movie, context.scene.frame_start if movie else None)


class AXISMELD_MT_image_plane(Menu):
    bl_label = 'Image Plane'

    def draw(self, context):
        source = menubar_runtime.resolve_source(context)
        if not source or source.area != context.area:
            return
        with menubar_runtime._override(source):
            for key, (_, label) in actions.IMAGE_ROWS.items():
                row = self.layout.row()
                row.operator_context = 'INVOKE_REGION_WIN'
                valid = actions.available(context, key)[0]
                row.enabled = valid
                op = row.operator('axismeld.camera_background', text=iface(label, MENU_CONTEXT), translate=False)
                op.movie = key == 'view.import_movie'
                if valid:
                    op.camera_token = _token(context.space_data.camera)
                    op.source = menubar_runtime.source_token(context)


class AXISMELD_OT_camera_background(Operator):
    bl_idname = 'axismeld.camera_background'
    bl_label = 'Image Plane'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    camera_token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    movie: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    filepath: StringProperty(subtype='FILE_PATH', options={'HIDDEN', 'SKIP_SAVE'})
    filter_image: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    filter_movie: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    filter_folder: BoolProperty(default=True, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return tip(actions.IMAGE_HINT)

    def invoke(self, context, event):
        stamp = _stamp(context, self.movie)
        if (not stamp or self.camera_token != stamp[0] or (self.source and self.source != stamp[1]) or
                not actions.available(context, 'view.import_movie' if self.movie else 'view.import_image')[0]):
            return {'CANCELLED'}
        self._origin = stamp
        self.filter_image = not self.movie
        self.filter_movie = self.movie
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        origin = getattr(self, '_origin', None)
        if not origin or origin != _stamp(context, self.movie) or not self.filepath:
            self.report({'WARNING'}, iface('The source camera view changed. Import cancelled.'))
            return {'CANCELLED'}
        data = context.space_data.camera.data
        shown = data.show_background_images
        image = slot = None
        try:
            image = bpy.data.images.load(self.filepath, check_existing=False)
            if (image.source != ('MOVIE' if self.movie else 'FILE') or
                    min(image.size) <= 0 or not image.has_data):
                raise ValueError
            frames = image.frame_duration if self.movie else 1
            if (self.movie and frames < 2) or origin != _stamp(context, self.movie):
                raise ValueError
            slot = data.background_images.new()
            slot.image = image
            if self.movie:
                user = slot.image_user
                user.frame_start = context.scene.frame_start
                user.frame_duration = frames
                user.use_auto_refresh = True
                if user.frame_start != context.scene.frame_start or user.frame_duration != frames:
                    raise ValueError
            if slot.image != image or not slot.show_background_image:
                raise ValueError
            data.show_background_images = True
            data.update_tag()
        except (OSError, RuntimeError, TypeError, ValueError, OverflowError):
            if slot is not None:
                slot.image = None
                data.background_images.remove(slot)
                data.show_background_images = shown
                data.update_tag()
            if image is not None and not image.users:
                bpy.data.images.remove(image, do_unlink=False)
            self.report({'WARNING'}, iface('Cannot load this file as the requested camera background.'))
            return {'CANCELLED'}
        return {'FINISHED'}
