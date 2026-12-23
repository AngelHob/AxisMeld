# SPDX-License-Identifier: GPL-2.0-or-later
"""Create one editable shape-key driver from one bone rotation channel."""

from math import degrees, isfinite, pi

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, StringProperty

from . import menubar_runtime, pose_correction


KEY = 'deform.pose_interpolator'
OPTIONS = KEY + '.options'
_ERRORS = (AttributeError, IndexError, KeyError, ReferenceError, RuntimeError, TypeError,
           ValueError, OverflowError)


def _t(en, zh):
    return zh if bpy.app.translations.locale.startswith('zh') else en


def _inputs(context):
    from bl_ui.space_axismeld_channel_blends import _editable

    if not pose_correction.available(context)[0]:
        return None
    obj = context.active_object
    keys = obj.data.shape_keys
    prefs = context.preferences.edit
    bindings = pose_correction._bindings(obj)
    if (len(bindings) != 1 or not prefs.use_global_undo or not prefs.undo_steps or
            not _editable(context, obj, keys) or obj.hide_select):
        return None
    rig = bindings[0][1]
    if (rig.mode != 'OBJECT' or rig.data.pose_position != 'POSE' or not rig.pose.bones or
            rig.data.users - int(rig.data.use_fake_user) != 1 or
            context.view_layer.objects.get(rig.name) != rig or
            any(not item.is_editable or item.library or item.override_library or item.is_evaluated
                for item in (context.scene, rig, rig.data))):
        return None
    if (rig.parent or rig.constraints or rig.modifiers or rig.rigid_body or rig.rigid_body_constraint or
            any(item.animation_data and (item.animation_data.drivers or item.animation_data.use_tweak_mode)
                for item in (rig, rig.data))):
        return None
    data = keys.animation_data
    if data and (data.action or data.nla_tracks or data.use_tweak_mode):
        return None
    return obj, keys, rig


def _allowed(context):
    try:
        return _inputs(context) is not None
    except _ERRORS:
        return False


def _choices(context, obj, keys, rig):
    # Run the scene and bone scans only at invocation and confirmation.
    if (any(tuple(item.users_scene) != (context.scene,) for item in (obj, rig)) or
            any(b.constraints for b in rig.pose.bones)):
        raise ValueError(_t('Use a single-scene rig without pose constraints',
                            '请使用仅属当前场景且无姿态约束的骨架'))
    bones = {}
    for bone in rig.pose.bones:
        if min(bone.scale) <= 0 or not all(map(isfinite, bone.scale)):
            continue
        rotation = tuple(bone.matrix_basis.to_euler('XYZ'))
        if all(map(isfinite, rotation)):
            bones[bone.name] = (bone.as_pointer(), bone.bone.as_pointer(), rotation)

    paths = {block.path_from_id('value'): block for block in keys.key_blocks}
    data = keys.animation_data
    drivers = tuple((fc.data_path, fc.array_index, fc.as_pointer()) for fc in data.drivers) if data else ()
    if any(path not in paths or index != 0 for path, index, _ in drivers):
        raise ValueError(_t('Shape keys have other driver dependencies', '形态键存在其他驱动依赖'))
    taken = {path for path, _, _ in drivers}
    shapes = {}
    for path, block in paths.items():
        if (block == keys.reference_key or block.lock_shape or block.mute or
                block.is_property_readonly('value') or path in taken):
            continue
        if all(map(isfinite, (block.value, block.slider_min, block.slider_max))):
            shapes[block.name] = (block.as_pointer(), path, block.value, block.slider_min, block.slider_max)
    if not bones or not shapes:
        raise ValueError(_t('No suitable pose bone or editable undriven shape key',
                            '没有可用的姿态骨骼或未受驱动的可编辑形态键'))
    return (pose_correction.target(context), context.workspace.session_uid,
            context.scene.frame_current_final, obj.name, rig.name, drivers, bones, shapes)


def _mapping(op):
    bones, shapes = op._source[-2:]
    if op.bone_name not in bones:
        raise ValueError(_t('Choose one bone with positive scale', '请选择缩放为正的骨骼'))
    if op.shape_name not in shapes:
        raise ValueError(_t('Choose an unlocked, unmuted, undriven non-basis key',
                            '请选择未锁定、未静音、无驱动的非基形键'))
    _, path, old, low, high = shapes[op.shape_name]
    if op.show_options:
        a, b = (op.start_angle, op.start_weight), (op.end_angle, op.end_weight)
    else:
        a, b = (0.0, 0.0), (pi / 2, 1.0)
    if (not all(map(isfinite, (*a, *b))) or abs(a[0] - b[0]) <= 0.0001 or a[1] == b[1]):
        raise ValueError(_t('Use distinct angles and weights', '请使用不同的起止角度和权重'))
    if not all(max(0.0, low) <= weight <= min(1.0, high) for _, weight in (a, b)):
        raise ValueError(_t('Both weights must fit the key slider and 0–1',
                            '两端权重须同时在滑块范围及 0–1 之间'))
    left, right = sorted((a, b))
    angle = bones[op.bone_name][2]['XYZ'.index(op.axis)]
    factor = max(0.0, min(1.0, (angle - left[0]) / (right[0] - left[0])))
    return path, (left, right), angle, old, left[1] + factor * (right[1] - left[1])


