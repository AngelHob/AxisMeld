# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Sample stable distribution points into one world-space POLY curve copy."""

from array import array
from math import isfinite

import bpy
from bpy.props import IntProperty
from mathutils import Vector

from . import distribution_cache as cache
from . import mesh_cache_create as pc2
from .context_history import _text
from .translations import iface


KEY = 'mash.distribution_trails'
COMMANDS = (KEY,)
_SELECT = 'Select one local distribution with Instances or Points output and a visible curve type'
_SHARED = 'Use an unshared distribution, node group and prototype in this scene'
_BUSY = 'Stop playback, rendering, baking or other frame sampling first'
_LIMIT = 'Use at most 128 frames sampled and 131072 total trail points'
_STATIC = 'No distribution point moved at the sampled times'
_STALE = 'Distribution, point order, viewport or time changed. Reopen the command.'
_FAILURE = 'Could not create distribution trails'


def _state(ctx, key, owner=None):
    if (pc2._ACTIVE is not owner or ctx.screen.is_scrubbing or
            bpy.app.is_job_running('RENDER') or bpy.app.is_job_running('OBJECT_BAKE')):
        raise ValueError(_BUSY)
    scene = ctx.scene
    if (key != KEY or not ctx.space_data.show_object_viewport_curve or scene.is_nla_tweakmode or
            scene.render.frame_map_old != scene.render.frame_map_new):
        raise ValueError(_SELECT)
    source, state, root = cache._state(ctx, cache.KEY)
    if source[-1] not in {'INSTANCES', 'POINTS'}:
        raise ValueError(_SELECT)
    obj = ctx.active_object
    if obj.data.users != 1 or obj.modifiers[0].node_group.users != 1:
        raise ValueError(_SHARED)
    return source, state, root


def available(context, key=KEY):
    try:
        _state(context, key)
        return True, ''
    except cache.grid._ERRORS as exc:
        return False, str(exc) if isinstance(exc, ValueError) else _SELECT


def target(context, key=KEY):
    try:
        return _state(context, key)[:2]
    except cache.grid._ERRORS:
        return None


def _capture(ctx, owner=None):
    _state(ctx, KEY, owner)
    stamp = cache._capture(ctx)
    source, _, root = _state(ctx, KEY, owner)
    mod, ids = cache.grid.inputs(root)
    proto = getattr(mod.properties.inputs, ids['source']).value.original
    if (source != stamp[0] or proto.data.users != 1 or tuple(proto.users_scene) != (ctx.scene,) or
            pc2.layer._shared(ctx, {proto})):
        raise ValueError(_SHARED)
    return stamp


def _frames(stamp, length, step):
    end = stamp[1][0]
    first = end - length
    frames = tuple(reversed(range(end, first, -step)))
    if first < -1048574 or len(frames) >= 128 or (len(frames) + 1) * stamp[2][0] > 131072:
        raise ValueError(_LIMIT)
    return (first, *frames)


def _failure(op, exc):
    message = str(exc) if isinstance(exc, ValueError) and str(exc) else _FAILURE
    op.report({'WARNING'}, iface(message))
    return {'CANCELLED'}


class OBJECT_OT_axismeld_distribution_trails(bpy.types.Operator):
    bl_idname = 'object.axismeld_distribution_trails'
    bl_label = 'Distribution Point Trails to Curve Copy'
    bl_options = {'INTERNAL'}

    length: IntProperty(min=1, max=4096, default=24, options={'SKIP_SAVE'})
    step: IntProperty(min=1, max=4096, default=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._stamp = _capture(context)
            return context.window_manager.invoke_props_dialog(
                self, width=490, title=_text(context, self.bl_label, '分布点轨迹转曲线副本'), translate=False)
        except Exception as exc:
            return _failure(self, exc)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._stamp[0][6][2], icon='MOD_INSTANCE', translate=False)
        layout.prop(self, 'length', text=_text(context, 'Frames Back', '回溯帧数'), translate=False)
        layout.prop(self, 'step', text=_text(context, 'Frame Step', '采样步长'), translate=False)
        try:
            frames = _frames(self._stamp, self.length, self.step)
            sub = self._stamp[1][1]
            layout.label(text=f"{frames[0]+sub:.3f} → {frames[-1]+sub:.3f}   ·   "
                         f"{self._stamp[2][0]} × {len(frames)} " + _text(context, 'samples', '采样点'),
                         translate=False)
        except ValueError as exc:
            layout.label(text=iface(str(exc)), icon='ERROR', translate=False)
        layout.label(text=_text(context, 'Temporary frame changes. Esc cancels and restores time.',
                                '临时切帧采样，Esc 取消并恢复时间。'), icon='INFO', translate=False)
        layout.label(text=_text(context, 'Static world paths, render off. Stationary points are skipped.',
                                '生成世界空间静态曲线，关闭渲染，跳过静止点。'), translate=False)

    def execute(self, context):
        try:
            stamp = getattr(self, '_stamp', None)
            self._stamp = None
            if not stamp or stamp != _capture(context):
                raise ValueError(_STALE)
            frames = _frames(stamp, self.length, self.step)
            return pc2._dispatch(bpy.ops.object.axismeld_distribution_trail_sample, (KEY, stamp, frames), undo=True)
        except Exception as exc:
            return _failure(self, exc)


