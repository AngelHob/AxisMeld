# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Apply custom UV step sizes to tool drags without changing native snap preferences."""
from math import atan2, degrees, radians, tau
from types import SimpleNamespace

import bpy
from bpy.props import BoolProperty
from bpy.types import Operator, SpaceImageEditor
from mathutils import Matrix, Vector

from . import align, buttons, shortcuts, transform, translate as t
from .drawing import draw
from .geometry import apply, bounds, edit_source, maps, uv_layout, view_signature

_active = {}
_held = {}
TOOLS = {'move_tool': 'Move', 'rotate_tool': 'Rotate', 'scale_tool': 'Scale'}


def clear(*_):
    for handle in _active.values():
        SpaceImageEditor.draw_handler_remove(handle, 'WINDOW')
    _active.clear()
    _held.clear()
    if clear in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(clear)


def _preview_edges(points):
    """Keep the moving indices and stationary neighbours for this one drag."""
    moving = {loop: i for i, (_, loop, _, _) in enumerate(points)}
    endpoints = []
    for index, (mesh, loop, _, _) in enumerate(points):
        other = loop.link_loop_next
        endpoints.extend((index, moving[other] if other in moving else mesh.co(other)))
        if loop.link_loop_prev not in moving:
            endpoints.extend((index, mesh.co(loop.link_loop_prev)))
    return endpoints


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
        self.key = event.type
        tool_map = 'Image Editor Tool: Uv, ' + TOOLS[buttons.active_tool(context)]
        if (self.token in _held or event.is_repeat or not shortcuts.step_binding(context, self.key, tool_map) or
                shortcuts.reserved(context, event, tool_map=tool_map, snap=True)):
            return {'PASS_THROUGH'}
        _held[self.token] = self.key
        if clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(clear)
        if not context.window_manager.modal_handler_add(self):
            self.cancel(context)
            return {'PASS_THROUGH'}
        return {'RUNNING_MODAL'}

    def cancel(self, context):
        _held.pop(self.token, None)
        if not _active and not _held:
            clear()

    def modal(self, context, event):
        if (self.token not in _held or event.type in {'ESC', 'WINDOW_DEACTIVATE'} or
                event.type == self.key and event.value == 'RELEASE' or not self.poll(context) or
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
        self.token = context.region.as_pointer()
        self.button = event.type
        held = _held.get(self.token)
        if (_active or self.tool not in TOOLS or event.value != 'CLICK_DRAG' or
                (self.temporary and not held)):
            return {'PASS_THROUGH'}
        self.tool_map = 'Image Editor Tool: Uv, ' + TOOLS[self.tool]
        if shortcuts.reserved(context, event, held or 'NONE', self.tool_map):
            return {'PASS_THROUGH'}
        f = context.window_manager.axismeld_uv_fields
        self.axis = f.axis
        self.mode = {'move_tool': f.move_snap, 'rotate_tool': f.angle_snap, 'scale_tool': f.scale_snap}[self.tool]
        self.original_mode = self.mode
        self.targets = None
        self.pressed = {}
        if held:
            self.mode = 'STEP' if self.mode == 'OFF' else 'OFF'
            self.pressed[held] = self.mode
        if self.mode == 'OFF' and not held and not (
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
        self.view = view_signature(context.region)
        self.layouts = [uv_layout(m) for m in self.meshes]
        self.endpoints = _preview_edges(self.points)
        self._update(context, event)
        _active[self.token] = SpaceImageEditor.draw_handler_add(self._draw, (), 'WINDOW', 'POST_VIEW')
        if clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(clear)
        try:
            if not context.window_manager.modal_handler_add(self):
                self.cancel(context)
                return {'CANCELLED'}
        except Exception:
            self.cancel(context)
            raise
        return {'RUNNING_MODAL'}

    def _function(self, context, point):
        f = context.window_manager.axismeld_uv_fields
        center = self.center
        if self.tool == 'move_tool':
            move = point - self.start
            if self.mode == 'GRID':
                steps = context.space_data.axismeld_grid_increment(context.region)
                move = align.grid_point(center + move, steps) - center
            elif self.mode == 'POINT':
                if self.targets is None:
                    self.targets = align.snap_targets(context.region, self.meshes, self.points)
                target = self.targets(point)
                if target is not None:
                    move = target - center
            settings = SimpleNamespace(axis=self.axis, move_snap=self.mode, move_increment=f.move_increment,
                                       position=move, absolute=False, keep_spacing=f.keep_spacing)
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

    def _change_snap(self, context, event):
        key = event.type
        if event.value == 'RELEASE' and key in self.pressed:
            del self.pressed[key]
            if _held.get(self.token) == key:
                _held.pop(self.token)
        elif (event.value == 'PRESS' and not event.is_repeat and key not in self.pressed and
              not (event.shift or event.ctrl or event.alt or event.oskey or event.hyper)):
            mode = {'X': 'GRID', 'V': 'POINT'}.get(key) if self.tool == 'move_tool' else None
            if shortcuts.step_binding(context, key):
                mode = 'STEP'
            if not mode or shortcuts.reserved(context, event, tool_map=self.tool_map, snap=True):
                return False
            self.pressed[key] = mode
        else:
            return False
        self.mode = next(reversed(self.pressed.values()), self.original_mode)
        return True

    def _update(self, context, event=None):
        if event is not None:
            self.current = Vector(context.region.view2d.region_to_view(event.mouse_region_x, event.mouse_region_y))
        self.error = ''
        try:
            fn = self._function(context, self.current)
        except ValueError as exc:
            self.error = str(exc)
            self.changes = []
        else:
            self.changes = [(m, l, co.lerp(fn(co), w)) for m, l, co, w in self.points]
        self.lines = ([self.changes[i][2] if isinstance(i, int) else i for i in self.endpoints]
                      if self.changes else [])
        context.area.tag_redraw()

    def _draw(self):
        if self.token in _active and bpy.context.region and bpy.context.region.as_pointer() == self.token:
            draw('LINES', self.lines, (.32, 1., .66, 1.))

    def cancel(self, context):
        if self.token in _active:
            SpaceImageEditor.draw_handler_remove(_active.pop(self.token), 'WINDOW')
        if not _active and not _held:
            clear()
        if context.area:
            context.area.tag_redraw()

    def modal(self, context, event):
        try:
            result = self._event(context, event)
        except ReferenceError:
            # Area, mesh or UV layer replaced while the drag was still active.
            result = {'CANCELLED'}
        except Exception:
            self.cancel(context)
            raise
        if result != {'RUNNING_MODAL'}:
            if 'CANCELLED' in result:
                _held.pop(self.token, None)
            self.cancel(context)
        return result

    def _event(self, context, event):
        if (event.type in {'ESC', 'WINDOW_DEACTIVATE', 'RIGHTMOUSE'} or self.token not in _active or
                not shortcuts.enabled(context, owner=self) or context.region.as_pointer() != self.token or
                self.source != edit_source(context) or self.view != view_signature(context.region) or
                any(not m.bm.is_valid or uv_layout(m) != layout
                    for m, layout in zip(self.meshes, self.layouts))):
            return {'CANCELLED'}
        if event.type == 'MOUSEMOVE':
            self._update(context, event)
        elif event.type == self.button and event.value == 'RELEASE':
            if any(not loop.is_valid or loop.face.hide or m.co(loop) != start
                   for m, loop, start, _ in self.points):
                self.report({'WARNING'}, t(context, 'UVs changed during drag', '拖动期间 UV 已更改'))
                return {'CANCELLED'}
            self._update(context, event)
            if self.error:
                self.report({'WARNING'}, self.error)
                return {'CANCELLED'}
            try:
                return apply(context, self.changes)
            except ValueError as exc:
                self.report({'WARNING'}, str(exc))
                return {'CANCELLED'}
        elif self._change_snap(context, event):
            self._update(context)
        return {'RUNNING_MODAL'}
