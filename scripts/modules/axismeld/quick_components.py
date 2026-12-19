# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Status-line world input on Blender edit meshes. Only visit vertices on focus or submit."""

from array import array
import math

import bmesh
from mathutils import Euler, Matrix, Vector

from .quick_transform import _numbers, _single, _t, tool


class SelectionChanged(ValueError):
    """An obsolete draft cannot be corrected by editing the numbers."""


def _targets(context, mode):
    kind = tool(context)
    view = context.space_data
    settings = context.tool_settings
    if (context.mode != 'EDIT_MESH' or not kind or mode not in {'ABS', 'REL'} or
            getattr(view, 'type', '') != 'VIEW_3D' or getattr(context.region, 'type', '') != 'WINDOW' or
            not context.edit_object or not context.scene.is_editable or context.screen.is_animation_playing):
        raise ValueError(_t(context, 'Use Q, W, E or R with editable mesh components and stop playback',
                            '请选择网格组件并使用 Q、W、E 或 R，暂停播放'))
    pivot = settings.transform_pivot_point
    if kind != 'MOVE':
        if mode != 'REL':
            raise ValueError(_t(context, 'Use Relative Transform for component rotation or scale',
                                '请使用相对变换旋转或缩放组件'))
        if pivot not in {'MEDIAN_POINT', 'BOUNDING_BOX_CENTER', 'CURSOR'}:
            raise ValueError(_t(context, 'Choose Median Point, Bounding Box Center or 3D Cursor',
                                '请选择中点、包围盒中心或三维游标'))
    if settings.use_proportional_edit or settings.use_mesh_automerge:
        raise ValueError(_t(context, 'Turn off Proportional Editing and Auto Merge for numeric input',
                            '数值输入需要关闭比例编辑与自动合并'))
    if getattr(view, 'axismeld_preserve_uv', False) or settings.use_transform_correct_face_attributes:
        raise ValueError(_t(context, 'Use handles with Preserve UVs or Correct Face Attributes',
                            '保留 UV 或校正面属性时请使用手柄'))
    if kind == 'MOVE' and (getattr(view, 'axismeld_move_edge_slide', False) or
                           getattr(view, 'axismeld_move_surface_slide', False)):
        raise ValueError(_t(context, 'Turn off edge and surface slide for world positions',
                            '输入世界坐标前请关闭边滑移和曲面滑移'))

    targets = []
    for obj in context.objects_in_mode_unique_data:
        mesh = obj.data
        if obj.type != 'MESH' or not mesh.is_editmode or not mesh.total_vert_sel:
            continue
        if (not obj.is_editable or obj.library or obj.override_library or not mesh.is_editable or
                mesh.library or mesh.override_library or mesh.users != 1 or mesh.shape_keys or
                not obj.visible_get(view_layer=context.view_layer, viewport=view) or
                any(m.show_viewport and m.show_in_editmode and m.show_on_cage for m in obj.modifiers)):
            raise ValueError(_t(context, 'Select unshared local meshes without shape keys or a modified edit cage',
                                '需要独享的本地网格，不能有形态键或修改器编辑笼'))
        if mesh.use_mirror_x or mesh.use_mirror_y or mesh.use_mirror_z:
            raise ValueError(_t(context, 'Use handles for mirrored components', '对称编辑时请使用手柄'))
        targets.append(obj)
    if not targets:
        raise ValueError(_t(context, 'Select vertices, edges or faces', '请选择点、边或面'))
    return kind, targets


def binding(context, mode):
    try:
        kind, objects = _targets(context, mode)
    except ValueError as error:
        return None, str(error)
    pivot = context.tool_settings.transform_pivot_point
    cursor = tuple(context.scene.cursor.location) if kind != 'MOVE' and pivot == 'CURSOR' else ()
    meshes = tuple((obj.session_uid, obj.data.session_uid, obj.data.total_vert_sel, obj.data.total_edge_sel,
                    obj.data.total_face_sel, tuple(tuple(row) for row in obj.matrix_world)) for obj in objects)
    return (kind, context.edit_object.session_uid, tuple(context.tool_settings.mesh_select_mode),
            pivot, cursor, meshes), ''


def _capture(context, objects, *, collect=False):
    # Keep no live BM elements in the window draft. Compare iteration slots and exact float positions.
    stamps, live = [], []
    for obj in objects:
        bm = bmesh.from_edit_mesh(obj.data)
        indices = array('I')
        coords = array('f')
        verts = []
        for i, vert in enumerate(bm.verts):
            if not vert.select:
                continue
            if vert.hide or not all(map(math.isfinite, vert.co)):
                raise ValueError(_t(context, 'Selection has hidden or invalid vertices',
                                    '选择中包含隐藏点或无效坐标'))
            indices.append(i)
            coords.extend(vert.co)
            if collect:
                verts.append(vert)
        if not indices or len(indices) != obj.data.total_vert_sel:
            raise SelectionChanged(_t(context, 'Selection changed. Start a new entry', '选择已变化，请重新输入'))
        stamps.append((obj.data.session_uid, len(bm.verts), len(bm.edges), len(bm.faces), indices, coords))
        if collect:
            live.append((obj, bm, verts, coords))
    return stamps, live