def _create(keys, rig, path, bone_name, axis, endpoints):
    # drivers.new rejects an existing path and allocates two native driver control points.
    empty = keys.animation_data is None
    curve = None
    try:
        data = keys.animation_data_create()
        curve = data.drivers.new(path, index=0)
        driver = curve.driver
        if len(curve.keyframe_points) != 2 or curve.modifiers or driver.variables:
            raise ValueError
        driver.type = 'AVERAGE'
        variable = driver.variables.new()
        variable.type = 'TRANSFORMS'
        ref = variable.targets[0]
        ref.id = rig
        ref.bone_target = bone_name
        ref.transform_space = 'TRANSFORM_SPACE'
        ref.rotation_mode = 'XYZ'
        ref.transform_type = 'ROT_' + axis
        if ref.id != rig or ref.bone_target != bone_name:
            raise ValueError
        curve.extrapolation = 'CONSTANT'
        for point, coords in zip(curve.keyframe_points, endpoints):
            point.co = coords
            point.interpolation = 'LINEAR'
        curve.update()
        keys.update_tag()
        return True
    except _ERRORS:
        data = keys.animation_data
        if curve is not None:
            data.drivers.remove(curve)
        if empty and data and not (data.action or data.nla_tracks or data.drivers):
            keys.animation_data_clear()
        return False


class POSE_OT_axismeld_pose_interpolator(bpy.types.Operator):
    bl_idname = 'pose.axismeld_pose_interpolator'
    bl_label = 'Create Bone Rotation Shape Key Driver'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    shape_name: StringProperty(options={'SKIP_SAVE'})
    bone_name: StringProperty(options={'SKIP_SAVE'})
    axis: EnumProperty(items=(('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', '')), options={'SKIP_SAVE'})
    start_angle: FloatProperty(subtype='ANGLE', min=-pi, max=pi, options={'SKIP_SAVE'})
    end_angle: FloatProperty(subtype='ANGLE', min=-pi, max=pi, default=pi / 2, options={'SKIP_SAVE'})
    start_weight: FloatProperty(min=0, max=1, options={'SKIP_SAVE'})
    end_weight: FloatProperty(min=0, max=1, default=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        self._options = self.show_options
        try:
            inputs = _inputs(context)
            if not self._token or not inputs:
                return {'CANCELLED'}
            self._source = _choices(context, *inputs)
            obj, keys, rig = inputs
            current = obj.active_shape_key
            bone = rig.data.bones.active
            self.shape_name = current.name if current and current.name in self._source[-1] else ''
            self.bone_name = bone.name if bone and bone.name in self._source[-2] else ''
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        except _ERRORS:
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=435, title=_t('Create Bone Rotation Shape Key Driver', '创建骨骼旋转形态键驱动'),
            confirm_text=_t('Create Driver', '创建驱动'))

    def check(self, context):
        return True

    def draw(self, context):
        layout = self.layout
        obj = context.active_object
        if pose_correction.target(context) != self._source[0]:
            layout.label(text=_t('Reopen the command', '请重新打开命令'), icon='ERROR', translate=False)
            return
        rig = pose_correction._bindings(obj)[0][1]
        layout.label(text=obj.name + ' · ' + rig.name, translate=False)
        layout.prop_search(self, 'bone_name', rig.pose, 'bones', text=_t('Bone', '骨骼'), translate=False)
        layout.prop_search(self, 'shape_name', obj.data.shape_keys, 'key_blocks',
                           text=_t('Shape Key', '形态键'), translate=False)
        layout.prop(self, 'axis', expand=True)
        layout.label(text=_t('Transform Space · XYZ Euler · No parent or constraints',
                             '变换空间 · XYZ 欧拉角 · 不含父级和约束'), translate=False)
        if self.show_options:
            for angle, weight, label in (('start_angle', 'start_weight', _t('Start', '起点')),
                                         ('end_angle', 'end_weight', _t('End', '终点'))):
                row = layout.row(align=True)
                row.prop(self, angle, text=label, translate=False)
                row.prop(self, weight, text=_t('Weight', '权重'), translate=False)
        else:
            layout.label(text=_t('Rotation 0° → 90° · Weight 0 → 1', '旋转 0° → 90° · 权重 0 → 1'),
                         translate=False)
        layout.label(text=_t('Linear between endpoints, constant outside',
                             '端点间线性变化，范围外保持端点权重'), translate=False)
        try:
            _, _, angle, old, new = _mapping(self)
        except ValueError as exc:
            layout.label(text=str(exc), icon='INFO', translate=False)
            return
        layout.label(text=_t('Current pose', '当前姿态') + f'  {degrees(angle):.3f}°  ·  ' +
                     _t('Weight', '权重') + f'  {old:.5g} → {new:.5g}', translate=False)
        layout.label(text=_t('May deform immediately. Euler angles can jump.',
                             '可能立即变形。欧拉角跨界时可能跳变。'), icon='ERROR', translate=False)

    def execute(self, context):
        origin = getattr(self, '_source', None)
        if not origin or self.show_options != self._options:
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, self._token, True)
        if not source:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                inputs = _inputs(ctx)
                if not inputs or _choices(ctx, *inputs) != origin:
                    raise ValueError(_t('Source or pose changed. Reopen the command.',
                                        '来源或姿态已改变，请重新打开命令'))
                path, endpoints, _, _, _ = _mapping(self)
                self._source = None
                _, keys, rig = inputs
                try:
                    if _create(keys, rig, path, self.bone_name, self.axis, endpoints):
                        return {'FINISHED'}
                except _ERRORS:
                    self.report({'ERROR'}, _t('Driver cleanup incomplete. Undo this operation.',
                                              '驱动未能完整回退，请撤销本次操作。'))
                    return {'FINISHED'}
                self.report({'WARNING'}, _t('Could not create driver', '无法创建驱动'))
        except ValueError as exc:
            self.report({'WARNING'}, str(exc))
        except _ERRORS:
            self.report({'WARNING'}, _t('Reopen the command', '请重新打开命令'))
        return {'CANCELLED'}


classes = (POSE_OT_axismeld_pose_interpolator,)
COMMAND_POLLS = {KEY: _allowed, OPTIONS: _allowed}
