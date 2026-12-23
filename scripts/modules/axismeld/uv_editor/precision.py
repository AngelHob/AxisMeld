# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Apply custom UV step sizes to tool drags without changing native snap preferences."""
from math import atan2, degrees, radians, tau
from types import SimpleNamespace

import bpy
from bpy.props import BoolProperty
from bpy.types import Operator, SpaceImageEditor
from mathutils import Matrix, Vector

from . import buttons, shortcuts, transform
from .drawing import draw
from .geometry import apply, bounds, edit_source, maps

_active = {}
_held = set()
TOOLS = {'move_tool': 'Move', 'rotate_tool': 'Rotate', 'scale_tool': 'Scale'}


def clear(*_):
    for handle in _active.values():
        SpaceImageEditor.draw_handler_remove(handle, 'WINDOW')
    _active.clear()
    _held.clear()
    if clear in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(clear)


class UV_OT_axismeld_uv_hold_step(Operator):
    """CLICK_DRAG can arrive without the non-modifier key held at press time."""
    bl_idname = 'uv.axismeld_uv_hold_step'
    bl_label = 'Temporary UV Step Snap'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return shortcuts.enabled(context) and buttons.active_tool(context) in TOOLS

    def invoke(self, context, event):
        self.token = context.region.as_pointer()
        if self.token in _held or shortcuts.reserved(context, event):
            return {'PASS_THROUGH'}
        _held.add(self.token)
        if clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(clear)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        _held.discard(self.token)
        if not _active and not _held:
            clear()

    def modal(self, context, event):
        if (self.token not in _held or event.type in {'ESC', 'WINDOW_DEACTIVATE'} or
                event.type == 'J' and event.value == 'RELEASE' or not self.poll(context) or
                context.region.as_pointer() != self.token):
            self.cancel(context)
            return {'CANCELLED', 'PASS_THROUGH'}
        return {'PASS_THROUGH'}


class UV_OT_axismeld_uv_precision(Operator):
    bl_idname = 'uv.axismeld_uv_precision'
    bl_label = 'UV Step Snap'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'UNDO', 'BLOCKING', 'INTERNAL'}

    temporary: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return shortcuts.enabled(context)

    def invoke(self, context, event):
        self.tool = buttons.active_tool(context)
        self.temporary = self.temporary or context.region.as_pointer() in _held
        if (_active or self.tool not in TOOLS or event.value != 'CLICK_DRAG' or
                shortcuts.reserved(context, event, 'J' if self.temporary else 'NONE',
                                   'Image Editor Tool: Uv, ' + TOOLS[self.tool])):
            return {'PASS_THROUGH'}
        f = context.window_manager.axismeld_uv_fields
        self.axis = f.axis
        self.mode = {'move_tool': f.move_snap, 'rotate_tool': f.angle_snap, 'scale_tool': f.scale_snap}[self.tool]
        if self.temporary:
            self.mode = 'STEP' if self.mode == 'OFF' else 'OFF'
        if self.mode == 'OFF' and not self.temporary and not (
                self.tool == 'move_tool' and self.axis != 'OFF' or
                self.tool == 'scale_tool' and f.prevent_negative and f.is_property_set('prevent_negative')):
            return {'PASS_THROUGH'}
        self.source = edit_source(context)
        self.meshes = maps(context)
        selected = [(m, l, m.co(l)) for m in self.meshes for l in m.selected]
        if not selected:
            return {'PASS_THROUGH'}
        self.box = bounds(co for _, _, co in selected)
        self.center = transform._pivot(context, f, self.box)
        self.points = [(m, loop, co, 1.) for m, loop, co in selected]
        self.points.extend(transform.soft_weights(context, self.meshes, selected))
        self.start = Vector(context.region.view2d.region_to_view(
            event.mouse_prev_press_x - context.region.x, event.mouse_prev_press_y - context.region.y))
        self.direction = self.start - self.center
        if self.tool != 'move_tool' and self.direction.length_squared < 1e-14:
            return {'PASS_THROUGH'}
        self.angle = self.last_angle = 0.
        self.token = context.region.as_pointer()
        self._update(context, event)
        _active[self.token] = SpaceImageEditor.draw_handler_add(self._draw, (), 'WINDOW', 'POST_VIEW')
        if clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(clear)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _function(self, context, point):
        f = context.window_manager.axismeld_uv_fields
        center = self.center
        if self.tool == 'move_tool':
            settings = SimpleNamespace(axis=self.axis, move_snap=self.mode, move_increment=f.move_increment,
                                       position=point - self.start, absolute=False, keep_spacing=f.keep_spacing)
            return transform._translate(settings, center, 'move', 0)
        current = point - center
        if self.tool == 'rotate_tool':
            angle = atan2(self.direction.cross(current), self.direction.dot(current))
            delta = angle - self.last_angle
            self.angle += delta - tau * round(delta / tau)
            self.last_angle = angle
            angle = degrees(self.angle)
            if self.mode != 'OFF':
                base = degrees(atan2(self.direction.y, self.direction.x)) if self.mode == 'ABS' else 0.
                angle = transform._step(angle + base, f.angle_increment) - base
            rotation = Matrix.Rotation(radians(angle), 2)
            return lambda co: center + rotation @ (co - center)
        factor = current.length / self.direction.length
        if current.dot(self.direction) < 0:
            factor = -factor
        settings = SimpleNamespace(scale=factor, scale_snap=self.mode, scale_increment=f.scale_increment,
                                   prevent_negative=f.prevent_negative)
        factors = transform._scale(context, settings, self.box, 'scale', 0)
        return lambda co: center + (co - center) * factors

    def _update(self, context, event):
        current = Vector(context.region.view2d.region_to_view(event.mouse_region_x, event.mouse_region_y))
        self.error = ''
        try:
            fn = self._function(context, current)
        except ValueError as exc:
            self.error = str(exc)
            self.changes = []
        else:
            self.changes = [(m, l, co.lerp(fn(co), w)) for m, l, co, w in self.points]
        moved = {l: p for _, l, p in self.changes}
        self.lines = []
        for m, l, p in self.changes:
            other = l.link_loop_next
            self.lines.extend((p, moved[other] if other in moved else m.co(other)))
            if l.link_loop_prev not in moved:
                self.lines.extend((p, m.co(l.link_loop_prev)))
        context.area.tag_redraw()

    def _draw(self):
        if self.token in _active and bpy.context.region.as_pointer() == self.token:
            draw('LINES', self.lines, (.32, 1., .66, 1.))

    def cancel(self, context):
        if self.token in _active:
            SpaceImageEditor.draw_handler_remove(_active.pop(self.token), 'WINDOW')
        if not _active and not _held:
            clear()
        if context.area:
            context.area.tag_redraw()

    def modal(self, context, event):
        if (event.type in {'ESC', 'WINDOW_DEACTIVATE', 'RIGHTMOUSE'} or self.token not in _active or
                not self.poll(context) or self.source != edit_source(context) or
                any(not m.bm.is_valid for m in self.meshes)):
            self.cancel(context)
            return {'CANCELLED'}
        if event.type == 'J':
            return {'PASS_THROUGH'}
        if event.type == 'MOUSEMOVE':
            self._update(context, event)
        if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
            self._update(context, event)
            self.cancel(context)
            if self.error:
                self.report({'WARNING'}, self.error)
                return {'CANCELLED'}
            try:
                return apply(context, self.changes)
            except ValueError as exc:
                self.report({'WARNING'}, str(exc))
                return {'CANCELLED'}
        return {'RUNNING_MODAL'}
