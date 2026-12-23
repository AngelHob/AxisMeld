# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Keyframed elastic motion of a dedicated Grease Pencil Hook, without simulation."""

from math import isfinite, sqrt
from uuid import uuid4

import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty, StringProperty
from bpy_extras.anim_utils import action_ensure_channelbag_for_slot
from mathutils import Matrix, Vector

from . import context_view, ink_modifier, keyframe_records, layer_cleanup, menubar_runtime, set_management
from .custom_axis import text


_MAKE = 'brush_animation.make_brush_spring'
_LOOP = 'brush_animation.loop_brush_animation'
_BAKE = 'brush_animation.bake_spring_animation'
_TITLE = {_MAKE: ('Animate an Elastic Stroke Hook', '创建笔画钩挂回弹动画'),
          _LOOP: ('Repeat Stroke Hook Motion', '循环笔画钩挂动画'),
          _BAKE: ('Bake Stroke Hook to a New Action', '采样笔画钩挂到新动作')}
SUPPORTED = frozenset(k + option for k in _TITLE for option in ('', '.options'))
_TAG = '_axismeld_ink_spring_v1'
_SHAPE = _TAG + '_keys'
_DRAW = 'Select a single plain Grease Pencil with one visible open stroke on its active layer'
_OWN = 'Select the original Grease Pencil with an unshared elastic Hook and unchanged action'
_ERRORS = ink_modifier._ERRORS
_LIMIT = 10000


def _stroke(drawing):
    if not drawing or len(drawing.strokes) != 1:
        raise ValueError
    stroke = drawing.strokes[0]
    if stroke.hide_stroke or stroke.cyclic or stroke.curve_type != 1 or not 3 <= len(stroke.points) <= 32768:
        raise ValueError
    return stroke


def _curve(action):
    if len(action.slots) != 1 or len(action.layers) != 1 or action.use_cyclic:
        raise ValueError
    strips = action.layers[0].strips
    if len(strips) != 1 or strips[0].type != 'KEYFRAME' or len(strips[0].channelbags) != 1:
        raise ValueError
    bag = strips[0].channelbags[0]
    if len(bag.fcurves) != 1 or bag.slot_handle != action.slots[0].handle:
        raise ValueError
    return bag.fcurves[0]


def _shape(fc):
    return repr((fc.array_index, tuple((tuple(p.co), p.interpolation, p.easing, p.period, p.amplitude)
                                      for p in fc.keyframe_points)))


def _binding(ctx, key):
    from .hotbox_generate import _view

    if (key not in SUPPORTED or not _view(ctx) or layer_cleanup._reason(ctx, layer_cleanup.PATHS) or
            len(ctx.selected_objects) != 1):
        raise ValueError
    if key.removesuffix('.options') == _MAKE:
        obj, ctrl, layer, _, drawing = ink_modifier._source(ctx, 'create_modifier')
        if ctrl:
            raise ValueError
        _stroke(drawing)
        return obj, layer, None, None, None
    obj = ctx.active_object
    if (not obj or obj != ctx.selected_objects[0] or obj.type != 'GREASEPENCIL' or
            obj.animation_data or obj.parent or obj.constraints or obj.shader_effects or obj.is_instancer or
            len(obj.modifiers) != 1 or obj.data.users - int(obj.data.use_fake_user) != 1 or
            obj.data.animation_data or not set_management.writable(obj) or not set_management.writable(obj.data)):
        raise ValueError
    mod, layer = obj.modifiers[0], obj.data.layers.active
    if (mod.type != 'GREASE_PENCIL_HOOK' or not mod.show_viewport or not mod.show_render or
            not layer or layer.lock or layer.hide or layer.parent or mod.tree_node_filter != layer):
        raise ValueError
    ctrl = mod.object
    if (not ctrl or ctrl.type != 'EMPTY' or ctrl.data or ctrl.parent or ctrl.constraints or
            ctrl.is_instancer or ctrl.asset_data or ctrl.modifiers or not set_management.writable(ctrl) or
            not isinstance(ctrl.get(_TAG), str) or len(ctrl[_TAG]) != 32 or
            any(not o.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) or o.hide_select or
                context_view.camera_hidden(ctx, o) for o in (obj, ctrl))):
        raise ValueError
    ad = ctrl.animation_data
    if (not ad or ad.drivers or ad.nla_tracks or ad.use_tweak_mode or ad.action_influence != 1 or
            ad.action_blend_type != 'REPLACE' or ad.action_extrapolation != 'HOLD'):
        raise ValueError
    action = ad.action
    if (not action or not set_management.writable(action) or action.asset_data or action.users != 1 or
            action.use_fake_user or action.get(_TAG) != ctrl[_TAG] or not ad.action_slot or
            ad.is_property_readonly('action')):
        raise ValueError
    fc = _curve(action)
    if (ad.action_slot != action.slots[0] or fc.data_path != 'delta_location' or
            fc.array_index not in (0, 1, 2) or ctrl.lock_location[fc.array_index] or
            fc.lock or fc.mute or fc.hide or not fc.is_valid or fc.group or fc.sampled_points or
            fc.extrapolation != 'CONSTANT' or len(fc.keyframe_points) != 3 or
            action.get(_SHAPE) != _shape(fc) or len(fc.modifiers) > 1):
        raise ValueError
    if fc.modifiers:
        cycle = fc.modifiers[0]
        if (cycle.type != 'CYCLES' or cycle.mute or cycle.use_restricted_range or cycle.use_influence or
                cycle.mode_before != 'NONE' or cycle.mode_after != 'REPEAT' or
                (key == _LOOP)):
            raise ValueError
    return obj, layer, ctrl, action, fc


