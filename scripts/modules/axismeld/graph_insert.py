# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Temporary Graph Editor insert gesture. Native commit owns undo."""

from math import isfinite

import bpy

from .commands import PRESET_NAME
from .editor_keys import owns_event
from .virtual_time import _inside, _modifiers


def _ready(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    area, region, space = context.area, context.region, context.space_data
    wm = context.window_manager
    return (context.window and area and area.type == 'GRAPH_EDITOR' and
            region and region.type == 'WINDOW' and area.spaces.active == space and
            space.mode == 'FCURVES' and is_maya_panel(context) and
            getattr(wm.keyconfigs.active, 'name', '') == PRESET_NAME and not wm.is_interface_locked and
            not context.screen.is_animation_playing and not context.screen.is_scrubbing)


_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _viewport(context):
    region = context.region
    return (context.window.as_pointer(), context.screen.session_uid, context.workspace.session_uid,
            context.scene.session_uid, context.view_layer.as_pointer(), context.area.as_pointer(),
            context.space_data.as_pointer(), region.as_pointer(), region.x, region.y, region.width, region.height,
            tuple(region.view2d.region_to_view(0, 0)), tuple(region.view2d.region_to_view(region.width, region.height)))


def _source(context):
    if not _ready(context):
        return None
    curves = tuple((fc.id_data.session_uid, fc.as_pointer(), fc.data_path, fc.array_index,
                    len(fc.keyframe_points)) for fc in (context.selected_editable_fcurves or ()))
    return (_viewport(context), curves) if curves else None


def _time(context, x, y):
    frame, _ = context.region.view2d.region_to_view(x, y)
    limits = context.scene.bl_rna.properties['frame_current']
    return frame if isfinite(frame) and limits.hard_min <= frame <= limits.hard_max else None


def _guide(operator):
    """A draw handler is installed per editor type. Draw only over the original region."""
    import blf
    import gpu
    from .parameter_draw import _fill, _line, _text
    context = bpy.context
    try:
        if not _ready(context) or _viewport(context) != operator._owner[0]:
            return
        region = context.region
        x, y = operator._xy
        frame = _time(context, x, y)
        if frame is None:
            return
        dpi = context.preferences.system.ui_scale
        label = f'{frame:.3f}'.rstrip('0').rstrip('.')
        color = (1.0, 0.61, 0.12, 1.0) if operator._pressed else (0.39, 0.83, 1.0, 1.0)
        blend = gpu.state.blend_get()
        try:
            gpu.state.blend_set('ALPHA')
            _line(((x, 0, 0), (x, region.height, 0)), color, max(1.0, dpi), 'LINES')
            blf.size(0, max(10, round(12 * dpi)))
            width, height = blf.dimensions(0, label)
            pad = 5 * dpi
            if width + 4 * pad < region.width and height + 5 * pad < region.height:
                left = max(pad, min(x + 2 * pad, region.width - width - 3 * pad))
                bottom = max(pad, min(y + 3 * pad, region.height - height - 3 * pad))
                _fill(left, bottom, width + 2 * pad, height + 2 * pad, (0.035, 0.035, 0.035, 0.92))
                _text(left + pad, bottom + pad, label, color)
        finally:
            gpu.state.blend_set(blend)
    except _ERRORS:
        operator._failed = True


class GRAPH_OT_axismeld_graph_insert(bpy.types.Operator):
    bl_idname = 'graph.axismeld_graph_insert'
    bl_label = "Insert Keyframes on Curves"
    bl_description = "Hold and middle-click to split selected curves at the pointer time without moving the playhead"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return bool(_ready(context))

    def invoke(self, context, event):
        if (event.is_repeat or not _inside(context, event) or
                not owns_event(context, 'graph.axismeld_graph_insert', event)):
            return {'PASS_THROUGH'}
        self._owner = _source(context)
        if not self._owner or not bpy.ops.graph.axismeld_insert_preserve.poll():
            return {'PASS_THROUGH'}
        self._trigger = event.type
        self._mods = _modifiers(event)
        self._pressed = self._released = self._failed = False
        self._handle = None
        self._move(context, event)
        try:
            self._handle = bpy.types.SpaceGraphEditor.draw_handler_add(_guide, (self,), 'WINDOW', 'POST_PIXEL')
            context.window_manager.modal_handler_add(self)
        except _ERRORS:
            self.cancel(context)
            return {'PASS_THROUGH'}
        return {'RUNNING_MODAL'}

    def _move(self, context, event):
        self._xy = event.mouse_x - context.region.x, event.mouse_y - context.region.y
        context.area.tag_redraw()

    def cancel(self, context):
        if self._handle is not None:
            try:
                bpy.types.SpaceGraphEditor.draw_handler_remove(self._handle, 'WINDOW')
            except _ERRORS:
                pass
            self._handle = None
        if context.area:
            context.area.tag_redraw()

    def modal(self, context, event):
        try:
            result = self._step(context, event)
        except _ERRORS:
            result = {'CANCELLED'}
        if 'FINISHED' in result or 'CANCELLED' in result:
            self.cancel(context)
            if (self._pressed and not self._released and event.type != 'WINDOW_DEACTIVATE' and
                    event.type != 'MIDDLEMOUSE' and 'PASS_THROUGH' not in result):
                # Discard the release of our stroke after an early trigger release or cancellation.
                self._released = True
                return {'RUNNING_MODAL'}
        return result

    def _step(self, context, event):
        if event.type == 'WINDOW_DEACTIVATE':
            return {'CANCELLED', 'PASS_THROUGH'}
        if self._released:
            if event.type == 'MIDDLEMOUSE' and event.value == 'RELEASE':
                return {'CANCELLED'}
            if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
                return {'RUNNING_MODAL'}
            if event.value == 'PRESS':
                return {'CANCELLED', 'PASS_THROUGH'}
            return {'PASS_THROUGH'}
        if (self._failed or not _ready(context) or _viewport(context) != self._owner[0] or
                event.type in {'ESC', 'RIGHTMOUSE'}):
            return {'CANCELLED'}
        if event.type == self._trigger:
            return {'CANCELLED'} if event.value == 'RELEASE' else {'RUNNING_MODAL'}
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}:
            if not _inside(context, event):
                return {'CANCELLED'}
            if event.type == 'MOUSEMOVE':
                self._move(context, event)
            return {'RUNNING_MODAL'}
        if event.type.startswith('TIMER'):
            return {'PASS_THROUGH'}
        if event.type != 'MIDDLEMOUSE':
            return {'CANCELLED', 'PASS_THROUGH'}
        if (_modifiers(event) != self._mods or not _inside(context, event) or
                _source(context) != self._owner):
            return {'CANCELLED'} if self._pressed else {'CANCELLED', 'PASS_THROUGH'}
        self._move(context, event)
        if event.value == 'PRESS' and not self._pressed:
            self._pressed = True
            return {'RUNNING_MODAL'}
        if event.value != 'RELEASE' or not self._pressed:
            return {'CANCELLED'}
        frame = _time(context, *self._xy)
        if frame is None or not bpy.ops.graph.axismeld_insert_preserve.poll():
            return {'CANCELLED'}
        return bpy.ops.graph.axismeld_insert_preserve('EXEC_DEFAULT', True, frame=frame)


