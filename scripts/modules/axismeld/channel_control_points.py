# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Channel Box rows for local coordinates in the active legacy edit cage."""

from hashlib import blake2s
from math import isfinite

from .quick_transform import _single, _t


def _source(context):
    obj = context.edit_object
    if (context.mode not in {'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_LATTICE'} or not obj or
            obj != context.active_object or context.mode != 'EDIT_' + obj.type or
            not obj.data.is_editmode or not context.scene or not context.scene.is_editable or
            not context.screen or context.screen.is_animation_playing):
        raise ValueError(_t(context, 'Edit the active curve, surface or lattice with playback stopped',
                            '请停止播放并编辑活动曲线、曲面或晶格'))
    data = obj.data
    view = context.space_data
    visibility = {'view_layer': context.view_layer}
    if getattr(view, 'type', '') == 'VIEW_3D':
        visibility['viewport'] = view
    if (data.users != 1 or data.shape_keys or data.animation_data or
            any(not item.is_editable or item.library or item.override_library for item in (obj, data)) or
            not obj.visible_get(**visibility) or
            any(m.show_viewport and m.show_in_editmode and m.show_on_cage for m in obj.modifiers)):
        raise ValueError(_t(context, 'Use visible, local, single-user data without shape keys, data animation or a modified cage',
                            '需要可见且独享的本地数据，不能有形态键、数据动画或修改器编辑笼'))
    return obj


def _bezier_supported():
    import bpy
    try:
        bpy.ops.curve.axismeld_bezier_positions.get_rna_type()
    except (AttributeError, KeyError, RuntimeError):
        return False
    return True


def _groups(context, obj, only=None):
    """Yield (spline ordinal, signature, points, grid size, label prefix)."""
    data = obj.data
    identity = (obj.type, obj.session_uid, data.session_uid)
    if obj.type == 'LATTICE':
        if only not in {None, 0}:
            return
        size = (data.points_u, data.points_v, data.points_w)
        if min(size) < 1:
            return
        if not hasattr(data.points[0], 'hide'):
            raise ValueError(_t(context, 'Lattice point visibility is unavailable',
                                '当前版本无法读取晶格点的隐藏状态'))
        yield 0, (identity, size, data.use_outside), data.points, size, ''
        return

    count = len(data.splines)
    if only is not None:
        if not 0 <= only < count:
            return
        splines = ((only, data.splines[only]),)
    else:
        splines = enumerate(data.splines)
    bezier_supported = None
    for number, spline in splines:
        if spline.hide:
            continue
        if spline.type == 'BEZIER' and obj.type == 'CURVE':
            if bezier_supported is None:
                bezier_supported = _bezier_supported()
            if not bezier_supported:
                continue
            points = spline.bezier_points
        elif spline.type in {'NURBS', 'POLY'}:
            points = spline.points
        else:
            continue
        u, v = spline.point_count_u, max(1, spline.point_count_v)
        if u < 1 or (obj.type == 'CURVE' and v != 1):
            continue
        signature = (identity, count, data.dimensions, spline.as_pointer(), spline.type, u, v,
                     spline.order_u, spline.order_v, spline.use_cyclic_u, spline.use_cyclic_v)
        yield number, signature, points, (u, v, 1), f'[{number}]' if count > 1 else ''


def _location(obj, point, size, index):
    selected = getattr(point, 'select_control_point', None)
    if point.hide or not (point.select if selected is None else selected):
        return None
    u, v, w = size
    coords = (index % u, index // u % v, index // (u * v))
    if obj.type == 'LATTICE':
        if obj.data.use_outside and all(0 < i < n - 1 for i, n in zip(coords, size)):
            return None
        return coords
    return coords[:2] if obj.type == 'SURFACE' else coords[:1]


def _record(context, obj, point, signature, number, index):
    lattice = obj.type == 'LATTICE'
    prop = 'co_deform' if lattice else 'co'
    original = tuple(getattr(point, prop))
    bezier = hasattr(point, 'select_control_point')
    weight = None if lattice or bezier else point.weight
    if (len(original) not in ((3,) if lattice or bezier else (3, 4)) or
            not all(map(isfinite, original)) or (weight is not None and not isfinite(weight)) or
            point.is_property_readonly(prop)):
        raise ValueError(_t(context, 'Point coordinates or weight cannot be edited safely',
                            '控制点坐标或权重无法安全编辑'))
    state = (signature, number, index, point.as_pointer(), original, weight)
    if bezier:
        left, right = tuple(point.handle_left), tuple(point.handle_right)
        if not all(map(isfinite, left + right)):
            raise ValueError(_t(context, 'Invalid Bézier handle coordinates', '贝塞尔控制柄坐标无效'))
        state += (context.window.as_pointer(), context.area.as_pointer(), context.scene.session_uid,
                  context.view_layer.as_pointer(), left, point.handle_left_type, point.select_left_handle,
                  right, point.handle_right_type, point.select_right_handle)
    digest = blake2s(repr(state).encode('ascii'), digest_size=16).hexdigest()
    return f'{number:x}.{index:x}.{digest}', prop, original, weight


def page(context, start, limit):
    """Return a page of selected rows and whether another visible selected point follows."""
    if type(start) is not int or type(limit) is not int or start < 0 or limit < 1:
        raise ValueError(_t(context, 'Invalid point page', '控制点分页参数无效'))
    obj = _source(context)
    rows = []
    for number, signature, points, size, prefix in _groups(context, obj):
        for index, point in enumerate(points):
            location = _location(obj, point, size, index)
            if location is None:
                continue
            if start:
                start -= 1
                continue
            if len(rows) == limit:
                return tuple(rows), True
            key, _, original, _ = _record(context, obj, point, signature, number, index)
            label = prefix + ''.join(f'[{i}]' for i in location)
            rows.append((key, label, original[:3]))
    return tuple(rows), False


def _resolve(context, key):
    obj = _source(context)
    stale = _t(context, 'The selected control point changed. Reopen the row',
               '选中的控制点已变化，请重新打开该行')
    if not isinstance(key, str) or len(key) > 64:
        raise ValueError(stale)
    try:
        group, position, _ = key.split('.')
        number, index = int(group, 16), int(position, 16)
    except ValueError:
        raise ValueError(stale) from None
    for _, signature, points, size, _ in _groups(context, obj, number):
        u, v, w = size
        if not 0 <= index < u * v * w:
            break
        point = points[index]
        if _location(obj, point, size, index) is None:
            break
        current, prop, original, weight = _record(context, obj, point, signature, number, index)
        if current == key:
            address = (number, index) if hasattr(point, 'select_control_point') else None
            return obj, point, prop, original, weight, address
    raise ValueError(stale)


def read(context, key):
    """Re-resolve the exact point without keeping any live RNA references between calls."""
    return _resolve(context, key)[3][:3]


_WRITE_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, OverflowError)


