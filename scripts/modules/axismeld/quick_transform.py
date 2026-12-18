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
    if context.mode != 'OBJECT' or not context.workspace:
        return ''
    return {'tools.select': 'MOVE', 'tools.move': 'MOVE', 'tools.rotate': 'ROTATE', 'tools.scale': 'SCALE'}.get(
        tool_hotbox.current_tool_root(context), '')


def _target(context, mode):
    kind = tool(context)
    if (not kind or not context.area or context.area.type != 'VIEW_3D' or
            not context.region or context.region.type != 'WINDOW' or mode not in (None, 'ABS', 'REL')):
        raise ValueError(_t(context, 'Use Q, W, E or R in Object Mode', '请在物体模式下使用 Q、W、E 或 R'))
    obj = context.active_object
    if (not obj or tuple(context.selected_objects) != (obj,) or not obj.is_editable or
            obj.library or obj.override_library or obj.is_evaluated or not context.scene.is_editable or
            obj.hide_select or not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        raise ValueError(_t(context, 'Select one editable local object', '请选择一个可编辑的本地物体'))
    settings = context.tool_settings
    if (obj.parent or obj.constraints or obj.animation_data or obj.rigid_body or
            settings.use_keyframe_insert_auto or settings.use_proportional_edit_objects or
            settings.use_transform_data_origin or settings.use_transform_skip_children or
            settings.use_transform_pivot_point_align or settings.transform_pivot_point == 'CURSOR'):
        raise ValueError(_t(context, 'Use a plain unparented object and standard pivot without Auto Keying',
                            '需要无父级、约束、动画或刚体的物体，使用常规轴心并关闭自动插帧及特殊变换选项'))
    if (any(obj.delta_location) or any(obj.delta_rotation_euler) or
            tuple(obj.delta_rotation_quaternion) != (1, 0, 0, 0) or tuple(obj.delta_scale) != (1, 1, 1)):
        raise ValueError(_t(context, 'Delta transforms are not supported', '暂不支持增量变换'))
    if kind == 'ROTATE' and obj.rotation_mode != 'XYZ':
        raise ValueError(_t(context, 'Rotation requires XYZ Euler mode', '旋转需要 XYZ 欧拉模式'))
    path = _PATH[kind]
    locks = getattr(obj, channel_actions.lock_field(path, 0)[0])
    if obj.is_property_readonly(path) or all(locks):
        raise ValueError(_t(context, 'Transform channels are locked or read-only', '变换通道已锁定或只读'))
    return obj, kind, path, locks


def available(context, mode=None):
    try:
        _target(context, mode)
    except ValueError as error:
        return False, str(error)
    return True, ''


def _single(context, value):
    # Compare at RNA storage precision before deciding whether to create an undo step.
    if math.isfinite(value) and abs(value) <= 3.4028234663852886e38:
        result = struct.unpack('f', struct.pack('f', value))[0]
        if result or not value:
            return result
    raise ValueError(_t(context, 'Value outside the supported range', '数值超出可用范围'))


def apply(context, mode, values):
    """Validate the complete submission, then assign one native transform vector."""
    obj, kind, path, locks = _target(context, mode)
    if (mode is None or not isinstance(values, (list, tuple)) or len(values) != 3 or
            not all(isinstance(text, str) for text in values)):
        raise ValueError(_t(context, 'Expected three text fields', '需要三个轴的文本输入'))
    fields = {i: text.strip() for i, text in enumerate(values) if text.strip()}
    if not fields or not all(_NUMBER.fullmatch(text) for text in fields.values()):
        raise ValueError(_t(context, 'Enter numbers or leave individual axes blank', '请输入数字，可留空部分轴'))
    before = tuple(getattr(obj, path))
    target = list(before)
    locked = _t(context, 'A required axis is locked', '所需轴已锁定')
    for index, text in fields.items():
        if locks[index]:
            raise ValueError(locked)
        value = float(text)
        if value == 0.0 and any(c in '123456789' for c in text.lower().partition('e')[0]):
            raise ValueError(_t(context, 'Value outside the supported range', '数值超出可用范围'))
        _single(context, value)
        if kind == 'ROTATE':
            value = math.radians(value)
        if mode == 'REL' and kind == 'MOVE':
            value += before[index]
        if mode == 'REL' and kind == 'SCALE':
            value *= before[index]
        target[index] = _single(context, value)
    if kind == 'ROTATE' and mode == 'REL':
        from mathutils import Euler
        delta = tuple(target[i] if i in fields else 0.0 for i in range(3))
        if not any(delta):
            return False
        current = obj.rotation_euler.copy()
        target = (Euler(delta, 'XYZ').to_matrix() @ current.to_matrix()).to_euler('XYZ', current)
    result = tuple(_single(context, value) for value in target)
    if any(locks[i] and result[i] != before[i] for i in range(3)):
        raise ValueError(locked)
    if result == before:
        return False
    setattr(obj, path, result)
    return True
