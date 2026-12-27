# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Transient UV marking menus. Use Blender's modal ownership and the editor's command routes."""
import sys
from time import monotonic

import _bpy
import blf
import bpy
from bpy.props import StringProperty
from bpy.types import Operator, SpaceImageEditor

from axismeld.workflows import uv
from . import buttons, shortcuts, translate as t
from .geometry import edit_source
from .marking_layout import Ring
from .navigation import visible_bounds

_active = {}
_HOVER_SECONDS = .08


def _token(context):
    return tuple(item.as_pointer() if item else 0 for item in (context.window, context.area, context.region))


def _remove(token, wm):
    handles = _active.pop(token, None)
    if handles:
        handle, timer = handles
        SpaceImageEditor.draw_handler_remove(handle, 'WINDOW')
        try:
            wm.event_timer_remove(timer)
        except ReferenceError:
            pass


def clear(*_args):
    for token in tuple(_active):
        _remove(token, bpy.context.window_manager)
    if clear in bpy.app.handlers.load_pre:
        bpy.app.handlers.load_pre.remove(clear)


def _label(context, key):
    if key == 'shell_border_uv':
        return t(context, 'Shell Border UVs', '壳边界 UV 点')
    if key == 'AxisMeld':
        return key
    if key.startswith(':'):
        return t(context, *uv.RING_NAMES[key[1:]])
    if key.startswith('/'):
        entry = (uv.MENUS.get(key[1:]) or uv.SUBMENUS[key[1:]])
        return t(context, *entry[:2])
    entry = uv.TOOLKIT_ACTIONS.get(key) or uv.EDITOR_ACTIONS[key]
    return t(context, *entry[:2])


