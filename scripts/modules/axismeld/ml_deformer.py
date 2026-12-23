# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Learn a local vertex model, review the training residual, then publish standard shape keys."""

from math import isfinite
from typing import NamedTuple

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty

from . import menubar_runtime, mesh_cache_create as pc2, ml_fit, ml_samples
from .cleanup_selection import _text
from .modal_timer import timer_advanced
from .translations import iface

KEY = 'deform.ml_deformer'
OPTIONS = KEY + '.options'
_LABEL = 'Fit Shape Key Copy from Armature Animation'
_STALE = ml_samples._STALE
_MESSAGES = frozenset({
    _STALE, ml_samples._MESH, ml_samples._RIG, ml_samples._ACTION, ml_samples._CHANNELS,
    ml_samples._BUSY, ml_samples._UNSAFE, ml_samples._SAMPLE,
    ml_fit._RANGE, ml_fit._SIZE, ml_fit._NO_INPUT, ml_fit._FLAT, ml_fit._FAILED,
})


class _Job(NamedTuple):
    token: str
    uid: int
    stamp: tuple
    channels: tuple
    vertices: int
    original: tuple
    frames: tuple
    strength: float


def available(context, command):
    if command not in {KEY, OPTIONS}:
        return False, _STALE
    return ml_samples.available(context)


def _fail(op, ctx, error):
    message = str(error)
    if message in _MESSAGES:
        message = iface(message)
    elif isinstance(error, MemoryError):
        message = iface(ml_fit._SIZE)
    elif isinstance(error, ImportError):
        message = _text(ctx, 'The bundled NumPy module is unavailable.', '无法加载随软件提供的 NumPy。')
    else:
        message = _text(ctx, 'Could not fit the vertex copy. Check the mesh, pose and animation.',
                        '未能拟合形态键副本，请检查网格、姿态和动作。')
    op.report({'WARNING'}, message)
    return {'CANCELLED'}


def _source(ctx, job):
    if ctx.scene.session_uid != job.uid or pc2._time(ctx.scene) != job.original:
        raise ValueError(_STALE)
    return ml_samples.source(ctx, job.stamp)