class GRAPH_OT_axismeld_key_step(bpy.types.Operator):
    """Insert at the current frame or move selected keys one frame"""
    bl_idname = 'graph.axismeld_key_step'
    bl_label = 'Edit Selected Keyframes'
    bl_options = {'INTERNAL', 'UNDO'}

    action: bpy.props.EnumProperty(items=(
        ('INSERT', 'Insert Key', ''), ('TRANSLATE', 'Insert Key on Translate', ''),
        ('ROTATE', 'Insert Key on Rotate', ''), ('SCALE', 'Insert Key on Scale', ''),
        ('FORWARD', 'Nudge Keys Forward', ''), ('BACKWARD', 'Nudge Keys Backward', ''),
    ), options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(_ready(context))

    def invoke(self, context, event):
        if not owns_event(context, 'graph.axismeld_key_step', event):
            return {'PASS_THROUGH'}
        return self.execute(context)

    def execute(self, context):
        if self.action in {'FORWARD', 'BACKWARD'}:
            from . import key_mark_edit
            done, message = key_mark_edit.run(context, self.action)
            if message:
                self.report({'WARNING'}, message)
            if done:
                context.area.tag_redraw()
            return {'FINISHED'} if done else {'CANCELLED'}
        selected = tuple(context.selected_editable_fcurves or ())
        if not selected or not bpy.ops.graph.axismeld_insert_preserve.poll():
            return {'CANCELLED'}
        paths = {'TRANSLATE': {'location'}, 'SCALE': {'scale'},
                 'ROTATE': {'rotation_euler', 'rotation_quaternion', 'rotation_axis_angle'}}
        # Native subdivision consumes selected channels, never key centers. Restore
        # the excluded channels before this enclosing operator pushes its undo step.
        excluded = [fc for fc in selected if self.action in paths and
                    fc.data_path.rsplit('.', 1)[-1] not in paths[self.action]]
        if len(excluded) == len(selected):
            return {'CANCELLED'}
        try:
            for fc in excluded:
                fc.select = False
            return bpy.ops.graph.axismeld_insert_preserve(
                'EXEC_DEFAULT', False, frame=context.scene.frame_current + context.scene.frame_subframe)
        finally:
            for fc in excluded:
                fc.select = True


classes = (GRAPH_OT_axismeld_graph_insert, GRAPH_OT_axismeld_key_step)
