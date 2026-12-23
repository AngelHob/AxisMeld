# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Interactive and numeric framing for one existing viewport. No camera or scene writes."""

from math import cos, isfinite, sin, sqrt
from time import monotonic

import bpy
from bpy.types import Operator

from . import menubar_runtime, view_bookmarks


def _text(context, en, zh):
    prefs = context.preferences.view
    return zh if prefs.use_translate_interface and prefs.language.startswith('zh') else en


def _values(view, camera):
    if camera:
        rv = view.region_3d
        return (*rv.view_camera_offset, rv.view_camera_zoom)
    return view.clip_start, view.clip_end


def _snapshot(context, camera):
    view = context.space_data
    if (context.mode not in {'OBJECT', 'EDIT_MESH'} or not view_bookmarks.available(view) or
            view.local_view or getattr(view, 'mirror_xr_session', False) or
            context.region_data != view.region_3d or context.region_data.use_clip_planes):
        return None
    rv = view.region_3d
    identity = (context.screen.session_uid, context.scene.session_uid, context.workspace.session_uid,
                view.as_pointer(), rv.as_pointer(), context.mode, camera)
    if camera:
        obj = view.camera
        if (context.mode != 'OBJECT' or rv.view_perspective != 'CAMERA' or
                not obj or obj.type != 'CAMERA' or not obj.data or obj.data.type not in {'PERSP', 'ORTHO'} or
                rv.is_property_readonly('view_camera_offset') or rv.is_property_readonly('view_camera_zoom')):
            return None
        identity += (obj.session_uid, obj.data.session_uid, view.use_local_camera)
    elif (rv.view_perspective != 'PERSP' or view.is_property_readonly('clip_start') or
          view.is_property_readonly('clip_end')):
        return None
    values = _values(view, camera)
    if not all(map(isfinite, values)) or (camera and max(abs(values[0]), abs(values[1])) > 1):
        return None
    return identity, values


def _write(view, camera, values):
    if camera:
        rv = view.region_3d
        rv.view_camera_offset = values[:2]
        rv.view_camera_zoom = values[2]
    elif values[0] >= view.clip_end:
        view.clip_end, view.clip_start = values[1], values[0]
    else:
        view.clip_start, view.clip_end = values


def _drag_frame(context):
    region, rv = context.region, context.region_data
    return region.x, region.y, region.width, region.height, rv.use_view_flip_x, rv.view_camera_roll


_NEUTRAL = (0.0, 0.0, 0.0)


@bpy.app.handlers.persistent
def clear_ignored_frames(_unused=None):
    view_bookmarks._ignored_frames.clear()


def _frame_stamp(context, identity):
    data = context.space_data.camera.data
    render = context.scene.render
    return (identity, menubar_runtime.source_token(context), _drag_frame(context),
            data.type, data.lens, data.ortho_scale, data.sensor_fit, data.sensor_width,
            data.sensor_height, data.shift_x, data.shift_y, render.resolution_x,
            render.resolution_y, render.resolution_percentage, render.pixel_aspect_x,
            render.pixel_aspect_y)


def ignore_camera_frame(context, *, execute=False):
    """Return the checked state, None if unavailable, or the operator result."""
    unavailable = {'CANCELLED'} if execute else None
    view = context.space_data
    if (getattr(view, 'type', '') != 'VIEW_3D' or
            getattr(context.region, 'type', '') != 'WINDOW'):
        return unavailable
    records = view_bookmarks._ignored_frames
    key = view.as_pointer()
    snapshot = _snapshot(context, True)
    if not snapshot:
        records.pop(key, None)
        return unavailable
    identity, current = snapshot
    record = records.get(key)
    if not record and current == _NEUTRAL:
        return unavailable
    stamp = _frame_stamp(context, identity)
    if (not stamp[1] or min(context.region.width, context.region.height) <= 0 or
            not -30 <= current[2] <= 600):
        records.pop(key, None)
        return unavailable
    if record and (current != _NEUTRAL or record[0] != stamp):
        del records[key]
        # Never reinterpret an expired restore request as a new reset.
        return unavailable
    if not record and len(records) >= 128:
        return unavailable
    if not execute:
        return record is not None
    target = record[1] if record else _NEUTRAL
    try:
        _write(view, True, target)
        if _values(view, True) != target:
            raise ValueError
    except (RuntimeError, ValueError, TypeError, AttributeError):
        _write(view, True, current)
        return {'CANCELLED'}
    if record:
        del records[key]
    else:
        records[key] = stamp, current
    context.area.tag_redraw()
    return {'FINISHED'}


def _drag_values(start, frame, dx, dy, zooming):
    """ED_view3d_camera_view_pan and BKE_screen_view3d_zoom_to_fac, from the press."""
    x, y, zoom = start
    _, _, width, height, flip, roll = frame
    if zooming:
        if not dx:
            return start
        # The native zoom factor is quadratic. Scale its square root.
        scale = 2.0 ** max(-8, min(8, 2 * dx / width))
        value = 50 * ((sqrt(2) + zoom / 50) * scale - sqrt(2))
        return x, y, max(-30, min(600, value))
    factor = (sqrt(2) + zoom / 50) ** 2 / 2
    px, py = dx if flip else -dx, -dy
    x += (cos(roll) * px + sin(roll) * py) / (width * factor)
    y += (cos(roll) * py - sin(roll) * px) / (height * factor)
    return max(-1, min(1, x)), max(-1, min(1, y)), zoom