def _publish(op, ctx):
    curve = result = None
    try:
        name = ctx.active_object.name + ' Trails'
        curve = bpy.data.curves.new(name, 'CURVE')
        curve.dimensions = '3D'
        curve.use_path = False
        for i in range(0, len(op._samples[0]), 3):
            coords = array('f')
            last = None
            for sample in op._samples:
                xyz = sample[i:i+3]
                if xyz != last:
                    coords.extend(xyz)
                    coords.append(1.0)
                    last = xyz
            if len(coords) < 8:
                continue
            spline = curve.splines.new('POLY')
            spline.points.add(len(coords) // 4 - 1)
            spline.points.foreach_set('co', coords)
        if not curve.splines:
            raise ValueError(_STATIC)
        result = bpy.data.objects.new(name, curve)
        result.hide_render = True
        ctx.scene.collection.objects.link(result)
    except Exception:
        try:
            if result is not None:
                bpy.data.objects.remove(result, do_unlink=True)
            if curve is not None:
                bpy.data.curves.remove(curve, do_unlink=False)
        except Exception:
            op.report({'ERROR'}, _text(ctx, 'Incomplete rollback. Undo this operation.',
                                      '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        raise
    op.report({'INFO'}, result.name + ' · ' + str(len(curve.splines)) + ' ' + _text(ctx, 'trails', '条轨迹'))
    return {'FINISHED'}


class OBJECT_OT_axismeld_distribution_trail_sample(bpy.types.Operator):
    bl_idname = 'object.axismeld_distribution_trail_sample'
    bl_label = 'Sample Distribution Trails'
    bl_options = {'INTERNAL', 'UNDO', 'BLOCKING'}

    _restore = pc2.OBJECT_OT_axismeld_pc2_sample._restore

    def invoke(self, context, event):
        payload = pc2._receive()
        if not payload or len(payload) != 3 or payload[0] != KEY or pc2._ACTIVE is not None:
            return {'CANCELLED'}
        _, self._stamp, self._frames = payload
        self._owned_time = self._stamp[1]
        self._samples = []
        self.timer = None
        self.timer_elapsed = 0.0
        self._progress = False
        pc2._ACTIVE = self
        try:
            wm = context.window_manager
            self.timer = wm.event_timer_add(0.02, window=context.window)
            wm.progress_begin(0, len(self._frames))
            self._progress = True
            if not wm.modal_handler_add(self):
                raise RuntimeError
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self.cancel(context)
            return _failure(self, exc)

    def cancel(self, context):
        if pc2._ACTIVE is not self:
            return
        try:
            self._restore()
        except Exception:
            self.report({'WARNING'}, _text(context, 'Original frame could not be restored',
                                          '未能恢复原始帧，请检查场景时间'))
        finally:
            pc2._ACTIVE = None
            self._samples.clear()
            if self.timer:
                context.window_manager.event_timer_remove(self.timer)
            if self._progress:
                context.window_manager.progress_end()

    def _step(self, ctx):
        source, original, topology = self._stamp[:3]
        scene = ctx.scene
        pc2._handlers()
        if pc2._time(scene) != self._owned_time or _state(ctx, KEY, self)[0] != source:
            raise ValueError(_STALE)
        self._owned_time = (self._frames[len(self._samples)], original[1])
        scene.frame_set(self._owned_time[0], subframe=self._owned_time[1])
        ctx.evaluated_depsgraph_get()
        current, _, root = _state(ctx, KEY, self)
        coords = array('f', [0.0]) * (3 * topology[0])
        if (current != source or pc2._time(scene) != self._owned_time or
                cache._sample(root, source[-1], coords) != topology):
            raise ValueError(_STALE)
        matrix = root.matrix_world.copy()
        for i in range(0, len(coords), 3):
            coords[i], coords[i+1], coords[i+2] = matrix @ Vector(coords[i:i+3])
        if not all(map(isfinite, coords)):
            raise ValueError(_STALE)
        self._samples.append(coords)
        ctx.window_manager.progress_update(len(self._samples))
        if len(self._samples) < len(self._frames):
            return None
        self._restore()
        if _capture(ctx, self) != self._stamp:
            raise ValueError(_STALE)
        return _publish(self, ctx)

    def modal(self, context, event):
        if event.type == 'WINDOW_DEACTIVATE' or (event.type == 'ESC' and event.value == 'PRESS'):
            self.cancel(context)
            return {'CANCELLED'}
        if event.type != 'TIMER':
            return {'RUNNING_MODAL'}
        try:
            if not pc2.timer_advanced(self):
                return {'PASS_THROUGH'}
            source = pc2.menubar_runtime._from_token(context, self._stamp[0][1], True)
            if not source:
                raise ValueError(_STALE)
            with pc2.menubar_runtime._override(source):
                result = self._step(bpy.context)
            if result is None:
                return {'PASS_THROUGH'}
        except Exception as exc:
            self.cancel(context)
            return _failure(self, exc)
        self.cancel(context)
        return result


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.object.axismeld_distribution_trails('INVOKE_DEFAULT', False)


classes = (OBJECT_OT_axismeld_distribution_trails, OBJECT_OT_axismeld_distribution_trail_sample)
