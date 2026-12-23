# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Inspect existing pose IK constraints and edit native settings in place."""

import bpy
from bpy.props import EnumProperty, StringProperty

from . import constraint_mute, context_view, menubar_runtime, paint_return, popup_choices
from .cleanup_selection import _text
from .translations import iface


KEY = 'window.ik_editor'
_SELECT = 'Choose a visible armature with IK or Spline IK in Object or Pose Mode'
_STALE = 'Armature or IK binding changed. Reopen the editor.'
_ERRORS = (AttributeError, IndexError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def _source(ctx, key):
    win, obj = ctx.window, ctx.active_object
    if (key != KEY or not paint_return._maya(ctx) or win.workspace != ctx.workspace or
            win.screen != ctx.screen or win.scene != ctx.scene or win.view_layer != ctx.view_layer or
            ctx.window_manager.is_interface_locked or ctx.screen.is_animation_playing or
            ctx.mode not in {'OBJECT', 'POSE'} or not obj or obj.type != 'ARMATURE' or
            obj.mode != ctx.mode or obj.is_evaluated or not obj.pose or
            obj != ctx.view_layer.objects.active or obj != ctx.object or
            not obj.select_get(view_layer=ctx.view_layer) or context_view.camera_hidden(ctx, obj) or
            not obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data)):
        return None
    return (key, win.as_pointer(), ctx.workspace.session_uid, ctx.screen.session_uid,
            ctx.area.as_pointer(), ctx.space_data.as_pointer(), ctx.region.as_pointer(),
            ctx.scene.session_uid, ctx.view_layer.as_pointer(), ctx.mode,
            obj.session_uid, obj.data.session_uid, obj.pose.ik_solver)


def target(context, key=KEY):
    try:
        stamp = _source(context, key)
        if stamp and next(constraint_mute._items(context.active_object, True), None):
            return stamp
    except _ERRORS:
        pass
    return None


def available(context, key=KEY):
    return (True, '') if target(context, key) else (False, _SELECT)


def _single(ctx, obj):
    prefs = ctx.preferences.edit
    return (prefs.use_global_undo and prefs.undo_steps and not obj.hide_select and
            tuple(ctx.selected_objects) == (obj,) and obj.users_scene == (ctx.scene,) and
            (ctx.mode != 'POSE' or tuple(ctx.objects_in_mode) == (obj,)) and
            obj.data.users - int(obj.data.use_fake_user) == 1 and
            all(i.is_editable and not i.library and not i.override_library
                for i in (ctx.scene, obj, obj.data)))


def _animated(ctx, obj):
    """None means the entire form is read-only. Otherwise lock only controlled fields."""
    if not _single(ctx, obj) or ctx.tool_settings.use_keyframe_insert_auto:
        return None
    ad = obj.animation_data
    if not ad:
        return set()
    if ad.use_tweak_mode or ad.nla_tracks:
        return None
    paths = {curve.data_path for curve in ad.drivers}
    if ad.action:
        if not ad.action_slot:
            return None
        for layer in ad.action.layers:
            for strip in layer.strips:
                if strip.type != 'KEYFRAME':
                    return None
                bag = strip.channelbag(ad.action_slot)
                if bag:
                    paths.update(curve.data_path for curve in bag.fcurves)
    return paths


def _identity(bone, con):
    return (bone.name, bone.as_pointer(), con.name, constraint_mute._key(con))


def _locatable(ctx, obj, bone):
    view = ctx.space_data
    return (ctx.mode == 'POSE' and _single(ctx, obj) and view.show_object_select_armature and
            view.overlay.show_overlays and view.overlay.show_bones and obj.display_type != 'BOUNDS' and
            not bone.hide and not bone.bone.hide_select and bone in (ctx.visible_pose_bones or ()))