class ANIM_OT_axismeld_camera_frame_drag(Operator):
    bl_idname = 'anim.axismeld_camera_frame_drag'
    bl_label = '2D Pan/Zoom Tool'
    bl_options = {'INTERNAL', 'BLOCKING'}

    held: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        self._key = None
        if self.held:
            from bl_ui.space_axismeld_layout import is_maya_panel
            from .interaction_keys import CAMERA_FRAME
            from .keymap import interaction_key_free
            if (event.value != 'PRESS' or event.is_repeat or event.hyper or
                    not is_maya_panel(context) or context.mode != 'OBJECT' or
                    getattr(context.area, 'type', '') != 'VIEW_3D' or
                    getattr(context.region, 'type', '') != 'WINDOW' or not context.region_data or
                    context.window.modal_operators or context.screen.is_animation_playing or
                    context.window_manager.is_interface_locked or
                    not interaction_key_free(context, CAMERA_FRAME, event) or not _snapshot(context, True)):
                return {'PASS_THROUGH'}
            self._key = event.type
            self._started = monotonic()
            self._used = False
        self._source = menubar_runtime.source_token(context)
        self._before = _snapshot(context, True)
        if not self._source or not self._before:
            return {'CANCELLED'}
        self._frame = _drag_frame(context)
        if min(self._frame[2:4]) <= 0 or not isfinite(self._frame[5]):
            return {'CANCELLED'}
        self._last = self._before[1]
        self._button = None
        if not context.window_manager.modal_handler_add(self):
            return {'CANCELLED'}
        if self.held:
            hint = _text(context, 'Tap to toggle framing   Drag to pan   Ctrl+Left drag to zoom   Esc to cancel',
                         '轻触切换画框    拖动平移    Ctrl+左键拖动缩放    松开快捷键确认    Esc 取消')
        else:
            hint = _text(context, 'Left/Middle drag: Pan   Ctrl+Left drag: Zoom horizontally   Release: Apply   Esc/RMB: Cancel',
                         '左键或中键拖动平移    Ctrl+左键水平拖动缩放    松开确认    Esc 或右键取消')
        context.workspace.status_text_set(hint)
        return {'RUNNING_MODAL'}

    def _finish(self, context, apply=False):
        try:
            if context.workspace and context.workspace.session_uid == self._before[0][2]:
                context.workspace.status_text_set(None)
            if not apply and self._last != self._before[1]:
                source = menubar_runtime._from_token(context, self._source, True)
                if source:
                    with menubar_runtime._override(source):
                        if _snapshot(bpy.context, True) == (self._before[0], self._last):
                            _write(bpy.context.space_data, True, self._before[1])
                            source.area.tag_redraw()
        except (AttributeError, ReferenceError, RuntimeError, ValueError, TypeError):
            return {'CANCELLED'}
        return {'FINISHED'} if apply else {'CANCELLED'}

    def cancel(self, context):
        self._finish(context)

    def modal(self, context, event):
        if event.type in {'WINDOW_DEACTIVATE', 'ESC', 'RIGHTMOUSE'}:
            return self._finish(context)
        if event.type == 'TIMER':
            return {'PASS_THROUGH'}
        try:
            source = menubar_runtime._from_token(context, self._source, True)
            if source:
                with menubar_runtime._override(source):
                    if (_snapshot(bpy.context, True) == (self._before[0], self._last) and
                            _drag_frame(bpy.context) == self._frame):
                        if self.held and event.type == self._key and event.value == 'RELEASE':
                            if self._button:
                                self._drag(source, event, final=True)
                            if self._last != self._before[1]:
                                view_bookmarks.forget_camera_frame(bpy.context.space_data)
                                return self._finish(context, apply=True)
                            if not self._used and monotonic() - self._started < 0.3:
                                result = ignore_camera_frame(bpy.context, execute=True)
                                return self._finish(context, apply='FINISHED' in result)
                            return self._finish(context)
                        result = self._drag(source, event)
                        if result is None:
                            return {'RUNNING_MODAL'}
                        if result:
                            return self._finish(context, apply=True)
        except (AttributeError, ReferenceError, RuntimeError, ValueError, TypeError):
            pass
        return self._finish(context)

    def _drag(self, source, event, *, final=False):
        if not self._button:
            if event.type not in {'LEFTMOUSE', 'MIDDLEMOUSE'} or event.value != 'PRESS':
                return None
            x, y, width, height = self._frame[:4]
            if (not (x <= event.mouse_x < x + width and y <= event.mouse_y < y + height)
                    or event.alt or event.oskey):
                return False
            self._button = event.type
            self._used = True
            self._origin = self._last
            self._zooming = event.ctrl and self._button == 'LEFTMOUSE'
            self._start = event.mouse_x, event.mouse_y
            return None

        release = event.type == self._button and event.value == 'RELEASE'
        if not (release or final or event.type == 'MOUSEMOVE'):
            return None
        values = _drag_values(self._origin, self._frame, event.mouse_x - self._start[0],
                              event.mouse_y - self._start[1], self._zooming)
        rv = bpy.context.region_data
        if self._zooming:
            rv.view_camera_zoom = values[2]
        else:
            rv.view_camera_offset = values[:2]
        # Read back RNA float precision for external-change detection.
        self._last = _values(bpy.context.space_data, True)
        source.area.tag_redraw()
        if self.held:
            if release:
                self._button = None
            return None
        if release and self._last != self._before[1]:
            view_bookmarks.forget_camera_frame(bpy.context.space_data)
            return True
        return False if release else None


