# SPDX-License-Identifier: GPL-2.0-or-later
"""Static rotation-order edits. Never convert an action or decompose a transform."""

from math import degrees, isfinite

import bpy
from bpy.props import EnumProperty
from mathutils import Quaternion, Vector


_ORDERS = ('XYZ', 'XZY', 'YXZ', 'YZX', 'ZXY', 'ZYX')
_ITEMS = tuple((order, order, '') for order in _ORDERS)
_HINT = 'For animated, constrained, locked or shared objects use Blender Object Properties > Transform'


def _eligible(obj, dialog):
    if (not obj.is_editable or obj.library or obj.override_library or obj.animation_data or
            obj.constraints or obj.parent or obj.rigid_body or obj.is_instancer or
            any(obj.lock_rotation) or obj.is_property_readonly('rotation_mode') or
            obj.is_property_readonly('rotation_euler') or any(obj.delta_location) or
            any(obj.delta_rotation_euler) or tuple(obj.delta_rotation_quaternion) != (1, 0, 0, 0) or
            tuple(obj.delta_scale) != (1, 1, 1)):
        return False
    if obj.rotation_mode in _ORDERS:
        return True
    if dialog or obj.lock_rotation_w:
        return False
    if obj.rotation_mode == 'QUATERNION':
        return abs(obj.rotation_quaternion.magnitude - 1) < 1e-6
    return obj.rotation_mode == 'AXIS_ANGLE' and abs(Vector(obj.rotation_axis_angle[1:]).length - 1) < 1e-6


def _available(context, dialog):
    if context.mode != 'OBJECT' or not context.scene or not context.scene.is_editable:
        return False
    objects = tuple(context.selected_objects)
    if dialog and (len(objects) != 1 or objects[0] != context.active_object or
                   getattr(context.area, 'type', '') != 'VIEW_3D'):
        return False
    return bool(objects) and all(_eligible(obj, dialog) for obj in objects)


def _dialog(context):
    return _available(context, True)


def _direct(context):
    return _available(context, False)


def _matrix(matrix):
    return tuple(map(tuple, matrix))


def _state(obj):
    return (obj.rotation_mode, tuple(obj.rotation_euler), tuple(obj.rotation_quaternion),
            tuple(obj.rotation_axis_angle), tuple(obj.location), tuple(obj.scale),
            _matrix(obj.matrix_basis), _matrix(obj.matrix_world))


def _snapshot(context, dialog):
    if not _available(context, dialog):
        raise ValueError(_HINT)
    objects = tuple(context.selected_objects)
    users = bpy.data.user_map(subset=set(objects))
    entries = []
    for obj in objects:
        if (tuple(obj.users_scene) != (context.scene,) or
                users[obj] - set(obj.users_collection) - {context.scene}):
            raise ValueError(_HINT)
        state = _state(obj)
        if not (all(isfinite(x) for field in state[1:6] for x in field) and
                all(isfinite(x) for matrix in state[6:] for row in matrix for x in row)):
            raise ValueError('Invalid transform')
        entries.append((obj, state))
    if any(o.instance_collection and any(obj.name in o.instance_collection.all_objects for obj in objects)
           for o in bpy.data.objects):
        raise ValueError(_HINT)
    stamp = (context.scene.session_uid, context.view_layer.as_pointer(),
             tuple((obj.session_uid, obj.name, state) for obj, state in entries))
    return entries, stamp


def _rotation(state):
    mode, euler, quat, axis = state[:4]
    if mode == 'QUATERNION':
        return Quaternion(quat).normalized()
    if mode == 'AXIS_ANGLE':
        return Quaternion(Vector(axis[1:]), axis[0])
    from mathutils import Euler
    return Euler(euler, mode).to_quaternion()


def _gimbal(state):
    rotation = _rotation(state)
    scores = {}
    for order in _ORDERS:
        angles = state[1] if order == state[0] else rotation.to_euler(order)
        angle = degrees(angles['XYZ'.index(order[1])]) % 180.0
        scores[order] = min(angle, 180.0 - angle) / 90.0
    return scores


def _close(a, b):
    return all(abs(x - y) <= 1e-5 * max(1.0, abs(x), abs(y))
               for ra, rb in zip(a, b) for x, y in zip(ra, rb))


