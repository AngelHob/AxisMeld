# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed transform-axis locks owned by a local collection asset."""

from typing import NamedTuple

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty
from idprop.types import IDPropertyGroup

from . import asset_fields, asset_members, asset_nodes, channel_actions, context_view
from . import layer_cleanup, menubar_runtime, set_management as sets
from .custom_axis import text


LOCK = 'asset.lock_unpublished'
UNLOCK = 'asset.unlock_unpublished'
COMMANDS = frozenset((LOCK, UNLOCK))
_KEY = '_axismeld_asset_locks_v1'
_TAG = 'AxisMeld.AssetLocks.1'
_PATHS = ('location', 'rotation_euler', 'scale')
_FIELDS = tuple(channel_actions.lock_field(path, i) for path in _PATHS for i in range(3))
_EULER = {'XYZ', 'XZY', 'YXZ', 'YZX', 'ZXY', 'ZYX'}
_ALL = (1 << len(_FIELDS)) - 1
_INVALID = ('资产变换锁记录损坏或同名属性冲突，未修改', 'Invalid or conflicting asset transform lock records')
_SCOPE = ('请仅选择当前资产中独享、可见、可选的本地成员',
          'Select only visible, selectable, unshared local members of the current asset')
_PUBLISHED = ('每个所选成员都需要有效的公开字段', 'Each selected member needs valid published fields')
_ROTATION = ('仅支持欧拉 XYZ 分量，不能使用四元数或轴角', 'Use Euler components, not quaternion or axis-angle rotation')
_CONTROLLED = ('变换锁只读、受动画控制或处于条带编辑中', 'Transform locks are read-only, animated or under NLA control')
_CONFLICT = ('锁状态或旋转模式与记录不符，请先核对手动更改',
             'Locks or rotation mode differ from the record. Review manual changes first')
_RECORDED = ('已有工具锁记录，请先恢复原记录', 'Restore the recorded locks before locking again')
_MISSING = ('所选成员没有本资产保存的锁记录', 'No locks recorded by this asset for the selected members')
_EMPTY = ('未公开的变换轴均已锁定或没有可锁的轴', 'No unlocked unpublished transform axes')
_STALE = ('当前资产、选区、公开字段或锁已变化，请重新确认', 'Asset, selection, publication or locks changed. Confirm again.')
_ERRORS = (AttributeError, IndexError, KeyError, OverflowError, ReferenceError, RuntimeError, TypeError, ValueError)


class _Record(NamedTuple):
    token: str
    obj: object
    mode: str
    before: int
    added: int


def _read(collection):
    if _KEY not in collection:
        return ()
    data = collection[_KEY]
    if not isinstance(data, IDPropertyGroup) or data.get('format') != _TAG or len(data) < 2:
        raise ValueError(*_INVALID)
    rows, seen = [], set()
    for token, item in data.items():
        if token == 'format':
            continue
        if (not sets.valid_token(token) or not isinstance(item, IDPropertyGroup) or
                set(item.keys()) != {'object', 'mode', 'before', 'added'}):
            raise ValueError(*_INVALID)
        obj, mode, before, added = (item[k] for k in ('object', 'mode', 'before', 'added'))
        if (not isinstance(mode, str) or mode not in _EULER or type(before) is not int or
                type(added) is not int or not 0 <= before <= _ALL or not 0 < added <= _ALL or
                before & added or (obj is not None and (not isinstance(obj, bpy.types.Object) or obj in seen))):
            raise ValueError(*_INVALID)
        if obj is not None:
            seen.add(obj)
        rows.append(_Record(token, obj, mode, before, added))
    return tuple(sorted(rows))


def _write(collection, rows):
    if rows:
        data = {'format': _TAG}
        for r in rows:
            data[r.token] = dict(object=r.obj, mode=r.mode, before=r.before, added=r.added)
        collection[_KEY] = data
    elif _KEY in collection:
        del collection[_KEY]


def _mask(obj):
    return sum(1 << i for i, (field, axis) in enumerate(_FIELDS) if getattr(obj, field)[axis])


def _set(obj, mask):
    for i, (field, axis) in enumerate(_FIELDS):
        state = bool(mask & (1 << i))
        vector = getattr(obj, field)
        if vector[axis] != state:
            vector[axis] = state
    if _mask(obj) != mask:
        raise ValueError(*_STALE)


