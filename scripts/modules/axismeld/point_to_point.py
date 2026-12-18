# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Align one whole, unparented mesh by confirmed world-space point pairs."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty
from bpy.types import Operator


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _pair(context, count=1):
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
        if (obj.type != 'MESH' or obj.data.total_vert_sel != count or obj.data.users != 1 or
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


def _rotation_key(obj):
    return 'rotation_quaternion' if obj.rotation_mode == 'QUATERNION' else 'rotation_euler'


def _rigid_channels(obj):
    if (obj.rotation_mode == 'AXIS_ANGLE' or any(obj.lock_rotation) or
            obj.is_property_readonly(_rotation_key(obj)) or
            any(obj.delta_location) or any(obj.delta_rotation_euler) or
            tuple(obj.delta_rotation_quaternion) != (1, 0, 0, 0) or tuple(obj.delta_scale) != (1, 1, 1) or
            not all(value > 0 and isfinite(value) for value in obj.scale)):
        return False
    if obj.rotation_mode == 'QUATERNION':
        return not obj.lock_rotation_w and abs(obj.rotation_quaternion.magnitude - 1) < 1e-6
    return True


def _ordered_snapshot(context, count):
    import bmesh
    from .menubar_runtime import source_token

    pair = _pair(context, count)
    token = source_token(context)
    if not pair or not token:
        return None
    stamps, groups = [], []
    for obj in pair:
        if not _rigid_channels(obj) or obj.children or tuple(obj.users_scene) != (context.scene,):
            return None
        bm = bmesh.from_edit_mesh(obj.data)
        if len(bm.select_history) != count:
            return None
        ordered = tuple(bm.select_history)
        if any(not isinstance(v, bmesh.types.BMVert) or v.hide or not v.select for v in ordered):
            return None
        bm.verts.index_update()
        world = obj.matrix_world
        points = tuple(world @ v.co for v in ordered)
        if not all(isfinite(x) for p in points for x in p):
            return None
        stamps.append((obj.session_uid, obj.data.session_uid, obj.name, tuple(v.index for v in ordered),
                       tuple(tuple(v.co) for v in ordered), tuple(obj.location), tuple(obj.scale),
                       obj.rotation_mode, tuple(getattr(obj, _rotation_key(obj))), tuple(map(tuple, world))))
        groups.append(points)
    return (token, *stamps), pair, groups


def _axis(points):
    direction = points[1] - points[0]
    if direction.length <= 1e-7 or not isfinite(direction.length):
        raise ValueError
    return direction.normalized()


def _frame(points, x):
    from mathutils import Matrix
    # Same signed twist as rotating the third point's projection around the aligned line.
    y = points[2] - points[0]
    z = x.cross(y)
    if z.length <= max(1e-7, y.length * 1e-5) or not isfinite(z.length):
        raise ValueError
    z.normalize()
    return Matrix((x, z.cross(x), z)).transposed()


def _placement(obj, source, target, anchor):
    x, y = _axis(source), _axis(target)
    if len(source) == 2:
        if x.dot(y) < -0.999999:
            raise ValueError  # Infinite choices of a half-turn axis.
        turn = x.rotation_difference(y)
    else:
        turn = (_frame(target, y) @ _frame(source, x).transposed()).to_quaternion()
    factor = {'START': 0.0, 'CENTER': 0.5, 'END': 1.0}[anchor]
    pivot = source[0].lerp(source[1], factor)
    fixed = target[0].lerp(target[1], factor)
    location = fixed + (turn @ (obj.location - pivot))
    key = _rotation_key(obj)
    original = getattr(obj, key).copy()
    rotation = turn @ (original if key == 'rotation_quaternion' else original.to_quaternion())
    rotation.normalize()
    if key == 'rotation_euler':
        rotation = rotation.to_euler(obj.rotation_mode, original)
    elif rotation.dot(original) < 0.0:
        rotation.negate()
    if not all(isfinite(value) for value in (*location, *rotation)):
        raise ValueError
    if location == obj.location and rotation == original:
        raise ValueError
    return key, rotation, location


def _commit_placement(obj, key, rotation, location):
    saved_rotation = getattr(obj, key).copy()
    saved_location = obj.location.copy()
    try:
        setattr(obj, key, rotation)
        obj.location = location
        if tuple(getattr(obj, key)) != tuple(rotation) or tuple(obj.location) != tuple(location):
            raise ValueError
    except (RuntimeError, ValueError, TypeError, OverflowError):
        try:
            obj.location = saved_location
        finally:
            setattr(obj, key, saved_rotation)
        return False
    return True


class _OrderedPointSnap:
    @classmethod
    def poll(cls, context):
        pair = _pair(context, cls.point_count)
        return bool(pair and all(_rigid_channels(obj) for obj in pair))

    def invoke(self, context, _event):
        state = _ordered_snapshot(context, self.point_count)
        if not state:
            self.report({'WARNING'}, _text(context, 'Select each vertex individually in matching order',
                                          '请按对应顺序逐个选择两个网格上的顶点'))
            return {'CANCELLED'}
        self._stamp = state[0]
        self.reverse = False
        if self.point_count == 2:
            self.anchor = 'START'
        title = _text(context, self.bl_label, '两点对齐到两点' if self.point_count == 2 else '三点对齐到三点')
        return context.window_manager.invoke_props_dialog(self, width=460, title=title, translate=False)

    def draw(self, context):
        _, first, active = self._stamp
        move, fixed = (active, first) if self.reverse else (first, active)
        for obj, en, zh in ((move, 'Move', '移动'), (fixed, 'Fixed', '固定')):
            self.layout.label(text=_text(context, en, zh) + '   ' + obj[2], translate=False)
            self.layout.label(text=_text(context, 'Vertex order   ', '顶点顺序   ') +
                              ' → '.join(map(str, obj[3])), translate=False)
        self.layout.prop(self, 'reverse', text=_text(context, 'Move active object instead', '改为移动活动物体'),
                         translate=False)
        if self.point_count == 2:
            row = self.layout.row(align=True)
            for key, en, zh in (('START', 'Start', '起点'), ('CENTER', 'Center', '中点'), ('END', 'End', '终点')):
                row.prop_enum(self, 'anchor', key, text=_text(context, en, zh), translate=False)
        self.layout.label(text=_text(context, 'Align anchor and orientation only. Keep scale.',
                                     '仅对齐锚点和方向，保留缩放。'), translate=False)

    def execute(self, context):
        state = _ordered_snapshot(context, self.point_count)
        if not state or state[0] != getattr(self, '_stamp', None):
            self.report({'WARNING'}, _text(context, 'Confirm the current point order', '请重新确认当前点序'))
            return {'CANCELLED'}
        _, pair, groups = state
        index = int(self.reverse)
        obj = pair[index]
        try:
            placement = _placement(obj, groups[index], groups[1 - index], getattr(self, 'anchor', 'START'))
        except (ValueError, OverflowError):
            self.report({'WARNING'}, _text(context, 'Ambiguous points or already aligned',
                                          '点位无法确定方向，或已经对齐'))
            return {'CANCELLED'}
        if not _commit_placement(obj, *placement):
            self.report({'WARNING'}, _text(context, 'Could not update the object transform', '无法更新物体变换'))
            return {'CANCELLED'}
        return {'FINISHED'}


class AXISMELD_OT_m3_two_points(_OrderedPointSnap, Operator):
    bl_idname = 'axismeld.m3_two_points'
    bl_label = '2 Points to 2 Points'
    bl_options = {'UNDO'}
    point_count = 2
    reverse: BoolProperty(options={'SKIP_SAVE'})
    anchor: EnumProperty(items=(('START', 'Start', ''), ('CENTER', 'Center', ''), ('END', 'End', '')),
                         options={'SKIP_SAVE'})


class AXISMELD_OT_m3_three_points(_OrderedPointSnap, Operator):
    bl_idname = 'axismeld.m3_three_points'
    bl_label = '3 Points to 3 Points'
    bl_options = {'UNDO'}
    point_count = 3
    reverse: BoolProperty(options={'SKIP_SAVE'})
