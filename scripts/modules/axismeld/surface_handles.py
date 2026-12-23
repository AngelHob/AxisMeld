# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reshape one static open surface by dragging its position, derivatives or normal."""

from array import array
from math import isfinite

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty
from bpy_extras import view3d_utils
from mathutils import Vector

from . import parameter_pick as picker
from .modal_timer import timer_advanced
from . import surface_handle_draw as draw
from .make_hole_copy import _text
from .parameter_project import ParameterProjector
from .surface_handle_field import Field
from .surface_seams import _Issue

_session = None
_KEYS = {'P': 'POSITION', 'U': 'U', 'V': 'V', 'N': 'NORMAL'}
_INDEX = {'U': 1, 'V': 2, 'NORMAL': 3}


def _source(context):
    source = picker._source(context, 'SURFACE')
    if (not source or picker._live is not None or
            not hasattr(context.active_object.data.splines[0], 'axismeld_surface_influence') or
            not context.preferences.edit.use_global_undo or not context.preferences.edit.undo_steps):
        return None
    return source


def _xy(context, point):
    return view3d_utils.location_3d_to_region_2d(context.region, context.region_data, point)


def _at(context, pos, depth):
    return view3d_utils.region_2d_to_location_3d(context.region, context.region_data, pos, depth)


def _pixels(context, center, pixels):
    xy = _xy(context, center)
    if xy is None:
        return None
    return (_at(context, (xy.x + pixels, xy.y), center) - _at(context, xy, center)).length


def _signature(context):
    return (context.region.width, context.region.height,
            tuple(value for row in context.region_data.perspective_matrix for value in row))


