# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Align one whole, unparented mesh by confirmed world-space point pairs."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty
from bpy.types import Operator


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _pair(context, count=1, *, hierarchy=False):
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
                obj.hide_select or (obj.parent and not hierarchy) or obj.modifiers or obj.constraints or
                obj.rigid_body or obj.rigid_body_constraint or obj.instance_type != 'NONE' or
                obj.data.shape_keys or any(obj.lock_location) or obj.is_property_readonly('location') or
                any(not id_.is_editable or id_.library or id_.override_library or id_.animation_data
                    for id_ in (obj, obj.data))):
            return None
    return (objects[1] if objects[0] == active else objects[0]), active


def _snapshot(context, *, hierarchy=False):
    import bmesh
    from .menubar_runtime import source_token

    pair = _pair(context, hierarchy=hierarchy)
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


class TRANSFORM_OT_axismeld_m3_point_to_point(Operator):
    bl_idname = 'transform.axismeld_m3_point_to_point'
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


def _ordered_snapshot(context, count, *, hierarchy=False):
    import bmesh
    from .menubar_runtime import source_token

    from . import component_pick_order as picks

    pair = _pair(context, count, hierarchy=hierarchy)
    token = source_token(context)
    if not pair or not token:
        return None
    stamps, groups = [], []
    for obj in pair:
        if not _rigid_channels(obj) or obj.children or tuple(obj.users_scene) != (context.scene,):
            return None
        bm = bmesh.from_edit_mesh(obj.data)
        ordered = picks.history(obj, bm)
        if len(ordered) != count:
            return None
        # This legacy tool may use a complete Blender history after explicit confirmation.
        # Expose its provenance and never write indices during preview.
        revision = picks.token(context, obj, bm)
        indices = {vertex: i for i, vertex in enumerate(bm.verts) if vertex.select}
        world = obj.matrix_world
        points = tuple(world @ v.co for v in ordered)
        if not all(isfinite(x) for p in points for x in p):
            return None
        stamps.append((obj.session_uid, obj.data.session_uid, obj.name, tuple(indices[v] for v in ordered),
                       tuple(tuple(v.co) for v in ordered), tuple(obj.location), tuple(obj.scale),
                       obj.rotation_mode, tuple(getattr(obj, _rotation_key(obj))), tuple(map(tuple, world)),
                       context.scene.session_uid, context.view_layer.as_pointer(), revision))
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


def _show_pairs(layout, context, source, target):
    mapping = '    '.join(f'{a} → {b}' for a, b in zip(source[3], target[3]))
    label = (_text(context, 'Pick pairs', '本次点选配对') if source[-1] and target[-1] else
             _text(context, 'Blender history', 'Blender 选择历史'))
    layout.label(text=label + '    ' + mapping, translate=False)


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
        _show_pairs(self.layout, context, move, fixed)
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


class TRANSFORM_OT_axismeld_m3_two_points(_OrderedPointSnap, Operator):
    bl_idname = 'transform.axismeld_m3_two_points'
    bl_label = '2 Points to 2 Points'
    bl_options = {'UNDO'}
    point_count = 2
    reverse: BoolProperty(options={'SKIP_SAVE'})
    anchor: EnumProperty(items=(('START', 'Start', ''), ('CENTER', 'Center', ''), ('END', 'End', '')),
                         options={'SKIP_SAVE'})


class TRANSFORM_OT_axismeld_m3_three_points(_OrderedPointSnap, Operator):
    bl_idname = 'transform.axismeld_m3_three_points'
    bl_label = '3 Points to 3 Points'
    bl_options = {'UNDO'}
    point_count = 3
    reverse: BoolProperty(options={'SKIP_SAVE'})


def _options_allowed(context, count):
    pair = _pair(context, count, hierarchy=True)
    return bool(pair and not context.screen.is_animation_playing and
                (count == 1 or all(_rigid_channels(obj) for obj in pair)))


