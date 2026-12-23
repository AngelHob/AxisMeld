# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Scrub with a held keyboard trigger and middle-drag in a Maya viewport."""

import bpy
from bpy.props import EnumProperty

from .commands import PRESET_NAME
from .interaction_keys import VIRTUAL_TIME
from .profiles import KEY_TYPES, MODIFIERS

_MODES = {'OBJECT', 'POSE', 'EDIT_MESH', 'EDIT_ARMATURE', 'EDIT_CURVE', 'EDIT_SURFACE', 'EDIT_LATTICE'}
_MOTION = {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'}


def _modifiers(event):
    return tuple(bool(getattr(event, key, False)) for key in (*MODIFIERS, 'hyper'))


def _original_knife(context):
    # The user may have disabled, moved or replaced the preset item since generation.
    km = context.window_manager.keyconfigs.user.keymaps.get('Mesh')
    if not km or km.is_modal or km.space_type != 'EMPTY' or km.region_type != 'WINDOW':
        return False
    matches = [item for item in km.keymap_items
               if item.type == 'K' and item.active and item.value in {'PRESS', 'ANY'} and
               item.key_modifier == 'NONE' and item.idname != 'anim.axismeld_virtual_time' and
               (item.any or not any(getattr(item, key) == 1 for key in (*MODIFIERS, 'hyper')))]
    if len(matches) != 1:
        return False
    item = matches[0]
    return (item.idname == 'wm.tool_set_by_id' and item.value == 'PRESS' and not item.any and
            not any(_modifiers(item)) and not item.is_user_defined and not item.is_user_modified and
            item.id > 0 and item.properties.name == 'builtin.knife' and item.properties.cycle)


def _inside(context, event):
    def contains(r):
        return (r.width > 1 and r.height > 1 and r.x <= event.mouse_x < r.x + r.width and
                r.y <= event.mouse_y < r.y + r.height)

    # A modal operator retains the originating WINDOW region over other editors and sidebars.
    return contains(context.region) and not any(
        contains(r) for r in context.area.regions if r.type != 'WINDOW')


def _source(context):
    from bl_ui.space_axismeld_layout import is_maya_panel

    win, area, region = context.window, context.area, context.region
    wm, screen, scene = context.window_manager, context.screen, context.scene
    if (not win or not area or area.type != 'VIEW_3D' or not region or region.type != 'WINDOW' or
            not context.region_data or context.mode not in _MODES or win.screen != screen or
            win.scene != scene or win.view_layer != context.view_layer or not is_maya_panel(context) or
            wm.keyconfigs.active.name != PRESET_NAME or wm.is_interface_locked or
            screen.is_animation_playing or screen.is_scrubbing or not bpy.ops.screen.frame_offset.poll()):
        return None
    obj = context.active_object
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    return (win.as_pointer(), screen.session_uid, context.workspace.session_uid, scene.session_uid,
            context.view_layer.as_pointer(), area.as_pointer(), context.space_data.as_pointer(),
            region.as_pointer(), region.width, context.mode, tool.idname if tool else '',
            obj.session_uid if obj else 0, obj.data.session_uid if obj and obj.data else 0)


def _frame(scene):
    return scene.frame_current, scene.frame_subframe


class ANIM_OT_axismeld_virtual_time(bpy.types.Operator):
    bl_idname = 'anim.axismeld_virtual_time'
    bl_label = 'Virtual Time Slider'
    bl_description = 'Hold the shortcut and middle-drag horizontally to scrub time. Esc restores the starting frame'
    bl_options = {'INTERNAL'}

    fallback: EnumProperty(items=(('NONE', 'None', ''), ('KNIFE', 'Cycle Knife Tool', '')),
                           default='NONE', options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        # Handoff checks poll before invoke. Let the next live binding compete while a modal owns input.
        return context.window is not None and not context.window.modal_operators

    def invoke(self, context, event):
        from .keymap import interaction_key_free
        if (event.type not in KEY_TYPES or event.type.endswith('MOUSE') or event.value != 'PRESS' or event.is_repeat or
                not self.poll(context)):
            return {'PASS_THROUGH'}
        self._owner = _source(context)
        if (not self._owner or not _inside(context, event) or
                not interaction_key_free(context, VIRTUAL_TIME, event)):
            return {'PASS_THROUGH'}
        self._key = event.type
        self._mods = _modifiers(event)
        self._knife = (self.fallback == 'KNIFE' and self._key == 'K' and
                       not any(self._mods) and context.mode == 'EDIT_MESH')
        if self._knife and not _original_knife(context):
            return {'PASS_THROUGH'}
        self._start = self._last = _frame(context.scene)
        self._anchor = None
        self._released = False
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _valid(self, context):
        return self._owner == _source(context) and self._last == _frame(context.scene)

    def _scrub(self, context, event):
        scene = context.scene
        x, frame, span = self._anchor
        step = round((event.mouse_x - x) * span / context.region.width)
        if step:
            prop = scene.bl_rna.properties['frame_current']
            low, high = prop.hard_min, prop.hard_max
            if scene.lock_frame_selection_to_range:
                low, high = _range(scene)
            target = (int(max(low, min(high, frame[0] + step))), 0.0)
        else:
            target = frame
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
            # Trigger released first. Consume only the tail of our own middle-button stroke.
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
                from .keymap import interaction_key_free
                if self._anchor is not None:
                    self._released = True
                    return {'RUNNING_MODAL'}
                if (self._knife and _inside(context, event) and _original_knife(context) and
                        interaction_key_free(context, VIRTUAL_TIME, event) and bpy.ops.wm.tool_set_by_id.poll()):
                    return bpy.ops.wm.tool_set_by_id('EXEC_DEFAULT', False, name='builtin.knife', cycle=True)
                return {'FINISHED'}
            if event.is_repeat:
                self._knife = False
            return {'RUNNING_MODAL'}
        if kind == 'MIDDLEMOUSE':
            self._knife = False
            if value == 'PRESS' and self._anchor is None:
                if not _inside(context, event):
                    return {'FINISHED', 'PASS_THROUGH'}
                low, high = _range(context.scene)
                self._anchor = event.mouse_x, self._last, max(1, high - low)
            elif self._anchor is None:
                return {'FINISHED', 'PASS_THROUGH'}
            elif value == 'RELEASE':
                self._scrub(context, event)
                self._anchor = None
            return {'RUNNING_MODAL'}
        if kind in _MOTION:
            if self._anchor is None:
                if not _inside(context, event):
                    self._knife = False
                return {'PASS_THROUGH'}
            if kind == 'MOUSEMOVE':
                self._scrub(context, event)
            return {'RUNNING_MODAL'}
        # Never turn other shortcuts, modifier changes or UI clicks into a tap.
        return {'FINISHED', 'PASS_THROUGH'}


def _range(scene):
    if scene.use_preview_range:
        return scene.frame_preview_start, scene.frame_preview_end
    return scene.frame_start, scene.frame_end


classes = (ANIM_OT_axismeld_virtual_time,)