def _protect(obj):
    paths = {name for name, _ in _FIELDS}
    if obj.rotation_mode not in _EULER:
        raise ValueError(*_ROTATION)
    if any(obj.is_property_readonly(name) for name in paths):
        raise ValueError(*_CONTROLLED)
    anim = obj.animation_data
    if not anim:
        return
    if anim.nla_tracks or anim.use_tweak_mode or any(c.data_path in paths for c in anim.drivers):
        raise ValueError(*_CONTROLLED)
    if anim.action:
        if not anim.action_slot:
            raise ValueError(*_CONTROLLED)
        for layer in anim.action.layers:
            for strip in layer.strips:
                if strip.type != 'KEYFRAME':
                    raise ValueError(*_CONTROLLED)
                bag = strip.channelbag(anim.action_slot)
                if bag and any(c.data_path in paths for c in bag.fcurves):
                    raise ValueError(*_CONTROLLED)


def _published(collection, selected):
    result = {}
    for row in asset_fields.records(collection):
        if row.obj not in selected:
            continue
        if not row.valid:
            raise ValueError(*_PUBLISHED)
        path, axis = row.path, row.index
        if path in {'rotation_quaternion', 'rotation_axis_angle'}:
            raise ValueError(*_ROTATION)
        mask = result.setdefault(row.obj, 0)
        if path in _PATHS:
            if type(axis) is not int or axis not in {-1, 0, 1, 2}:
                raise ValueError(*_PUBLISHED)
            result[row.obj] = mask | ((7 if axis == -1 else 1 << axis) << (3 * _PATHS.index(path)))
    if selected != set(result):
        raise ValueError(*_PUBLISHED)
    return result


def _plan(ctx, command, *, full=False):
    prefs = ctx.preferences.edit
    if (command not in COMMANDS or not asset_members._view(ctx) or not sets.writable(ctx.scene) or
            ctx.screen.is_animation_playing or not prefs.use_global_undo or not prefs.undo_steps):
        raise ValueError('请停止播放并在物体模式启用撤销', 'Stop playback and enable Undo in Object Mode')
    collection = ctx.space_data.axismeld_current_asset()
    asset = asset_nodes._asset(collection)
    if collection.animation_data:
        raise ValueError(*_CONTROLLED)
    selected = set(ctx.selected_objects)
    if (not selected or selected != set(ctx.selected_editable_objects) or
            not selected.issubset(collection.all_objects)):
        raise ValueError(*_SCOPE)
    records = _read(collection)
    by_owner = {r.obj: r for r in records if r.obj}
    published = _published(collection, selected) if command == LOCK else {}
    changes, state = [], []
    for obj in sorted(selected, key=lambda ob: ob.session_uid):
        if (obj.mode != 'OBJECT' or obj.hide_select or obj.is_evaluated or not sets.writable(obj) or
                obj.instance_type != 'NONE' or obj.instance_collection or
                (obj.data and obj.data.users - int(obj.data.use_fake_user) > 1) or
                not obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) or
                context_view.camera_hidden(ctx, obj)):
            raise ValueError(*_SCOPE)
        _protect(obj)
        before = _mask(obj)
        old = by_owner.get(obj)
        state.append((asset_nodes._identity(obj), obj.rotation_mode, before))
        if old and (obj.rotation_mode != old.mode or before != (old.before | old.added)):
            raise ValueError(*_CONFLICT)
        if command == LOCK:
            if old:
                raise ValueError(*_RECORDED)
            after = before | (_ALL & ~published[obj])
        else:
            after = old.before if old else before
        if before != after:
            changes.append((obj, before, after))
    if not changes:
        raise ValueError(*(_EMPTY if command == LOCK else _MISSING))
    if not full:
        return
    if (not selected <= context_view.selectable(ctx) or layer_cleanup._shared(ctx, selected) or
            any(c != collection and c.asset_data and not selected.isdisjoint(c.all_objects)
                for c in bpy.data.collections)):
        raise ValueError(*_SCOPE)
    receipt = tuple((r.token, asset_nodes._identity(r.obj), r.mode, r.before, r.added) for r in records)
    stamp = (command, ctx.workspace.session_uid, ctx.space_data.as_pointer(), ctx.scene.session_uid,
             ctx.view_layer.as_pointer(), asset, asset_nodes._identity(ctx.active_object),
             asset_fields.signature(collection), receipt, tuple(state))
    return stamp, collection, records, changes


def available(context, command):
    try:
        _plan(context, command)
        return True, ''
    except _ERRORS as exc:
        return False, exc.args[1] if isinstance(exc, ValueError) and len(exc.args) == 2 else _STALE[1]


