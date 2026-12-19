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


def _shared(mode, kind, pivot, selected):
    return (mode == 'REL' and kind != 'MOVE' and pivot != 'INDIVIDUAL_ORIGINS' and
            (pivot == 'CURSOR' or len(selected) > 1 or selected[0].parent is not None))


def _object_target(context, obj, kind, path, shared=False):
    if (not obj.is_editable or obj.library or obj.override_library or obj.is_evaluated or obj.hide_select or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        raise ValueError(_t(context, 'Select editable local objects only', '请选择可编辑的本地物体'))
    if obj.constraints or obj.animation_data or obj.rigid_body:
        raise ValueError(_t(context, 'Use static objects without constraints, animation or rigid bodies',
                            '请选择无约束、动画或刚体的静态物体'))
    if obj.parent and kind != 'MOVE' and not shared:
        raise ValueError(_t(context, 'Use Relative Transform and a shared pivot for parented objects',
                            '有父级的物体请使用相对变换及共同轴心'))
    if (any(obj.delta_location) or any(obj.delta_rotation_euler) or
            tuple(obj.delta_rotation_quaternion) != (1, 0, 0, 0) or tuple(obj.delta_scale) != (1, 1, 1)):
        raise ValueError(_t(context, 'Delta transforms are not supported', '暂不支持增量变换'))
    if kind == 'ROTATE' and obj.rotation_mode in {'QUATERNION', 'AXIS_ANGLE'}:
        raise ValueError(_t(context, 'Rotation requires an Euler rotation mode', '旋转需要使用欧拉旋转模式'))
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
    shared = _shared(mode, kind, pivot, selected)
    if shared and context.screen.is_animation_playing:
        raise ValueError(_t(context, 'Stop playback before changing the shared pivot', '请在停止播放后使用共同轴心变换'))
    if (settings.use_keyframe_insert_auto or
            settings.use_proportional_edit_objects or
            settings.use_transform_data_origin or settings.use_transform_skip_children or
            settings.use_transform_pivot_point_align or (pivot == 'CURSOR' and kind != 'MOVE' and not shared)):
        raise ValueError(_t(context, 'Use a standard pivot without Auto Keying or special transform options',
                            '请使用常规轴心并关闭自动插帧及特殊变换选项'))
    if len(selected) > 1 and kind != 'MOVE' and pivot != 'INDIVIDUAL_ORIGINS' and not shared:
        raise ValueError(_t(context, 'Use Relative Transform for a shared pivot, or choose Individual Origins',
                            '共同轴心请使用相对变换，也可将轴心改为各自原点'))
    path = _PATH[kind]
    ancestors = {}
    members = set(selected)
    targets = []
    for obj in selected:
        try:
            locks = _object_target(context, obj, kind, path, shared)
            nearest = _ancestry(context, obj, members, ancestors)
            targets.append((obj, locks, nearest))
        except ValueError as error:
            raise ValueError(f'{obj.name} · {error}') from None
    # The draft must expire on changes to secondary selections or intermediate parents.
    cursor = tuple(context.scene.cursor.location) if shared and pivot == 'CURSOR' else None
    prevent = kind == 'SCALE' and getattr(context.space_data, 'axismeld_prevent_negative_scale', False)
    orders = tuple(obj.rotation_mode for obj in selected) if kind == 'ROTATE' else None
    identity = (pivot, cursor, prevent, orders, tuple(obj.session_uid for obj in selected),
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
        return (Euler(delta, 'XYZ').to_matrix() @ current.to_matrix()).to_euler(current.order, current)
    for index, value in fields.items():
        if kind == 'ROTATE':
            value = math.radians(value)
        elif mode == 'REL':
            value *= before[index]
        target[index] = value
    return target


def _origin(context, pivot, roots):
    """Object-mode bounds use participating origins, not corners of their meshes."""
    from mathutils import Vector
    if pivot == 'ACTIVE_ELEMENT':
        return context.active_object.matrix_world.translation.copy()
    if pivot == 'CURSOR':
        return context.scene.cursor.location.copy()
    coords = [tuple(obj.matrix_world.translation) for obj in roots]
    if pivot == 'BOUNDING_BOX_CENTER':
        return Vector(tuple((min(axis) + max(axis)) * .5 for axis in zip(*coords)))
    return Vector(tuple(math.fsum(axis) / len(coords) for axis in zip(*coords)))


def _basis(context, obj):
    from mathutils import Matrix
    if obj.parent is None:
        identity = Matrix.Identity(3)
        return identity, identity
    basis = (obj.parent.matrix_world @ obj.matrix_parent_inverse).to_3x3()
    try:
        return basis, basis.inverted()
    except ValueError:
        raise ValueError(_t(context, 'Parent transform cannot be inverted', '父级变换矩阵不可逆')) from None


def _shared_scale(obj, basis, factors, issue):
    # Holding local rotation fixed, each nonzero world basis vector must simply
    # change length or sign. Using its largest component avoids division by zero.
    result = list(obj.scale)
    if factors[0] == factors[1] == factors[2]:
        return [s * factors[0] for s in result]
    axes = basis @ obj.matrix_basis.to_3x3()
    for index, column in enumerate(axes.col):
        if not result[index]:
            continue
        lengths = tuple(abs(component) for component in column)
        largest = max(range(3), key=lengths.__getitem__)
        if not lengths[largest]:
            raise ValueError(issue)
        factor = factors[largest]
        if any(length > lengths[largest] * 1.0e-6 and factors[j] != factor
               for j, length in enumerate(lengths)):
            raise ValueError(issue)
        result[index] *= factor
    return result


def _shared_change(context, obj, kind, pivot, delta, factors):
    from mathutils import Matrix
    basis, inverse = _basis(context, obj)
    issue = _t(context, 'Transform would require shear. Use the handles or a uniform scale.',
               '变换需要剪切，请改用手柄或等比缩放。')
    if kind == 'ROTATE':
        current = obj.rotation_euler.copy()
        rotation = inverse @ delta @ basis @ current.to_matrix()
        gram = rotation.transposed() @ rotation
        if (any(abs(gram[i][j] - (i == j)) > 1.0e-5 for i in range(3) for j in range(3)) or
                abs(rotation.determinant() - 1.0) > 1.0e-5):
            raise ValueError(issue)
        result = rotation.to_euler(current.order, current)
    else:
        result = _shared_scale(obj, basis, factors, issue)
    offset = obj.matrix_world.translation - pivot
    difference = inverse @ ((delta - Matrix.Identity(3)) @ offset)
    return result, tuple(value + change for value, change in zip(obj.location, difference))


def _group_arguments(context, kind, targets, fields):
    from mathutils import Euler, Matrix
    roots = [obj for obj, _, ancestor in targets if ancestor is None]
    center = _origin(context, context.tool_settings.transform_pivot_point, roots)
    if kind == 'ROTATE':
        angles = tuple(_single(context, math.radians(fields.get(i, 0.0))) for i in range(3))
        if not any(angles):
            return None
        return center, Euler(angles, 'XYZ').to_matrix(), None
    factors = tuple(_single(context, fields.get(i, 1.0)) for i in range(3))
    if factors == (1.0, 1.0, 1.0):
        return None
    return center, Matrix.Diagonal(factors), factors


def apply(context, mode, values):
    """Plan all changes before touching RNA. The caller owns one Undo step."""
    if mode not in {'ABS', 'REL'}:
        raise ValueError(_t(context, 'Choose Absolute or Relative Transform', '请选择绝对或相对变换'))
    kind, path, targets, _ = _targets(context, mode)
    fields = _numbers(context, values)
    if (kind == 'SCALE' and getattr(context.space_data, 'axismeld_prevent_negative_scale', False) and
            min(fields.values()) < 0):
        raise ValueError(_t(context, 'Prevent Negative Scale is on', '防止负比例已开启'))
    shared = _shared(mode, kind, context.tool_settings.transform_pivot_point, [row[0] for row in targets])
    if shared:
        group = _group_arguments(context, kind, targets, fields)
        if group is None:
            return False
    locked = _t(context, 'A required axis is locked', '所需轴已锁定')
    changes = []
    for obj, locks, ancestor in targets:
        before = tuple(getattr(obj, path))
        try:
            if shared and ancestor is not None:
                continue
            if not obj.parent and not shared and any(locks[index] for index in fields):
                raise ValueError(locked)
            if shared:
                target, location = _shared_change(context, obj, kind, *group)
                location = tuple(_single(context, value) for value in location)
                old_location = tuple(obj.location)
                if location != old_location:
                    if (obj.is_property_readonly('location') or
                            any(locked_axis and a != b for locked_axis, a, b in
                                zip(obj.lock_location, location, old_location))):
                        raise ValueError(locked)
                    changes.append((obj, 'location', old_location, location))
            elif kind == 'MOVE':
                target = _move(context, mode, obj, ancestor, fields, before)
            else:
                target = _orient(context, obj, mode, kind, fields, before)
            result = tuple(_single(context, value) for value in target)
            if any(locks[i] and result[i] != before[i] for i in range(3)):
                raise ValueError(locked)
            if result != before:
                changes.append((obj, path, before, result))
        except (ValueError, OverflowError) as error:
            raise ValueError(f'{obj.name} · {error}') from None

    touched = []
    try:
        for obj, path, before, result in changes:
            touched.append((obj, path, before))
            setattr(obj, path, result)
            if tuple(getattr(obj, path)) != result:
                raise ValueError(_t(context, 'Value outside the supported range', '数值超出可用范围'))
    except (TypeError, ValueError, RuntimeError, OverflowError) as error:
        for owner, attr, original in reversed(touched):
            setattr(owner, attr, original)
        raise ValueError(f'{obj.name} · {error}') from None
    return bool(changes)
