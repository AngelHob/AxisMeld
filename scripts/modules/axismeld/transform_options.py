# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed local reset or native Apply for a fixed set of independent meshes."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, StringProperty
from bpy.types import Operator

from .custom_axis import text


def _rotation(obj):
    if obj.rotation_mode == 'QUATERNION':
        return 'rotation_quaternion', (1, 0, 0, 0)
    if obj.rotation_mode == 'AXIS_ANGLE':
        return 'rotation_axis_angle', (0, 0, 1, 0)
    return 'rotation_euler', (0, 0, 0)


def _channels(obj):
    return (('location', (0, 0, 0)), _rotation(obj), ('scale', (1, 1, 1)))


def _independent(obj, freeze):
    if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.hide_select or
            obj.parent or obj.constraints or obj.modifiers or obj.instance_type != 'NONE' or
            obj.rigid_body or obj.rigid_body_constraint or any(obj.lock_location) or
            any(obj.lock_rotation) or obj.lock_rotation_w or any(obj.lock_scale)):
        return False
    mesh = obj.data
    if (not mesh or not mesh.vertices or mesh.is_editmode or mesh.shape_keys or
            (freeze and mesh.has_custom_normals) or
            any(block.users != 1 or not block.is_editable or block.library or block.override_library or
                block.animation_data for block in (obj, mesh))):
        return False
    return (tuple(obj.delta_location) == (0, 0, 0) and tuple(obj.delta_scale) == (1, 1, 1) and
            tuple(obj.delta_rotation_euler) == (0, 0, 0) and
            tuple(obj.delta_rotation_quaternion) == (1, 0, 0, 0) and
            min(obj.scale) > 1e-6 and
            all(not obj.is_property_readonly(key) and all(isfinite(x) for x in getattr(obj, key))
                for key, _ in _channels(obj)) and
            all(isfinite(x) for row in obj.matrix_basis for x in row) and
            obj.matrix_basis.determinant() > 1e-12)


def allowed(context, freeze):
    view = context.space_data
    undo = context.preferences.edit
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            not context.active_object or not context.scene.is_editable or
            not undo.use_global_undo or not undo.undo_steps or context.screen.is_animation_playing or
            context.tool_settings.use_keyframe_insert_auto or context.tool_settings.use_transform_data_origin or
            (freeze and not bpy.ops.object.transform_apply.poll())):
        return False
    objects = set(context.selected_objects)
    return (context.active_object in objects and objects == set(context.selected_editable_objects) and
            all(_independent(obj, freeze) and obj.visible_get(view_layer=context.view_layer, viewport=view)
                for obj in objects))


def _targets(objects):
    return tuple(sorted((obj.session_uid, obj.data.session_uid, obj.name, obj.rotation_mode,
                         tuple(tuple(getattr(obj, key)) for key, _ in _channels(obj)))
                        for obj in objects))


def channel_source(context):
    """Short-lived context stamp shared by the channel popup and its child menu."""
    from hashlib import sha256
    from bl_ui import space_axismeld_dock as dock

    if (context.mode != 'OBJECT' or context.window_manager.is_interface_locked or
            not context.area or context.area.type != 'VIEW_3D'):
        return ''
    token = dock._channel_token(context)
    if not token or token in dock._scrub_preview or not allowed(context, True):
        return ''
    stamp = (token, dock._channel_view(context, token), context.workspace.session_uid,
             context.space_data.as_pointer(), context.view_layer.as_pointer(),
             dock._current(context.area), context.area.axismeld_channel_detached,
             _targets(context.selected_objects))
    return sha256(repr(stamp).encode('utf-8')).hexdigest()


def _snapshot(context, freeze):
    from .menubar_runtime import source_token

    if not allowed(context, freeze):
        return None
    token = source_token(context)
    objects = set(context.selected_objects)
    layer = context.view_layer
    if not token or objects != {obj for obj in layer.objects if obj.select_get(view_layer=layer)}:
        return None
    # Full dependency checks only when opening and accepting, never during menu layout.
    users = bpy.data.user_map(subset=objects | {obj.data for obj in objects})
    for obj in objects:
        if (users[obj.data] - {obj} or users[obj] - set(obj.users_collection) - {context.scene} or
                tuple(obj.users_scene) != (context.scene,)):
            return None
    if any(obj in objects for inst in bpy.data.objects if inst.instance_collection
           for obj in inst.instance_collection.all_objects):
        return None
    return token, freeze, context.active_object.session_uid, _targets(objects)


