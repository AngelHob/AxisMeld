# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Review plain object NLA strips before detaching them without losing their Actions."""

from collections import Counter
from math import isfinite

import bpy
from bpy.props import BoolProperty, IntProperty

from . import context_view, layer_cleanup as layer, menubar_runtime, nla_match, type_unlink
from .layer_empty import _editable

KEY = 'edit.unlink_layer_clips'
COMMANDS = frozenset({KEY})
_PAGE = 5
_ERRORS = type_unlink._ERRORS + (OverflowError, MemoryError)
_STACK = ('同一物体有受保护的轨道或片段', 'Another track or strip on this object is protected')
_ACTION = ('动作只读、受保护或无有效物体槽', 'Protected Action or no usable object slot')


def available(context, command=KEY):
    try:
        if command == KEY:
            reason = layer._reason(context, layer.PATHS)
            if reason:
                return False, reason
            if context.scene.is_nla_tweakmode:
                return False, 'Leave NLA Tweak Mode first'
            return True, ''
    except _ERRORS:
        pass
    return False, 'Source view layer is unavailable'


def target(context, command=KEY):
    try:
        if available(context, command)[0]:
            token = menubar_runtime.source_token(context)
            if token:
                return (command, token, context.workspace.session_uid, layer._id(context.scene),
                        context.view_layer.as_pointer(), context.view_layer.name,
                        context.space_data.as_pointer(), context.region_data.as_pointer())
    except _ERRORS:
        pass
    return None


def _owner(ctx, obj, audit, selectable, shared):
    memberships, paths, users, other_selected, counts = audit
    reason = layer._skip(ctx, obj, layer.PATHS, selectable, shared, users[obj])
    if reason:
        return reason
    ad = obj.animation_data
    if not ad.use_nla or ad.action or ad.action_tweak_storage:
        return ('NLA 停用、活动动作或暂存动作', 'Disabled NLA, active Action or stored tweak Action')
    if (not _editable(obj) or obj.use_extra_user or obj.users - int(obj.use_fake_user) != 1 or
            obj.parent or obj.constraints or obj.rigid_body or obj.rigid_body_constraint or
            obj.modifiers or obj.particle_systems or obj.motion_path or obj in other_selected):
        return ('物体共享、受保护或存在其他依赖', 'Shared, protected or dependent object')
    collection = memberships.get(obj)
    scene = ctx.scene
    if (not collection or not paths.get(collection) or users[obj] - {scene, collection} or
            scene.user_of_id(obj) != counts[obj] + int(collection == scene.collection) or
            (collection != scene.collection and collection.user_of_id(obj) != 1)):
        return ('非独立集合路径或外部引用', 'Ambiguous collection path or external reference')
    return ()


def _protected(strip, slots):
    if strip.type != 'CLIP' or strip.strips:
        return ('转场、元片段或非动作片段', 'Transition, meta or non-Action strip')
    if (strip.mute or strip.use_auto_blend or strip.blend_type != 'REPLACE' or
            strip.blend_in or strip.blend_out or strip.use_animated_influence or
            strip.use_animated_time or strip.use_animated_time_cyclic or strip.fcurves or
            strip.modifiers or strip.is_property_readonly('select')):
        return ('静音、混合、动画控制或修改器', 'Mute, blending, animated controls or modifiers')
    action = strip.action
    if (not action or not _editable(action) or action.asset_data or action.use_extra_user or
            action.users <= int(action.use_fake_user) or
            (not action.use_fake_user and action.is_property_readonly('use_fake_user')) or
            not nla_match._source(strip, slots)):
        return _ACTION
    return ()