class _Session:
    def __init__(self, context, source, operator):
        self.source = source
        self.geometry = picker._geometry(context.active_object)
        self.manager = context.window_manager
        self.workspace = context.workspace
        self.locked = operator.locked
        self.normal_only = operator.normal_only
        self.timer = self.pressed = self.center = self.hover = self.field = None
        self.timer_elapsed = 0.0
        self.failed = self.dragging = self.changed = False
        self.handles = {}
        self.handlers = []
        self.history = []
        self.lines = self.buttons = self.uv = self.offsets = ()
        self.pos = (-1, -1)
        self.scale = max(0.75, context.preferences.system.ui_scale)
        self.mode = 'POSITION'
        self.projector = ParameterProjector(context, context.active_object, 'SURFACE')
        self.view = _signature(context)
        saved = picker._read(context, 'SURFACE', source)
        if saved:
            _, u, v = saved[-1]
            try:
                if picker._visible(context, self.projector.at(u, v)[2]):
                    self.anchor(context, (u, v))
            except _Issue:
                pass

    def current(self, context):
        return (_source(context) == self.source and picker._geometry(context.active_object) == self.geometry)

    def prompt(self, context):
        self.workspace.status_text_set(_text(
            context, 'Pick and drag   P Position   U/V Tangents   N Normal   X/Y/Z Align   Enter Apply   Esc Cancel',
            '单击定位或拖动   P 位置   U/V 切线   N 法线   X/Y/Z 对齐   Enter 应用   Esc 取消'))
        context.area.tag_redraw()

    def anchor(self, context, uv):
        field = Field(context.active_object, uv, self.locked)
        self.uv = uv
        self.field = field
        self.offsets = field.zero
        self.history.clear()
        self.refresh(context)

    def refresh(self, context):
        self.view = _signature(context)
        if not self.field:
            return
        frame = self.field.frame(self.offsets)
        self.center = frame[0]
        self.changed = any(v.length_squared > 0.0 for v in self.offsets)
        self.lines = self.field.guides(self.offsets)
        self.handles = {}
        length = _pixels(context, self.center, 78 * self.scale)
        if length and isfinite(length) and length > 1e-10:
            self.size = length
            for key, index in _INDEX.items():
                if key in self.field.directions():
                    direction = frame[index].normalized()
                    self.handles[key] = self.center + direction * length

    def pick(self, context):
        hit = self.projector.pick(context, self.pos, self.scale * 12)
        return hit if hit and picker._visible(context, hit[2]) else None

    def near(self, context):
        if self.center is None:
            return None
        best = (12 * self.scale, '')
        for key, point in (('POSITION', self.center), *self.handles.items()):
            xy = _xy(context, point)
            if xy is not None:
                distance = (Vector(self.pos) - xy).length
                if distance < best[0]:
                    best = distance, key
        return best[1] or None

    def begin(self, context):
        self.hover = None
        hit = self.near(context)
        if not hit:
            if self.changed:
                raise _Issue('Drag this handle, or apply before choosing another point',
                             '请拖动当前操作柄，或先应用再选取其他曲面点')
            sample = self.pick(context)
            if not sample:
                return
            self.anchor(context, sample[:2])
            # The first click places the triad. Subsequent drags can target any end handle.
            if self.mode != 'POSITION':
                return
            hit = self.mode
        if hit not in self.field.directions():
            raise _Issue('This handle is constrained by locked boundaries', '此操作柄受边界锁定限制')
        if not self.handles and hit != 'POSITION':
            return
        self.mode = hit
        self.start = self.pos
        self.depth = self.handles.get(hit, self.center)
        self.start_offsets = self.offsets
        self.start_size = _pixels(context, self.center, 78 * self.scale)
        if not self.start_size or self.start_size < 1e-10:
            return
        self.dragging = True

    def move(self, context):
        if not self.dragging:
            return
        if self.view != _signature(context):
            self.abort(context)
            raise _Issue('View changed during the drag', '拖动期间视角已改变')
        if max(abs(a - b) for a, b in zip(self.pos, self.start)) < 2 * self.scale:
            self.offsets = self.start_offsets
        else:
            delta = _at(context, self.pos, self.depth) - _at(context, self.start, self.depth)
            if self.mode == 'POSITION' and self.normal_only:
                point, _, _, axis = self.field.frame(self.start_offsets)
                a, b = _xy(context, point), _xy(context, point + axis * self.start_size)
                if a is None or b is None or (b - a).length < 8 * self.scale:
                    raise _Issue('Orbit to see the normal direction before moving along it',
                                 '请先旋转视角，使曲面法线方向可见')
                distance = (Vector(self.pos) - Vector(self.start)).dot(b - a) / (b - a).length_squared
                delta = axis * (distance * self.start_size)
            self.offsets = self.field.displace(self.mode, self.start_offsets, delta, self.start_size)
        self.refresh(context)

    def abort(self, context):
        if self.dragging:
            self.dragging = False
            self.offsets = self.start_offsets
            self.refresh(context)

    def history_push(self, original):
        if any((a - b).length_squared for a, b in zip(original, self.offsets)):
            self.history.append(original)
            del self.history[:-32]

    def release(self, context):
        if self.dragging:
            self.move(context)
            self.dragging = False
            self.history_push(self.start_offsets)

    def align(self, context, key):
        if self.mode not in _INDEX or self.mode not in self.handles:
            return
        direction = self.field.frame(self.offsets)[_INDEX[self.mode]].normalized()
        axis = Vector((0.0, 0.0, 0.0))
        i = 'XYZ'.index(key)
        axis[i] = -1.0 if direction[i] < 0 else 1.0
        original = self.offsets
        self.offsets = self.field.displace(self.mode, original, axis - direction, 1.0)
        self.history_push(original)
        self.refresh(context)


@persistent
def _clear(*_args):
    global _session
    s, _session = _session, None
    if not s:
        return
    for handle in s.handlers:
        try:
            bpy.types.SpaceView3D.draw_handler_remove(handle, 'WINDOW')
        except picker._ERRORS:
            pass
    try:
        if s.timer is not None:
            s.manager.event_timer_remove(s.timer)
    except picker._ERRORS:
        pass
    try:
        s.workspace.status_text_set(None)
    except picker._ERRORS:
        pass


def _hooks():
    return (bpy.app.handlers.load_pre, bpy.app.handlers.undo_pre, bpy.app.handlers.redo_pre)


