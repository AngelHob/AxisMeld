# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Direct, one-way object channel connections using Blender property drivers."""

from math import isclose, isfinite
from typing import NamedTuple

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty

from . import menubar_runtime
from .custom_axis import text
from .translations import iface

KEY = 'window.connection_editor'
_FIELDS = {'location': ('Location', '位置', 'lock_location'),
           'rotation_euler': ('Euler Rotation', '欧拉旋转', 'lock_rotation'),
           'scale': ('Scale', '缩放', 'lock_scale')}
_AXES = {f'{path}:{index}': (path, index) for path in _FIELDS for index in range(3)}
_PATHS = {f'{path}[{i}]': code for code, (path, i) in _AXES.items()}
_ITEMS = tuple((code, _FIELDS[path][0] + ' ' + 'XYZ'[i], '') for code, (path, i) in _AXES.items())
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, IndexError)
_PAIR = 'Select two visible local objects with the destination active'


def _pair(context):
    from bl_ui import space_axismeld_dock as dock
    if (context.mode != 'OBJECT' or not context.area or context.area.type != 'VIEW_3D' or
            not context.region or context.region.type != 'WINDOW' or not dock.is_maya(context)):
        return None
    objects = context.selected_objects
    active = context.active_object
    if len(objects) != 2 or active not in objects:
        return None
    for obj in objects:
        if (obj.mode != 'OBJECT' or not obj.is_editable or obj.library or obj.override_library or
                obj.hide_select or not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            return None
    return (objects[1] if active == objects[0] else objects[0], active)


def target(context, key=KEY):
    pair = _pair(context) if key == KEY else None
    return tuple(obj.session_uid for obj in pair) if pair else None


def available(context, key=KEY):
    try:
        if not target(context, key):
            return False, _PAIR
        edit = context.preferences.edit
        if (context.window_manager.is_interface_locked or context.screen.is_animation_playing or
                not edit.use_global_undo or not edit.undo_steps or not context.scene.is_editable):
            return False, 'Stop playback and enable Global Undo before connecting channels'
        return True, ''
    except _ERRORS:
        return False, _PAIR


def run(context, key=KEY, *, target_axis=None):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    axis = next((code for code, pair in _AXES.items() if pair == target_axis), None)
    if target_axis is not None and not axis:
        return {'CANCELLED'}
    return bpy.ops.node.axismeld_connection_editor('INVOKE_REGION_WIN', True, target_axis=axis or 'location:0')


class _Object(NamedTuple):
    uid: int
    name: str
    mode: str
    values: tuple
    locked: tuple
    blocked: bool
    animated: bool
    drivers: tuple


def _driver_input(curve):
    driver = curve.driver
    if driver and driver.type == 'AVERAGE' and len(driver.variables) == 1:
        var = driver.variables[0]
        if var.type == 'SINGLE_PROP':
            item = var.targets[0]
            if item.id_type == 'OBJECT' and item.id and item.data_path in _PATHS:
                return item.id.session_uid, item.id.name, _PATHS[item.data_path]
    return None


def _snapshot(obj):
    data = obj.animation_data
    # Only the nine supported channels can possibly be eligible.
    drivers = []
    if data:
        for curve in data.drivers:
            channel = f'{curve.data_path}:{curve.array_index}'
            drivers.append((channel if channel in _AXES else '', _driver_input(curve)))
            if len(drivers) > len(_AXES):
                break
    blocked = bool(obj.parent or obj.constraints or obj.rigid_body or obj.rigid_body_constraint or
                   obj.instance_type != 'NONE' or len(obj.users_scene) != 1 or (data and data.use_tweak_mode))
    return _Object(obj.session_uid, obj.name, obj.rotation_mode,
                   tuple(tuple(getattr(obj, field)) for field in _FIELDS),
                   tuple(tuple(getattr(obj, lock)) for _, _, lock in _FIELDS.values()),
                   blocked, bool(data and (data.action or data.nla_tracks)), tuple(drivers))


def _capture(context):
    if available(context)[0]:
        return (context.scene.frame_current_final, *map(_snapshot, _pair(context)))
    return None


def _label(context, code):
    path, axis = _AXES[code]
    return text(context, *_FIELDS[path][:2]) + ' ' + 'XYZ'[axis]


def _reason(ctx, source, dest, left, right):
    path, i = _AXES[left]
    field, j = _AXES[right]
    for code, existing in dest.drivers:
        if code == right:
            if existing:
                return text(ctx, 'Driver input: ', '已有驱动输入：') + existing[1] + ' · ' + _label(ctx, existing[2])
            return text(ctx, 'Target already has a driver', '目标已有驱动')
    if source.blocked or dest.blocked:
        return text(ctx, 'Use independent objects without constraints or simulation',
                    '仅支持无父级、约束或刚体的单场景独立物体')
    if source.drivers:
        return text(ctx, 'Source already has drivers. No chains or reverse links.',
                    '来源已有驱动，不建立串联或反向连接。')
    if dest.animated:
        return text(ctx, 'Target has an action or NLA tracks', '目标已有动作或非线性动画轨道')
    if any(not code or not item or item[0] != source.uid or _AXES[item[2]][0] != _AXES[code][0]
           for code, item in dest.drivers):
        return text(ctx, 'Target has other driver dependencies', '目标已有其他驱动依赖')
    if path != field:
        return text(ctx, 'Choose matching transform types', '请选择同类变换通道')
    if path == 'rotation_euler' and any(obj.mode in {'QUATERNION', 'AXIS_ANGLE'} for obj in (source, dest)):
        return text(ctx, 'Both objects must use Euler rotation', '两物体均需使用欧拉旋转')
    group = tuple(_FIELDS).index(path)
    if dest.locked[group][j]:
        return text(ctx, 'Target channel is locked', '目标通道已锁定')
    if not all(map(isfinite, (source.values[group][i], dest.values[group][j]))):
        return text(ctx, 'Invalid channel value', '通道数值无效')
    return ''


def _marker(left, right):
    return 'AxisMeldLink_' + left.replace(':', '_') + '_to_' + right.replace(':', '_')


def _connect(source, dest, left, right):
    path, i = _AXES[left]
    field, j = _AXES[right]
    empty = dest.animation_data is None
    if not empty and dest.animation_data.drivers.find(field, index=j):
        return False
    try:
        curve = dest.driver_add(field, j)
        driver = curve.driver
        driver.type = 'AVERAGE'
        # driver_add initially supplies a constant Python expression. Never keep it as a payload.
        driver.expression = ''
        variable = driver.variables.new()
        variable.type = 'SINGLE_PROP'
        variable.name = _marker(left, right)
        variable.targets[0].id = source
        variable.targets[0].data_path = f'{path}[{i}]'
        for point in curve.keyframe_points:
            point.interpolation = 'LINEAR'
        curve.update()
        dest.update_tag()
        return True
    except _ERRORS:
        data = dest.animation_data
        if data and data.drivers.find(field, index=j):
            dest.driver_remove(field, j)
        if empty and data and not (data.drivers or data.action or data.nla_tracks):
            dest.animation_data_clear()
        return False


class NODE_OT_axismeld_connection_editor(bpy.types.Operator):
    bl_idname = 'node.axismeld_connection_editor'
    bl_label = 'Connection Editor (Transform Drivers)'
    bl_options = {'INTERNAL', 'UNDO'}

    source_axis: EnumProperty(items=_ITEMS, options={'SKIP_SAVE'})
    target_axis: EnumProperty(items=_ITEMS, options={'SKIP_SAVE'})
    reverse: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        self._state = _capture(context)
        if not self._source or not self._state:
            return {'CANCELLED'}
        self.source_axis = self.target_axis
        return context.window_manager.invoke_props_dialog(
            self, width=430, confirm_text=text(context, 'Connect', '连接'))

    def draw(self, context):
        pair = self._state[1:]
        source, dest = pair[::-1] if self.reverse else pair
        layout = self.layout
        layout.prop(self, 'reverse', text=text(context, 'Swap Objects', '交换物体'), translate=False)
        split = layout.split(factor=0.5)
        for name, obj, prop in ((text(context, 'Source', '来源'), source, 'source_axis'),
                                (text(context, 'Target', '目标'), dest, 'target_axis')):
            col = split.column(align=True)
            col.label(text=name + ' · ' + obj.name, translate=False)
            for code in _AXES:
                col.prop_enum(self, prop, code, text=_label(context, code),
                              icon='DRIVER' if any(k == code for k, _ in obj.drivers) else 'NONE')
        reason = _reason(context, source, dest, self.source_axis, self.target_axis)
        layout.label(text=reason or text(context, 'Free target · Drive local value across view layers',
                                         '目标可用 · 驱动局部数值，影响所有视层'),
                     icon='ERROR' if reason else 'INFO', translate=False)

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not owner:
            return {'CANCELLED'}
        with menubar_runtime._override(owner):
            ctx = bpy.context
            if _capture(ctx) != self._state:
                self.report({'WARNING'}, text(ctx, 'Objects changed. Reopen the editor.', '物体已变化，请重新打开。'))
                return {'CANCELLED'}
            pair = self._state[1:]
            objects = _pair(ctx)
            if self.reverse:
                pair, objects = pair[::-1], objects[::-1]
            reason = _reason(ctx, *pair, self.source_axis, self.target_axis)
            if reason:
                self.report({'WARNING'}, reason)
                return {'CANCELLED'}
            if not _connect(*objects, self.source_axis, self.target_axis):
                self.report({'ERROR'}, text(ctx, 'Could not add driver', '无法添加驱动'))
                return {'CANCELLED'}
        return {'FINISHED'}


class _Link(NamedTuple):
    source_uid: int
    source_name: str
    left: str
    right: str
    curve: int
    value: float


def _direct_input(curve, right):
    existing = _driver_input(curve)
    if not existing:
        return None
    _, _, left = existing
    driver = curve.driver
    variable = driver.variables[0]
    item = variable.targets[0]
    if (_AXES[left][0] != _AXES[right][0] or variable.name != _marker(left, right) or
            driver.expression or driver.use_self or not driver.is_valid or item.use_fallback_value or
            not curve.is_valid or curve.lock or curve.mute or curve.group or curve.modifiers or
            curve.sampled_points or curve.extrapolation != 'LINEAR' or len(curve.keyframe_points) != 2):
        return None
    for i, point in enumerate(curve.keyframe_points):
        if tuple(point.co) != (i, i) or point.interpolation != 'LINEAR':
            return None
    return item.id, left


def _matching(obj, mask):
    from . import channel_actions
    data = obj.animation_data
    if not data or data.action or data.nla_tracks or data.use_tweak_mode:
        return
    for path, index in channel_actions.fields(obj, mask):
        right = f'{path}:{index}'
        if right not in _AXES or getattr(obj, _FIELDS[path][2])[index] or obj.is_property_readonly(path):
            continue
        curve = data.drivers.find(path, index=index)
        direct = _direct_input(curve, right) if curve else None
        if direct:
            source, left = direct
            if source != obj and not (source.animation_data and source.animation_data.drivers):
                yield source, left, right, curve.as_pointer()


def draw_break(layout, context, token, view, mask):
    if context.mode != 'OBJECT':
        return
    obj = context.active_object
    row = layout.row()
    row.enabled = bool(obj and mask and next(_matching(obj, mask), None))
    row.operator_context = 'INVOKE_REGION_WIN'
    op = row.operator('transform.axismeld_break_transform_links', icon='UNLINKED', translate=False,
                      text=text(context, 'Break Direct Links (Active)...', '断开变换直连（活动物体）…'))
    op.token, op.display, op.mask = token, repr(view), mask


def _break_snapshot(ctx, op):
    from bl_ui import space_axismeld_dock as dock
    edit = ctx.preferences.edit
    if (ctx.mode != 'OBJECT' or not op.token or op.token != dock._channel_token(ctx) or
            op.token in dock._scrub_preview or ctx.window_manager.is_interface_locked or
            ctx.screen.is_animation_playing or not edit.use_global_undo or not edit.undo_steps or
            not ctx.scene.is_editable):
        return None
    view = dock._channel_view(ctx, op.token)
    if (op.display != repr(view) or not op.mask or op.mask & ~view[1] or
            (op.mask != view[2] and (op.mask.bit_count() != 1 or op.mask & view[2]))):
        return None
    obj = ctx.active_object
    if (obj.library or obj.override_library or not obj.is_editable or obj.hide_select or
            not obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) or _snapshot(obj).blocked):
        return None
    depsgraph = ctx.evaluated_depsgraph_get()
    evaluated = obj.evaluated_get(depsgraph)
    links = []
    for source, left, right, pointer in _matching(obj, op.mask):
        if (source.library or source.override_library or source.mode != 'OBJECT' or
                ctx.scene.objects.get(source.name) != source or _snapshot(source).blocked):
            continue
        path, i = _AXES[left]
        field, j = _AXES[right]
        if path == 'rotation_euler' and source.rotation_mode in {'QUATERNION', 'AXIS_ANGLE'}:
            continue
        value = getattr(evaluated, field)[j]
        original = getattr(source.evaluated_get(depsgraph), path)[i]
        if isfinite(value) and isclose(original, value, rel_tol=1e-6, abs_tol=1e-7):
            links.append(_Link(source.session_uid, source.name, left, right, pointer, value))
    if links:
        return (obj.session_uid, obj.name, ctx.scene.frame_current_final, dock._channel_targets(ctx), tuple(links))
    return None