def _plan(context, key, xyz):
    obj, point, prop, original, weight, address = _resolve(context, key)
    try:
        x, y, z = xyz
        values = tuple(_single(context, value) for value in (x, y, z))
    except (TypeError, ValueError, OverflowError):
        raise ValueError(_t(context, 'Enter three finite coordinates within range',
                            '请输入三个范围内的有限坐标')) from None
    if obj.type != 'LATTICE' and obj.data.dimensions == '2D' and (values[2] or original[2]):
        raise ValueError(_t(context, 'Keep local Z at zero for 2D control points',
                            '二维控制点的局部 Z 必须保持为零'))
    return obj, address, (point, prop, original, weight, values + original[3:])


def _matches(point, prop, coordinates, weight):
    try:
        return tuple(getattr(point, prop)) == coordinates and (weight is None or point.weight == weight)
    except _WRITE_ERRORS:
        return False


def _restore(attempted):
    for point, prop, original, weight, _ in reversed(attempted):
        try:
            if tuple(getattr(point, prop)) != original:
                setattr(point, prop, original)
        except _WRITE_ERRORS:
            pass
        try:
            if weight is not None and point.weight != weight:
                point.weight = weight
        except _WRITE_ERRORS:
            pass
    return all(_matches(point, prop, original, weight) for point, prop, original, weight, _ in attempted)


def _commit_bezier(owner, entries):
    import bpy
    padding = (0,) * (6 - len(entries))
    coordinates = (0.0,) * (3 * len(padding))
    return bpy.ops.curve.axismeld_bezier_positions(
        'EXEC_DEFAULT', False, object_uid=owner[0], data_uid=owner[1], count=len(entries),
        splines=tuple(address[0] for address, _, _ in entries) + padding,
        indices=tuple(address[1] for address, _, _ in entries) + padding,
        before=tuple(v for _, original, _ in entries for v in original) + coordinates,
        after=tuple(v for _, _, updated in entries for v in updated) + coordinates,
    ) == {'FINISHED'}


def apply_many(context, changes):
    """Apply one page atomically. Only the caller creates an undo step."""
    owner = None
    bezier = []
    plans = []
    seen = set()
    try:
        entries = iter(changes)
    except TypeError:
        raise ValueError(_t(context, 'Invalid control point list', '控制点列表无效')) from None
    for entry in entries:
        if len(seen) == 6:
            raise ValueError(_t(context, 'Edit up to six control points at once', '一次最多编辑六个控制点'))
        try:
            key, xyz = entry
        except (TypeError, ValueError):
            raise ValueError(_t(context, 'Invalid control point entry', '控制点条目无效')) from None
        obj, address, plan = _plan(context, key, xyz)
        identity = (str(obj.session_uid), str(obj.data.session_uid))
        if owner is not None and owner != identity:
            raise ValueError(_t(context, 'The active object changed', '活动物体已变化'))
        owner = identity
        if key in seen:
            raise ValueError(_t(context, 'Duplicate control point', '控制点重复'))
        seen.add(key)
        if plan[2] != plan[4]:
            if address is None:
                plans.append(plan)
            else:
                bezier.append((address, plan[2], plan[4]))
    if not plans and not bezier:
        return False

    attempted = []
    try:
        for plan in plans:
            point, prop, _, weight, updated = plan
            # A setter may fail after touching one or more components.
            attempted.append(plan)
            setattr(point, prop, updated)
            if not _matches(point, prop, updated, weight):
                raise RuntimeError
        if not all(_matches(point, prop, updated, weight) for point, prop, _, weight, updated in plans):
            raise RuntimeError
        # The native operator owns all Bézier handle changes. Nothing can fail after it succeeds.
        if not bezier or _commit_bezier(owner, bezier):
            return True
    except _WRITE_ERRORS:
        pass

    if not _restore(attempted):
        error = ValueError(_t(context, 'Could not restore the control point. Undo the edit',
                             '未能恢复控制点，请撤销编辑'))
        error.rollback_incomplete = True
        raise error
    raise ValueError(_t(context, 'Could not apply the point coordinates', '无法应用控制点坐标'))


def apply(context, key, xyz):
    """Update just one point. The caller owns the undo step."""
    apply_many(context, ((key, xyz),))