def _apply(op, context, dialog):
    try:
        entries, stamp = _snapshot(context, dialog)
        if dialog and stamp != getattr(op, '_initial', None):
            raise ValueError('Object, selection or transform changed. Reopen Reorder Rotation')
    except (RuntimeError, ValueError, ReferenceError) as error:
        op.report({'WARNING'}, str(error))
        return {'CANCELLED'}

    written = []
    try:
        for obj, state in entries:
            if state[0] == op.order:
                continue
            written.append((obj, state))
            # No animation data is allowed. Blender uses its static quaternion
            # conversion path, leaving location, signed scale and animation alone.
            obj.convert_rotation_mode(op.order, bake=False)
            obj.update_tag(refresh={'OBJECT'})
        if not written:
            return {'CANCELLED'} if dialog else {'FINISHED'}
        context.view_layer.update()
        for obj, before in written:
            after = _state(obj)
            if (after[0] != op.order or before[2:6] != after[2:6] or
                    not _close(_rotation(before).to_matrix(), _rotation(after).to_matrix()) or
                    not _close(before[6], after[6]) or not _close(before[7], after[7])):
                raise ValueError('Could not preserve the current transform')
    except Exception as error:
        failed = False
        for obj, state in reversed(written):
            try:
                mode, euler, quat, axis = state[:4]
                if obj.rotation_mode != mode:
                    obj.rotation_mode = mode
                if tuple(obj.rotation_euler) != euler:
                    obj.rotation_euler = euler
                if tuple(obj.rotation_quaternion) != quat:
                    obj.rotation_quaternion = quat
                if tuple(obj.rotation_axis_angle) != axis:
                    obj.rotation_axis_angle = axis
                failed |= _state(obj)[:6] != state[:6]
            except Exception:
                failed = True
        if failed:
            op.report({'WARNING'}, 'Rotation recovery incomplete. Undo required')
            return {'FINISHED'}
        op.report({'WARNING'}, str(error))
        return {'CANCELLED'}
    return {'FINISHED'}


class OBJECT_OT_axismeld_m3_rotation_order(bpy.types.Operator):
    bl_idname = 'object.axismeld_m3_rotation_order'
    bl_label = 'Set Rotation Order'
    bl_options = {'REGISTER', 'UNDO'}
    order: EnumProperty(items=_ITEMS)

    @classmethod
    def poll(cls, context):
        return _direct(context)

    def execute(self, context):
        return _apply(self, context, False)


class OBJECT_OT_axismeld_m3_reorder_rotation(bpy.types.Operator):
    bl_idname = 'object.axismeld_m3_reorder_rotation'
    bl_label = 'Reorder Rotation'
    bl_options = {'INTERNAL', 'UNDO'}
    order: EnumProperty(items=_ITEMS, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _dialog(context)

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        from bl_ui.space_axismeld_layout import _t
        self._source = runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        try:
            entries, self._initial = _snapshot(context, True)
            obj, state = entries[0]
            self.order = self._current = state[0]
            self._name = obj.name
            self._scores = _gimbal(state)
        except (RuntimeError, ValueError, ReferenceError) as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, title=_t(context, 'Reorder Rotation', '重排旋转顺序'), width=365, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.label(text=self._name + '  ·  ' + self._current, translate=False)
        layout.label(text=_t(context, 'Gimbal lock proximity at the current pose',
                             '当前姿态接近万向锁的程度'), translate=False)
        col = layout.column(align=True)
        for order, value in self._scores.items():
            row = col.split(factor=0.3, align=True)
            row.prop_enum(self, 'order', order, text=order, translate=False)
            row.progress(factor=value, type='BAR', text=f'{value:.1%}', translate=False)
        layout.label(text=_t(context, '100% at ±90° on the middle axis. No baking.',
                             '中间轴为 ±90° 时达到 100%，不烘焙动画。'), translate=False)
        layout.label(text=_t(context, 'Keeps the pose. Full turns may change.',
                             '保持姿态，整圈旋转数可能改变。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            return _apply(self, bpy.context, True)


COMMAND_POLLS = {'transform.rotation_order_' + order.lower(): _direct for order in _ORDERS}
COMMAND_POLLS['transform.reorder_rotation'] = _dialog
