# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create native cameras with independently movable aim and up controls."""

from math import isfinite, pi

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty
from mathutils import Vector

from .custom_axis import text


def _allowed(context, controls):
    view = context.space_data
    if (context.mode != 'OBJECT' or not view or view.type != 'VIEW_3D' or
            not context.region or context.region.type != 'WINDOW' or not context.region_data or
            view.local_view or view.use_local_collections or
            not view.show_object_viewport_camera or not view.show_object_select_camera or
            (controls and not (view.show_object_viewport_empty and view.show_object_select_empty))):
        return False
    layer = context.view_layer.active_layer_collection
    collection = layer.collection
    return (layer.is_visible and not layer.exclude and collection == context.collection and
            not collection.hide_select and not collection.hide_viewport and
            all(item.is_editable and not item.library and not item.override_library
                for item in (context.scene, collection)))


COMMAND_POLLS = {
    'object.create_camera.options': lambda c: _allowed(c, False),
    **{key: lambda c: _allowed(c, True) for key in (
        'object.create_camera_aim', 'object.create_camera_aim.options',
        'object.create_camera_aim_up', 'object.create_camera_aim_up.options')},
}


def _source(context, kind):
    from . import menubar_runtime

    if not _allowed(context, kind != 'CAMERA'):
        return None
    token = menubar_runtime.source_token(context)
    return token and (token, kind, context.workspace.session_uid, context.scene.session_uid,
                      context.space_data.as_pointer(), context.view_layer.active_layer_collection.as_pointer(),
                      context.collection.session_uid, tuple(context.scene.cursor.location),
                      tuple(context.region_data.view_rotation) if kind == 'CAMERA' else ())


def _create(context, op):
    controls = op.kind != 'CAMERA'
    use_up = op.kind == 'AIM_UP'
    eye = context.scene.cursor.location.copy()
    aim = eye + Vector((0, op.distance, 0))
    up = eye + Vector((0, 0, op.height))
    if (not all(map(isfinite, (*eye, op.lens, op.near, op.far))) or op.near >= op.far or
            (controls and (not isfinite(aim.y) or aim.y <= eye.y)) or
            (use_up and (not isfinite(up.z) or up.z <= eye.z))):
        op.report({'WARNING'}, text(context, 'Invalid clipping range or control distance.',
                                    '裁剪范围或控制物距离无效。'))
        return {'CANCELLED'}

    layer = context.view_layer
    active = layer.objects.active
    selected = tuple(context.selected_objects)
    created = []
    data = None
    selecting = False

    def new(name, position, camera_data=None):
        obj = bpy.data.objects.new(name, camera_data)
        created.append(obj)
        obj.location = position
        return obj

    try:
        data = bpy.data.cameras.new('Camera')
        data.lens, data.clip_start, data.clip_end = op.lens, op.near, op.far
        camera = new(data.name, eye, data)
        if not controls:
            camera.rotation_euler = context.region_data.view_rotation.to_euler()
        else:
            camera.rotation_euler.x = pi / 2
            target = new(camera.name + '_Aim', aim)
            target.empty_display_type = 'PLAIN_AXES'
            track = camera.constraints.new('DAMPED_TRACK' if use_up else 'TRACK_TO')
            track.track_axis = 'TRACK_NEGATIVE_Z'
            track.target = target
            if use_up:
                guide = new(camera.name + '_Up', up)
                guide.empty_display_type = 'ARROWS'
                roll = camera.constraints.new('LOCKED_TRACK')
                roll.lock_axis = 'LOCK_Z'
                roll.track_axis = 'TRACK_Y'
                roll.target = guide
            else:
                track.up_axis = 'UP_Y'
                track.use_target_z = False

        collection = context.collection
        for obj in created:
            collection.objects.link(obj)
        layer.update()
        selectable = context.selectable_objects
        if not all(obj in selectable and obj.visible_get(view_layer=layer, viewport=context.space_data)
                   for obj in created):
            raise RuntimeError(text(context, 'Camera or controls would be hidden or unselectable.',
                                    '摄影机或控制物会被隐藏或禁止选择。'))
        selecting = True
        for obj in selected:
            obj.select_set(False, view_layer=layer)
        camera.select_set(True, view_layer=layer)
        layer.objects.active = camera
    except (RuntimeError, ReferenceError, TypeError, ValueError, AttributeError, OverflowError) as exc:
        for obj in created:
            bpy.data.objects.remove(obj, do_unlink=True)
        if data is not None and not data.users:
            bpy.data.cameras.remove(data)
        if selecting:
            for obj in selected:
                obj.select_set(True, view_layer=layer)
            layer.objects.active = active
        op.report({'WARNING'}, str(exc))
        return {'CANCELLED'}
    return {'FINISHED'}