def available(context, suffix, *, cache=None):
    key = suffix.removeprefix('generate.')
    try:
        _binding(context, key)
        return True, ''
    except _ERRORS:
        return False, _DRAW if key.removesuffix('.options') == _MAKE else _OWN


def target(context, suffix, *, cache=None):
    key = suffix.removeprefix('generate.')
    try:
        obj, layer, ctrl, action, fc = _binding(context, key)
        scene = context.scene
        stamp = (key, menubar_runtime.source_token(context), context.workspace.session_uid,
                 scene.session_uid, scene.frame_current_final, scene.frame_start, scene.frame_end,
                 layer_cleanup._id(obj), layer_cleanup._id(obj.data), layer.as_pointer(), layer.name,
                 tuple(map(tuple, obj.matrix_world)))
        if not ctrl:
            return stamp + (layer.current_frame().drawing.as_pointer(),)
        hook = obj.modifiers[0]
        return stamp + (layer_cleanup._id(ctrl), ctrl[_TAG], tuple(map(tuple, ctrl.matrix_world)),
                        hook.as_pointer(), hook.strength, hook.falloff_type, hook.falloff_radius,
                        tuple(hook.center), tuple(map(tuple, hook.matrix_inverse)),
                        layer_cleanup._id(action), fc.as_pointer(), keyframe_records.read(fc),
                        tuple((m.as_pointer(), m.cycles_after) for m in fc.modifiers))
    except _ERRORS:
        return None


def _capture(ctx, key):
    stamp = target(ctx, key)
    if not stamp:
        raise ValueError
    obj, layer, ctrl, action, fc = _binding(ctx, key)
    if not ctrl:
        original, _, _, _, _, extent = ink_modifier._capture(ctx)
        if not 1e-6 < extent < 100000:
            raise ValueError
        return (stamp, original), extent
    wanted = {ctrl, obj}
    if (not wanted.issubset(context_view.selectable(ctx)) or layer_cleanup._shared(ctx, wanted) or
            any(o != obj and o.select_get(view_layer=ctx.view_layer) for o in ctx.view_layer.objects)):
        raise ValueError
    owners = bpy.data.user_map(subset={ctrl}).get(ctrl, set())
    if owners.difference({ctx.scene, obj, *ctrl.users_collection}):
        raise ValueError
    return (stamp, ()), 0.0


def _rollback_error(op, ctx):
    op.report({'WARNING'}, text(ctx, 'Incomplete rollback. Undo now.', '回退不完整，请立即撤销。'))
    return {'FINISHED'}


