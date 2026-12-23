# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Stereo controls for one selected camera, a camera group or a multi-selection."""

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import menubar_runtime, popup_choices
from .custom_axis import text

SINGLE = 'window.stereo_editor'
MULTI = 'window.stereo_group_editor'
PREVIEW = 'window.stereo_eye_preview'
LAYER = 'window.create_stereo_layer'


def _cameras(context, key):
    render = context.scene.render
    if not render.use_multiview or render.views_format != 'STEREO_3D':
        return (), 'Enable Multi-View with Stereo 3D in Output Properties first'
    if (key not in {SINGLE, MULTI, PREVIEW, LAYER} or context.mode != 'OBJECT' or
            context.window_manager.is_interface_locked or bpy.app.is_job_running('RENDER') or
            context.screen.is_animation_playing):
        return (), 'Stop playback and rendering and use Object Mode'
    if key == PREVIEW:
        return _preview_camera(context)
    if key == LAYER:
        if (getattr(context.space_data, 'type', None) != 'VIEW_3D' or
                context.window.scene != context.scene or context.window.view_layer != context.view_layer):
            return (), 'Use a 3D Viewport'
        # A missing camera is valid for browsing existing collections.
        return _layer_camera(context), ''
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
    cameras, reason = _cameras(context, key)
    if not reason and key in {PREVIEW, LAYER}:
        origin = (menubar_runtime.source_token(context), context.workspace.session_uid,
                  context.space_data.as_pointer(), _identity(context, cameras))
        if key == LAYER:
            return origin
        return (*origin, context.space_data.stereo_3d_camera, cameras[0].name)
    return _identity(context, cameras) if cameras else None


def available(context, key):
    cameras, reason = _cameras(context, key)
    return not reason and (key == LAYER or bool(cameras)), reason


def run(context, key):
    if not target(context, key):
        return {'CANCELLED'}
    if key == PREVIEW:
        return bpy.ops.object.axismeld_stereo_eye_preview('INVOKE_DEFAULT', False)
    if key == LAYER:
        return bpy.ops.object.axismeld_stereo_camera_set('INVOKE_DEFAULT', True)
    return bpy.ops.object.axismeld_stereo_editor('INVOKE_DEFAULT', False, group=key == MULTI)


def _preview_camera(context):
    from bl_ui import space_axismeld_dock as dock

    if not dock.panel_copy_available(context, hotbox=True):
        return (), 'Use an unlocked, single 3D Viewport outside Local View and Rendered shading'
    view = context.space_data
    camera = view.camera
    if (view.region_3d.view_perspective != 'CAMERA' or not camera or camera.type != 'CAMERA' or
            camera.data.type not in {'PERSP', 'ORTHO'} or context.view_layer.objects.get(camera.name) != camera):
        return (), 'Look through a perspective or orthographic camera in the current view layer'
    return (camera,), ''


def _open_eye(context, eye):
    manager = context.window_manager
    scene, layer, source = context.scene, context.view_layer, context.space_data
    camera = source.camera
    windows = {win.as_pointer() for win in manager.windows}
    screens = {win.screen.as_pointer() for win in manager.windows}
    result = bpy.ops.screen.area_dupli('INVOKE_DEFAULT', False)
    created = [win for win in manager.windows if win.as_pointer() not in windows]
    if len(created) != 1:
        return {'CANCELLED'}
    win = created[0]
    try:
        if (result != {'FINISHED'} or win.screen.as_pointer() in screens or
                win.scene != scene or win.view_layer != layer or len(win.screen.areas) != 1):
            raise RuntimeError
        area = win.screen.areas[0]
        view = area.spaces.active
        if (area.type != 'VIEW_3D' or view == source or view.camera != camera or
                view.region_3d.view_perspective != 'CAMERA'):
            raise RuntimeError
        with bpy.context.temp_override(window=win, area=area):
            # Never assign SpaceView3D.camera while the scene lock might still be on.
            view.lock_camera = False
            view.use_local_camera = True
            view.stereo_3d_camera = eye
            if (view.lock_camera or not view.use_local_camera or view.camera != camera or
                    view.stereo_3d_camera != eye):
                raise RuntimeError
            area.tag_redraw()
        return {'FINISHED'}
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        with bpy.context.temp_override(window=win):
            bpy.ops.wm.window_close('EXEC_DEFAULT', False)
        return {'CANCELLED'}


