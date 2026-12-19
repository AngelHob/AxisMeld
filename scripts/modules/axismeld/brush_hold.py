# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Hold a sculpt shortcut and left-drag. Only the final value reaches the brush."""

import math

import bpy

from .commands import PRESET_NAME
from .virtual_time import _inside, _modifiers


_MOTION = {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}


def _setting(context, strength):
    from bl_ui.space_axismeld_layout import is_maya_panel

    window, area, region = context.window, context.area, context.region
    wm = context.window_manager
    if (not window or not area or area.type != 'VIEW_3D' or not region or region.type != 'WINDOW' or
            not context.region_data or context.mode != 'SCULPT' or not is_maya_panel(context) or
            wm.is_interface_locked or wm.keyconfigs.active.name != PRESET_NAME or
            window.scene != context.scene or window.view_layer != context.view_layer):
        return None
    obj = context.sculpt_object
    tool = context.workspace.tools.from_space_view3d_mode('SCULPT', create=False)
    paint = context.tool_settings.sculpt
    if (not obj or obj != context.active_object or obj.type != 'MESH' or
            not obj.is_editable or not obj.data.is_editable or not tool or not tool.use_brushes or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
            not paint or not paint.brush):
        return None

    brush = paint.brush
    unified = brush.use_unified_strength if strength else brush.use_unified_size
    owner = paint.unified_paint_settings if unified else brush
    key = 'strength' if strength else ('unprojected_size' if owner.use_locked_size == 'SCENE' else 'size')
    value = getattr(owner, key)
    if (not owner.id_data.is_editable or owner.is_property_readonly(key) or
            not math.isfinite(value) or (not strength and value <= 0)):
        return None
    token = (window.as_pointer(), region.as_pointer(), area.as_pointer(), context.space_data.as_pointer(),
             context.screen.session_uid, context.workspace.session_uid, context.scene.session_uid,
             context.view_layer.as_pointer(), obj.session_uid, obj.data.session_uid, tool.idname,
             brush.session_uid, brush.sculpt_brush_type, unified, owner.as_pointer(), key, value)
    return token, owner, key, value


def _preview(state):
    import blf
    from gpu_extras.presets import draw_circle_2d

    context = bpy.context
    region = context.region
    if (not region or not context.window or
            (context.window.as_pointer(), region.as_pointer()) != state['source']):
        return
    center, radius, scale = state['center'], state['radius'], state['scale']
    color = (1.0, 0.78, 0.22, 1.0)
    if radius and radius < region.width + region.height:
        draw_circle_2d(center, (0.06, 0.06, 0.06, 1.0), radius + 1, segments=96)
        draw_circle_2d(center, color, radius, segments=96)
    blf.size(0, round(14 * scale))
    label = state['text']
    if blf.dimensions(0, label)[0] > region.width - 12:
        label = state['value']
    width, height = blf.dimensions(0, label)
    x = max(6, min(center[0] - width / 2, region.width - width - 6))
    y = max(6, min(center[1] + 26 * scale, region.height - height - 8))
    blf.position(0, x + 1, y - 1, 0)
    blf.color(0, 0.0, 0.0, 0.0, 1.0)
    blf.draw(0, label)
    blf.position(0, x, y, 0)
    blf.color(0, *color)
    blf.draw(0, label)