class OBJECT_OT_axismeld_create_camera(bpy.types.Operator):
    bl_idname = 'object.axismeld_create_camera'
    bl_label = 'Create Camera'
    bl_options = {'UNDO'}

    kind: EnumProperty(items=(('CAMERA', 'Camera', ''), ('AIM', 'Camera and Aim', ''),
                              ('AIM_UP', 'Camera, Aim and Up', '')), options={'HIDDEN', 'SKIP_SAVE'})
    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    lens: FloatProperty(default=50, min=1, soft_max=5000, options={'SKIP_SAVE'})
    near: FloatProperty(default=0.1, min=1e-6, subtype='DISTANCE', options={'SKIP_SAVE'})
    far: FloatProperty(default=1000, min=1e-6, subtype='DISTANCE', options={'SKIP_SAVE'})
    distance: FloatProperty(default=10, min=0.001, subtype='DISTANCE', options={'SKIP_SAVE'})
    height: FloatProperty(default=2, min=0.001, subtype='DISTANCE', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _allowed(context, False)

    def invoke(self, context, event):
        self._origin = _source(context, self.kind)
        if not self._origin:
            return {'CANCELLED'}
        if not self.show_options:
            return self.execute(context)
        title = {'CAMERA': ('Camera', '摄影机'), 'AIM': ('Camera and Aim', '摄影机与目标'),
                 'AIM_UP': ('Camera, Aim and Up', '摄影机、目标与上方向')}[self.kind]
        return context.window_manager.invoke_props_dialog(
            self, width=360, title=text(context, *title), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.prop(self, 'lens', text=text(context, 'Focal Length (mm)', '焦距（毫米）'), translate=False)
        layout.prop(self, 'near', text=text(context, 'Clip Start', '近裁剪'), translate=False)
        layout.prop(self, 'far', text=text(context, 'Clip End', '远裁剪'), translate=False)
        if self.kind != 'CAMERA':
            layout.prop(self, 'distance', text=text(context, 'Aim Distance (+Y)', '目标距离（+Y）'), translate=False)
        if self.kind == 'AIM_UP':
            layout.prop(self, 'height', text=text(context, 'Up Distance (+Z)', '上方向距离（+Z）'), translate=False)
        layout.label(text=text(context, 'At cursor. Keep the current view and render camera.',
                               '在游标处创建，保留当前视图和渲染摄影机。'), translate=False, icon='INFO')

    def execute(self, context):
        from . import menubar_runtime

        origin = getattr(self, '_origin', None)
        self._origin = None
        if not self.show_options:
            return _create(context, self) if _source(context, self.kind) else {'CANCELLED'}
        source = origin and menubar_runtime._from_token(context, origin[0], True)
        if source:
            with menubar_runtime._override(source):
                if _source(bpy.context, self.kind) == origin:
                    return _create(bpy.context, self)
        self.report({'WARNING'}, text(context, 'Source view, collection or cursor changed.',
                                      '来源视图、集合或游标已改变。'))
        return {'CANCELLED'}


classes = (OBJECT_OT_axismeld_create_camera,)