class CURVE_OT_axismeld_surface_handles(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_handles'
    bl_label = 'Surface Editing Tool'
    bl_description = 'Drag a point on the active NURBS surface, its U/V tangents or normal'
    bl_options = {'BLOCKING', 'UNDO'}

    locked: BoolProperty(default=False, options={'SKIP_SAVE'})
    normal_only: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        for callbacks in _hooks():
            if _clear not in callbacks:
                callbacks.append(_clear)

    @classmethod
    def unregister(cls):
        _clear()
        for callbacks in _hooks():
            if _clear in callbacks:
                callbacks.remove(_clear)

    @classmethod
    def poll(cls, context):
        return _session is None and _source(context) is not None

    def invoke(self, context, _event):
        global _session
        source = _source(context)
        if not source or _session is not None:
            return {'CANCELLED'}
        try:
            self._owned = _session = s = _Session(context, source, self)
            for callback, stage in ((draw.guide_draw, 'POST_VIEW'), (draw.controls_draw, 'POST_PIXEL')):
                s.handlers.append(bpy.types.SpaceView3D.draw_handler_add(callback, (s,), 'WINDOW', stage))
            s.timer = s.manager.event_timer_add(0.35, window=context.window)
            s.prompt(context)
            s.manager.modal_handler_add(self)
        except picker._ERRORS as exc:
            _clear()
            self.report({'WARNING'}, _text(context, *exc.args) if isinstance(exc, _Issue) else str(exc))
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        if getattr(self, '_owned', None) is _session:
            _clear()
        if context.area:
            context.area.tag_redraw()

    def _finish(self, context, *, apply=False, handoff=False):
        s = self._owned
        result = {'CANCELLED'}
        if apply and s is _session and s.current(context) and s.changed and not s.failed:
            pending = s.field.coordinates(s.geometry[0], s.offsets)
            if pending.tobytes() != s.geometry[0]:
                obj = context.active_object
                points = obj.data.splines[0].points
                try:
                    points.foreach_set('co', pending)
                    obj.data.update_tag()
                    result = {'FINISHED'}
                except picker._ERRORS as exc:
                    try:
                        original = array('f')
                        original.frombytes(s.geometry[0])
                        points.foreach_set('co', original)
                        obj.data.update_tag()
                    except picker._ERRORS:
                        self.report({'WARNING'}, _text(context, 'Partial surface edit. Undo to restore.',
                                                       '曲面编辑未完整恢复，请撤销。'))
                        result = {'FINISHED'}
                    else:
                        self.report({'WARNING'}, str(exc))
                    handoff = False
        self.cancel(context)
        if handoff:
            result.add('PASS_THROUGH')
        return result

    def _button(self, context, key):
        s = self._owned
        if key == 'CANCEL':
            return self._finish(context)
        if key == 'CONFIRM':
            return self._finish(context, apply=True)
        if s.field and key not in s.field.directions():
            raise _Issue('Unlock the boundary or choose another location', '请解锁边界或选择其他位置')
        s.mode = key
        s.hover = None
        context.area.tag_redraw()
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        try:
            return self._event(context, event)
        except _Issue as exc:
            if _session is self._owned and self._owned.dragging:
                self._owned.abort(context)
            self.report({'INFO'}, _text(context, *exc.args))
            if context.area:
                context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        except picker._ERRORS as exc:
            self.report({'WARNING'}, str(exc))
            return self._finish(context)

    def _event(self, context, event):
        s = self._owned
        if s is not _session or s.failed or _source(context) != s.source:
            return self._finish(context)
        key = event.type
        if key == 'WINDOW_DEACTIVATE' or (event.value == 'PRESS' and not event.alt and
                                          key in {'ESC', 'RIGHTMOUSE'}):
            return self._finish(context)
        if key == 'TIMER':
            if not timer_advanced(s):
                return {'PASS_THROUGH'}
            if not s.current(context):
                return self._finish(context)
            if not s.dragging and s.view != _signature(context):
                s.refresh(context)
                context.area.tag_redraw()
            return {'PASS_THROUGH'}
        if not s.dragging and not s.pressed and (
                key in {'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE',
                        'TRACKPADPAN', 'TRACKPADZOOM', 'NDOF_MOTION'} or
                (event.alt and key in {'LEFTMOUSE', 'RIGHTMOUSE', 'MOUSEMOVE'})):
            s.hover = None
            return {'PASS_THROUGH'}
        if not s.dragging and s.view != _signature(context):
            s.refresh(context)
        s.pos = (event.mouse_region_x, event.mouse_region_y)
        button = draw.button_at(s, s.pos)
        if key == 'LEFTMOUSE':
            if event.value == 'PRESS':
                if not s.current(context):
                    return self._finish(context)
                s.pressed = button
                if not button:
                    s.begin(context)
            elif event.value == 'RELEASE':
                if s.pressed:
                    pressed, s.pressed = s.pressed, None
                    if pressed == button:
                        return self._button(context, pressed)
                else:
                    s.release(context)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if key == 'MOUSEMOVE':
            if s.dragging:
                s.move(context)
            else:
                hit = None if s.changed or button or s.pressed or s.near(context) else s.pick(context)
                s.hover = hit[-1] if hit else None
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if event.value != 'PRESS' or event.is_repeat or s.pressed:
            return {'RUNNING_MODAL'}
        if picker._handoff(context, event):
            if s.dragging:
                s.release(context)
            return self._finish(context, apply=True, handoff=True)
        if key in {'RET', 'NUMPAD_ENTER'} and not (event.ctrl or event.alt or event.oskey):
            if s.dragging:
                s.release(context)
            return self._finish(context, apply=True)
        if key == 'Z' and event.ctrl and not event.shift:
            if s.dragging:
                s.abort(context)
            elif s.history:
                s.offsets = s.history.pop()
                s.refresh(context)
            context.area.tag_redraw()
            return {'RUNNING_MODAL'}
        if s.dragging or event.ctrl or event.oskey or event.alt:
            return {'RUNNING_MODAL'}
        if key in _KEYS:
            return self._button(context, _KEYS[key])
        if key in {'X', 'Y', 'Z'}:
            s.align(context, key)
            context.area.tag_redraw()
        return {'RUNNING_MODAL'}


class CURVE_OT_axismeld_surface_handle_options(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_handle_options'
    bl_label = 'Surface Editing Tool Options'
    bl_options = {'INTERNAL'}

    locked: BoolProperty(default=False, options={'SKIP_SAVE'})
    normal_only: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return CURVE_OT_axismeld_surface_handles.poll(context)

    def invoke(self, context, _event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        self._identity = _source(context), picker._geometry(context.active_object)
        self._name = context.active_object.name
        return context.window_manager.invoke_props_dialog(
            self, width=420, title=_text(context, 'Surface Editing Tool Options', '曲面编辑工具选项'),
            confirm_text=_text(context, 'Start Tool', '开始编辑'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._name, icon='SURFACE_DATA', translate=False)
        layout.prop(self, 'locked', text=_text(context, 'Lock Boundary Controls', '锁定边界控制点'),
                    translate=False)
        layout.prop(self, 'normal_only', text=_text(context, 'Move Position Along Normal', '沿法线移动位置'),
                    translate=False)
        layout.label(text=_text(context, 'Apply changes control positions on the original surface.',
                                 '应用后将修改原曲面的控制点位置。'), icon='INFO', translate=False)
        layout.label(text=_text(context, 'Enter to apply, Esc to discard.', 'Enter 应用，Esc 放弃。'),
                     translate=False)

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            ctx = bpy.context
            if not self.poll(ctx) or (_source(ctx), picker._geometry(ctx.active_object)) != self._identity:
                return {'CANCELLED'}
            result = bpy.ops.curve.axismeld_surface_handles('INVOKE_DEFAULT', True,
                                                       locked=self.locked, normal_only=self.normal_only)
            return {'FINISHED'} if 'RUNNING_MODAL' in result else result


classes = (CURVE_OT_axismeld_surface_handles, CURVE_OT_axismeld_surface_handle_options)
COMMAND_POLLS = {key: CURVE_OT_axismeld_surface_handles.poll
                 for key in ('surface.edit_handles', 'surface.edit_handles.options')}
