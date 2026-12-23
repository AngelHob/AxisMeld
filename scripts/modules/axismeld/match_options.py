# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Match selected channels on independent objects without decomposing untouched channels."""

from math import isclose, isfinite

import bpy
from bpy.props import BoolProperty, BoolVectorProperty, EnumProperty

from . import transform_options
from .custom_axis import text


_ACTIONS = {
    'ALL': ('Match All Transforms', '匹配全部变换'),
    'LOCATION': ('Match Translation', '匹配平移'),
    'ROTATION': ('Match Rotation', '匹配旋转'),
    'SCALE': ('Match Scale', '匹配缩放'),
}
_XYZ = (True, True, True)


def allowed(context):
    return len(context.selected_objects) >= 2 and transform_options.allowed(context, False)


def _snapshot(context, action):
    if not allowed(context):
        return None
    state = transform_options._snapshot(context, False)
    if not state:
        return None
    objects = context.selected_objects
    dimensions = tuple(sorted((ob.session_uid, tuple(ob.dimensions)) for ob in objects))
    same_euler = (context.active_object.rotation_mode not in {'QUATERNION', 'AXIS_ANGLE'} and
                  all(ob.rotation_mode == context.active_object.rotation_mode for ob in objects))
    return state, action, dimensions, same_euler


def _orientation(reference, obj):
    if reference.rotation_mode == obj.rotation_mode:
        return tuple(getattr(reference, transform_options._rotation(reference)[0]))
    rotation = reference.matrix_world.to_quaternion()
    if obj.rotation_mode == 'QUATERNION':
        return tuple(rotation)
    if obj.rotation_mode == 'AXIS_ANGLE':
        axis, angle = rotation.to_axis_angle()
        return (angle, *axis)
    return tuple(rotation.to_euler(obj.rotation_mode, obj.rotation_euler))


def _close(a, b):
    return isclose(a, b, rel_tol=2e-6, abs_tol=1e-7)


def _apply(context, operator, same_euler):
    reference = context.active_object
    axes = _XYZ if operator.action == 'ALL' else tuple(operator.axes)
    if operator.action == 'ALL':
        channels = tuple(operator.channels)
    else:
        channels = tuple(operator.action == name for name in ('LOCATION', 'ROTATION', 'SCALE'))
    if not any(axes) or not any(channels):
        operator.report({'WARNING'}, text(context, 'Choose at least one channel or axis', '请至少选择一个通道或轴'))
        return {'CANCELLED'}
    if channels[1] and not all(axes) and not same_euler:
        operator.report({'WARNING'}, text(context, 'Partial rotation requires matching Euler orders',
                                          '逐轴旋转要求相同的欧拉顺序'))
        return {'CANCELLED'}
    box = channels[2] and operator.match_dimensions
    changes = []
    targets = [ob for ob in context.selected_objects if ob != reference]
    for obj in targets:
        for channel, (key, _) in enumerate(transform_options._channels(obj)):
            if not channels[channel]:
                continue
            old = tuple(getattr(obj, key))
            new = list(old)
            if channel == 1 and all(axes):
                new = _orientation(reference, obj)
            else:
                for axis, enabled in enumerate(axes):
                    if not enabled:
                        continue
                    if channel == 2 and box:
                        size = obj.dimensions[axis]
                        goal = reference.dimensions[axis]
                        if not (isfinite(size) and isfinite(goal) and size > 1e-8 and goal > 1e-8):
                            operator.report({'WARNING'}, text(context, 'A selected axis has no usable extent',
                                                              '所选轴上的包围盒尺寸无效或为零'))
                            return {'CANCELLED'}
                        new[axis] = old[axis] * goal / size
                    else:
                        new[axis] = getattr(reference, key)[axis]
            if not all(map(isfinite, new)) or (channel == 2 and min(new) <= 1e-6):
                operator.report({'WARNING'}, text(context, 'Invalid transform result', '变换结果无效'))
                return {'CANCELLED'}
            if tuple(new) != old:
                changes.append((obj, key, old, tuple(new)))
    if not changes:
        return {'CANCELLED'}
    written = []
    try:
        for obj, key, old, new in changes:
            written.append((obj, key, old))
            setattr(obj, key, new)
        context.view_layer.update()
        if any(not _close(a, b) for obj, key, _, values in changes
               for a, b in zip(getattr(obj, key), values)):
            raise RuntimeError
        if box and any(enabled and not _close(obj.dimensions[i], reference.dimensions[i])
                       for obj in targets for i, enabled in enumerate(axes)):
            raise RuntimeError
        if channels[1] and all(axes):
            expected = reference.matrix_world.to_quaternion()
            if any(not _close(abs(expected.dot(obj.matrix_world.to_quaternion())), 1.0) for obj in targets):
                raise RuntimeError
    except Exception:
        restored = True
        for obj, key, old in reversed(written):
            try:
                setattr(obj, key, old)
            except Exception:
                restored = False
        try:
            context.view_layer.update()
            restored = restored and all(tuple(getattr(obj, key)) == old for obj, key, old in written)
        except Exception:
            restored = False
        if not restored:
            operator.report({'ERROR'}, text(context, 'Incomplete rollback. Undo this operation.',
                                            '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        operator.report({'WARNING'}, text(context, 'Transform match failed. Original values restored.',
                                          '匹配失败，已恢复原值。'))
        return {'CANCELLED'}
    return {'FINISHED'}