def _row(obj, track, strip, reason):
    action = strip.action
    times = (strip.frame_start, strip.frame_end, strip.action_frame_start, strip.action_frame_end,
             strip.scale, strip.repeat, strip.blend_in, strip.blend_out, strip.influence)
    if not all(map(isfinite, times)) or times[1] <= times[0]:
        reason = reason or ('无效片段范围', 'Invalid strip range')
    info = (layer._id(obj), obj.animation_data.as_pointer(), track.as_pointer(), track.active,
            track.select, track.lock, track.mute, track.is_solo, strip.as_pointer(), strip.type,
            strip.select, strip.active, strip.mute, strip.action_slot_handle, strip.extrapolation,
            strip.blend_type, strip.use_reverse, strip.use_sync_length, times, layer._id(action),
            action.users if action else 0, action.use_fake_user if action else False)
    return (obj.name_full, track.name, strip.name, action.name_full if action else strip.type,
            times[0], times[1], reason, info)


def _plan(ctx):
    source = target(ctx)
    if not source:
        raise ValueError
    objects = tuple(o for o in ctx.view_layer.objects if o.animation_data and
                    any(t.strips for t in o.animation_data.nla_tracks))
    if not objects:
        return None, (), (), ()
    audit = type_unlink._audit(ctx, objects)
    selectable = context_view.selectable(ctx)
    shared = layer._shared(ctx, set(objects))
    slots, rows, pending = {}, [], []
    for obj in objects:
        reason = _owner(ctx, obj, audit, selectable, shared)
        current = []
        for track in obj.animation_data.nla_tracks:
            track_reason = reason
            if not reason and (track.lock or track.is_solo or track.mute):
                track_reason = ('锁定、独奏或静音轨道', 'Locked, solo or muted track')
            for strip in track.strips:
                row = _row(obj, track, strip, track_reason or _protected(strip, slots))
                current.append((row, track, strip))
        skip = any(row[6] for row, _, _ in current)
        for row, track, strip in current:
            if skip:
                rows.append((*row[:6], row[6] or _STACK, row[7], False))
            else:
                pending.append((row, track, strip, strip.action))
    counts = Counter(action for _, _, _, action in pending)
    protect = tuple(a for a, n in counts.items() if not a.use_fake_user and a.users == n)
    protected = set(protect)
    targets = []
    for row, track, strip, action in pending:
        if counts[action] > action.users - int(action.use_fake_user):
            raise ValueError
        rows.append((*row, action in protected))
        targets.append((track, strip))
    rows.sort(key=lambda row: (bool(row[6]), row[0].casefold(), row[1], row[4], row[2]))
    signature = (source, ctx.scene.frame_current_final, layer._id(ctx.view_layer.objects.active),
                 tuple(sorted(o.session_uid for o in ctx.selected_objects)), tuple(rows))
    return signature, targets, protect, tuple(rows)


def _apply(op, ctx, targets, protect):
    text = layer._text
    changed = []
    started = False
    try:
        for action in protect:
            changed.append(action)
            action.use_fake_user = True
            if not action.use_fake_user:
                raise ValueError
        # Removing a strip invalidates that RNA wrapper. Never revisit it, even on failure.
        for track, strip in reversed(targets):
            started = True
            track.strips.remove(strip)
    except Exception:
        if not started:
            try:
                for action in changed:
                    action.use_fake_user = False
                op.report({'WARNING'}, text(ctx, '无法保留动作，未解除任何引用',
                                             'Could not protect Actions. No clips were removed.'))
                return {'CANCELLED'}
            except Exception:
                pass
        op.report({'ERROR'}, text(ctx, '操作未完整完成，请立即撤销',
                                 'Operation incomplete. Undo immediately.'))
        return {'FINISHED'}
    op.report({'INFO'}, text(ctx, f'已解除 {len(targets)} 个片段，动作与轨道均保留',
                            f'Unlinked {len(targets)} clips. Actions and tracks retained.'))
    return {'FINISHED'}