class OBJECT_OT_axismeld_ml_deformer(bpy.types.Operator):
    bl_idname = 'object.axismeld_ml_deformer'
    bl_label = _LABEL
    bl_options = {'INTERNAL'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    start: IntProperty(min=-1048574, max=1048574, options={'SKIP_SAVE'})
    end: IntProperty(min=-1048574, max=1048574, options={'SKIP_SAVE'})
    count: IntProperty(default=24, min=3, max=64, options={'SKIP_SAVE'})
    strength: FloatProperty(default=0.0001, min=0.000001, max=10, precision=6, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            token = menubar_runtime.source_token(context)
            if not token:
                raise ValueError(_STALE)
            stamp, channels, vertices = ml_samples.capture(context)
            scene = context.scene
            self.start, self.end = pc2._range(scene)
            self._limit = ml_fit.capacity(vertices)
            self.count = max(3, min(self.end - self.start + 1, self._limit, 24))
            if not self.show_options:
                ml_fit.frame_list(self.start, self.end, self.count, vertices)
            self._job = _Job(token, scene.session_uid, stamp, channels, vertices, pc2._time(scene), (), 0.0)
            self._name = context.active_object.name
        except Exception as exc:
            return _fail(self, context, exc)
        return context.window_manager.invoke_props_dialog(
            self, title=_text(context, _LABEL, '从骨架动画拟合形态键副本'), width=510,
            confirm_text=_text(context, 'Sample and Fit', '采样并拟合'), translate=False)

    def check(self, context):
        return True

    def draw(self, context):
        col = self.layout.column(align=True)
        job = self._job
        col.label(text=self._name, icon='MESH_DATA', translate=False)
        col.label(text=_text(context, 'Vertices / input channels', '顶点数 / 输入通道数') +
                  f'   {job.vertices:,} / {len(job.channels)}', translate=False)
        if self.show_options:
            row = col.row(align=True)
            row.prop(self, 'start', text=_text(context, 'Start', '起始帧'))
            row.prop(self, 'end', text=_text(context, 'End', '结束帧'))
            col.prop(self, 'count', text=_text(context, 'Sample count', '采样帧数'))
            col.prop(self, 'strength', text=_text(context, 'Regularization', '正则强度'))
            limit = max(0, min(self.end - self.start + 1, self._limit))
            if self.count > limit:
                col.label(text=_text(context, 'Maximum samples for this range and mesh', '此区间和网格允许的最大采样数')
                          + f'   {limit}', icon='ERROR', translate=False)
        else:
            col.label(text=_text(context, 'Playback range / samples', '播放区间 / 采样帧数') +
                      f'   {self.start} – {self.end} / {self.count}', translate=False)
        col.separator()
        col.label(text=_text(context, 'Samples the timeline and restores your frame. Esc cancels.',
                             '采样会移动时间轴，结束后复帧。按 Esc 可取消。'), icon='TIME')
        col.label(text=_text(context, 'Review the linear fit before creating a separate, non-rendering copy.',
                             '查看线性拟合误差后，再决定是否创建不渲染的独立副本。'))
        col.label(text=_text(context, 'Large rotations may differ from the source animation.',
                             '关节旋转幅度大时，形变可能偏离原动画。'), icon='INFO')

    def execute(self, context):
        job = getattr(self, '_job', None)
        self._job = None
        if not job:
            return {'CANCELLED'}
        try:
            source = menubar_runtime._from_token(context, job.token, True)
            if not source or not isfinite(self.strength) or pc2._ACTIVE is not None:
                raise ValueError(_STALE)
            frames = ml_fit.frame_list(self.start, self.end, self.count, job.vertices)
            with menubar_runtime._override(source):
                ctx = bpy.context
                if not self.show_options and pc2._range(ctx.scene) != (self.start, self.end):
                    raise ValueError(_STALE)
                _source(ctx, job)
                # The host acquires the payload synchronously in invoke. No stored project properties.
                return pc2._dispatch(bpy.ops.object.axismeld_ml_sample,
                                     (job._replace(frames=frames, strength=self.strength),))
        except Exception as exc:
            return _fail(self, context, exc)


class OBJECT_OT_axismeld_ml_sample(bpy.types.Operator):
    bl_idname = 'object.axismeld_ml_sample'
    bl_label = 'Fit Vertex Deltas'
    bl_options = {'BLOCKING', 'INTERNAL'}

    def invoke(self, context, event):
        payload = pc2._receive()
        if (not payload or len(payload) != 1 or not isinstance(payload[0], _Job) or
                pc2._ACTIVE is not None):
            return {'CANCELLED'}
        self._job = job = payload[0]
        self._owned_time = job.original
        self.timer = self._iterator = self._buffer = None
        self.timer_elapsed = 0.0
        self._progress = False
        self._started = True
        pc2._ACTIVE = ml_samples.FRAME_OWNER
        try:
            self._buffer = ml_fit.Samples(job.channels, len(job.frames), job.vertices)
            wm = context.window_manager
            self.timer = wm.event_timer_add(0.02, window=context.window)
            wm.progress_begin(0, 100)
            self._progress = True
            if not wm.modal_handler_add(self):
                raise RuntimeError
            return {'RUNNING_MODAL'}
        except Exception as exc:
            self.cancel(context)
            return _fail(self, context, exc)

    def _restore(self):
        job = self._job
        if self._owned_time == job.original:
            return
        scene = next((scene for scene in bpy.data.scenes if scene.session_uid == job.uid), None)
        # Do not rewind a different scene or overwrite a time change from another window.
        if not scene or pc2._time(scene) != self._owned_time:
            raise ValueError(_STALE)
        scene.frame_set(job.original[0], subframe=job.original[1])
        if pc2._time(scene) != job.original:
            raise ValueError(_STALE)
        self._owned_time = job.original

    def _advance(self, ctx):
        job = self._job
        if (pc2._ACTIVE is not ml_samples.FRAME_OWNER or ctx.scene.session_uid != job.uid or
                pc2._time(ctx.scene) != self._owned_time):
            raise ValueError(_STALE)
        if self._buffer.size < len(job.frames):
            frame = job.frames[self._buffer.size]
            try:
                values, coords = ml_samples.sample(ctx, job.stamp, frame)
            finally:
                # A failed read may already have advanced the frame.
                if pc2._time(ctx.scene) == (frame, 0.0):
                    self._owned_time = (frame, 0.0)
            self._buffer.append(values, coords)
            ctx.window_manager.progress_update(70 * self._buffer.size / len(job.frames))
            if self._buffer.size == len(job.frames):
                self._restore()
                self._iterator = self._buffer.fit_blocks(job.strength)
            return None
        try:
            fraction = next(self._iterator)
        except StopIteration as done:
            return done.value
        ctx.window_manager.progress_update(70 + 30 * fraction)
        return None

    def cancel(self, context):
        if not getattr(self, '_started', False):
            return
        self._started = False
        if pc2._ACTIVE is ml_samples.FRAME_OWNER:
            try:
                self._restore()
            except Exception:
                self.report({'WARNING'}, _text(context, 'Could not restore the original frame.',
                                              '未能恢复原始帧，请检查场景时间。'))
            finally:
                pc2._ACTIVE = None
        self._buffer = self._iterator = None
        try:
            if self.timer:
                context.window_manager.event_timer_remove(self.timer)
        finally:
            if self._progress:
                context.window_manager.progress_end()

    def modal(self, context, event):
        if event.type == 'WINDOW_DEACTIVATE' or (event.type == 'ESC' and event.value == 'PRESS'):
            self.cancel(context)
            return {'CANCELLED'}
        if event.type != 'TIMER':
            return {'RUNNING_MODAL'}
        try:
            if not timer_advanced(self):
                return {'PASS_THROUGH'}
            job = self._job
            source = menubar_runtime._from_token(context, job.token, True)
            if not source:
                raise ValueError(_STALE)
            with menubar_runtime._override(source):
                fitted = self._advance(bpy.context)
                if fitted is None:
                    return {'PASS_THROUGH'}
                self.cancel(bpy.context)
                _source(bpy.context, job)
                return pc2._dispatch(bpy.ops.object.axismeld_ml_publish, (job, fitted), undo=True)
        except Exception as exc:
            self.cancel(context)
            return _fail(self, context, exc)


class OBJECT_OT_axismeld_ml_publish(bpy.types.Operator):
    bl_idname = 'object.axismeld_ml_publish'
    bl_label = 'Review Shape Key Fit'
    bl_options = {'INTERNAL', 'UNDO'}

    def invoke(self, context, event):
        payload = pc2._receive()
        if (not payload or len(payload) != 2 or not isinstance(payload[0], _Job) or
                not isinstance(payload[1], ml_fit.Fitted)):
            return {'CANCELLED'}
        self._result = payload
        return context.window_manager.invoke_props_dialog(
            self, width=520, title=_text(context, 'Review Shape Key Fit', '检查形态键拟合结果'),
            confirm_text=_text(context, 'Create Copy', '创建副本'), translate=False)

    def draw(self, context):
        job, fit = self._result
        col = self.layout.column(align=True)
        col.label(text=_text(context, 'Training frames / changing channels / static channels',
                             '训练帧数 / 变化通道 / 静止通道') +
                  f'   {len(job.frames)} / {len(fit.channels)} / {len(job.channels) - len(fit.channels)}',
                  translate=False)
        col.label(text=_text(context, 'RMS point error', '点位均方根误差') + f'   {fit.rms:.6g}', translate=False)
        col.label(text=_text(context, 'Maximum point error', '最大点位误差') + f'   {fit.maximum:.6g}', translate=False)
        col.label(text=_text(context, 'Local mesh units on training frames only. New poses may differ.',
                             '单位为网格局部单位。只统计训练帧，新姿态可能偏离。'), icon='INFO')
        col.label(text=_text(context, 'Outside the sampled channel range each driver holds its endpoint.',
                             '各驱动器在采样范围外保持对应端点值。'))
        col.separator()
        col.label(text=_text(context, 'Keep the original and create a non-rendering copy in place.',
                             '保留原物体，在原位生成不参与渲染的副本。'))

    def execute(self, context):
        result = getattr(self, '_result', None)
        self._result = None
        if not result or pc2._ACTIVE is not None:
            return {'CANCELLED'}
        job, fit = result
        try:
            from . import ml_publish
            source = menubar_runtime._from_token(context, job.token, True)
            if not source:
                raise ValueError(_STALE)
            with menubar_runtime._override(source):
                ctx = bpy.context
                obj, rig = _source(ctx, job)
                try:
                    copy = ml_publish.publish(ctx, obj, rig, fit.channels, fit.bounds, fit.basis, fit.deltas)
                except ml_publish.Incomplete:
                    self.report({'ERROR'}, _text(ctx, 'Incomplete copy. Undo this operation.',
                                                '副本未完整生成，请立即撤销本次操作。'))
                    return {'FINISHED'}
        except Exception as exc:
            return _fail(self, context, exc)
        self.report({'INFO'}, _text(context, 'Created', '已创建') + ' · ' + copy.name)
        return {'FINISHED'}


COMMAND_POLLS = {key: (lambda context, k=key: available(context, k)[0]) for key in (KEY, OPTIONS)}
classes = (OBJECT_OT_axismeld_ml_deformer, OBJECT_OT_axismeld_ml_sample, OBJECT_OT_axismeld_ml_publish)