def _scope_member(context, obj):
    if (obj.type not in {'EMPTY', 'MESH'} or obj.parent_type != 'OBJECT' or
            obj.instance_type != 'NONE' or obj.instance_collection or
            not obj.is_editable or obj.library or obj.override_library or obj.animation_data or
            obj.constraints or obj.modifiers or obj.rigid_body or obj.rigid_body_constraint or
            obj.hide_select or any(obj.lock_location) or obj.is_property_readonly('location') or
            tuple(obj.users_scene) != (context.scene,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return False
    if obj.type == 'EMPTY':
        return not obj.data
    return not (obj.data.animation_data or obj.data.shape_keys or obj.data.library or obj.data.override_library)


def _options_snapshot(context, count):
    if not _options_allowed(context, count):
        return None
    state = (_snapshot(context, hierarchy=True) if count == 1 else
             _ordered_snapshot(context, count, hierarchy=True))
    if not state:
        return None
    stamp, pair, points = state
    chains = []
    members = set()
    for mesh in pair:
        chain = [mesh]
        while chain[-1].parent:
            parent = chain[-1].parent
            if len(chain) == 3 or parent.type != 'EMPTY' or parent in chain:
                return None
            chain.append(parent)
        chains.append(chain)
        root = chain[-1]
        members.add(root)
        members.update(root.children_recursive)
    records = []
    for obj in members:
        if (not _scope_member(context, obj) or (count > 1 and not _rigid_channels(obj)) or
                not all(isfinite(x) for matrix in (obj.matrix_world, obj.matrix_parent_inverse)
                        for row in matrix for x in row)):
            return None
        records.append((obj.session_uid, obj.name, obj.parent.session_uid if obj.parent else 0,
                        obj.data.session_uid if obj.data else 0, tuple(obj.location), obj.rotation_mode,
                        tuple(getattr(obj, _rotation_key(obj))), tuple(obj.scale),
                        tuple(map(tuple, obj.matrix_world)), tuple(map(tuple, obj.matrix_parent_inverse))))
    choices = tuple(tuple((ob.name, len(ob.children_recursive), ob in chains[1 - i]) for ob in chain)
                    for i, chain in enumerate(chains))
    return (stamp, count, tuple(sorted(records)), choices), chains, points


def _in_parent_space(obj, groups, count):
    if not obj.parent:
        return groups
    basis = obj.parent.matrix_world @ obj.matrix_parent_inverse
    if count > 1:
        axes = basis.to_3x3()
        lengths = [col.length for col in axes.col]
        if (axes.determinant() <= 0 or min(lengths) <= 1e-7 or
                max(lengths) > min(lengths) * (1 + 1e-6) or not axes.is_orthogonal_axis_vectors):
            raise ValueError
    inverse = basis.inverted()
    if count == 1:
        return tuple(inverse @ p for p in groups)
    return tuple(tuple(inverse @ p for p in group) for group in groups)


class TRANSFORM_OT_axismeld_point_pair_options(Operator):
    bl_idname = 'transform.axismeld_point_pair_options'
    bl_label = 'Snap Align Objects'
    bl_options = {'INTERNAL', 'UNDO'}

    count: IntProperty(min=1, max=3, default=1, options={'HIDDEN', 'SKIP_SAVE'})
    reverse: BoolProperty(options={'SKIP_SAVE'})
    level: EnumProperty(items=(('OBJECT', 'Object', ''), ('PARENT', 'Parent', ''),
                               ('GRANDPARENT', 'Grandparent', '')), options={'SKIP_SAVE'})
    anchor: EnumProperty(items=(('START', 'Start', ''), ('CENTER', 'Center', ''), ('END', 'End', '')),
                         options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        state = _options_snapshot(context, self.count)
        if not state:
            self.report({'WARNING'}, _text(context, 'Pick matching vertices in order on two static meshes '
                                           'with up to two levels of visible, unlocked Empty groups',
                                           '请在两个静态网格上按对应顺序选点，仅支持最多两层可见、未锁定的空物体组'))
            return {'CANCELLED'}
        self._stamp = state[0]
        title = (('Point to Point', '点到点'), ('2 Points to 2 Points', '两点对齐到两点'),
                 ('3 Points to 3 Points', '三点对齐到三点'))[self.count - 1]
        return context.window_manager.invoke_props_dialog(self, width=470, title=_text(context, *title),
                                                         translate=False)

    def _depth(self):
        return ('OBJECT', 'PARENT', 'GRANDPARENT').index(self.level)

    def draw(self, context):
        stamp, count, _, choices = self._stamp
        i = int(self.reverse)
        for obj, en, zh in ((stamp[i + 1], 'Source', '源'), (stamp[2 - i], 'Fixed', '固定')):
            self.layout.label(text=_text(context, en, zh) + '   ' + obj[2], translate=False)
        if count > 1:
            _show_pairs(self.layout, context, stamp[i + 1], stamp[2 - i])
        self.layout.prop(self, 'reverse', text=_text(context, 'Move active side instead', '改为移动活动端'),
                         translate=False)
        row = self.layout.row(align=True)
        for n, (key, en, zh) in enumerate((('OBJECT', 'Object', '物体'), ('PARENT', 'Parent', '父级'),
                                          ('GRANDPARENT', 'Grandparent', '祖父级'))):
            cell = row.row(align=True)
            cell.enabled = n < len(choices[i]) and not choices[i][n][2]
            cell.prop_enum(self, 'level', key, text=_text(context, en, zh), translate=False)
        depth = self._depth()
        if depth >= len(choices[i]) or choices[i][depth][2]:
            self.layout.label(text=_text(context, 'Choose a level outside the fixed target hierarchy',
                                         '请选择存在且不包含固定目标的层级'), icon='ERROR', translate=False)
        else:
            name, children, _ = choices[i][depth]
            self.layout.label(text=_text(context, f'Move {name} and {children} descendants',
                                         f'移动 {name} 及其 {children} 个子级'), translate=False)
        if count == 2:
            row = self.layout.row(align=True)
            for key, en, zh in (('START', 'Start', '起点'), ('CENTER', 'Center', '中点'), ('END', 'End', '终点')):
                row.prop_enum(self, 'anchor', key, text=_text(context, en, zh), translate=False)
        if count > 1:
            self.layout.label(text=_text(context, 'Align anchor and orientation only. Keep scale.',
                                         '仅对齐锚点和方向，保留缩放。'), translate=False)

    def execute(self, context):
        from . import menubar_runtime
        stamp = getattr(self, '_stamp', None)
        source = menubar_runtime._from_token(context, stamp[0][0], True) if stamp else None
        if source:
            with menubar_runtime._override(source):
                state = _options_snapshot(bpy.context, self.count)
                if state and state[0] == stamp:
                    return self._apply(bpy.context, state)
        self.report({'WARNING'}, _text(context, 'Confirm the current point order and hierarchy',
                                       '请重新确认当前点序和层级'))
        return {'CANCELLED'}

    def _apply(self, context, state):
        _, chains, groups = state
        i, depth = int(self.reverse), self._depth()
        if depth >= len(chains[i]) or chains[i][depth] in chains[1 - i]:
            self.report({'WARNING'}, _text(context, 'Missing level or shared parent', '层级不存在或包含固定目标'))
            return {'CANCELLED'}
        obj = chains[i][depth]
        try:
            pair = _in_parent_space(obj, groups, self.count)
            if self.count == 1:
                old = obj.location.copy()
                location = old + (pair[1 - i] - pair[i])
                if location == old or not all(isfinite(x) for x in location):
                    raise ValueError
                try:
                    obj.location = location
                    if tuple(obj.location) != tuple(location):
                        raise ValueError
                except (RuntimeError, ValueError, TypeError, OverflowError):
                    obj.location = old
                    raise
            else:
                anchor = self.anchor if self.count == 2 else 'START'
                placement = _placement(obj, pair[i], pair[1 - i], anchor)
                if not _commit_placement(obj, *placement):
                    raise ValueError
        except (RuntimeError, ValueError, TypeError, OverflowError):
            self.report({'WARNING'}, _text(context, 'Check parent scale, point order or existing alignment',
                                           '请检查父级缩放、点序，或确认是否已对齐'))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {
    'snap.point_to_point.options': lambda context: _options_allowed(context, 1),
    'snap.two_points.options': lambda context: _options_allowed(context, 2),
    'snap.three_points.options': lambda context: _options_allowed(context, 3),
}
classes = (TRANSFORM_OT_axismeld_point_pair_options,)
