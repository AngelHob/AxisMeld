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
        if pivot == 'INDIVIDUAL_ORIGINS':
            if tuple(settings.mesh_select_mode) not in {(False, True, False), (False, False, True)}:
                raise ValueError(_t(context, 'Use Edge or Face selection for Individual Origins',
                                    '各自原点数值输入需要单独选择边模式或面模式'))
        elif pivot not in {'MEDIAN_POINT', 'BOUNDING_BOX_CENTER', 'CURSOR', 'ACTIVE_ELEMENT'}:
            raise ValueError(_t(context, 'Choose a supported transform pivot', '请选择支持的变换轴心'))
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
        if (kind != 'MOVE' and pivot == 'INDIVIDUAL_ORIGINS' and
                any(m.type == 'MIRROR' and m.show_viewport and m.use_clip and any(m.use_axis)
                    for m in obj.modifiers)):
            raise ValueError(_t(context, 'Use handles with Mirror clipping enabled',
                                '镜像修改器启用裁切时请使用手柄'))
        targets.append(obj)
    if not targets:
        raise ValueError(_t(context, 'Select vertices, edges or faces', '请选择点、边或面'))
    if (kind != 'MOVE' and pivot == 'ACTIVE_ELEMENT' and
            (context.edit_object != context.view_layer.objects.active or context.edit_object not in targets)):
        raise SelectionChanged(_t(context, 'Select an element on the active edit mesh',
                                  '请在活动编辑网格上选择一个元素'))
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


def _active_pivot(context, obj, bm):
    # select_history.active exposes the tail only. Match BM_select_history_active_get
    # for face precedence and fail closed instead of falling back to another center.
    def invalid():
        return SelectionChanged(_t(context, 'Reselect an active vertex, edge or face on the active mesh',
                                   '请在活动网格上重新选择活动点、边或面'))

    try:
        last = bm.select_history.active
        if last is not None and (not last.is_valid or last.hide or not last.select):
            raise invalid()
        element = last
        if last is None or isinstance(last, bmesh.types.BMFace):
            face = bm.faces.active
            if face is not None and face.is_valid and face.select:
                element = face
        if element is None or not element.is_valid or element.hide or not element.select:
            raise invalid()

        if isinstance(element, bmesh.types.BMVert):
            verts = (element,)
            center = element.co.copy()
        elif isinstance(element, bmesh.types.BMEdge):
            verts = tuple(element.verts)
            center = (verts[0].co + verts[1].co) * 0.5
        elif isinstance(element, bmesh.types.BMFace):
            verts = tuple(element.verts)
            center = element.calc_center_median()
        else:
            raise invalid()
        if any(not v.is_valid or v.hide or not v.select for v in verts):
            raise invalid()
        world = obj.matrix_world @ center
        if not all(map(math.isfinite, world)):
            raise invalid()
        # BMesh hashes use native identities, unlike the mutable element indices.
        token = (obj.session_uid, hash(bm), hash(last) if last is not None else None,
                 type(element).__name__, hash(element), tuple(map(hash, verts)), tuple(world))
        return token, world
    except (ReferenceError, RuntimeError) as error:
        raise invalid() from error


def _island_stamp(context, obj, bm):
    # A different set of selected edges or faces can cover exactly the same vertices.
    # Capture membership, not groups. Blender builds the islands at execution.
    faces = context.tool_settings.mesh_select_mode[2]
    domain = 'FACE' if faces else 'EDGE'
    elements = bm.faces if faces else bm.edges
    expected = obj.data.total_face_sel if faces else obj.data.total_edge_sel
    changed = _t(context, 'Reselect complete visible edges or faces', '请重新选择完整可见的边或面')
    if not expected or bm.select_mode != {domain}:
        raise SelectionChanged(changed)
    members = array('q')
    covered = set()
    count = 0
    for element in elements:
        if not element.select:
            continue
        if element.hide:
            raise SelectionChanged(changed)
        count += 1
        members.extend((hash(element), len(element.verts)))
        for vert in element.verts:
            if not vert.select or vert.hide:
                raise SelectionChanged(changed)
            members.append(hash(vert))
            covered.add(vert)
    if count != expected or len(covered) != obj.data.total_vert_sel:
        raise SelectionChanged(changed)
    return domain, hash(bm), members


