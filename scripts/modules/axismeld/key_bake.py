# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirm visual transform baking without exposing destructive NLA bake options."""

import bpy
from bpy.props import IntProperty, StringProperty

from . import menubar_runtime
from .edit_keys import BAKE as KEY, BAKE_OPTIONS as OPTIONS
from .translations import iface

_SELECT = 'Select editable objects or visible bones on one pose armature'
_LOCAL = 'Use local editable objects in one scene and writable local actions'
_ANIMATION = 'Use Replace blending at full influence without NLA tracks or Tweak Mode'
_RANGE = 'Use start 0 or later and end 1 to 300000, at or after start'
_STALE = 'Source or selection changed. Reopen the command.'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def _local(item):
    return item.is_editable and not item.library and not item.override_library


def _range_ok(start, end):
    return 0 <= start <= end and 1 <= end <= 300000


def _inspect(context, command, detailed):
    scene = context.scene
    undo = context.preferences.edit
    if (command not in {KEY, OPTIONS} or context.mode not in {'OBJECT', 'POSE'} or
            context.area.type != 'VIEW_3D' or context.screen.is_animation_playing or
            context.window_manager.is_interface_locked or bpy.app.is_job_running('RENDER') or
            not bpy.ops.nla.bake.poll()):
        return None, _SELECT
    if not undo.use_global_undo or not undo.undo_steps:
        return None, 'Enable Global Undo before baking'
    if not _local(scene):
        return None, _LOCAL
    start, end = ((scene.frame_preview_start, scene.frame_preview_end) if scene.use_preview_range
                  else (scene.frame_start, scene.frame_end))
    if command == KEY and not _range_ok(start, end):
        return None, _RANGE

    objects = tuple(context.selected_editable_objects)
    if not objects or set(objects) != set(context.selected_objects):
        return None, _SELECT
    bones = ()
    if context.mode == 'POSE':
        obj = context.pose_object
        selected = set(context.selected_pose_bones or ())
        if (not obj or objects != (obj,) or not selected or not _local(obj.data) or
                obj.data.pose_position != 'POSE' or
                not selected.issubset(context.visible_pose_bones or ()) or
                selected != {bone for bone in obj.pose.bones if bone.select}):
            return None, _SELECT
        bones = tuple(sorted((b.name, b.as_pointer(), b.rotation_mode) for b in selected))

    rows = []
    for obj in objects:
        if (not _local(obj) or obj.mode != context.mode or
                (detailed and tuple(obj.users_scene) != (scene,))):
            return None, _LOCAL
        data = obj.animation_data
        if data and (data.use_tweak_mode or data.nla_tracks or data.action_blend_type != 'REPLACE'
                     or data.action_influence != 1.0 or data.is_property_readonly('action')):
            return None, _ANIMATION
        action = data.action if data else None
        if action and (not _local(action) or action.is_property_readonly('use_fake_user')):
            return None, _LOCAL
        rows.append((obj.session_uid, obj.name, obj.rotation_mode,
                     (action.session_uid, action.name, action.use_fake_user, data.action_slot_handle)
                     if action else None))
    active = context.active_object
    return (command, menubar_runtime.source_token(context), context.workspace.session_uid,
            scene.session_uid, scene.frame_current, scene.frame_subframe, scene.use_preview_range,
            active.session_uid if active else 0, tuple(sorted(rows)), bones, start, end), ''


def _source(context, command, detailed=True):
    try:
        return _inspect(context, command, detailed)
    except _ERRORS:
        return None, _SELECT


def available(context, command):
    state, reason = _source(context, command, False)
    return bool(state), reason


def target(context, command):
    return _source(context, command)[0]


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.anim.axismeld_key_bake('INVOKE_DEFAULT', True, command=command)