def _make(op, ctx):
    obj = ctx.active_object
    layer = obj.data.layers.active
    stroke = _stroke(layer.current_frame().drawing)
    center = Vector(stroke.points[len(stroke.points) // 2].position)
    start, duration = op.start, op.duration
    if (not isfinite(op.distance) or not abs(op.distance) > 1e-6 or
            not isfinite(op.period) or start + duration > 1048574):
        raise ValueError
    ctrl = action = None
    try:
        ctrl = bpy.data.objects.new('Stroke Rebound', None)
        ctrl.empty_display_type = 'SPHERE'
        ctrl.empty_display_size = max(0.001, op._extent * 0.1)
        ctrl.matrix_world = Matrix.Translation(obj.matrix_world @ center)
        ctrl[_TAG] = uuid4().hex
        ctx.scene.collection.objects.link(ctrl)
        result = ink_modifier._bind(op, ctx, obj, ctrl, layer.name, center)
        if 'FINISHED' not in result or len(obj.modifiers) != 1 or obj.modifiers[0].object != ctrl:
            raise ValueError
        action = bpy.data.actions.new('Stroke Rebound')
        slot = action.slots.new('OBJECT', ctrl.name)
        bag = action_ensure_channelbag_for_slot(action, slot)
        fc = bag.fcurves.new('delta_location', index='XYZ'.index(op.axis))
        fc.keyframe_points.add(3)
        for p, frame, value, kind in zip(fc.keyframe_points,
                                        (start, start + max(1, duration // 5), start + duration),
                                        (0.0, op.distance, 0.0), ('SINE', 'ELASTIC', 'LINEAR')):
            p.co = frame, value
            p.interpolation = kind
            p.easing = 'EASE_OUT'
            if kind == 'ELASTIC':
                p.period = op.period
                p.amplitude = abs(op.distance)
        fc.update()
        action[_TAG] = ctrl[_TAG]
        action[_SHAPE] = _shape(fc)
        ad = ctrl.animation_data_create()
        ad.action = action
        ad.action_slot = slot
        if ad.action != action or ad.action_slot != slot:
            raise ValueError
    except Exception:
        try:
            if ctrl is not None:
                for mod in tuple(obj.modifiers):
                    if mod.type == 'GREASE_PENCIL_HOOK' and mod.object == ctrl:
                        obj.modifiers.remove(mod)
                bpy.data.objects.remove(ctrl, do_unlink=True)
            if action is not None:
                bpy.data.actions.remove(action, do_unlink=False)
        except Exception:
            return _rollback_error(op, ctx)
        raise
    return {'FINISHED'}


def _loop(op, ctx, fc):
    old = fc.modifiers[0] if fc.modifiers else None
    count = old.cycles_after if old else 0
    cycle = old
    try:
        if cycle is None:
            cycle = fc.modifiers.new('CYCLES')
            cycle.mode_before = 'NONE'
            cycle.mode_after = 'REPEAT'
        cycle.cycles_after = op.repeats
        if cycle.cycles_after != op.repeats:
            raise ValueError
        fc.update()
    except Exception:
        try:
            if old:
                old.cycles_after = count
            elif cycle:
                fc.modifiers.remove(cycle)
            fc.update()
        except Exception:
            return _rollback_error(op, ctx)
        raise
    return {'FINISHED'}


def _bake(op, ctx, ctrl, action):
    start, end, step = op.start, op.end, op.step
    if not 1 <= end - start <= _LIMIT:
        raise ValueError
    ad = ctrl.animation_data
    copy = None
    try:
        copy = action.copy()
        copy.name = 'Stroke Hook Samples'
        del copy[_TAG]
        del copy[_SHAPE]
        fc = _curve(copy)
        end_value = fc.evaluate(end)
        fc.bake(start=start, end=end, step=step, remove='ALL')
        if fc.modifiers:
            fc.modifiers.remove(fc.modifiers[0])
        if (end - start) % step:
            fc.keyframe_points.insert(end, end_value, options={'FAST'})
        for p in fc.keyframe_points:
            p.interpolation = 'LINEAR'
        fc.update()
        if (len(fc.keyframe_points) != 1 + (end - start + step - 1) // step or
                fc.keyframe_points[-1].co.x != end or
                not all(isfinite(p.co.y) for p in fc.keyframe_points)):
            raise ValueError
        action.use_fake_user = True
        ad.action = copy
        ad.action_slot = copy.slots[0]
        if ad.action != copy or ad.action_slot != copy.slots[0]:
            raise ValueError
    except Exception:
        try:
            if ad.action != action:
                ad.action = action
                ad.action_slot = action.slots[0]
            action.use_fake_user = False
            if copy is not None:
                bpy.data.actions.remove(copy, do_unlink=False)
        except Exception:
            return _rollback_error(op, ctx)
        raise
    return {'FINISHED'}


class GREASE_PENCIL_OT_axismeld_ink_spring(bpy.types.Operator):
    bl_idname = 'grease_pencil.axismeld_ink_spring'
    bl_label = 'Stroke Hook Animation'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    axis: EnumProperty(items=tuple((a, a, '') for a in 'XYZ'), default='Z', options={'SKIP_SAVE'})
    distance: FloatProperty(subtype='DISTANCE', min=-100000, max=100000, options={'SKIP_SAVE'})
    start: IntProperty(min=-1048574, max=1048574, options={'SKIP_SAVE'})
    end: IntProperty(min=-1048574, max=1048574, options={'SKIP_SAVE'})
    duration: IntProperty(min=6, max=1000, default=24, options={'SKIP_SAVE'})
    period: FloatProperty(min=2.0, max=100.0, default=8.0, options={'SKIP_SAVE'})
    repeats: IntProperty(min=0, max=1000, default=0, options={'SKIP_SAVE'})
    step: IntProperty(min=1, max=100, default=1, options={'SKIP_SAVE'})
    # Parameters consumed by ink_modifier._bind.
    radius: FloatProperty(min=0.0001, max=1000000, options={'HIDDEN', 'SKIP_SAVE'})
    strength: FloatProperty(default=1.0, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        if not self._origin or self.command not in SUPPORTED:
            return {'CANCELLED'}
        try:
            self._stamp, self._extent = _capture(context, self.command)
            obj, layer, ctrl, action, fc = _binding(context, self.command)
            self._kind = self.command.removesuffix('.options')
            self._options = self.command != self._kind
            self._label = obj.name + ' · ' + layer.name
            if self._kind == _MAKE:
                self.start = context.scene.frame_current
                self.distance = max(0.0001, self._extent * 0.25)
                reach = self._extent * 2.0
                self.radius = max(0.001, 1.25 * max(reach, sqrt(reach)))
                self.axis, self.duration, self.period, self.strength = 'Z', 24, 8.0, 1.0
            else:
                self._action = action.name
                self.start = int(fc.keyframe_points[0].co.x)
                self.end = int(fc.keyframe_points[-1].co.x)
                self.repeats = fc.modifiers[0].cycles_after if fc.modifiers else 0
                self.step = 1
                if self._kind == _BAKE and fc.modifiers:
                    self.end = max(self.end, context.scene.frame_end)
                else:
                    self._length = self.end - self.start
            return context.window_manager.invoke_props_dialog(
                self, width=460, title=text(context, *_TITLE[self._kind]),
                confirm_text=text(context, 'Apply', '应用'), translate=False)
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'Check the active layer and exclusive Hook ownership.',
                                         '请检查活动图层与钩挂物体是否独占。'))
            return {'CANCELLED'}

    def draw(self, context):
        ui = self.layout
        ui.label(text=self._label, translate=False)

        def note(en, zh):
            ui.label(text=text(context, en, zh), translate=False)

        def field(prop, en, zh):
            ui.prop(self, prop, text=text(context, en, zh), translate=False)

        if self._kind == _MAKE:
            if self._options:
                field('start', 'Start Frame', '起始帧')
                field('duration', 'Duration (Frames)', '持续帧数')
                field('axis', 'World Axis', '世界轴')
                field('distance', 'Signed Offset', '有符号偏移')
                field('period', 'Elastic Period (Frames)', '回弹周期（帧）')
            else:
                note(f'Frames {self.start}–{self.start + self.duration} · World Z +{self.distance:.4g}',
                     f'第 {self.start}–{self.start + self.duration} 帧 · 世界 Z +{self.distance:.4g}')
            note('New Empty and Hook. Elastic keys without dynamics.', '新增空物体与钩挂修改器。使用弹性插值，不做动力学模拟。')
            note('Affects this layer across frames, including renders.', '作用于该层所有帧，包括渲染。')
        elif self._kind == _LOOP:
            ui.label(text=self._action, translate=False)
            if self._options:
                field('repeats', 'Extra Cycles (0 = Infinite)', '额外次数（0 为无限）')
            else:
                note('Repeat indefinitely after the last key.', '最后一帧关键帧后无限重复。')
            note(f'One cycle = {self._length} frames', f'每轮 {self._length} 帧')
        else:
            ui.label(text=self._action, translate=False)
            if self._options:
                field('start', 'Start Frame', '起始帧')
                field('end', 'End Frame', '结束帧')
                field('step', 'Sample Interval (Frames)', '采样间隔（帧）')
            else:
                note(f'Every frame from {self.start} to {self.end}', f'逐帧采样 {self.start}–{self.end}')
            if not 1 <= self.end - self.start <= _LIMIT:
                note('Choose a positive span up to 10,000 frames.', '请选择 1 至 10000 帧跨度。')
            note('New linear action holds the end values outside the range.', '改用新线性动作，范围外保持端点值。')
            note('Original action retained with a fake user.', '原动作设置伪用户保留，可在动作编辑器切回。')

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not source or self.command != self._stamp[0][0]:
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                if _capture(ctx, self.command)[0] != self._stamp:
                    raise ValueError
                if self._kind == _MAKE:
                    return _make(self, ctx)
                _, _, ctrl, action, fc = _binding(ctx, self.command)
                if self._kind == _LOOP:
                    return _loop(self, ctx, fc)
                return _bake(self, ctx, ctrl, action)
        except _ERRORS:
            self.report({'WARNING'}, text(context, 'Source changed, invalid range or Hook operation failed.',
                                         '来源已变、范围无效或钩挂操作失败。'))
            return {'CANCELLED'}


def run(context, suffix, *, cache=None):
    from bl_ui.space_axismeld_dock import _after_hotbox_release

    key = suffix.removeprefix('generate.')
    stamp = target(context, key)
    if not stamp:
        return {'CANCELLED'}

    def open_dialog(ctx, _token):
        if target(ctx, key) != stamp:
            return {'CANCELLED'}
        return bpy.ops.grease_pencil.axismeld_ink_spring('INVOKE_DEFAULT', True, command=key)

    return _after_hotbox_release(context, open_dialog, defer=True)


classes = (GREASE_PENCIL_OT_axismeld_ink_spring,)