class POSE_OT_axismeld_ik_locate(bpy.types.Operator):
    bl_idname = 'pose.axismeld_ik_locate'
    bl_label = 'Select IK Owner Bone'
    bl_options = {'INTERNAL', 'UNDO'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    stamp: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    owner: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    constraint: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        source = menubar_runtime._from_token(context, self.source, True)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            ctx = bpy.context
            stamp = _source(ctx, KEY)
            if not stamp:
                return {'CANCELLED'}
            obj = ctx.active_object
            bone = obj.pose.bones.get(self.owner)
            con = bone.constraints.get(self.constraint) if bone else None
            if (not con or con.type not in {'IK', 'SPLINE_IK'} or
                    self.stamp != repr((stamp, _identity(bone, con))) or
                    not _locatable(ctx, obj, bone)):
                return {'CANCELLED'}
            bones = obj.data.bones
            active, selected, old = bones.active, bone.select, bone.constraints.active
            if active == bone.bone and selected and old == con:
                return {'CANCELLED'}
            try:
                bone.select = True
                bones.active = bone.bone
                bone.constraints.active = con
                if not bone.select or bones.active != bone.bone or bone.constraints.active != con:
                    raise RuntimeError
            except _ERRORS:
                try:
                    bone.constraints.active = old
                    bones.active = active
                    bone.select = selected
                except _ERRORS:
                    self.report({'ERROR'}, _text(ctx, 'Incomplete rollback. Undo this operation.',
                                                 '回滚未完成，请撤销本次操作。'))
                    return {'FINISHED'}
                return {'CANCELLED'}
            return {'FINISHED'}


def _parameters(layout, ctx, obj, con):
    locked = _animated(ctx, obj)
    col = layout.column(align=True)
    col.use_property_split = True
    col.use_property_decorate = True

    def field(name, enabled=True):
        row = col.row()
        row.enabled = (enabled and locked is not None and not con.is_property_readonly(name) and
                       con.path_from_id(name) not in locked)
        row.prop(con, name)

    if con.type == 'SPLINE_IK':
        field('chain_count')
        field('use_even_divisions')
        field('use_chain_offset')
        field('use_curve_radius')
        field('y_scale_mode')
        field('xz_scale_mode')
    else:
        itasc = obj.pose.ik_solver == 'ITASC'
        field('chain_count')
        field('use_tail')
        field('use_stretch')
        if con.pole_target:
            field('pole_angle')
        if not itasc:
            field('iterations')
        if itasc and con.ik_type == 'DISTANCE':
            field('limit_mode')
            field('distance')
            field('weight')
        else:
            field('use_location')
            field('weight', con.use_location)
            field('use_rotation')
            field('orient_weight', con.use_rotation)
    field('influence')
    if locked is None:
        layout.label(text=_text(ctx, 'Read only: check ownership, selection and animation settings.',
                                '只读，请留意数据归属、选择和动画设置。'), icon='LOCKED', translate=False)


def _reference(layout, label, obj, subtarget=''):
    name = obj.name_full if obj else iface('None')
    if obj and subtarget:
        name += ' / ' + subtarget
    layout.label(text=f'{iface(label)} · {name}', icon='LINKED' if obj else 'INFO', translate=False)


class POSE_OT_axismeld_ik_editor(bpy.types.Operator):
    bl_idname = 'pose.axismeld_ik_editor'
    bl_label = 'Armature IK Editor'
    bl_options = {'INTERNAL'}

    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    entry: EnumProperty(items=popup_choices.items('entry'), options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._token = menubar_runtime.source_token(context)
        self._stamp = target(context)
        if not self._token or not self._stamp:
            return {'CANCELLED'}
        obj = context.active_object
        active = obj.data.bones.active
        rows, choices = {}, []
        initial = None
        for name, con in constraint_mute._items(obj, True):
            bone = obj.pose.bones[name]
            index = len(choices)
            code = f'IK_{index}'
            rows[code] = _identity(bone, con)
            kind = 'IK' if con.type == 'IK' else iface('Spline IK')
            text = f'{kind} · {name} / {con.name}'
            choices.append((code, text, text, index))
            if active == bone.bone and (initial is None or bone.constraints.active == con):
                initial = code
        if not rows:
            return {'CANCELLED'}
        self._rows = rows
        popup_choices.bind(self, entry=choices)
        self.entry = initial or choices[0][0]
        scale = max(.5, context.preferences.system.ui_scale)
        return context.window_manager.invoke_popup(
            self, width=max(300, min(460, int(context.window.width / scale) - 48)))

    def check(self, _context):
        return True

    def execute(self, _context):
        # Native fields own edits. Closing the browser performs no operation.
        return {'FINISHED'}

    def draw(self, context):
        source = menubar_runtime._from_token(context, self._token, True)
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                if _source(ctx, KEY) == self._stamp:
                    self._draw_entry(ctx)
                    return
        self.layout.label(text=iface(_STALE), icon='ERROR', translate=False)

    def _draw_entry(self, ctx):
        obj = ctx.active_object
        layout = self.layout
        layout.label(text=f'{obj.name_full} · {len(self._rows)}', icon='ARMATURE_DATA', translate=False)
        layout.prop(self, 'entry', text='', translate=False)
        row = self._rows.get(self.entry)
        bone = obj.pose.bones.get(row[0]) if row else None
        con = bone.constraints.get(row[2]) if bone else None
        if not con or _identity(bone, con) != row:
            layout.label(text=iface(_STALE), icon='ERROR', translate=False)
            return
        layout.label(text=bone.name, icon='BONE_DATA', translate=False)
        if ctx.mode == 'POSE':
            button = layout.row()
            button.enabled = _locatable(ctx, obj, bone)
            op = button.operator('pose.axismeld_ik_locate', icon='RESTRICT_SELECT_OFF')
            op.source, op.stamp = self._token, repr((self._stamp, row))
            op.owner, op.constraint = bone.name, con.name
        else:
            layout.label(text=_text(ctx, 'Use Pose Mode to select the owner bone.',
                                    '进入姿态模式可定位所属骨骼。'), icon='INFO', translate=False)
        if con.mute or not con.is_valid:
            layout.label(text=iface('Muted' if con.mute else 'Invalid constraint'), icon='INFO', translate=False)
        _reference(layout, 'Target', con.target, getattr(con, 'subtarget', ''))
        if con.type == 'IK':
            _reference(layout, 'Pole Target', con.pole_target, con.pole_subtarget)
        _parameters(layout, ctx, obj, con)


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    return bpy.ops.pose.axismeld_ik_editor('INVOKE_DEFAULT', False)


classes = (POSE_OT_axismeld_ik_locate, POSE_OT_axismeld_ik_editor)
