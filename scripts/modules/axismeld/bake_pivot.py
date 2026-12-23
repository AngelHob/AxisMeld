# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Explicitly bake the active tool's named orientation into one static mesh origin."""

from math import isfinite

import bpy
from bpy.types import Operator

from .custom_axis import SLOTS, text


def _mesh_target(context):
    view = context.space_data
    scene = context.scene
    obj = context.active_object
    undo = context.preferences.edit
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view or not scene or not obj or obj.type != 'MESH' or
            obj.mode != 'OBJECT' or tuple(context.selected_objects) != (obj,) or
            tuple(context.selected_editable_objects) != (obj,) or obj.hide_select or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or
            not undo.use_global_undo or not undo.undo_steps or context.screen.is_animation_playing or
            context.tool_settings.use_keyframe_insert_auto or context.tool_settings.use_transform_data_origin):
        return None
    mesh = obj.data
    if (obj.users != 1 or mesh.users != 1 or mesh.is_editmode or not mesh.vertices or
            mesh.shape_keys or mesh.has_custom_normals or obj.constraints or obj.modifiers or
            obj.parent or obj.rigid_body or obj.rigid_body_constraint or obj.instance_type != 'NONE' or
            any(obj.lock_rotation) or obj.lock_rotation_w or any(obj.lock_location) or any(obj.lock_scale) or
            tuple(obj.scale) != (1, 1, 1) or tuple(obj.delta_scale) != (1, 1, 1) or
            tuple(obj.delta_location) != (0, 0, 0) or tuple(obj.delta_rotation_euler) != (0, 0, 0) or
            tuple(obj.delta_rotation_quaternion) != (1, 0, 0, 0) or
            any(not item.is_editable or item.library or item.override_library or item.animation_data
                for item in (scene, obj, mesh))):
        return None
    return obj


def _target(context):
    from .tool_hotbox import current_tool_root

    obj = _mesh_target(context)
    if not obj:
        return None
    scene = context.scene
    tool = current_tool_root(context)
    if not tool or tool.removeprefix('tools.') not in SLOTS:
        return None
    slots = scene.transform_orientation_slots
    slot = slots[SLOTS[tool.removeprefix('tools.')]]
    axis = (slot if slot.use else slots[0]).custom_orientation
    if axis:
        return obj, tool, axis
    return None


def _independent(context, obj):
    if (obj.children or tuple(obj.users_scene) != (context.scene,) or
            any(item != obj and item.select_get(view_layer=context.view_layer)
                for item in context.view_layer.objects) or
            any(item.instance_collection and obj.name in item.instance_collection.all_objects
                for item in bpy.data.objects)):
        return False
    users = bpy.data.user_map(subset={obj, obj.data})
    return not (users[obj.data] - {obj} or users[obj] - set(obj.users_collection) - {context.scene})


def _snapshot(context):
    from .menubar_runtime import source_token

    token = source_token(context)
    target = _target(context)
    if not token or not target:
        return None
    obj, tool, axis = target
    matrix = axis.matrix
    world = obj.matrix_world
    if (not all(isfinite(x) for m in (matrix, world) for row in m for x in row) or
            not matrix.is_orthogonal or abs(matrix.determinant() - 1) > 1e-5 or
            world.to_3x3() == matrix or not _independent(context, obj)):
        return None
    return (token, obj.session_uid, obj.data.session_uid, obj.name, tool, axis.name,
            tuple(tuple(row) for row in matrix), tuple(tuple(row) for row in world), obj.rotation_mode)


class TRANSFORM_OT_axismeld_m3_bake_pivot(Operator):
    bl_idname = 'transform.axismeld_m3_bake_pivot'
    bl_label = 'Bake Custom Pivot Orientation'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _target(context) is not None

    def invoke(self, context, event):
        self._stamp = _snapshot(context)
        if not self._stamp:
            self.report({'WARNING'}, text(context, 'Choose a different custom orientation and an independent static mesh.',
                                          '请选择不同的自定义方向及无外部依赖的独立静态网格。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=490, title=text(context, 'Bake Custom Pivot Orientation', '烘焙自定义枢轴方向'),
            confirm_text=text(context, 'Bake Orientation', '烘焙方向'), translate=False)

    def draw(self, context):
        self.layout.label(text=self._stamp[3] + '    →    ' + self._stamp[5], translate=False)
        self.layout.label(text=text(context, 'Origin position and world geometry stay in place.',
                                    '原点位置和世界空间几何保持不变。'), translate=False)
        self.layout.label(text=text(context, 'Rotation channels and local vertex coordinates will change.',
                                    '旋转通道和局部顶点坐标会改变。'), translate=False)
        self.layout.label(text=text(context, 'Generated/Object coordinates and local attributes may change.',
                                    'Generated/Object 坐标和局部属性可能变化。'), icon='ERROR', translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp or stamp != _snapshot(context):
            self.report({'WARNING'}, text(context, 'Target or orientation changed. Confirm again.',
                                          '目标或方向已改变，请重新确认。'))
            return {'CANCELLED'}
        return bpy.ops.transform.axismeld_bake_pivot_axis('EXEC_DEFAULT', False, axismeld_pivot_owner=stamp[1])
