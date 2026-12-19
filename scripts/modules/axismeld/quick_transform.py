# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Status-line numeric input. The calling operator owns source validation and Undo."""
import math
import re
import struct

from . import channel_actions, tool_hotbox


_PATH = {'MOVE': 'location', 'ROTATE': 'rotation_euler', 'SCALE': 'scale'}
_NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')


def _t(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def tool(context):
    if context.mode not in {'OBJECT', 'EDIT_MESH'} or not context.workspace:
        return ''
    return {'tools.select': 'MOVE', 'tools.move': 'MOVE', 'tools.rotate': 'ROTATE', 'tools.scale': 'SCALE'}.get(
        tool_hotbox.current_tool_root(context), '')


def _ancestry(context, obj, selected, cache):
    """Find the nearest selected ancestor without re-walking common subtrees."""
    branch = []
    seen = set()
    while obj.parent is not None:
        if obj in cache:
            ancestor = cache[obj]
            break
        parent = obj.parent
        if (obj in seen or obj.parent_type != 'OBJECT' or parent.type in {'CURVE', 'LATTICE'} or
                parent.constraints or parent.animation_data or parent.rigid_body):
            raise ValueError(_t(context, 'Use a static object parent chain', '需要静态物体父级链'))
        branch.append(obj)
        seen.add(obj)
        if parent in selected:
            ancestor = parent
            break
        obj = parent
    else:
        ancestor = None
    for part in branch:
        cache[part] = ancestor
    return ancestor


def _object_target(context, obj, kind, path):
    if (not obj.is_editable or obj.library or obj.override_library or obj.is_evaluated or obj.hide_select or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        raise ValueError(_t(context, 'Select editable local objects only', '请选择可编辑的本地物体'))
    if ((obj.parent and kind != 'MOVE') or obj.constraints or obj.animation_data or obj.rigid_body):
        raise ValueError(_t(context, 'Use static objects. Parented objects support Move only',
                            '需要无约束、动画或刚体的静态物体，有父级时仅支持移动'))
    if (any(obj.delta_location) or any(obj.delta_rotation_euler) or
            tuple(obj.delta_rotation_quaternion) != (1, 0, 0, 0) or tuple(obj.delta_scale) != (1, 1, 1)):
        raise ValueError(_t(context, 'Delta transforms are not supported', '暂不支持增量变换'))
    if kind == 'ROTATE' and obj.rotation_mode != 'XYZ':
        raise ValueError(_t(context, 'Rotation requires XYZ Euler mode', '旋转需要 XYZ 欧拉模式'))
    locks = tuple(getattr(obj, channel_actions.lock_field(path, 0)[0]))
    if obj.is_property_readonly(path) or all(locks):
        raise ValueError(_t(context, 'Transform channels are locked or read-only', '变换通道已锁定或只读'))
    return locks


def _targets(context, mode):
    kind = tool(context)
    if (context.mode != 'OBJECT' or not kind or not context.area or context.area.type != 'VIEW_3D' or
            not context.region or context.region.type != 'WINDOW' or mode not in (None, 'ABS', 'REL')):
        raise ValueError(_t(context, 'Use Q, W, E or R in Object Mode', '请在物体模式下使用 Q、W、E 或 R'))
    selected = tuple(context.selected_objects)
    if not selected or context.active_object not in selected or not context.scene.is_editable:
        raise ValueError(_t(context, 'Select editable local objects', '请选择可编辑的本地物体'))
    settings = context.tool_settings
    pivot = settings.transform_pivot_point
    if (settings.use_keyframe_insert_auto or settings.use_proportional_edit_objects or
            settings.use_transform_data_origin or settings.use_transform_skip_children or
            settings.use_transform_pivot_point_align or pivot == 'CURSOR'):
        raise ValueError(_t(context, 'Use a standard pivot without Auto Keying or special transform options',
                            '请使用常规轴心并关闭自动插帧及特殊变换选项'))
    if len(selected) > 1 and kind != 'MOVE' and pivot != 'INDIVIDUAL_ORIGINS':
        raise ValueError(_t(context, 'Choose Individual Origins for multiple rotations or scales',
                            '多物体旋转或缩放请使用各自原点'))
    path = _PATH[kind]
    ancestors = {}
    members = set(selected)
    targets = []
    for obj in selected:
        try:
            locks = _object_target(context, obj, kind, path)
            nearest = _ancestry(context, obj, members, ancestors)
            targets.append((obj, locks, nearest))
        except ValueError as error:
            raise ValueError(f'{obj.name} · {error}') from None
    # The draft must expire on changes to secondary selections or intermediate parents.
    identity = (pivot, tuple(obj.session_uid for obj in selected),
                tuple((child.session_uid, child.parent.session_uid) for child in ancestors))
    return kind, path, targets, identity


def binding(context, mode):
    try:
        return _targets(context, mode)[-1], ''
    except ValueError as error:
        return None, str(error)


def available(context, mode=None):
    key, message = binding(context, mode)
    return key is not None, message


def _single(context, value):
    # Compare at RNA storage precision before deciding whether to create an undo step.
    if math.isfinite(value) and abs(value) <= 3.4028234663852886e38:
        result = struct.unpack('f', struct.pack('f', value))[0]
        if result or not value:
            return result
    raise ValueError(_t(context, 'Value outside the supported range', '数值超出可用范围'))


def _numbers(context, values):
    if (not isinstance(values, (list, tuple)) or len(values) != 3 or
            not all(isinstance(text, str) for text in values)):
        raise ValueError(_t(context, 'Expected three text fields', '需要三个轴的文本输入'))
    fields = {i: text.strip() for i, text in enumerate(values) if text.strip()}
    if not fields or not all(_NUMBER.fullmatch(text) for text in fields.values()):
        raise ValueError(_t(context, 'Enter numbers or leave individual axes blank', '请输入数字，可留空部分轴'))
    for index, text in fields.items():
        value = float(text)
        if value == 0.0 and any(c in '123456789' for c in text.lower().partition('e')[0]):
            raise ValueError(_t(context, 'Value outside the supported range', '数值超出可用范围'))
        _single(context, value)
        fields[index] = value
    return fields


def _move(context, mode, obj, ancestor, fields, before):
    target = list(before)
    if obj.parent is None:
        for index, value in fields.items():
            target[index] = value if mode == 'ABS' else before[index] + value
        return target

    # A moving ancestor translates this whole subtree by exactly the same world delta.
    linear = (obj.parent.matrix_world @ obj.matrix_parent_inverse).to_3x3()
    try:
        inverse = linear.inverted()
    except ValueError:
        raise ValueError(_t(context, 'Parent transform cannot be inverted', '父级变换矩阵不可逆')) from None
    origin = obj.matrix_world.translation
    delta = [0.0] * 3
    for index, value in fields.items():
        if mode == 'REL':
            delta[index] = 0.0 if ancestor else value
        else:
            goal = ancestor.matrix_world.translation[index] if ancestor else value
            delta[index] = goal - origin[index]
    for i, row in enumerate(inverse):
        target[i] += math.fsum(a * b for a, b in zip(row, delta))
    return target


def _orient(context, obj, mode, kind, fields, before):
    target = list(before)
    if kind == 'ROTATE' and mode == 'REL':
        from mathutils import Euler
        delta = tuple(_single(context, math.radians(fields.get(i, 0.0))) for i in range(3))
        if not any(delta):
            return before
        current = obj.rotation_euler.copy()
        return (Euler(delta, 'XYZ').to_matrix() @ current.to_matrix()).to_euler('XYZ', current)
    for index, value in fields.items():
        if kind == 'ROTATE':
            value = math.radians(value)
        elif mode == 'REL':
            value *= before[index]
        target[index] = value
    return target


def apply(context, mode, values):
    """Plan all changes before touching RNA. The caller owns one Undo step."""
    if mode not in {'ABS', 'REL'}:
        raise ValueError(_t(context, 'Choose Absolute or Relative Transform', '请选择绝对或相对变换'))
    kind, path, targets, _ = _targets(context, mode)
    fields = _numbers(context, values)
    locked = _t(context, 'A required axis is locked', '所需轴已锁定')
    changes = []
    for obj, locks, ancestor in targets:
        before = tuple(getattr(obj, path))
        try:
            if not obj.parent and any(locks[index] for index in fields):
                raise ValueError(locked)
            if kind == 'MOVE':
                target = _move(context, mode, obj, ancestor, fields, before)
            else:
                target = _orient(context, obj, mode, kind, fields, before)
            result = tuple(_single(context, value) for value in target)
            if any(locks[i] and result[i] != before[i] for i in range(3)):
                raise ValueError(locked)
            if result != before:
                changes.append((obj, before, result))
        except ValueError as error:
            raise ValueError(f'{obj.name} · {error}') from None

    touched = []
    try:
        for obj, before, result in changes:
            touched.append((obj, before))
            setattr(obj, path, result)
            if tuple(getattr(obj, path)) != result:
                raise ValueError(_t(context, 'Value outside the supported range', '数值超出可用范围'))
    except (TypeError, ValueError, RuntimeError, OverflowError) as error:
        for owner, original in reversed(touched):
            setattr(owner, path, original)
        raise ValueError(f'{obj.name} · {error}') from None
    return bool(changes)