class TRANSFORM_OT_axismeld_transform_options(Operator):
    bl_idname = 'transform.axismeld_transform_options'
    bl_label = 'Transform Channels'
    bl_options = {'INTERNAL', 'UNDO'}

    channel_source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    freeze: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    location: BoolProperty(name='Translation', default=True, options={'SKIP_SAVE'})
    rotation: BoolProperty(name='Rotation', default=True, options={'SKIP_SAVE'})
    scale: BoolProperty(name='Scale', default=True, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._channel = self.channel_source
        if self._channel and (not self.freeze or self._channel != channel_source(context)):
            self.report({'WARNING'}, text(context, 'Reopen the Channel Box menu.', '请重新打开通道盒菜单。'))
            return {'CANCELLED'}
        self._stamp = _snapshot(context, self.freeze)
        if not self._stamp:
            self.report({'WARNING'}, text(context, 'Select independent, unlocked static meshes.',
                                           '请选择独立、未锁定的静态网格。'))
            return {'CANCELLED'}
        title = (text(context, 'Freeze Transformations', '冻结变换') if self.freeze else
                 text(context, 'Reset Transformations', '重置变换'))
        return context.window_manager.invoke_props_dialog(self, width=410, title=title)

    def draw(self, context):
        layout = self.layout
        targets = self._stamp[-1]
        layout.label(text=f"{text(context, 'Meshes', '网格')} ({len(targets)})", translate=False)
        for target in targets[:3]:
            layout.label(text=target[2], icon='MESH_DATA', translate=False)
        if len(targets) > 3:
            layout.label(text=f"… +{len(targets) - 3}", translate=False)
        row = layout.row()
        for key, en, zh in (('location', 'Translation', '平移'), ('rotation', 'Rotation', '旋转'),
                            ('scale', 'Scale', '缩放')):
            row.prop(self, key, text=text(context, en, zh), translate=False)
        if self.freeze:
            layout.label(text=text(context, 'Bake into mesh data. Local coordinates and origin may change.',
                                   '写入网格数据，局部坐标和原点可能改变。'), translate=False)
            layout.label(text=text(context, 'Generated/Object textures may change.',
                                   'Generated/Object 纹理可能变化。'), icon='ERROR', translate=False)
        else:
            layout.label(text=text(context, 'Reset local channels. Objects may move or resize.',
                                   '重置本地通道，物体位置、方向或大小可能改变。'), translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        enabled = self.location, self.rotation, self.scale
        if not any(enabled):
            self.report({'WARNING'}, text(context, 'Choose at least one channel.', '请至少选择一组通道。'))
            return {'CANCELLED'}
        if (not stamp or (self._channel and self._channel != channel_source(context)) or
                stamp != _snapshot(context, self.freeze)):
            self.report({'WARNING'}, text(context, 'Selection or transforms changed. Confirm again.',
                                           '选择或变换已改变，请重新确认。'))
            return {'CANCELLED'}
        if self.freeze:
            return bpy.ops.object.transform_apply('EXEC_DEFAULT', False, location=self.location,
                                                  rotation=self.rotation, scale=self.scale,
                                                  isolate_users=False)
        # Use the same local identity values as m3_match RESET. Avoid decomposing
        # matrix_basis, which can also change channels left unchecked.
        before = []
        try:
            for obj in context.selected_objects:
                for use, (key, value) in zip(enabled, _channels(obj)):
                    if use:
                        before.append((obj, key, tuple(getattr(obj, key))))
                        setattr(obj, key, value)
        except (AttributeError, RuntimeError, TypeError, ValueError) as error:
            for obj, key, value in reversed(before):
                setattr(obj, key, value)
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (TRANSFORM_OT_axismeld_transform_options,)