class VIEW3D_OT_axismeld_panel_view_values(Operator):
    bl_idname = 'view3d.axismeld_panel_view_values'
    bl_label = 'Viewport Settings'
    bl_options = {'INTERNAL'}

    camera: bpy.props.BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    action: bpy.props.EnumProperty(items=(
        ('CUSTOM', 'Set', ''),
        ('CENTER', 'Center', ''),
        ('RESET', 'Reset', ''),
    ), options={'SKIP_SAVE'})
    offset: bpy.props.FloatVectorProperty(size=2, min=-1, max=1, precision=4, options={'SKIP_SAVE'})
    zoom: bpy.props.FloatProperty(min=-30, max=600, precision=2, options={'SKIP_SAVE'})
    near: bpy.props.FloatProperty(subtype='DISTANCE', unit='LENGTH', precision=6, min=1e-6,
                                  default=.01, options={'SKIP_SAVE'})
    far: bpy.props.FloatProperty(subtype='DISTANCE', unit='LENGTH', precision=6, min=1e-6,
                                 default=1000, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        self._source = menubar_runtime.source_token(context)
        self._before = _snapshot(context, self.camera)
        if not self._source or not self._before:
            return {'CANCELLED'}
        values = self._before[1]
        if self.camera:
            self.action = 'CUSTOM'
            self.offset, self.zoom = values[:2], values[2]
            title = _text(context, '2D Pan/Zoom (Numeric)', '二维平移/缩放（数值）')
        else:
            self.near, self.far = values
            title = _text(context, 'Viewport Clipping Range', '视区裁剪范围')
        return context.window_manager.invoke_props_dialog(self, width=360, title=title)

    def draw(self, context):
        layout = self.layout
        layout.label(text=_text(context, 'This viewport only. Camera data stays unchanged.',
                                '仅影响此视区，摄影机数据不变。'), translate=False, icon='INFO')
        if self.camera:
            buttons = layout.row(align=True)
            for key, en, zh in (('CUSTOM', 'Set', '设置'), ('CENTER', 'Center Only', '仅居中'),
                                ('RESET', 'Reset Both', '全部归零')):
                buttons.prop_enum(self, 'action', key, text=_text(context, en, zh), translate=False)
            if self.action == 'CUSTOM':
                layout.prop(self, 'offset', index=0, text=_text(context, 'Horizontal', '水平偏移'), translate=False)
                layout.prop(self, 'offset', index=1, text=_text(context, 'Vertical', '垂直偏移'), translate=False)
                layout.prop(self, 'zoom', text=_text(context, 'Camera View Zoom', '视区缩放值'), translate=False)
        else:
            layout.prop(self, 'near', text=_text(context, 'Near', '近端'), translate=False)
            layout.prop(self, 'far', text=_text(context, 'Far', '远端'), translate=False)
            if self.near >= self.far:
                layout.label(text=_text(context, 'Near must be less than Far', '近端必须小于远端'),
                             translate=False, icon='ERROR')

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            before = _snapshot(bpy.context, self.camera)
            if not before or before != getattr(self, '_before', None):
                self.report({'WARNING'}, _text(context, 'Viewport changed. Reopen the dialog.',
                                              '视区已变更，请重新打开对话框。'))
                return {'CANCELLED'}
            old = before[1]
            if self.camera:
                values = (*self.offset, self.zoom) if self.action == 'CUSTOM' else (
                    0.0, 0.0, old[2] if self.action == 'CENTER' else 0.0)
            else:
                values = self.near, self.far
            if (not all(map(isfinite, values)) or values == old or
                    (not self.camera and self.near >= self.far)):
                return {'CANCELLED'}
            view = bpy.context.space_data
            try:
                _write(view, self.camera, values)
                if _values(view, self.camera) != values:
                    raise ValueError
            except (RuntimeError, ValueError, TypeError, AttributeError):
                _write(view, self.camera, old)
                return {'CANCELLED'}
            if self.camera:
                view_bookmarks.forget_camera_frame(view)
            source.area.tag_redraw()
        return {'FINISHED'}