def _apply(op, ctx, collection, records, changes):
    owners = {obj for obj, _, _ in changes}
    if op.command == LOCK:
        new = tuple(_Record(sets.new_token(), obj, obj.rotation_mode, before, before ^ after)
                    for obj, before, after in changes)
        desired = tuple(sorted((*records, *new)))
    else:
        desired = tuple(r for r in records if r.obj not in owners)
    touched = []
    try:
        for obj, before, after in changes:
            touched.append((obj, before))
            _set(obj, after)
        _write(collection, desired)
        if _read(collection) != desired:
            raise ValueError(*_STALE)
    except _ERRORS:
        failed = False
        for obj, before in reversed(touched):
            try:
                _set(obj, before)
            except _ERRORS:
                failed = True
        try:
            _write(collection, records)
            failed |= _read(collection) != records
        except _ERRORS:
            failed = True
        if failed:
            op.report({'ERROR'}, text(ctx, 'Incomplete restoration. Undo immediately.',
                                     '恢复不完整，请立即撤销。'))
            return {'FINISHED'}
        raise
    return {'FINISHED'}


class OBJECT_OT_axismeld_asset_locks(bpy.types.Operator):
    bl_idname = 'object.axismeld_asset_locks'
    bl_label = 'Unpublished Transform Axes'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})
    confirmed: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        self._origin = menubar_runtime.source_token(context)
        if not self._origin:
            return {'CANCELLED'}
        try:
            self._stamp, collection, _, changes = _plan(context, self.command, full=True)
        except _ERRORS as exc:
            self.report({'WARNING'}, asset_members._message(context, exc))
            return {'CANCELLED'}
        self._name = collection.name
        self._rows = tuple((obj.name, old ^ new) for obj, old, new in changes)
        self._lock = self.command == LOCK
        self.page, self.confirmed = 1, False
        scale = max(.5, context.preferences.system.ui_scale)
        self._size = max(1, min(8, (int(context.window.height / scale) - 300) // 28))
        self._pages = (len(self._rows) + self._size - 1) // self._size
        title = (text(context, 'Lock Unpublished Transform Axes', '锁定未公开变换轴') if self._lock else
                 text(context, 'Restore Recorded Transform Locks', '恢复记录的变换轴锁'))
        return context.window_manager.invoke_props_dialog(
            self, width=max(300, min(480, int(context.window.width / scale) - 48)),
            title=title, confirm_text=text(context, 'Apply', '应用'), translate=False)

    def check(self, _context):
        self.page = min(self.page, self._pages)
        return True

    def draw(self, context):
        ui = self.layout
        ui.label(text=f'{self._name} · {len(self._rows)}', icon='OUTLINER_COLLECTION', translate=False)
        ui.label(text=text(context, 'Object locks affect all native transform editing tools.',
                           '物体锁影响所有使用原生变换锁的编辑入口。'), icon='INFO', translate=False)
        if self._pages > 1:
            ui.prop(self, 'page', text=text(context, 'Page', '页') + f' / {self._pages}', translate=False)
        start = (self.page - 1) * self._size
        for name, mask in self._rows[start:start + self._size]:
            axes = []
            for i, prefix in enumerate(text(context, 'TRS', '移旋缩')):
                letters = ''.join(axis for j, axis in enumerate('XYZ') if mask & (1 << (i * 3 + j)))
                if letters:
                    axes.append(prefix + ' ' + letters)
            row = ui.split(factor=.46)
            row.label(text=name, translate=False)
            row.label(text='  ·  '.join(axes), translate=False)
        if not self._lock:
            ui.label(text=text(context, 'Only the recorded additions will be unlocked.',
                               '仅解开上次由工具新增的锁，不按当前公开范围重算。'), translate=False)
            ui.label(text=text(context, 'Manual relocking to the same state cannot be detected.',
                               '手动解锁后又锁回原值无法识别。'), icon='INFO', translate=False)
        note = (text(context, 'Lock all listed axes and save the record', '锁定列出的全部轴并保存记录')
                if self._lock else text(context, 'All listed locks still belong to this tool',
                                        '确认所列锁仍全部由本工具管理'))
        ui.prop(self, 'confirmed', text=note, translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not source or not self.confirmed or not hasattr(self, '_stamp'):
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, collection, records, changes = _plan(ctx, self.command, full=True)
                if stamp != self._stamp:
                    raise ValueError(*_STALE)
                return _apply(self, ctx, collection, records, changes)
        except _ERRORS as exc:
            self.report({'WARNING'}, asset_members._message(context, exc))
            return {'CANCELLED'}


COMMAND_POLLS = {cmd: (lambda context, command=cmd: available(context, command)[0]) for cmd in COMMANDS}
classes = (OBJECT_OT_axismeld_asset_locks,)