class ANIM_OT_axismeld_clip_unlink(bpy.types.Operator):
    bl_idname = 'anim.axismeld_clip_unlink'
    bl_label = 'Unlink Plain NLA Clips'
    bl_options = {'INTERNAL', 'UNDO'}

    confirmed: BoolProperty(default=False, options={'SKIP_SAVE'})
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        text = layer._text
        try:
            self._source = menubar_runtime.source_token(context)
            if not menubar_runtime._from_token(context, self._source, True):
                return {'CANCELLED'}
            self._signature, targets, protect, self._rows = _plan(context)
            if not self._rows:
                self.report({'INFO'}, text(context, '当前视图层没有物体 NLA 片段',
                                          'No object NLA clips in this view layer'))
                return {'CANCELLED'}
            self._count = len(targets)
            self._keep = len(protect)
            self._name = context.scene.name + ' / ' + context.view_layer.name
            self.page, self.confirmed = 1, False
            return context.window_manager.invoke_props_dialog(
                self, width=645, translate=False, title=text(context, '解除普通 NLA 片段引用', self.bl_label),
                confirm_text=text(context, '解除引用', 'Unlink') if targets else text(context, '关闭', 'Close'))
        except _ERRORS:
            self.report({'WARNING'}, text(context, *type_unlink._STALE))
            return {'CANCELLED'}

    def check(self, context):
        self.page = min(self.page, (len(self._rows) + _PAGE - 1) // _PAGE)
        return True

    def draw(self, context):
        text, layout = layer._text, self.layout
        total = len(self._rows)
        pages = (total + _PAGE - 1) // _PAGE
        start = (min(self.page, pages) - 1) * _PAGE
        layout.label(text=self._name, icon='RENDERLAYERS', translate=False)
        layout.label(text=text(context, '包括未选物体。解除引用会改变所有视图层的动画和渲染。',
                               'Includes unselected objects. Changes animation and renders across all layers.'),
                     icon='ERROR', translate=False)
        layout.label(text=text(context, f'保留轨道和动作。为 {self._keep} 个将失去引用的动作启用假用户。',
                               f'Keep tracks and Actions. Enable Fake User for {self._keep} orphaned Actions.'),
                     translate=False)
        header = layout.row()
        header.label(text=text(context, f'解除 {self._count} 个，跳过 {total - self._count} 个',
                               f'Unlink {self._count}, skip {total - self._count}'), translate=False)
        if pages > 1:
            header.prop(self, 'page', text=text(context, f'页（共 {pages} 页）', f'Page of {pages}'),
                        translate=False)
        box = layout.box()
        for obj, track, name, action, first, last, reason, _, fake in self._rows[start:start + _PAGE]:
            row = box.row()
            row.label(text=obj, icon='CANCEL' if reason else 'CHECKMARK', translate=False)
            row.label(text=track, translate=False)
            row.label(text=f'{first:g} – {last:g}', translate=False)
            row = box.row()
            row.label(text=name, translate=False)
            row.label(text=action, icon='ACTION', translate=False)
            if fake:
                row.label(text=text(context, '启用假用户', 'Add Fake User'), translate=False)
            if reason:
                box.label(text=text(context, *reason), icon='INFO', translate=False)
        if self._count:
            layout.prop(self, 'confirmed', text=text(context, '确认解除所有页中勾选的片段引用，可一次撤销',
                                                     'Unlink checked clips on all pages in one undo step'),
                        translate=False)

    def execute(self, context):
        signature = getattr(self, '_signature', None)
        self._signature = None
        if not signature or not self._count:
            return {'CANCELLED'}
        if not self.confirmed:
            self.report({'WARNING'}, layer._text(context, '未确认解除引用', 'Unlink was not confirmed'))
            return {'CANCELLED'}
        try:
            source = menubar_runtime._from_token(context, self._source, True)
            if source:
                with menubar_runtime._override(source):
                    current, targets, protect, _ = _plan(bpy.context)
                    if targets and current == signature:
                        return _apply(self, bpy.context, targets, protect)
        except _ERRORS:
            pass
        self.report({'WARNING'}, layer._text(context, *type_unlink._STALE))
        return {'CANCELLED'}


def run(context, command=KEY):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.anim.axismeld_clip_unlink('INVOKE_DEFAULT', True)


classes = (ANIM_OT_axismeld_clip_unlink,)
