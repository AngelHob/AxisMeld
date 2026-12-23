# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Shift-S in the viewport and F-Curve editor. The window hotbox owns drawing and release."""

import json

import bpy
from bpy.props import StringProperty

from . import editor_keys, key_mark_edit, key_tangent, keymap
from .translations import iface


def _ready(context):
    from bl_ui.space_axismeld_layout import is_maya_panel

    return (context.mode == 'OBJECT' and context.area and context.region and context.region.type == 'WINDOW' and
            context.area.spaces.active == context.space_data and is_maya_panel(context) and
            ((context.area.type == 'VIEW_3D' and context.mode == 'OBJECT') or
             (context.area.type == 'GRAPH_EDITOR' and context.space_data.mode == 'FCURVES')) and
            not context.screen.is_animation_playing and not context.screen.is_scrubbing and
            not context.window_manager.is_interface_locked and not bpy.app.is_job_running('RENDER'))


def _source(context):
    scene = context.scene
    objects = ()
    if context.area.type == 'VIEW_3D':
        objects = tuple((ob.session_uid, ob.animation_data.action.session_uid
                         if ob.animation_data and ob.animation_data.action else 0)
                        for ob in context.selected_objects)
    return str(hash((context.window.as_pointer(), context.workspace.session_uid,
                     context.area.as_pointer(), context.region.as_pointer(), context.mode,
                     scene.session_uid, scene.frame_current, scene.frame_subframe, context.view_layer.as_pointer(),
                     context.active_object.session_uid if context.active_object else 0, objects)))


def _binding(context, key, modifiers):
    """The held command may be rebound. Tapping inserts only for a matching factory fallback."""
    configs = context.window_manager.keyconfigs
    if not configs.user or getattr(configs.active, 'name', '') != keymap.PRESET_NAME:
        return False, False
    bound = fallback = 0
    for km in configs.user.keymaps:
        if ('Object Mode' not in keymap._map_modes(km) and
                (km.is_modal or km.region_type != 'WINDOW' or km.space_type != 'EMPTY' or
                 km.name not in {'Screen Editing', 'Animation', 'User Interface'})):
            continue
        for item in km.keymap_items:
            if not item.active or item.type != key or item.key_modifier != 'NONE':
                continue
            if not item.any and any(getattr(item, mod) not in {-1, int(value)}
                                    for mod, value in modifiers.items()):
                continue
            if km.name == 'Object Mode' and item.value == 'PRESS' and item.map_type == 'KEYBOARD':
                if item.idname == editor_keys.KEY_MARK:
                    bound += 1
                    continue
                if (item.idname == 'anim.keyframe_insert' and item.type == 'S' and item.shift == 1 and
                        not item.any and not item.repeat and not item.is_user_modified and
                        not item.is_user_defined and item.id > 0 and
                        all(getattr(item, mod) == 0 for mod in ('alt', 'ctrl', 'oskey', 'hyper'))):
                    fallback += 1
                    continue
            return False, False
    return bound == 1 and fallback < 2, fallback == 1


class ANIM_OT_axismeld_key_mark_menu(bpy.types.Operator):
    bl_idname = 'anim.axismeld_key_mark_menu'
    bl_label = 'Keyframe and Tangent Marking Menu'
    bl_description = 'Hold and press the left mouse button. Move left for keys or right for tangents'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        if event.value != 'PRESS' or context.window.modal_operators or not _ready(context):
            return {'PASS_THROUGH'}
        if context.area.type == 'GRAPH_EDITOR':
            claim, tap = editor_keys.owns_event(context, self.bl_idname, event), False
        else:
            claim, tap = _binding(context, event.type, {key: getattr(event, key) for key in editor_keys._MODS})
        if not claim:
            return {'PASS_THROUGH'}
        if event.is_repeat:
            return {'CANCELLED'}
        try:
            status = bpy.ops.anim.axismeld_key_mark('INVOKE_DEFAULT', origin=_source(context), tap=tap)
        except (AttributeError, RuntimeError):
            return {'PASS_THROUGH'}
        # Only the native operator owns a modal handler.
        return {'FINISHED'} if 'RUNNING_MODAL' in status else status


def _run(op, context):
    if not _ready(context):
        return {'CANCELLED'}
    parts = op.origin.split('/')
    if len(parts) != 3 or parts[0] != _source(context):
        op.report({'WARNING'}, iface('Key selection changed. Open the menu again.'))
        return {'CANCELLED'}
    edit = op.action in key_mark_edit._ACTIONS
    module = key_mark_edit if edit else key_tangent
    expected = parts[1 if edit else 2]
    if not expected:
        return {'CANCELLED'}
    done, message = module.run(context, op.action, expected=expected)
    if message:
        op.report({'WARNING'}, iface(message))
    if done and op.action != 'COPY':
        context.area.tag_redraw()
    return {'FINISHED'} if done else {'CANCELLED'}


class ANIM_OT_axismeld_key_mark_request(bpy.types.Operator):
    bl_idname = 'anim.axismeld_key_mark_request'
    bl_label = 'Keyframe Menu Request'
    bl_options = {'INTERNAL'}
    action: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    origin: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    def execute(self, context):
        if self.action == 'COPY':
            return _run(self, context)
        if not _ready(context) or self.origin != _source(context):
            return {'CANCELLED'}
        if self.action == 'TAP' and context.area.type == 'VIEW_3D':
            mods = {key: key == 'shift' for key in editor_keys._MODS}
            if _binding(context, 'S', mods) == (True, True) and bpy.ops.anim.keyframe_insert.poll():
                return bpy.ops.anim.keyframe_insert('INVOKE_DEFAULT')
            return {'CANCELLED'}
        if self.action != 'POST':
            return {'CANCELLED'}
        wm = context.window_manager
        wm.axismeld_hotbox_snapshot = ''
        edits, edit_stamp = key_mark_edit.menu_state(context)
        tangents, tangent_stamp = key_tangent.menu_state(context)
        result = {key: '' if enabled else iface(reason or 'Unavailable')
                  for key, (enabled, reason) in (edits | tangents).items()}
        result['origin'] = '/'.join((self.origin, edit_stamp, tangent_stamp))
        wm.axismeld_hotbox_snapshot = json.dumps(result, ensure_ascii=False)
        return {'FINISHED'}


class ANIM_OT_axismeld_key_mark_apply(bpy.types.Operator):
    bl_idname = 'anim.axismeld_key_mark_apply'
    bl_label = 'Edit Keys and Tangents'
    bl_options = {'INTERNAL', 'UNDO'}
    action: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})
    origin: StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    def execute(self, context):
        if self.action in {'COPY', 'TAP', 'POST'}:
            return {'CANCELLED'}
        return _run(self, context)


classes = (ANIM_OT_axismeld_key_mark_menu, ANIM_OT_axismeld_key_mark_request, ANIM_OT_axismeld_key_mark_apply)