class TRANSFORM_OT_axismeld_break_transform_links(bpy.types.Operator):
    bl_idname = 'transform.axismeld_break_transform_links'
    bl_label = 'Break Direct Links (Active)'
    bl_options = {'INTERNAL', 'UNDO'}

    token: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    display: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    mask: IntProperty(min=0, max=1023, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        self._state = _break_snapshot(context, self)
        if not self._source or not self._state:
            self.report({'WARNING'}, text(context, 'No eligible direct links. Use the Drivers Editor.',
                                         '没有可断开的直连，请使用驱动器编辑器。'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=510, title=text(context, 'Break Direct Links (Active)', '断开变换直连（活动物体）'),
            translate=False, confirm_text=text(context, 'Break Links', '断开连接'))

    def draw(self, context):
        _, name, _, _, links = self._state
        layout = self.layout
        layout.label(text=text(context, 'Active target only: ', '仅活动目标：') + name, translate=False)
        for link in links:
            unit = ' rad' if _AXES[link.right][0] == 'rotation_euler' else ''
            layout.label(text=(f'{link.source_name} · {_label(context, link.left)} → '
                               f'{_label(context, link.right)} = {link.value:.7g}{unit}'), translate=False)
        skipped = self.mask.bit_count() - len(links)
        layout.label(text=text(context, f'Keep current local values · Skipped rows: {skipped}',
                               f'保留当前局部值 · 跳过 {skipped} 行'), icon='INFO', translate=False)

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        self._source = ''
        if not owner:
            return {'CANCELLED'}
        with menubar_runtime._override(owner):
            ctx = bpy.context
            if not self._state or _break_snapshot(ctx, self) != self._state:
                self.report({'WARNING'}, text(ctx, 'Connections changed. Reopen the menu.', '连接已变化，请重新打开菜单。'))
                return {'CANCELLED'}
            obj = ctx.active_object
            removed = []
            try:
                for link in self._state[-1]:
                    path, index = _AXES[link.right]
                    if not obj.driver_remove(path, index):
                        raise RuntimeError
                    removed.append(link)
                    getattr(obj, path)[index] = link.value
                obj.update_tag()
                return {'FINISHED'}
            except _ERRORS:
                restored = True
                for link in removed:
                    source = ctx.scene.objects.get(link.source_name)
                    if (not source or source.session_uid != link.source_uid or
                            not _connect(source, obj, link.left, link.right)):
                        restored = False
                if not restored:
                    self.report({'ERROR'}, text(ctx, 'Partial change. Undo now.', '仅完成部分修改，请立即撤销。'))
                    return {'FINISHED'}
                self.report({'WARNING'}, text(ctx, 'Could not break direct links', '无法断开直连'))
                return {'CANCELLED'}


classes = (NODE_OT_axismeld_connection_editor, TRANSFORM_OT_axismeld_break_transform_links)