class _BrushHold:
    _handle = None
    _anchor = None
    _tail = False

    def invoke(self, context, event):
        from .sculpt_keys import claim

        if (event.value != 'PRESS' or event.is_repeat or not context.window or
                context.window.modal_operators):
            return {'PASS_THROUGH'}
        setting = _setting(context, self._strength)
        if not setting or not _inside(context, event):
            return {'PASS_THROUGH'}
        owned, tap = claim(context, event, self.bl_idname)
        if not owned:
            return {'PASS_THROUGH'}
        self._token, owner, self._prop, self._initial = setting
        prop = owner.bl_rna.properties[self._prop]
        self._low = prop.hard_min
        self._high = max(self._initial, prop.soft_max) if self._strength else prop.hard_max
        self._trigger = event.type
        self._mods = _modifiers(event)
        self._tap = tap and not self._strength
        self._scale = max(0.5, context.preferences.system.ui_scale)
        self._value = self._initial
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _update(self, context, event):
        from bl_ui.space_axismeld_layout import _t

        dx = event.mouse_x - self._anchor
        if abs(dx) <= self._threshold:
            dx = 0
        delta = dx / self._scale
        value = self._initial
        if self._prop == 'strength':
            value += delta / 200
        elif self._prop == 'size':
            value += 2 * dx
        else:
            value *= 2.0 ** max(-12.0, min(12.0, delta / 100))
        self._value = max(self._low, min(value, self._high)) if dx else self._initial
        if self._prop == 'strength':
            text = _t(context, 'Strength', '强度') + f' {self._value:.3f}'
        else:
            unit = 'px' if self._prop == 'size' else 'BU'
            text = _t(context, 'Radius', '半径') + f' {self._value / 2:.6g} {unit}'
        self._preview_state.update(
            radius=self._value / 2 if self._prop == 'size' else None,
            value=text, text=text + _t(context, '   Release to set   Esc cancel', '   松开确认   Esc 取消'))
        context.region.tag_redraw()

    def cancel(self, context):
        if self._handle is not None:
            bpy.types.SpaceView3D.draw_handler_remove(self._handle, 'WINDOW')
            self._handle = None
            if context.region:
                context.region.tag_redraw()

    def _finish(self, context, event, *, commit=False, forward=False):
        self.cancel(context)
        self._result = {'FINISHED'} if commit else {'CANCELLED'}
        if self._anchor is not None and event.type != 'LEFTMOUSE':
            self._tail = True
            return {'RUNNING_MODAL', 'PASS_THROUGH'} if forward else {'RUNNING_MODAL'}
        return self._result | {'PASS_THROUGH'} if forward else self._result

    def modal(self, context, event):
        kind, value = event.type, event.value
        if kind == 'WINDOW_DEACTIVATE':
            self.cancel(context)
            return {'CANCELLED', 'PASS_THROUGH'}
        if self._tail:
            # A key-up can commit first. Never pass the tail of a drag to the sculpt tool.
            if kind == 'LEFTMOUSE' and value == 'RELEASE':
                return self._result
            if kind in _MOTION:
                return {'RUNNING_MODAL'}
            if kind == self._trigger and event.is_repeat:
                return {'RUNNING_MODAL'}
            if value == 'PRESS' and not event.is_repeat:
                return self._result | {'PASS_THROUGH'}
            return {'PASS_THROUGH'}
        if kind.startswith('TIMER'):
            return {'PASS_THROUGH'}
        if kind in {'ESC', 'RIGHTMOUSE'} and value == 'PRESS':
            return self._finish(context, event)
        if kind == self._trigger and value == 'PRESS' and event.is_repeat:
            return {'RUNNING_MODAL'}

        key_up = kind == self._trigger and value == 'RELEASE'
        left_up = kind == 'LEFTMOUSE' and value == 'RELEASE'
        setting = _setting(context, self._strength)
        if (not setting or setting[0] != self._token or not _inside(context, event) or
                _modifiers(event) != self._mods):
            # Never forward a pressed sculpt button through an invalidated hold.
            consume = key_up or kind == 'LEFTMOUSE' or (self._anchor is not None and kind in _MOTION)
            return self._finish(context, event, forward=not consume)

        if self._anchor is None:
            if key_up:
                if self._tap and bpy.ops.wm.call_asset_shelf_popover.poll():
                    bpy.ops.wm.call_asset_shelf_popover(
                        'INVOKE_DEFAULT', False, name='VIEW3D_AST_brush_sculpt')
                    return {'FINISHED'}
                return {'CANCELLED'}
            if kind == 'LEFTMOUSE' and value == 'PRESS':
                self._anchor = event.mouse_x
                inputs = context.preferences.inputs
                self._threshold = (inputs.drag_threshold_tablet if event.is_tablet else
                                   inputs.drag_threshold_mouse) * self._scale
                self._preview_state = dict(source=self._token[:2], scale=self._scale,
                                           center=(event.mouse_region_x, event.mouse_region_y))
                self._update(context, event)
                self._handle = bpy.types.SpaceView3D.draw_handler_add(
                    _preview, (self._preview_state,), 'WINDOW', 'POST_PIXEL')
                return {'RUNNING_MODAL'}
            if kind in _MOTION:
                return {'RUNNING_MODAL'}
        elif kind in _MOTION or left_up or key_up:
            self._update(context, event)
            if not (left_up or key_up):
                return {'RUNNING_MODAL'}
            if self._value == self._initial:
                return self._finish(context, event)
            try:
                setattr(setting[1], self._prop, self._value)
            except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError) as exc:
                self.report({'WARNING'}, str(exc))
                return self._finish(context, event)
            return self._finish(context, event, commit=True)

        if kind == 'LEFTMOUSE' and self._anchor is not None:
            return {'RUNNING_MODAL'}
        if value in {'PRESS', 'RELEASE'} or kind.startswith(('TRACKPAD', 'NDOF')):
            return self._finish(context, event, forward=True)
        return {'PASS_THROUGH'}


class AXISMELD_OT_sculpt_size(_BrushHold, bpy.types.Operator):
    bl_idname = 'axismeld.sculpt_size'
    bl_label = 'Adjust Sculpt Brush Radius'
    bl_description = 'Hold the shortcut and left-drag horizontally to adjust the sculpt brush radius'
    bl_options = {'INTERNAL'}
    _strength = False


class AXISMELD_OT_sculpt_strength(_BrushHold, bpy.types.Operator):
    bl_idname = 'axismeld.sculpt_strength'
    bl_label = 'Adjust Sculpt Brush Strength'
    bl_description = 'Hold the shortcut and left-drag horizontally to adjust the sculpt brush strength'
    bl_options = {'INTERNAL'}
    _strength = True


classes = (AXISMELD_OT_sculpt_size, AXISMELD_OT_sculpt_strength)
