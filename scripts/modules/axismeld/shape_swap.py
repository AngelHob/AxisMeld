# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Swap two relative shape targets without moving their animation channels."""

from hashlib import sha256

import bpy
from bpy.props import StringProperty


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _weights_only(keys):
    anim = keys.animation_data
    if not anim:
        return True
    if anim.nla_tracks:
        return False
    paths = {item.path_from_id('value') for item in keys.key_blocks}
    if any(f.data_path not in paths for f in anim.drivers):
        return False
    if anim.action:
        if not anim.action_slot:
            return False
        for layer in anim.action.layers:
            for strip in layer.strips:
                if strip.type != 'KEYFRAME':
                    return False
                bag = strip.channelbag(anim.action_slot)
                if bag and any(f.data_path not in paths for f in bag.fcurves):
                    return False
    return True


def _targets(context, *, choose_both=False):
    obj = context.active_object
    if (context.mode != 'OBJECT' or getattr(context.space_data, 'type', '') != 'VIEW_3D' or
            not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or not obj.active_shape_key or
            obj.data.users != 1 or obj.data.is_editmode or not context.scene.is_editable or
            context.screen.is_animation_playing or not context.preferences.edit.use_global_undo or
            not context.preferences.edit.undo_steps or tuple(context.selected_objects) != (obj,) or
            tuple(context.selected_editable_objects) != (obj,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return None
    keys = obj.data.shape_keys
    if (not keys or not keys.use_relative or len(keys.key_blocks) < 3 or
            any(not item.is_editable or item.library or item.override_library for item in (obj, obj.data, keys))):
        return None
    first = obj.active_shape_key
    basis = keys.reference_key
    count = len(obj.data.vertices)
    if (not count or not basis or len(basis.points) != count or
            (not choose_both and first.vertex_group and not obj.vertex_groups.get(first.vertex_group))):
        return None
    parents = {item.relative_key.as_pointer() for item in keys.key_blocks if item.relative_key}
    candidates = {item.name: item for item in keys.key_blocks
                  if item != basis and item.relative_key == basis and not item.lock_shape and
                  item.as_pointer() not in parents and (choose_both or item.vertex_group == first.vertex_group) and
                  len(item.points) == count}
    if len(candidates) < 2 or not _weights_only(keys):
        return None
    if choose_both:
        masks = {group.name for group in obj.vertex_groups}
        eligible = {name: item for name, item in candidates.items()
                    if not item.vertex_group or item.vertex_group in masks}
        if len({item.vertex_group for item in eligible.values()}) == len(eligible):
            return None
        return obj, first, eligible
    if first.name not in candidates:
        return None
    del candidates[first.name]
    return obj, first, candidates


def _source(context, targets):
    from .menubar_runtime import source_token

    obj, first, candidates = targets
    keys = obj.data.shape_keys
    token = source_token(context)
    if not token:
        return None
    return (token, obj.session_uid, obj.data.session_uid, keys.session_uid, obj.name,
            first.name, first.as_pointer(), first.vertex_group, keys.reference_key.as_pointer(),
            tuple((name, item.as_pointer(), item.vertex_group) for name, item in candidates.items()))


def _pair(first, second):
    import numpy as np
    a = np.empty(len(first.points) * 3, dtype=np.float32)
    b = np.empty_like(a)
    first.points.foreach_get('co', a)
    second.points.foreach_get('co', b)
    if not np.isfinite(a).all() or not np.isfinite(b).all() or np.array_equal(a, b):
        return None
    return (second.name, sha256(a).digest(), sha256(b).digest()), a, b


class OBJECT_OT_axismeld_shape_swap(bpy.types.Operator):
    bl_idname = 'object.axismeld_shape_swap'
    bl_label = 'Swap Shape Key Target Geometry'
    bl_options = {'INTERNAL', 'UNDO'}

    other: StringProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _targets(context) is not None

    def invoke(self, context, event):
        targets = _targets(context)
        if not targets:
            return {'CANCELLED'}
        self._owner = _source(context, targets)
        if not self._owner:
            return {'CANCELLED'}
        self.other = next(iter(targets[2]))
        self._chosen = None
        self.check(context)
        return context.window_manager.invoke_props_dialog(
            self, width=520, title=_text(context, 'Swap Shape Key Target Geometry', '交换形态键目标几何'),
            confirm_text=_text(context, 'Swap Geometry', '交换几何'), translate=False)

    def check(self, context):
        if self.other == self._chosen:
            return False
        self._chosen = self.other
        self._stamp = None
        targets = _targets(context)
        if targets and self._owner == _source(context, targets) and self.other in targets[2]:
            pair = _pair(targets[1], targets[2][self.other])
            if pair:
                self._stamp = pair[0]
        return True

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._owner[4] + '    /    ' + self._owner[5], translate=False)
        obj = context.active_object
        if not obj or obj.session_uid != self._owner[1] or not obj.data.shape_keys:
            return
        layout.prop_search(self, 'other', obj.data.shape_keys, 'key_blocks',
                           text=_text(context, 'Swap With', '交换目标'), translate=False)
        if not self._stamp:
            layout.label(text=_text(context, 'Choose a different unlocked leaf with the same basis and mask.',
                                    '请选择几何不同、基准和顶点组相同、未锁定且无下级的键。'),
                         icon='ERROR', translate=False)
        layout.label(text=_text(context, 'Swap all point coordinates. Keep channel names, weights and drivers.',
                                '交换两个目标的全部点坐标，保留通道名称、权重和驱动。'), translate=False)
        layout.label(text=_text(context, 'Existing animation will drive the exchanged shapes.',
                                '已有动画将驱动交换后的形状。'), icon='INFO', translate=False)

    def execute(self, context):
        expected = getattr(self, '_stamp', None)
        self._stamp = None
        targets = _targets(context)
        if not expected or not targets or _source(context, targets) != self._owner or self.other not in targets[2]:
            self.report({'WARNING'}, _text(context, 'Reopen and choose two compatible targets.',
                                           '请重新打开并选择两个兼容的目标。'))
            return {'CANCELLED'}
        obj, first, candidates = targets
        second = candidates[self.other]
        pair = _pair(first, second)
        if not pair or pair[0] != expected:
            self.report({'WARNING'}, _text(context, 'Target coordinates changed.', '目标坐标已改变。'))
            return {'CANCELLED'}
        return _exchange(self, context, first, second, pair)


def _exchange(self, context, first, second, pair):
    _, a, b = pair
    try:
        first.points.foreach_set('co', b)
        second.points.foreach_set('co', a)
    except (RuntimeError, ValueError, TypeError, MemoryError) as error:
        try:
            first.points.foreach_set('co', a)
            second.points.foreach_set('co', b)
        except (RuntimeError, ValueError, TypeError, MemoryError):
            self.report({'ERROR'}, _text(context, 'Restore failed. Undo this operation.',
                                         '恢复失败，请立即撤销本次操作。'))
            return {'FINISHED'}  # Preserve an undo step if restoration itself failed.
        self.report({'ERROR'}, str(error))
        return {'CANCELLED'}
    return {'FINISHED'}


def _chosen_pair(context, owner, left, right):
    if not owner or not left or not right or left == right:
        return None
    targets = _targets(context, choose_both=True)
    if not targets or _source(context, targets) != owner:
        return None
    a, b = targets[2].get(left), targets[2].get(right)
    if not a or not b or a.vertex_group != b.vertex_group:
        return None
    pair = _pair(a, b)
    return ((left, pair[0]), a, b, pair) if pair else None


class OBJECT_OT_axismeld_shape_swap_options(bpy.types.Operator):
    bl_idname = 'object.axismeld_shape_swap_options'
    bl_label = 'Choose Two Shape Key Targets'
    bl_options = {'INTERNAL', 'UNDO'}

    left: StringProperty(options={'SKIP_SAVE'})
    right: StringProperty(options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _targets(context, choose_both=True) is not None

    def invoke(self, context, event):
        targets = _targets(context, choose_both=True)
        self._owner = _source(context, targets) if targets else None
        if not self._owner:
            return {'CANCELLED'}
        self._stamp = None
        self._chosen = ('', '')
        self.left = self.right = ''
        return context.window_manager.invoke_props_dialog(
            self, width=540, title=_text(context, 'Choose Two Shape Key Targets', '选择要交换的两个形态键目标'),
            confirm_text=_text(context, 'Swap Geometry', '交换几何'), translate=False)

    def check(self, context):
        if (self.left, self.right) == self._chosen:
            return False
        self._chosen = self.left, self.right
        self._stamp = None
        choice = _chosen_pair(context, self._owner, self.left, self.right)
        if choice:
            self._stamp = choice[0]
        return True

    def draw(self, context):
        layout = self.layout
        targets = _targets(context, choose_both=True)
        if not targets or _source(context, targets) != self._owner:
            layout.label(text=_text(context, 'Targets changed. Reopen the menu.', '目标已改变，请重新打开菜单。'),
                         icon='ERROR', translate=False)
            return
        keys = targets[0].data.shape_keys
        layout.label(text=self._owner[4] + '    /    ' + keys.name, translate=False)
        for field, en, zh in (('left', 'First Target', '第一个目标'), ('right', 'Second Target', '第二个目标')):
            layout.prop_search(self, field, keys, 'key_blocks', text=_text(context, en, zh), translate=False)
        if not self._stamp:
            layout.label(text=_text(context, 'Choose two distinct unlocked leaf shapes with the same basis and mask.',
                                    '请选择形状不同、基准和遮罩相同、未锁定且无下级的两个目标。'),
                         icon='INFO', translate=False)
        layout.label(text=_text(context, 'Keep active key, names, weights and drivers.',
                                '保留活动形态键、名称、权重和驱动。'), translate=False)
        layout.label(text=_text(context, 'Existing animation will drive the exchanged shapes.',
                                '已有动画将驱动交换后的形状。'), icon='INFO', translate=False)

    def execute(self, context):
        stamp = getattr(self, '_stamp', None)
        self._stamp = None
        if not stamp:
            return {'CANCELLED'}
        choice = _chosen_pair(context, self._owner, self.left, self.right)
        if not choice or choice[0] != stamp:
            self.report({'WARNING'}, _text(context, 'Targets changed. Reopen the menu.', '目标已改变，请重新打开菜单。'))
            return {'CANCELLED'}
        return _exchange(self, context, *choice[1:])


classes = (OBJECT_OT_axismeld_shape_swap, OBJECT_OT_axismeld_shape_swap_options)