def _capture(context, objects, *, collect=False):
    # Keep no live BM elements in the window draft. Compare iteration slots and exact float positions.
    stamps, live = [], []
    pivot = context.tool_settings.transform_pivot_point if tool(context) != 'MOVE' else None
    use_active = pivot == 'ACTIVE_ELEMENT'
    active_center = None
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
        if pivot == 'INDIVIDUAL_ORIGINS':
            stamps[-1] += (_island_stamp(context, obj, bm),)
        elif use_active and obj == context.edit_object:
            token, active_center = _active_pivot(context, obj, bm)
            stamps[-1] += (token,)
    if use_active and active_center is None:
        raise SelectionChanged(_t(context, 'Selection changed. Start a new entry', '选择已变化，请重新输入'))
    return stamps, live, active_center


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


def _world_delta(context, mode, kind, values, live, active_center):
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
    center = active_center if active_center is not None else _pivot(context, live)
    return change - identity, offset, center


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


def _individual(context, kind, values, live):
    import bpy

    if (not context.region_data or context.area.spaces.active != context.space_data or
            context.window.screen != context.screen or context.window.view_layer != context.view_layer or
            context.window.scene != context.scene or context.window_manager.is_interface_locked):
        raise SelectionChanged(_t(context, 'Selection changed. Start a new entry', '选择已变化，请重新输入'))

    fields = {i: _single(context, n) for i, n in _numbers(context, values).items()}
    options = dict(orient_type='GLOBAL', mirror=False, use_proportional_edit=False, snap=False)
    if kind == 'ROTATE':
        axes = [i for i, n in fields.items() if n]
        if not axes:
            return False
        if len(axes) > 1:
            raise ValueError(_t(context, 'Rotate individual origins around one world axis at a time',
                                '各自原点旋转每次只能输入一个世界轴的角度'))
        axis = axes[0]
        operation = bpy.ops.transform.rotate
        # A free 3D rotation reverses its axis. Explicitly constrain the positive world axis.
        options.update(value=_single(context, math.radians(fields[axis])), orient_axis='XYZ'[axis],
                       constraint_axis=tuple(i == axis for i in range(3)))
    else:
        if getattr(context.space_data, 'axismeld_prevent_negative_scale', False) and min(fields.values()) < 0:
            raise ValueError(_t(context, 'Prevent Negative Scale is enabled', '当前已阻止负缩放'))
        factors = tuple(fields.get(i, 1.0) for i in range(3))
        if factors == (1.0, 1.0, 1.0):
            return False
        operation = bpy.ops.transform.resize
        options.update(value=factors)

    failure = _t(context, 'Edit mesh transform failed', '编辑网格变换失败')
    if not operation.poll():
        raise ValueError(failure)
    for obj, _, _, _ in live:
        try:
            inverse = obj.matrix_world.to_3x3().inverted()
        except ValueError:
            raise ValueError(_t(context, 'Mesh transform cannot be inverted', '网格的变换矩阵不可逆')) from None
        if not all(math.isfinite(v) for row in inverse for v in row):
            raise ValueError(_t(context, 'Value outside the supported range', '数值超出可用范围'))

    # One non-modal transform for the entire edit session. Selection is already stamped;
    # the enclosing status-line operator alone owns undo.
    try:
        if 'FINISHED' not in operation('EXEC_DEFAULT', False, **options):
            raise ValueError(failure)
        changed = False
        for _, _, verts, coords in live:
            for i, vert in enumerate(verts):
                if not all(map(math.isfinite, vert.co)):
                    raise ValueError(failure)
                if not changed and tuple(vert.co) != tuple(coords[3 * i:3 * i + 3]):
                    changed = True
        return changed
    except (RuntimeError, ReferenceError, ValueError, TypeError, OverflowError) as error:
        # Restore every mesh before requesting any derived-data updates.
        for _, _, verts, coords in live:
            for i, vert in enumerate(verts):
                vert.co = tuple(coords[3 * i:3 * i + 3])
        for obj, bm, _, _ in live:
            _update(obj, bm)
        raise ValueError(failure) from error


def apply(context, mode, values, stamp):
    kind, objects = _targets(context, mode)
    current, live, active_center = _capture(context, objects, collect=True)
    if not stamp or current != stamp:
        raise SelectionChanged(_t(context, 'Selection changed. Start a new entry', '选择已变化，请重新输入'))
    if kind != 'MOVE' and context.tool_settings.transform_pivot_point == 'INDIVIDUAL_ORIGINS':
        return _individual(context, kind, values, live)
    delta = _world_delta(context, mode, kind, values, live, active_center)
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