class UV_OT_axismeld_uv_marking(Operator):
    bl_idname = 'uv.axismeld_uv_marking'
    bl_label = 'UV Marking Menu'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL', 'BLOCKING'}

    root: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        if context.mode == 'OBJECT':
            return shortcuts.object_source(context) is not None
        return bool(shortcuts.enabled(context))

    def _open(self, context, name, position):
        rows = () if self.from_object else uv.RING_LISTS.get(name, ())
        if name in uv.MASKS:
            rows += uv.CONTEXT_TAIL
        blf.size(0, self.size)
        labels = {}

        def width(key):
            label = labels[key] = _label(context, key)
            return blf.dimensions(0, label)[0] / self.scale

        directions = uv.RINGS[name]
        if name == 'uvs':
            directions = {**directions, 'S': 'shell_border_uv'}
        ring = Ring(position, self.bounds, directions, rows, width)
        self.stack.append((name, ring, labels))
        self.parked = position
        self.return_armed = False
        self.painted = False
        self.hot = None
        self.hover = None

    def _mouse(self, event):
        return event.mouse_region_x / self.scale, event.mouse_region_y / self.scale

    def invoke(self, context, event):
        self.system_capture = False
        self.key_released = False
        self.token = _token(context)
        self.from_object = self.root == 'object_components'
        if self.from_object:
            if (event.type != 'RIGHTMOUSE' or event.value != 'PRESS' or
                    event.ctrl or event.shift or event.alt or event.oskey):
                return {'PASS_THROUGH'}
            self.source = shortcuts.object_source(context)
            if self.source is None:
                return {'PASS_THROUGH'}
            self.held = 'NONE'
        else:
            if not shortcuts.enabled(context):
                return {'PASS_THROUGH'}
            self.source = edit_source(context)
            self.held = next((k for _, _, k, name in uv.MARKING_KEYS if name == self.root), None)
        if not self.held or self.token in _active or shortcuts.reserved(context, event, self.held):
            return {'PASS_THROUGH'}
        self.trigger = 'LEFTMOUSE' if self.held != 'NONE' else event.type
        self.scale = context.preferences.system.ui_scale
        self.size = context.preferences.ui_styles[0].widget.points * self.scale
        self.bounds = visible_bounds(context, self.scale)
        self.stack = []
        self.mask = None if self.from_object else buttons.active_mask(context.tool_settings)
        self.mouse = self._mouse(event)
        x, y = self.mouse
        left, bottom, right, top = self.bounds
        if not (left <= x <= right and bottom <= y <= top):
            return {'PASS_THROUGH'}
        if self.held != 'NONE':
            name = {'Q': 'select_box', 'W': 'move', 'E': 'rotate', 'R': 'scale'}[self.held]
            result = bpy.ops.wm.tool_set_by_id('EXEC_REGION_WIN', name='builtin.' + name, space_type='IMAGE_EDITOR')
            if 'FINISHED' not in result:
                return {'PASS_THROUGH'}
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        return self._begin(context, event)

    def _begin(self, context, event):
        self.mouse = self._mouse(event)
        self.stack.clear()
        try:
            name = self.mask if self.root == 'context' else self.root
            self._open(context, 'components' if self.from_object else name, self.mouse)
        except ValueError:
            if self.from_object:
                return {'CANCELLED'}
            # Do not compress direction targets when a region cannot fit the ring.
            bpy.ops.wm.call_menu(name='IMAGE_MT_axismeld_uv_editor')
            return {'FINISHED'}
        wm = context.window_manager
        timer = wm.event_timer_add(.05, window=context.window)
        handle = SpaceImageEditor.draw_handler_add(self._draw, (), 'WINDOW', 'POST_PIXEL')
        _active[self.token] = (handle, timer)
        if clear not in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.append(clear)
        if self.held == 'NONE':
            wm.modal_handler_add(self)
        context.area.tag_redraw()
        return {'RUNNING_MODAL'}

    def _draw(self):
        if self.token != _token(bpy.context) or self.token not in _active:
            return
        _, ring, labels = self.stack[-1]
        if not self.painted:
            self.painted = True
            if not self.parked:
                self._highlight(ring.hit(*self.mouse))

        def entry(box):
            key = box.key
            submenu = key.startswith((':', '/'))
            enabled = not self.from_object or key in ('uv', 'island')
            return (labels[key], box.x, box.y, box.width, box.height,
                    box == self.hot, enabled, submenu, key == self.mask)

        _bpy.axismeld_uv_marking_draw(
            tuple(entry(box) for box in ring.buttons if box.key),
            tuple(entry(box) for box in ring.rows if box.key),
            tuple((layer.center.x, layer.center.y) for _, layer, _ in self.stack),
            self.mouse, self.stack[0][1].origin, self.scale, self.held != 'NONE',
        )

    def cancel(self, context):
        _remove(self.token, context.window_manager)
        if not _active and clear in bpy.app.handlers.load_pre:
            bpy.app.handlers.load_pre.remove(clear)
        if context.area:
            context.area.tag_redraw()

    def _update(self, context, event):
        self.mouse = self._mouse(event)
        _, ring, _ = self.stack[-1]
        if self.parked:
            if (self.mouse[0] - self.parked[0]) ** 2 + (self.mouse[1] - self.parked[1]) ** 2 <= 3 ** 2:
                return
            self.parked = None
        current = ring.hit(*self.mouse, blind=not self.painted)
        if len(self.stack) > 1 and self.painted:
            if current or not ring.center.contains(*self.mouse):
                self.return_armed = True
            elif self.return_armed:
                # Returning to this layer's center retracts exactly one page.
                # The hidden parent center can overlap a valid child stroke.
                self.stack.pop()
                self.parked = self.mouse
                self.return_armed = False
                self.painted = False
                self.hot = self.hover = None
                return
        self._highlight(current)

    def _highlight(self, current):
        if self.from_object and current:
            ring = self.stack[-1][1]
            if (current.key not in {'uv', 'island'} or
                    (self.painted and any(not b.key and b.contains(*self.mouse) for b in ring.buttons))):
                current = None
        if current != self.hot:
            self.hot = current
            self.hover = monotonic() if current and current.key.startswith(':') else None

    def _dispatch(self, context, key):
        if self.from_object:
            from axismeld.context_hotbox import UV_MASKS
            row = next((row for row, mask in UV_MASKS.items() if mask == key), None)
            if not row or key not in {'uv', 'island'}:
                return {'CANCELLED'}
            return bpy.ops.uv.axismeld_uv_marking_selection('EXEC_REGION_WIN', True, row=row)
        if key.startswith(':'):
            target = key[1:]
            key = uv.RING_DEFAULTS.get(target)
            if key is None:
                def menu(self, ctx):
                    for action in uv.RINGS[target].values():
                        buttons.button(self.layout, ctx, action)
                context.window_manager.popup_menu(menu, title=t(context, *uv.RING_NAMES[target]))
                return {'FINISHED'}
        try:
            result = shortcuts.run(context, key)
        except RuntimeError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        # The invoked tool owns any new modal. Never return its RUNNING_MODAL here.
        return {'CANCELLED'} if 'CANCELLED' in result else {'FINISHED'}

    def modal(self, context, event):
        if (self.token != _token(context) or
                (self.from_object and self.source != shortcuts.object_source(context)) or
                (not self.from_object and (not shortcuts.enabled(context) or self.source != edit_source(context))) or
                event.type == 'WINDOW_DEACTIVATE' or (event.type == 'ESC' and event.value == 'PRESS') or
                self.bounds != visible_bounds(context, self.scale)):
            self.cancel(context)
            return {'CANCELLED'}
        if self.token not in _active:
            if self.held == 'NONE' or self.stack or (event.type == self.held and event.value == 'RELEASE'):
                return {'CANCELLED'}
            if event.type == self.held and event.value == 'PRESS':
                return {'RUNNING_MODAL'}
            if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
                x, y = self._mouse(event)
                left, bottom, right, top = self.bounds
                if (left <= x <= right and bottom <= y <= top and
                        not (event.ctrl or event.alt or event.shift or event.oskey) and
                        not shortcuts.reserved(context, event, self.held)):
                    return self._begin(context, event)
            if event.value == 'PRESS':
                return {'CANCELLED', 'PASS_THROUGH'}
            return {'PASS_THROUGH'}
        if sys.platform == 'win32':
            if event.value == 'PRESS' and (event.type == 'OSKEY' or
                                           (event.oskey and event.type in {'LEFT_SHIFT', 'RIGHT_SHIFT', 'S'})):
                self.system_capture = True
            if self.system_capture:
                if event.value == 'RELEASE' and event.type in {self.trigger, 'LEFTMOUSE'}:
                    self.cancel(context)
                    return {'CANCELLED'}
                return {'PASS_THROUGH'}
        # Once a click owns this ring, only that button can commit it. Keep
        # the original tool key for drawing and suppress repeat-click rearming.
        if self.trigger == 'SPACE' and event.type == 'LEFTMOUSE' and event.value == 'PRESS':
            self.trigger = 'LEFTMOUSE'
        if self.held != 'NONE' and event.type == self.held and event.value == 'RELEASE':
            self.key_released = True
            return {'RUNNING_MODAL'}
        if event.type == 'TIMER':
            if self.hover and monotonic() - self.hover >= _HOVER_SECONDS:
                try:
                    self._open(context, self.hot.key[1:], self.mouse)
                except ValueError:
                    # A submenu may need more room than the root. On release
                    # the same entry can still open the native list.
                    self.hover = None
                context.area.tag_redraw()
            return {'PASS_THROUGH'}
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE', self.trigger, 'LEFTMOUSE'}:
            self._update(context, event)
            context.area.tag_redraw()
        if event.type == self.trigger and event.value == 'RELEASE':
            self.cancel(context)
            if self.hot:
                result = self._dispatch(context, self.hot.key)
                if self.held == 'NONE' or self.key_released or self.hot.key.startswith((':', '/')) or self.hot.key in buttons.INVOKE:
                    return result
            if self.held != 'NONE' and not self.key_released:
                self.stack.clear()
                return {'RUNNING_MODAL'}
            return {'CANCELLED'}
        if (event.type in {'LEFTMOUSE', 'RIGHTMOUSE', 'MIDDLEMOUSE', 'SPACE'} and event.value == 'PRESS'
                and event.type != self.trigger and not (self.root == 'space' and event.type == 'SPACE')):
            self.cancel(context)
            return {'CANCELLED'}
        return {'RUNNING_MODAL'}
