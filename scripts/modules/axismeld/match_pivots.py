# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Match the shared rotation and scale origin of an independent static mesh."""

from math import isfinite

import bpy
from bpy.types import Operator


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _pair(context):
    view = context.space_data
    scene = context.scene
    undo = context.preferences.edit
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view is not None or not scene or not scene.is_editable or
            scene.library or scene.override_library or scene.animation_data or
            context.tool_settings.use_keyframe_insert_auto or context.tool_settings.use_transform_data_origin or
            not undo.use_global_undo or not undo.undo_steps or context.screen.is_animation_playing):
        return None
    objects = tuple(context.selected_objects)
    active = context.active_object
    if len(objects) != 2 or active not in objects:
        return None
    for obj in objects:
        if (obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.data.is_editmode or
                not obj.data.vertices or obj.data.users != 1 or obj.data.shape_keys or
                obj.hide_select or not obj.visible_get(view_layer=context.view_layer, viewport=view) or
                obj.parent or obj.constraints or obj.modifiers or obj.instance_type != 'NONE' or
                obj.rigid_body or obj.rigid_body_constraint or obj.is_property_readonly('location') or
                any(obj.lock_location) or any(not item.is_editable or item.library or
                                             item.override_library or item.animation_data
                                             for item in (obj, obj.data))):
            return None
    moving = objects[1] if objects[0] == active else objects[0]
    return moving, active


def _snapshot(context):
    from .menubar_runtime import source_token

    pair = _pair(context)
    token = source_token(context)
    if not pair or not token:
        return None
    stamps = []
    for obj in pair:
        matrix = obj.matrix_world
        if (obj.children or tuple(obj.users_scene) != (context.scene,) or
                not all(isfinite(x) for row in matrix for x in row) or
                not 1e-6 <= min(matrix.to_scale()) <= max(matrix.to_scale()) <= 1e6 or
                tuple(obj.delta_scale) != (1, 1, 1) or tuple(obj.delta_location) != (0, 0, 0) or
                tuple(obj.delta_rotation_euler) != (0, 0, 0) or tuple(obj.delta_rotation_quaternion) != (1, 0, 0, 0)):
            return None
        stamps.append((obj.session_uid, obj.data.session_uid, obj.name, tuple(tuple(row) for row in matrix)))
    moving, target = pair
    if moving.matrix_world.translation == target.matrix_world.translation:
        return None
    # Reject other users such as constraint targets and driver inputs before moving the origin.
    users = bpy.data.user_map(subset={moving, moving.data})
    if (users[moving.data] - {moving} or
            users[moving] - set(moving.users_collection) - {context.scene}):
        return None
    return (token, *stamps), pair


class TRANSFORM_OT_axismeld_m3_match_pivots(Operator):
    bl_idname = 'transform.axismeld_m3_match_pivots'
    bl_label = 'Match Pivots'
    bl_options = {'UNDO'}

    @classmethod
    def poll(cls, context):
        return _pair(context) is not None

    def invoke(self, context, _event):
        state = _snapshot(context)
        if not state:
            self.report({'WARNING'}, _text(context, 'Use two independent static meshes with different origins',
                                          '请选择两个原点不同、无层级和外部依赖的独立静态网格'))
            return {'CANCELLED'}
        self._stamp = state[0]
        return context.window_manager.invoke_props_dialog(
            self, width=460, title=_text(context, 'Match Pivots', '匹配枢轴'), translate=False)

    def draw(self, context):
        _, moving, target = self._stamp
        self.layout.label(text=_text(context, 'Move origin of    ', '移动原点    ') + moving[2], translate=False)
        self.layout.label(text=_text(context, 'To active origin    ', '对齐活动物体原点    ') + target[2], translate=False)
        self.layout.label(text=_text(context, 'Rotation and scale share one origin. Geometry stays in place.',
                                     '旋转和缩放共用一个原点。几何体保持原位。'), translate=False)
        self.layout.label(text=_text(context, 'Local vertex coordinates and object location will change.',
                                     '局部顶点坐标和物体位置通道会改变。'), translate=False)

    def execute(self, context):
        state = _snapshot(context)
        if not state or state[0] != getattr(self, '_stamp', None):
            self.report({'WARNING'}, _text(context, 'Selection or transforms changed. Reopen Match Pivots.',
                                          '选择或变换已改变，请重新打开匹配枢轴。'))
            return {'CANCELLED'}
        moving, target = state[1]
        cursor = context.scene.cursor
        saved = cursor.location.copy()
        with context.temp_override(object=moving, active_object=moving, selected_objects=[moving],
                                   selected_editable_objects=[moving]):
            if not bpy.ops.object.origin_set.poll():
                return {'CANCELLED'}
            try:
                cursor.location = target.matrix_world.translation
                return bpy.ops.object.origin_set('EXEC_DEFAULT', False, type='ORIGIN_CURSOR')
            finally:
                cursor.location = saved
