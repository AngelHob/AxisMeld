# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pause native constraints or restore this session's own changes only."""

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, IntProperty

from . import context_history, context_view, layer_cleanup, menubar_runtime
from .cleanup_selection import _text


CONSTRAINTS = 'modify.constraints'
IK = 'modify.ik_solvers'
COMMANDS = frozenset((CONSTRAINTS, IK))
_IK = {'IK', 'SPLINE_IK'}
_ERRORS = context_history._ERRORS + (LookupError, ArithmeticError)
_PENDING = {}
_PAGE = 8
_EPOCH = 0
_UNSAFE = 'Use local selected objects without drivers, NLA, sharing or animated constraint switches'
_EMPTY = 'No enabled constraints or matching session pauses on this selection'


def _items(obj, ik):
    if not ik:
        for constraint in obj.constraints:
            if constraint.type not in _IK:
                yield '', constraint
    elif obj.type == 'ARMATURE' and obj.pose:
        for bone in obj.pose.bones:
            for constraint in bone.constraints:
                if constraint.type in _IK:
                    yield bone.name, constraint


def _key(constraint):
    target = getattr(constraint, 'target', None)
    pole = getattr(constraint, 'pole_target', None)
    return (constraint.path_from_id(), constraint.as_pointer(), constraint.type,
            target.session_uid if target else 0, getattr(constraint, 'subtarget', ''),
            pole.session_uid if pole else 0, getattr(constraint, 'pole_subtarget', ''))


def _signature(obj, items):
    return context_history._identity(obj), tuple(_key(c) for _, c in items)


@persistent
def _reset(_):
    global _EPOCH
    _EPOCH += 1
    _PENDING.clear()


def _prune(obj):
    for ik in (False, True):
        key = obj.session_uid, ik
        record = _PENDING.get(key)
        if not record:
            continue
        try:
            _, identity, indices = record
            # Resolve only the paused paths on owner updates, never store live RNA.
            if context_history._identity(obj) == identity[0]:
                for index in indices:
                    original = identity[1][index]
                    item = obj.path_resolve(original[0])
                    if not item.mute or _key(item) != original:
                        break
                else:
                    continue
        except _ERRORS:
            pass
        _PENDING.pop(key, None)


@persistent
def _changed(_scene, graph):
    if _PENDING:
        for update in graph.updates:
            obj = update.id.original
            if isinstance(obj, bpy.types.Object):
                _prune(obj)


@persistent
def _undo(_):
    global _EPOCH
    _EPOCH += 1
    if _PENDING:
        missing = {uid for uid, _ in _PENDING}
        for obj in bpy.data.objects:
            if obj.session_uid in missing:
                missing.remove(obj.session_uid)
                _prune(obj)
        for uid in missing:
            for ik in (False, True):
                _PENDING.pop((uid, ik), None)


def _hooks():
    h = bpy.app.handlers
    return ((h.load_pre, _reset), (h.depsgraph_update_post, _changed),
            (h.undo_post, _undo), (h.redo_post, _undo))


def _selection(context, command):
    reason = layer_cleanup._reason(context, layer_cleanup.PATHS)
    if reason:
        raise ValueError(reason)
    ik = command == IK
    objects = tuple(context.selected_objects)
    if (command not in COMMANDS or not 1 <= len(objects) <= 32 or
            context.active_object not in objects or context.tool_settings.use_keyframe_insert_auto):
        raise ValueError(_UNSAFE)
    for obj in objects:
        ad = obj.animation_data
        if (obj.mode != 'OBJECT' or obj.is_evaluated or obj.hide_select or obj.is_instancer or
                obj.instance_collection or obj.asset_data or obj.library or obj.override_library or
                not obj.is_editable or not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                context_view.camera_hidden(context, obj) or
                (ad and (ad.drivers or ad.nla_tracks or ad.use_tweak_mode)) or
                (ik and (obj.type != 'ARMATURE' or not obj.pose or obj.data.users != 1 or
                         obj.data.library or obj.data.override_library or not obj.data.is_editable))):
            raise ValueError(_UNSAFE)
    return tuple(sorted(objects, key=lambda obj: obj.session_uid))