class OBJECT_OT_axismeld_stereo_eye_preview(bpy.types.Operator):
    bl_idname = 'object.axismeld_stereo_eye_preview'
    bl_label = 'New Stereo Eye Preview Window'
    bl_options = {'INTERNAL'}

    eye: EnumProperty(items=(('LEFT', 'Left Eye', ''), ('RIGHT', 'Right Eye', '')), options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._stamp = target(context, PREVIEW)
        if not self._stamp or not self._stamp[0]:
            return {'CANCELLED'}
        self.eye = 'RIGHT' if context.space_data.stereo_3d_camera == 'LEFT' else 'LEFT'
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        ui = self.layout
        ui.label(text=self._stamp[-1], icon='CAMERA_STEREO', translate=False)
        ui.row().prop(self, 'eye', expand=True)
        ui.label(text=text(context, 'Only the new window uses this eye.',
                           '仅新窗口使用此眼位。'), translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        owner = stamp and menubar_runtime._from_token(context, stamp[0], True)
        if owner:
            with menubar_runtime._override(owner):
                if target(bpy.context, PREVIEW) == stamp:
                    return _open_eye(bpy.context, self.eye)
        self.report({'WARNING'}, text(context, 'Camera view changed. Reopen preview.',
                                       '摄影机视图已变化，请重新打开预览。'))
        return {'CANCELLED'}



_COLLECTION_TAG = '_axismeld_stereo_camera_set_v1'


def _layer_camera(context):
    obj = context.view_layer.objects.active
    if (obj and obj.type == 'CAMERA' and obj.select_get() and obj.visible_get(viewport=context.space_data)
            and obj.library is None and not obj.override_library and obj.is_editable):
        return (obj,)
    return ()


def _camera_sets():
    result = {}
    for item in bpy.data.collections:
        if item.library or item.override_library or type(item.get(_COLLECTION_TAG)) is not int or item[_COLLECTION_TAG] != 1:
            continue
        cameras = tuple((obj.session_uid, obj.data.session_uid, obj.name)
                        for obj in item.objects if obj.type == 'CAMERA')
        writable = (item.is_editable and item.use_fake_user and item.users == 1 and
                    not item.asset_data and not item.children and len(cameras) == len(item.objects))
        result[str(item.session_uid)] = (item.name, item.use_fake_user, writable, cameras)
    return result


class OBJECT_OT_axismeld_stereo_camera_set(bpy.types.Operator):
    bl_idname = 'object.axismeld_stereo_camera_set'
    bl_label = 'Stereo Camera Collections'
    bl_options = {'INTERNAL', 'UNDO'}

    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    collection: EnumProperty(items=popup_choices.items('collection'), options={'SKIP_SAVE'},
                             translation_context='AXISMELD_COLLECTION_NAME')
    new_name: StringProperty(options={'SKIP_SAVE'})
    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._stamp = target(context, LAYER)
        if not self._stamp or not self._stamp[0]:
            return {'CANCELLED'}
        self._sets = _camera_sets()
        self._camera = next(iter(self._stamp[3][2]), None)
        choices = [(uid, data[0], '') for uid, data in self._sets.items()]
        if self._camera:
            choices.insert(0, ('NEW', text(context, 'Create New Collection', '新建集合'), ''))
        if not choices:
            self.report({'INFO'}, text(context, 'Select a local camera to create the first collection.',
                                       '请选中本地摄影机以创建首个集合。'))
            return {'CANCELLED'}
        popup_choices.bind(self, collection=choices)
        self.collection = choices[0][0]
        base = text(context, 'Stereo Cameras', '立体摄影机')
        self.new_name = base
        index = 1
        while self.new_name in bpy.data.collections:
            self.new_name = f'{base}.{index:03d}'
            index += 1
        return context.window_manager.invoke_props_dialog(self, width=400)

    def draw(self, context):
        ui = self.layout
        ui.prop(self, 'collection', text=text(context, 'Collection', '集合'), translate=False)
        entry = self._sets.get(self.collection)
        if entry:
            _, protected, writable, cameras = entry
            ui.label(text=text(context, 'Fake User enabled', '已开启伪用户保护') if protected else
                     text(context, 'No Fake User protection', '未开启伪用户保护'), translate=False)
            pages = max(1, (len(cameras) + 5) // 6)
            page = min(self.page, pages)
            if pages > 1:
                ui.prop(self, 'page', text=text(context, 'Page', '页码') + f' ({page}/{pages})', translate=False)
            box = ui.box()
            box.label(text=text(context, 'Cameras', '摄影机') + f' ({len(cameras)})', translate=False)
            for _, _, name in cameras[(page - 1) * 6:page * 6]:
                box.label(text=name, icon='CAMERA_DATA', translate=False)
            if not writable:
                ui.label(text=text(context, 'In use or modified. View only.', '集合已被引用或修改，仅可查看。'),
                         icon='INFO', translate=False)
                return
            if self._camera in cameras:
                ui.label(text=text(context, 'Camera already included.', '已包含该摄影机。'), translate=False)
                return
        else:
            ui.prop(self, 'new_name', text=text(context, 'Name', '名称'), translate=False)
            ui.label(text=text(context, 'New collection uses a Fake User.', '新集合将开启伪用户保护。'), translate=False)
        if self._camera:
            ui.label(text=text(context, 'Add camera · ', '添加摄影机 · ') + self._camera[2],
                     icon='CAMERA_STEREO', translate=False)
            ui.label(text=text(context, 'No scene link or camera switch.', '不链接到场景，不切换摄影机。'), translate=False)
        else:
            ui.label(text=text(context, 'Select a local camera to add it.', '请选择本地摄影机后重新打开。'),
                     icon='INFO', translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        owner = stamp and menubar_runtime._from_token(context, stamp[0], True)
        if owner and self._camera:
            with menubar_runtime._override(owner):
                if target(bpy.context, LAYER) == stamp:
                    return self._add(bpy.context)
        return {'CANCELLED'}

    def _add(self, context):
        camera = context.view_layer.objects.active
        entry = self._sets.get(self.collection)
        new = self.collection == 'NEW'
        if new:
            name = self.new_name.strip()
            if (not name or not name.isprintable() or len(name.encode('utf-8')) > 63 or
                    name in bpy.data.collections):
                self.report({'WARNING'}, text(context, 'Use a unique, short collection name.',
                                               '请使用未占用的简短集合名。'))
                return {'CANCELLED'}
        elif not entry or not entry[2] or self._camera in entry[3]:
            return {'CANCELLED'}
        elif _camera_sets().get(self.collection) != entry:
            self.report({'WARNING'}, text(context, 'Collection changed. Reopen the dialog.',
                                           '集合已变化，请重新打开。'))
            return {'CANCELLED'}
        item = None
        try:
            if new:
                item = bpy.data.collections.new(name)
                item.use_fake_user = True
                item[_COLLECTION_TAG] = 1
            else:
                item = bpy.data.collections.get((entry[0], None))
                if (not item or str(item.session_uid) != self.collection or
                        bpy.data.user_map(subset={item}).get(item)):
                    return {'CANCELLED'}
            item.objects.link(camera)
            return {'FINISHED'}
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError) as exc:
            self.report({'ERROR'}, str(exc))
            if new and item is not None:
                try:
                    item.use_fake_user = False
                    bpy.data.collections.remove(item, do_unlink=False)
                except (ReferenceError, RuntimeError, TypeError):
                    return {'FINISHED'}
            return {'CANCELLED'}



class OBJECT_OT_axismeld_stereo_editor(bpy.types.Operator):
    bl_idname = 'object.axismeld_stereo_editor'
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


classes = (OBJECT_OT_axismeld_stereo_editor, OBJECT_OT_axismeld_stereo_eye_preview, OBJECT_OT_axismeld_stereo_camera_set)
