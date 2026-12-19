# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Stereo controls for one selected camera, a camera group or a multi-selection."""

import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty

from . import menubar_runtime, popup_choices
from .custom_axis import text

SINGLE = 'window.stereo_editor'
MULTI = 'window.stereo_group_editor'


def _cameras(context, key):
    render = context.scene.render
    if not render.use_multiview or render.views_format != 'STEREO_3D':
        return (), 'Enable Multi-View with Stereo 3D in Output Properties first'
    if (key not in {SINGLE, MULTI} or context.mode != 'OBJECT' or
            context.window_manager.is_interface_locked or bpy.app.is_job_running('RENDER') or
            context.screen.is_animation_playing):
        return (), 'Stop playback and rendering and use Object Mode'
    active = context.view_layer.objects.active
    if key == SINGLE:
        cameras = (active,) if active and active.type == 'CAMERA' and active.select_get() else ()
    else:
        cameras = [obj for obj in context.selected_objects if obj.type == 'CAMERA']
        if len(cameras) < 2 and active and active.select_get():
            parent = active if active.type == 'EMPTY' else active.parent if active.type == 'CAMERA' else None
            if parent and parent.type == 'EMPTY':
                cameras = [obj for obj in parent.children if obj.type == 'CAMERA' and
                           context.view_layer.objects.get(obj.name) == obj]
    if not cameras or (key == MULTI and len(cameras) < 2):
        return (), ('Select a camera group or at least two cameras' if key == MULTI else 'Select a camera')
    return tuple(sorted(cameras, key=lambda obj: (obj != active, obj.name))), ''


def _identity(context, cameras):
    return (context.scene.session_uid, context.view_layer.as_pointer(),
            tuple((obj.session_uid, obj.data.session_uid, obj.name) for obj in cameras))


def target(context, key):
    cameras, _ = _cameras(context, key)
    return _identity(context, cameras) if cameras else None


def available(context, key):
    cameras, reason = _cameras(context, key)
    return bool(cameras), reason


def run(context, key):
    if not target(context, key):
        return {'CANCELLED'}
    return bpy.ops.axismeld.stereo_editor('INVOKE_DEFAULT', False, group=key == MULTI)


class AXISMELD_OT_stereo_editor(bpy.types.Operator):
    bl_idname = 'axismeld.stereo_editor'
    bl_label = 'Stereo Camera Settings'
    bl_options = {'INTERNAL'}

    group: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    camera: EnumProperty(items=popup_choices.items('camera'), options={'SKIP_SAVE'},
                         translation_context='AXISMELD_CAMERA_NAME')

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        self._key = MULTI if self.group else SINGLE
        cameras, _ = _cameras(context, self._key)
        if not self._source or not cameras:
            return {'CANCELLED'}
        self._stamp = _identity(context, cameras)
        popup_choices.bind(self, camera=[(str(obj.session_uid), obj.name, '') for obj in cameras])
        self.camera = str(cameras[0].session_uid)
        return context.window_manager.invoke_popup(self, width=390)

    def draw(self, context):
        from bl_ui.properties_data_camera import DATA_PT_camera_stereoscopy

        layout = self.layout
        owner = menubar_runtime._from_token(context, self._source, True)
        if owner:
            with menubar_runtime._override(owner):
                cameras, _ = _cameras(bpy.context, self._key)
                if cameras and self._stamp == _identity(bpy.context, cameras):
                    obj = next((o for o in cameras if str(o.session_uid) == self.camera), None)
                    if obj is not None:
                        if self.group:
                            layout.prop(self, 'camera', text=text(context, 'Camera', '摄影机'), translate=False)
                        else:
                            layout.label(text=obj.name, icon='CAMERA_STEREO', translate=False)
                        if obj.data.users > 1:
                            layout.label(text=text(context, 'Shared camera data. Edits affect its users.',
                                                   '摄影机数据已共享，编辑会影响其使用者。'),
                                         icon='LINKED', translate=False)
                        column = layout.column()
                        column.enabled = obj.data.is_editable
                        DATA_PT_camera_stereoscopy.draw_settings(column, bpy.context.scene.render, obj.data)
                        return
        layout.label(text=text(context, 'Camera selection changed. Reopen settings.',
                               '摄影机选择已变化，请重新打开设置。'), icon='INFO', translate=False)


classes = (AXISMELD_OT_stereo_editor,)