def available(context, command):
    try:
        objects = _selection(context, command)
        ik = command == IK
        for obj in objects:
            if (obj.session_uid, ik) in _PENDING or any(
                    not c.mute and c.is_valid and not c.is_property_readonly('mute')
                    for _, c in _items(obj, ik)):
                return True, ''
        return False, _EMPTY
    except ValueError as exc:
        return False, str(exc) or _UNSAFE
    except _ERRORS:
        return False, _UNSAFE


def _animated(obj, items):
    ad = obj.animation_data
    if not ad or not ad.action:
        return False
    if not ad.action_slot:
        return True
    switches = {c.path_from_id(prop) for _, c in items for prop in ('mute', 'enabled')}
    for layer in ad.action.layers:
        for strip in layer.strips:
            if strip.type != 'KEYFRAME':
                return True
            for bag in strip.channelbags:
                if bag.slot_handle == ad.action_slot_handle and any(
                        fc.data_path in switches for fc in bag.fcurves):
                    return True
    return False


def _plan(context, ik):
    objects = _selection(context, IK if ik else CONSTRAINTS)
    owners = set(objects)
    if not owners.issubset(context_view.selectable(context)) or layer_cleanup._shared(context, owners):
        raise ValueError(_UNSAFE)
    users = bpy.data.user_map(subset=owners)
    scene = context.scene.session_uid
    batches = ([], [])
    snapshot = []
    preserved = 0
    for obj in objects:
        if any(layer_cleanup._reads_driver(user, obj) for user in users[obj]):
            raise ValueError(_UNSAFE)
        items = tuple(_items(obj, ik))
        if _animated(obj, items):
            raise ValueError(_UNSAFE)
        key = obj.session_uid, ik
        signature = _signature(obj, items)
        states = tuple((c.mute, c.is_valid, c.is_property_readonly('mute')) for _, c in items)
        record = _PENDING.get(key)
        if record and (record[:2] != (scene, signature) or
                       not all(states[i][0] for i in record[2])):
            # Never carry permission to a new owner, reordered stack or changed target.
            _PENDING.pop(key, None)
            record = None
        restore = bool(record)
        indices = record[2] if restore else tuple(
            i for i, (muted, valid, locked) in enumerate(states) if not muted and valid and not locked)
        if restore and any(states[i][2] for i in indices):
            raise ValueError(_UNSAFE)
        preserved += sum(s[0] for s in states) - (len(indices) if restore else 0)
        snapshot.append((key, signature, states, record))
        if indices:
            rows = tuple(((obj.name, items[i][0], items[i][1].name), items[i][1]) for i in indices)
            batches[restore].append((key, (scene, signature, indices), rows))
    if not any(batches):
        raise ValueError(_EMPTY)
    labels = tuple(tuple(label for _, _, rows in batch for label, _ in rows) for batch in batches)
    stamp = (_EPOCH, scene, context.workspace.session_uid, context.view_layer.as_pointer(),
             context.space_data.as_pointer(), context.active_object.session_uid, ik,
             context.scene.frame_current, context.scene.frame_subframe, tuple(snapshot), labels)
    return stamp, batches, preserved


def _apply(op, context, batch, restore):
    targets = [item for _, _, rows in batch for _, item in rows]
    changed = []
    try:
        for c in targets:
            if c.mute != restore:
                raise ValueError
            changed.append(c)
            c.mute = not restore
        if any(c.mute == restore for c in targets):
            raise ValueError
    except Exception:
        incomplete = False
        for c in reversed(changed):
            try:
                c.mute = restore
                incomplete |= c.mute != restore
            except Exception:
                incomplete = True
        if incomplete:
            for key, _, _ in batch:
                _PENDING.pop(key, None)
            op.report({'WARNING'}, _text(context, 'Incomplete restoration. Undo this operation.',
                                         '恢复不完整，请撤销本次操作。'))
            return {'FINISHED'}
        return op.reject(context)
    for key, record, _ in batch:
        if restore:
            _PENDING.pop(key, None)
        else:
            _PENDING[key] = record
    return {'FINISHED'}


