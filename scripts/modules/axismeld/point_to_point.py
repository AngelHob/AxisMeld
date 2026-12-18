# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Move one whole, unparented mesh between two selected world points."""

from math import isfinite

import bpy
from bpy.props import BoolProperty
from bpy.types import Operator


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _pair(context):
    view = context.space_data
    settings = context.tool_settings
    if (context.mode != 'EDIT_MESH' or getattr(view, 'type', '') != 'VIEW_3D' or
            view.local_view is not None or not context.scene.is_editable or
            tuple(settings.mesh_select_mode) != (True, False, False) or
            settings.use_keyframe_insert_auto or settings.use_transform_data_origin or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps):
        return None
    active = context.active_object
    objects = tuple(context.objects_in_mode)
    if len(objects) != 2 or active not in objects:
        return None
    for obj in objects:
        if (obj.type != 'MESH' or obj.data.total_vert_sel != 1 or obj.data.users != 1 or
                not obj.visible_get(view_layer=context.view_layer, viewport=view) or
                obj.hide_select or obj.parent or obj.modifiers or obj.constraints or
                obj.rigid_body or obj.rigid_body_constraint or obj.instance_type != 'NONE' or
                obj.data.shape_keys or any(obj.lock_location) or obj.is_property_readonly('location') or
                any(not id_.is_editable or id_.library or id_.override_library or id_.animation_data
                    for id_ in (obj, obj.data))):
            return None
    return (objects[1] if objects[0] == active else objects[0]), active


def _snapshot(context):
    import bmesh
    from .menubar_runtime import source_token

    pair = _pair(context)
    source = source_token(context)
    if not pair or not source:
        return None
    stamps, points = [], []
    for obj in pair:
        if obj.children or tuple(obj.users_scene) != (context.scene,):
            return None
        bm = bmesh.from_edit_mesh(obj.data)
        vert = bm.select_history.active
        if not isinstance(vert, bmesh.types.BMVert) or not vert.select:
            vert = next((v for v in bm.verts if v.select), None)
        if vert is None or vert.hide:
            return None
        world = obj.matrix_world
        point = world @ vert.co
        if not all(isfinite(value) for value in point):
            return None
        stamps.append((obj.session_uid, obj.data.session_uid, obj.name, tuple(obj.location),
                       tuple(vert.co), tuple(tuple(row) for row in world)))
        points.append(point)
    return (source, *stamps), pair, points


class AXISMELD_OT_m3_point_to_point(Operator):
    bl_idname = 'axismeld.m3_point_to_point'
    bl_label = 'Point to Point'
    bl_options = {'UNDO'}

    reverse: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _pair(context) is not None

    def invoke(self, context, _event):
        state = _snapshot(context)
        if not state:
            self.report({'WARNING'}, _text(context, 'Use two visible vertices on independent root meshes',
                                          '请在两个独立、无子级的根网格上各选一个可见顶点'))
            return {'CANCELLED'}
        self._stamp = state[0]
        self.reverse = False
        return context.window_manager.invoke_props_dialog(
            self, width=420, title=_text(context, 'Point to Point', '点到点'), translate=False)

    def draw(self, context):
        _, first, active = self._stamp
        move, fixed = (active, first) if self.reverse else (first, active)
        self.layout.label(text=_text(context, 'Move entire object    ', '整体移动  ') + move[2], translate=False)
        self.layout.label(text=_text(context, 'Fixed target    ', '固定目标  ') + fixed[2], translate=False)
        self.layout.prop(self, 'reverse', text=_text(context, 'Move active object instead', '改为移动活动物体'),
                         translate=False)

    def execute(self, context):
        state = _snapshot(context)
        if not state or getattr(self, '_stamp', None) != state[0]:
            self.report({'WARNING'}, _text(context, 'Confirm the current point pair', '请重新确认当前点对'))
            return {'CANCELLED'}
        _, pair, points = state
        moved = int(self.reverse)
        src, dst = points[moved], points[1 - moved]
        obj = pair[moved]
        # Without parents or constraints a world-space displacement is a location delta,
        # including for non-uniformly scaled and rotated meshes. Never transform edit data.
        location = obj.location + (dst - src)
        if location == obj.location or not all(isfinite(x) for x in location):
            self.report({'WARNING'}, _text(context, 'No valid displacement', '没有有效位移'))
            return {'CANCELLED'}
        obj.location = location
        return {'FINISHED'}
