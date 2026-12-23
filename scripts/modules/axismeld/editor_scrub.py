# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Relative middle-drag scrubbing in Maya animation editor windows."""

from math import isfinite

import bpy

from . import editor_keys
from .virtual_time import _MOTION, _frame, _inside, _modifiers, _range


def _source(context):
    from bl_ui.space_axismeld_layout import is_maya_panel

    win, area, region = context.window, context.area, context.region
    space, screen = context.space_data, context.screen
    if (not win or not area or not region or region.type != 'WINDOW' or
            area.type not in {'GRAPH_EDITOR', 'DOPESHEET_EDITOR'} or
            space != area.spaces.active or not is_maya_panel(context) or
            win.scene != context.scene or win.screen != screen or
            context.window_manager.is_interface_locked or screen.is_animation_playing or
            screen.is_scrubbing or not bpy.ops.anim.change_frame.poll()):
        return None
    if area.type == 'GRAPH_EDITOR':
        if space.mode != 'FCURVES':
            return None
    elif space.mode not in {'DOPESHEET', 'TIMELINE'}:
        return None
    return (win.as_pointer(), screen.session_uid, context.workspace.session_uid,
            context.scene.session_uid, area.as_pointer(), space.as_pointer(), space.mode,
            region.as_pointer(), region.x, region.width)


def _frames_per_pixel(region):
    # View2D is affine. Use the full width to retain precision at remote frame numbers.
    left = region.view2d.region_to_view(0, 0)[0]
    right = region.view2d.region_to_view(region.width, 0)[0]
    return (right - left) / region.width


class ANIM_OT_axismeld_editor_scrub(bpy.types.Operator):
    bl_idname = 'anim.axismeld_editor_scrub'
    bl_label = 'Virtual Time Slider in Animation Editors'
    bl_description = 'Hold the shortcut and middle-drag horizontally to scrub time. Esc restores the starting frame'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        if (event.is_repeat or not editor_keys.owns_event(context, 'anim.axismeld_editor_scrub', event)):
            return {'PASS_THROUGH'}
        self._owner = _source(context)
        if not self._owner or not _inside(context, event):
            return {'PASS_THROUGH'}
        self._key = event.type
        self._mods = _modifiers(event)
        self._tap = (context.area.type == 'DOPESHEET_EDITOR' and
                     editor_keys.column_tap(context, event))
        self._active = context.active_object.session_uid if context.active_object else 0
        self._start = self._last = _frame(context.scene)
        self._anchor = None
        self._released = False
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _valid(self, context):
        return self._owner == _source(context) and self._last == _frame(context.scene)

    def _scrub(self, context, event):
        x, origin, scale = self._anchor
        scene = context.scene
        step = round((event.mouse_x - x) * scale)
        target = origin
        if step:
            if scene.lock_frame_selection_to_range:
                low, high = _range(scene)
            else:
                prop = scene.bl_rna.properties['frame_current']
                low, high = prop.hard_min, prop.hard_max
            target = (int(max(low, min(high, origin[0] + step))), 0.0)
        if target != self._last:
            scene.frame_set(target[0], subframe=target[1])
            self._last = target

    def cancel(self, context):
        if not self._released and self._last != self._start and self._valid(context):
            context.scene.frame_set(self._start[0], subframe=self._start[1])

    def modal(self, context, event):
        kind, value = event.type, event.value
        if kind == 'WINDOW_DEACTIVATE':
            self.cancel(context)
            return {'CANCELLED', 'PASS_THROUGH'}
        if self._released:
            # The trigger was released first. Swallow only the tail of this middle-drag.
            if kind == 'MIDDLEMOUSE' and value == 'RELEASE':
                return {'FINISHED'}
            if kind in _MOTION:
                return {'RUNNING_MODAL'}
            if value == 'PRESS':
                return {'FINISHED', 'PASS_THROUGH'}
            return {'PASS_THROUGH'}
        if kind.startswith('TIMER'):
            return {'PASS_THROUGH'}
        if not self._valid(context):
            return {'CANCELLED', 'PASS_THROUGH'}
        if kind == 'ESC' and value == 'PRESS':
            self.cancel(context)
            return {'CANCELLED'}
        if _modifiers(event) != self._mods:
            return {'FINISHED', 'PASS_THROUGH'}
        if kind == self._key:
            if value == 'RELEASE':
                if self._anchor is None:
                    if (self._tap and _inside(context, event) and
                            self._active == (context.active_object.session_uid if context.active_object else 0) and
                            editor_keys.column_tap(context, event) and bpy.ops.action.select_column.poll()):
                        return bpy.ops.action.select_column('EXEC_DEFAULT', True, mode='KEYS')
                    return {'FINISHED'}
                self._released = True
            if event.is_repeat:
                self._tap = False
            return {'RUNNING_MODAL'}
        if kind == 'MIDDLEMOUSE':
            self._tap = False
            if self._anchor is None:
                if value != 'PRESS' or not _inside(context, event):
                    return {'FINISHED', 'PASS_THROUGH'}
                scale = _frames_per_pixel(context.region)
                if not isfinite(scale) or scale <= 0:
                    return {'FINISHED', 'PASS_THROUGH'}
                self._anchor = event.mouse_x, self._last, scale
            elif value == 'RELEASE':
                self._scrub(context, event)
                self._anchor = None
            return {'RUNNING_MODAL'}
        if kind in _MOTION:
            if self._anchor is None:
                if not _inside(context, event):
                    self._tap = False
                return {'PASS_THROUGH'}
            if kind == 'MOUSEMOVE':
                self._scrub(context, event)
            return {'RUNNING_MODAL'}
        return {'FINISHED', 'PASS_THROUGH'}


classes = (ANIM_OT_axismeld_editor_scrub,)