def _page_one(self, context):
    self.page = 1


class OBJECT_OT_axismeld_constraint_mute(bpy.types.Operator):
    bl_idname = 'object.axismeld_constraint_mute'
    bl_label = 'Selected Constraint Evaluation'
    bl_options = {'INTERNAL', 'UNDO'}

    ik: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    restore: BoolProperty(options={'SKIP_SAVE'}, update=_page_one)
    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        for group, handler in _hooks():
            if handler not in group:
                group.append(handler)

    @classmethod
    def unregister(cls):
        _reset(None)
        for group, handler in _hooks():
            if handler in group:
                group.remove(handler)

    def reject(self, context):
        self.report({'WARNING'}, _text(context, 'Selection or constraints changed or protected. Check Constraint Properties.',
                                      '选区或约束已变化或受保护，请检查约束属性。'))
        return {'CANCELLED'}

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        if not self._token:
            return self.reject(context)
        try:
            self._stamp, _, self._preserved = _plan(context, self.ik)
        except _ERRORS:
            return self.reject(context)
        self.restore = bool(self._stamp[-1][1])
        title = (_text(context, 'IK on Selected Armatures', '所选骨架的 IK')
                 if self.ik else _text(context, 'Selected Object Constraints', '所选物体的约束'))
        return context.window_manager.invoke_props_dialog(self, width=590, title=title, translate=False)

    def check(self, context):
        pages = max(1, (len(self._stamp[-1][self.restore]) + _PAGE - 1) // _PAGE)
        if self.page > pages:
            self.page = pages
        return True

    def draw(self, context):
        layout = self.layout
        choices = self._stamp[-1]
        if all(choices):
            layout.prop(self, 'restore', text=_text(context, 'Restore session pauses instead of pausing new items',
                                                   '恢复本次会话暂停项（取消勾选则暂停新项）'), translate=False)
        labels = choices[self.restore]
        scope = (_text(context, 'IK and Spline IK on all pose bones, including hidden bones.',
                       '全部姿态骨上的 IK 和样条 IK，包含隐藏骨。') if self.ik else
                 _text(context, 'Object constraints only. Bone constraints are unchanged.',
                       '只处理物体自身约束，骨骼约束保持不变。'))
        layout.label(text=scope, translate=False)
        action = (_text(context, 'Restore paused', '恢复本工具暂停项') if self.restore else
                  _text(context, 'Pause enabled', '暂停已启用项'))
        keep = _text(context, 'Previously muted, untouched', '保留原已静音项')
        layout.label(text=f'{action} ({len(labels)}) · {keep} ({self._preserved})', translate=False)
        pages = (len(labels) + _PAGE - 1) // _PAGE
        if pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页码') + f' / {pages}', translate=False)
        start = (min(self.page, pages) - 1) * _PAGE
        for owner, bone, name in labels[start:start + _PAGE]:
            row = layout.row(align=True)
            row.label(text=owner, translate=False)
            if self.ik:
                row.label(text=bone, translate=False)
            row.label(text=name, translate=False)
        layout.label(text=_text(context, 'Saved with the file. Affects poses, all views and renders.',
                                '开关随工程保存，会影响姿态、所有视窗和渲染。'), icon='INFO', translate=False)
        layout.label(text=_text(context, 'Restore before editing constraints or reopening the file.',
                                '请在编辑约束或重开工程前恢复。'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not source or not hasattr(self, '_stamp'):
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, batches, _ = _plan(ctx, self.ik)
                if stamp != self._stamp or not batches[self.restore]:
                    return self.reject(ctx)
                return _apply(self, ctx, batches[self.restore], self.restore)
        except _ERRORS:
            return self.reject(context)


COMMAND_POLLS = {command: (lambda context, key=command: available(context, key)[0]) for command in COMMANDS}
classes = (OBJECT_OT_axismeld_constraint_mute,)
