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
                attributes = key == actions.IMAGE_ATTRIBUTES
                operator = 'object.axismeld_image_plane_attributes' if attributes else 'object.axismeld_camera_background'
                op = row.operator(operator, text=iface(label, MENU_CONTEXT), translate=False)
                if not attributes:
                    op.movie = key == 'view.import_movie'
                if valid:
                    op.camera_token = _token(context.space_data.camera)
                    op.source = menubar_runtime.source_token(context)


def _slot_label(index, bg):
    media = bg.image if bg.source == 'IMAGE' else bg.clip
    name = media.name if media else iface('Not Set')
    if bg.source == 'MOVIE_CLIP' and bg.use_camera_clip:
        name = iface('Active Clip')
    return f'{index + 1}. {name}'


def _slot_key(origin, index, bg):
    return f'{origin[2]}/{origin[3]}/{index}/{bg.as_pointer()}'


def _attributes_origin(context):
    source = menubar_runtime.resolve_source(context)
    if not source or not source.area or source.area != context.area:
        return None
    with menubar_runtime._override(source):
        camera = actions.background_target(context, attributes=True)
        active = getattr(context.window_manager.keyconfigs, 'active', None)
        if not camera or getattr(active, 'name', '') != PRESET_NAME:
            return None
        return (_token(camera), menubar_runtime.source_token(context),
                context.workspace.session_uid, context.space_data.as_pointer())


class OBJECT_OT_axismeld_image_plane_attributes(Operator):
    bl_idname = 'object.axismeld_image_plane_attributes'
    bl_label = 'Image Plane Attributes'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    camera_token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    slot: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def description(cls, context, properties):
        return tip(actions.ATTRIBUTES_HINT)

    def invoke(self, context, event):
        origin = _attributes_origin(context)
        if (not origin or self.camera_token != origin[0] or (self.source and self.source != origin[1]) or
                not actions.available(context, actions.IMAGE_ATTRIBUTES)[0]):
            return {'CANCELLED'}
        slots = context.space_data.camera.data.background_images
        if not self.slot and len(slots) > 1:
            def draw(menu, context):
                if _attributes_origin(context) != origin:
                    return
                menu.layout.operator_context = 'INVOKE_REGION_WIN'
                for index, bg in enumerate(context.space_data.camera.data.background_images):
                    op = menu.layout.operator('object.axismeld_image_plane_attributes',
                                              text=_slot_label(index, bg), translate=False)
                    op.camera_token, op.source = origin[:2]
                    op.slot = _slot_key(origin, index, bg)

            context.window_manager.popup_menu(draw, title=iface(self.bl_label))
            return {'FINISHED'}
        if not self.slot:
            self.slot = _slot_key(origin, 0, slots[0])
        self._origin = origin
        if self._resolve(context) is None:
            return {'CANCELLED'}
        return context.window_manager.invoke_popup(self, width=360)

    def execute(self, context):
        # The popup template requires an exec callback even for native property
        # buttons. Replaying this operator must never write camera defaults.
        return {'FINISHED'} if self._resolve(context) is not None else {'CANCELLED'}

    def _resolve(self, context):
        if not getattr(self, '_origin', None) or _attributes_origin(context) != self._origin:
            return None
        for index, bg in enumerate(context.space_data.camera.data.background_images):
            if self.slot == _slot_key(self._origin, index, bg):
                return index, bg
        return None

    def draw(self, context):
        # No changes on opening. These are native camera RNA buttons, not operator defaults.
        found = self._resolve(context)
        if found is None:
            self.layout.label(text=iface('The source camera background changed.'), translate=False, icon='INFO')
            return
        index, bg = found
        camera = context.space_data.camera
        layout = self.layout
        layout.label(text=camera.name, translate=False, icon='CAMERA_DATA')
        layout.prop(camera.data, 'show_background_images', text='Background Images')
        box = layout.box()
        box.active = camera.data.show_background_images
        box.prop(bg, 'show_background_image', text=_slot_label(index, bg), translate=False)
        box.prop(bg, 'alpha')
        box.row().prop(bg, 'display_depth', expand=True)
        box.row().prop(bg, 'frame_method', expand=True)
        box.prop(bg, 'offset')
        box.prop(bg, 'rotation')
        box.prop(bg, 'scale')
        row = box.row(align=True)
        row.prop(bg, 'use_flip_x')
        row.prop(bg, 'use_flip_y')


class OBJECT_OT_axismeld_camera_background(Operator):
    bl_idname = 'object.axismeld_camera_background'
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