def snapshot(context, mode):
    return _capture(context, _targets(context, mode)[1])[0]


def _pivot(context, live):
    pivot = context.tool_settings.transform_pivot_point
    if pivot == 'CURSOR':
        return context.scene.cursor.location.copy()
    low, high = [math.inf] * 3, [-math.inf] * 3
    total = [0.0, 0.0, 0.0]
    count = 0
    for obj, _, verts, _ in live:
        world = obj.matrix_world
        for vert in verts:
            for i, value in enumerate(world @ vert.co):
                if pivot == 'MEDIAN_POINT':
                    total[i] += value
                else:
                    low[i] = min(low[i], value)
                    high[i] = max(high[i], value)
            count += 1
    if pivot == 'MEDIAN_POINT':
        return Vector(tuple(v / count for v in total))
    return Vector(tuple((a + b) / 2.0 for a, b in zip(low, high)))


def _world_delta(context, mode, kind, values, live):
    fields = {i: _single(context, n) for i, n in _numbers(context, values).items()}
    identity = Matrix.Identity(3)
    offset = Vector((0.0, 0.0, 0.0))
    if kind == 'MOVE':
        change = Matrix.Identity(3)
        for i, value in fields.items():
            offset[i] = value
            if mode == 'ABS':
                change[i][i] = 0.0
        return change - identity, offset, Vector()
    if kind == 'ROTATE':
        angles = tuple(_single(context, math.radians(fields.get(i, 0.0))) for i in range(3))
        change = Euler(angles, 'XYZ').to_matrix()
    else:
        if getattr(context.space_data, 'axismeld_prevent_negative_scale', False) and min(fields.values()) < 0:
            raise ValueError(_t(context, 'Prevent Negative Scale is enabled', '当前已阻止负缩放'))
        change = Matrix.Diagonal(Vector(tuple(fields.get(i, 1.0) for i in range(3))))
    return change - identity, offset, _pivot(context, live)


def _local(context, obj, delta, offset, center):
    world = obj.matrix_world
    basis = world.to_3x3()
    try:
        inverse = basis.inverted()
    except ValueError:
        raise ValueError(_t(context, 'Mesh transform cannot be inverted', '网格的变换矩阵不可逆')) from None
    # Work with displacement to avoid round-tripping every vertex through large world coordinates.
    result = (Matrix.Identity(3) + inverse @ delta @ basis).to_4x4()
    result.translation = inverse @ (delta @ (world.translation - center) + offset)
    if not all(math.isfinite(v) for row in result for v in row):
        raise ValueError(_t(context, 'Value outside the supported range', '数值超出可用范围'))
    return result


def _update(obj, bm):
    bm.normal_update()
    bmesh.update_edit_mesh(obj.data, loop_triangles=True, destructive=False)


def apply(context, mode, values, stamp):
    kind, objects = _targets(context, mode)
    current, live = _capture(context, objects, collect=True)
    if not stamp or current != stamp:
        raise SelectionChanged(_t(context, 'Selection changed. Start a new entry', '选择已变化，请重新输入'))
    delta = _world_delta(context, mode, kind, values, live)
    plan = []
    for obj, bm, verts, coords in live:
        matrix = _local(context, obj, *delta)
        changed = False
        for vert in verts:
            point = matrix @ vert.co
            if not all(map(math.isfinite, point)):
                raise ValueError(_t(context, 'Value outside the supported range', '数值超出可用范围'))
            if not changed and tuple(point) != tuple(vert.co):
                changed = True
        if changed:
            plan.append((obj, bm, verts, coords, matrix))
    touched = []
    try:
        for obj, bm, verts, coords, matrix in plan:
            touched.append((obj, bm, verts, coords))
            bmesh.ops.transform(bm, matrix=matrix, verts=verts)
            _update(obj, bm)
    except (RuntimeError, ValueError, TypeError, OverflowError) as error:
        for obj, bm, verts, coords in reversed(touched):
            for i, vert in enumerate(verts):
                vert.co = tuple(coords[3 * i:3 * i + 3])
            _update(obj, bm)
        raise ValueError(_t(context, 'Edit mesh transform failed', '编辑网格变换失败')) from error
    return bool(touched)