class TRANSFORM_OT_axismeld_match_options(bpy.types.Operator):
    bl_idname = 'transform.axismeld_match_options'
    bl_label = 'Match Transform Options'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=[(key, title, '') for key, (title, _) in _ACTIONS.items()],
                         options={'HIDDEN', 'SKIP_SAVE'})
    channels: BoolVectorProperty(size=3, default=_XYZ, options={'SKIP_SAVE'})
    axes: BoolVectorProperty(size=3, default=_XYZ, options={'SKIP_SAVE'})
    match_dimensions: BoolProperty(default=False, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._stamp = _snapshot(context, self.action)
        if not self._stamp:
            self.report({'WARNING'}, text(context, 'Select at least two independent, unlocked static meshes',
                                           '请至少选择两个独立且未锁定的静态网格'))
            return {'CANCELLED'}
        self._reference = context.active_object.name
        return context.window_manager.invoke_props_dialog(
            self, width=430, title=text(context, *_ACTIONS[self.action]), translate=False,
            confirm_text=text(context, 'Match', '匹配'))

    def draw(self, context):
        layout = self.layout
        layout.label(text=f"{text(context, 'Reference', '参照')} · {self._reference}", translate=False)
        if self.action == 'ALL':
            row = layout.row()
            for i, pair in enumerate((('Translation', '平移'), ('Rotation', '旋转'), ('Scale', '缩放'))):
                row.prop(self, 'channels', index=i, text=text(context, *pair), translate=False)
        elif self.action == 'ROTATION' and not self._stamp[3]:
            layout.label(text=text(context, 'Different orders or non-Euler rotations: full orientation only',
                                   '旋转顺序不同或使用非欧拉旋转，仅匹配完整朝向'), translate=False, icon='INFO')
        else:
            row = layout.row()
            for i, axis in enumerate('XYZ'):
                row.prop(self, 'axes', index=i, text=axis, translate=False)
        if self.action in {'ALL', 'SCALE'}:
            row = layout.row()
            row.enabled = self.action == 'SCALE' or self.channels[2]
            row.prop(self, 'match_dimensions', text=text(context, 'Match Bounding Box Size (Object Axes)',
                                                         '匹配包围盒尺寸（物体轴）'), translate=False)

    def execute(self, context):
        from . import menubar_runtime
        stamp = getattr(self, '_stamp', None)
        source = menubar_runtime._from_token(context, stamp[0][0], True) if stamp else None
        if source:
            with menubar_runtime._override(source):
                if stamp == _snapshot(bpy.context, self.action):
                    return _apply(bpy.context, self, stamp[3])
        self.report({'WARNING'}, text(context, 'Selection, transform or dimensions changed. Confirm again.',
                                      '选择、变换或尺寸已改变，请重新确认。'))
        return {'CANCELLED'}


COMMAND_POLLS = {'transform.match_' + key.lower() + '.options': allowed for key in _ACTIONS}
classes = (TRANSFORM_OT_axismeld_match_options,)