def _bake(op, context, state, start, end, step):
    scene = context.scene
    frame, subframe = state[4:6]
    pose = bool(state[-3])
    previous = [(obj, obj.animation_data.action if obj.animation_data else None)
                for obj in context.selected_editable_objects]
    protected = []
    count = len(bpy.data.actions)
    try:
        for _, action in previous:
            if action and not action.use_fake_user:
                protected.append(action)
                action.use_fake_user = True
                if not action.use_fake_user:
                    raise RuntimeError(_LOCAL)
        try:
            result = bpy.ops.nla.bake(
                'EXEC_DEFAULT', False, frame_start=start, frame_end=end, step=step,
                bake_types={'POSE'} if pose else {'OBJECT'}, only_selected=True,
                channel_types={'LOCATION', 'ROTATION', 'SCALE'}, visual_keying=True,
                use_current_action=False, clear_parents=False, clear_constraints=False,
                clean_curves=False)
        finally:
            # Native sampling restores the integer frame before writing the new transforms.
            scene.frame_set(frame, subframe=subframe)
        if 'FINISHED' in result and all(
                obj.animation_data and obj.animation_data.action and obj.animation_data.action != old
                for obj, old in previous):
            return {'FINISHED'}
    except _ERRORS:
        pass
    try:
        if len(bpy.data.actions) == count and all(
                (obj.animation_data.action if obj.animation_data else None) == old
                for obj, old in previous):
            for action in protected:
                action.use_fake_user = False
            op.report({'WARNING'}, iface('No new action was baked'))
            return {'CANCELLED'}
    except _ERRORS:
        pass
    # A native failure may have assigned only some actions. Leave the undo step intact.
    op.report({'WARNING'}, iface('Bake incomplete. Undo this operation.'))
    return {'FINISHED'}


class ANIM_OT_axismeld_key_bake(bpy.types.Operator):
    bl_idname = 'anim.axismeld_key_bake'
    bl_label = 'Bake Selected Visual Transforms'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    start: IntProperty(name='Start Frame', min=-1048574, max=1048574, options={'SKIP_SAVE'})
    end: IntProperty(name='End Frame', min=-1048574, max=1048574, options={'SKIP_SAVE'})
    step: IntProperty(name='Frame Step', min=1, max=120, default=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        state, reason = _source(context, self.command)
        if not state:
            self.report({'WARNING'}, iface(reason))
            return {'CANCELLED'}
        self._state = state
        self.start, self.end = state[-2:]
        return context.window_manager.invoke_props_dialog(
            self, width=510, title=iface('Bake Selected Visual Transforms'),
            confirm_text=iface('Bake to New Action'), translate=False)

    def draw(self, context):
        layout = self.layout
        rows, bones, start, end = self._state[-4:]
        if bones:
            layout.label(text=rows[0][1], icon='ARMATURE_DATA', translate=False)
        names = [b[0] for b in bones] if bones else [row[1] for row in rows]
        label = iface('Selected Bones') if bones else iface('Selected Objects')
        layout.label(text=f'{label} ({len(names)})  ' + ', '.join(names[:3]) +
                     (' …' if len(names) > 3 else ''), translate=False)
        if self.command == OPTIONS:
            line = layout.row(align=True)
            for prop in ('start', 'end', 'step'):
                line.prop(self, prop)
            if not _range_ok(self.start, self.end):
                layout.label(text=iface(_RANGE), icon='ERROR', translate=False)
        else:
            layout.label(text=iface('Frame Range') + f'  {start} – {end}  ·  ' +
                         iface('Frame Step') + ' 1', translate=False)
        layout.label(text=iface('Visual location, rotation and scale only. No simulation cache.'),
                     translate=False)
        if any(row[-1] for row in rows):
            layout.label(text=iface('Keep previous actions (Fake User) and activate new actions.'),
                         icon='INFO', translate=False)
            if bones:
                layout.label(text=iface('The new action replaces playback for the entire armature.'),
                             translate=False)
        layout.label(text=iface('Parents and constraints remain active and can affect the result.'),
                     translate=False)

    def execute(self, context):
        expected = getattr(self, '_state', None)
        if not expected:
            return {'CANCELLED'}
        self._state = None
        source = menubar_runtime._from_token(context, expected[1], True)
        if source:
            with menubar_runtime._override(source):
                if target(bpy.context, self.command) == expected:
                    start, end, step = ((self.start, self.end, self.step) if self.command == OPTIONS
                                        else (*expected[-2:], 1))
                    if not _range_ok(start, end):
                        self.report({'WARNING'}, iface(_RANGE))
                        return {'CANCELLED'}
                    return _bake(self, bpy.context, expected, start, end, step)
        self.report({'WARNING'}, iface(_STALE))
        return {'CANCELLED'}


classes = (ANIM_OT_axismeld_key_bake,)
