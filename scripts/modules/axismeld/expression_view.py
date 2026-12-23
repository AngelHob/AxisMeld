# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pause simple native expression F-Curves and restore only recorded mutes."""

from collections import Counter

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, IntProperty

from . import channel_cleanup, context_view, driver_cleanup as drivers, layer_cleanup as layer, menubar_runtime
from .cleanup_selection import _text


KEY = 'modify.expressions'
_PAGE = 5
_PENDING = {}
_EPOCH = 0
_ERRORS = drivers._ERRORS
_SIMPLE = ('仅支持原生简单表达式', 'Only native simple expressions')
_INVALID = ('无效或只读驱动', 'Invalid or read-only driver')
_INPUT = ('不支持此变量来源', 'Unsupported variable source')
_MUTED = ('原已静音或会话记录失效', 'Previously muted or session record expired')
_OTHER = ('同一物体有其它活动脚本', 'Another active Python driver on this object')
_EMPTY = 'Select objects with valid simple expression drivers'


def _simple(fc):
    driver = fc.driver
    return (driver and driver.type == 'SCRIPTED' and fc.is_valid and driver.is_valid and
            not driver.use_self and driver.is_simple_expression)


def _key(obj, fc):
    return obj.session_uid, fc.as_pointer()


def _receipt(obj, fc):
    return (layer._id(obj), fc.driver.as_pointer(), drivers._identity(fc),
            fc.hide, fc.lock, len(fc.keyframe_points), len(fc.sampled_points), bool(fc.group),
            tuple(obj.lock_location), tuple(obj.lock_rotation), tuple(obj.lock_scale),
            obj.lock_rotations_4d, obj.lock_rotation_w)


@persistent
def _reset(_):
    global _EPOCH
    _EPOCH += 1
    _PENDING.clear()


@persistent
def _changed(_scene, graph):
    if not _PENDING:
        return
    owners = {uid for uid, _ in _PENDING}
    for update in graph.updates:
        obj = update.id.original
        if not isinstance(obj, bpy.types.Object) or obj.session_uid not in owners:
            continue
        try:
            kept = {_key(obj, fc) for fc in drivers._scripted(obj) if fc.mute and
                    _key(obj, fc) in _PENDING and _simple(fc) and
                    _PENDING[_key(obj, fc)][1] == _receipt(obj, fc)}
        except _ERRORS:
            kept = set()
        for key in tuple(_PENDING):
            if key[0] == obj.session_uid and key not in kept:
                del _PENDING[key]


def _hooks():
    h = bpy.app.handlers
    return ((h.load_pre, _reset), (h.depsgraph_update_post, _changed),
            (h.undo_pre, _reset), (h.redo_pre, _reset))


def available(context, command=KEY):
    if command != KEY:
        return False, _EMPTY
    ok, reason = drivers.available(context, drivers.SELECTED)
    if not ok:
        return False, reason
    try:
        for obj in context.selected_objects:
            for fc in drivers._scripted(obj):
                if (not fc.mute or _key(obj, fc) in _PENDING) and _simple(fc):
                    return True, ''
    except _ERRORS:
        pass
    return False, _EMPTY


def _paths(obj):
    paths = dict(channel_cleanup._TRANSFORMS)
    for key, value in obj.items():
        if (key and not key.startswith('_') and isinstance(value, (float, bool, int)) and
                obj.bl_rna.properties.get(key) is None):
            paths['["' + bpy.utils.escape_identifier(key) + '"]'] = 1
    return paths


def _inputs(driver, scene, paths):
    for var in driver.variables:
        if var.type not in {'SINGLE_PROP', 'TRANSFORMS'}:
            return False
        target = var.targets[0]
        obj = target.id
        if (not isinstance(obj, bpy.types.Object) or obj.library or obj.override_library or
                obj.is_evaluated or scene.objects.get(obj.name) != obj):
            return False
        if var.type == 'TRANSFORMS':
            if target.bone_target:
                return False
        else:
            if obj not in paths:
                paths[obj] = _paths(obj)
            path = target.data_path
            if not any((path == name if width == 1 else
                        any(path == f'{name}[{index}]' for index in range(width)))
                       for name, width in paths[obj].items()):
                return False
    return True


def _plan(context):
    origin = drivers.target(context, drivers.SELECTED)
    if not origin:
        raise ValueError
    selected = tuple(sorted(context.selected_objects, key=lambda obj: obj.session_uid))
    shared = layer._shared(context, set(selected))
    selectable = context_view.selectable(context)
    batches = ([], [])
    protected, stamp, paths = [], [], {}
    for obj in selected:
        curves = tuple(drivers._scripted(obj))
        if not curves:
            continue
        block = drivers._blocked(obj, selectable, shared)
        if not block and any(not fc.mute and fc.driver.is_valid and fc.is_valid and
                             not fc.driver.is_simple_expression for fc in curves):
            block = _OTHER
        paths[obj] = _paths(obj)
        counts = Counter((c.data_path, c.array_index) for c in obj.animation_data.drivers)
        for fc in curves:
            key = _key(obj, fc)
            reason = block
            if not reason:
                if not fc.is_valid or not fc.driver.is_valid or fc.is_property_readonly('mute'):
                    reason = _INVALID
                elif not _simple(fc):
                    reason = _SIMPLE
                elif not _inputs(fc.driver, context.scene, paths):
                    reason = _INPUT
                elif not fc.mute:
                    reason = drivers._skip(obj, fc, paths[obj], counts)
                elif (fc.data_path not in paths[obj] or counts[fc.data_path, fc.array_index] != 1 or
                      fc.group or fc.lock or fc.hide or fc.keyframe_points or fc.sampled_points or
                      any(m.type != 'GENERATOR' for m in fc.modifiers)):
                    reason = _MUTED
            receipt = None if reason else (context.scene.session_uid, _receipt(obj, fc))
            if fc.mute and not reason and _PENDING.get(key) != receipt:
                reason = _MUTED
            label = obj.name, f'{fc.data_path}[{fc.array_index}]', fc.driver.expression
            stamp.append((key, label, reason, fc.mute, receipt))
            if reason:
                protected.append((label, reason))
            else:
                batches[bool(fc.mute)].append((key, receipt, fc, label))
    if not stamp:
        raise ValueError
    return (_EPOCH, origin, tuple(stamp)), batches, tuple(protected)


def _write(op, context, rows):
    changed = []
    restore = op.restore
    try:
        for key, receipt, fc, _ in rows:
            if fc.mute != restore or not _simple(fc) or (restore and _PENDING.get(key) != receipt):
                raise ValueError
            changed.append(fc)
            fc.mute = not restore
        if any(fc.mute == restore for fc in changed):
            raise ValueError
    except Exception:
        incomplete = False
        for fc in reversed(changed):
            try:
                fc.mute = restore
                incomplete |= fc.mute != restore
            except Exception:
                incomplete = True
        if incomplete:
            for key, *_ in rows:
                _PENDING.pop(key, None)
            op.report({'WARNING'}, _text(context, 'Incomplete restoration. Undo this operation.',
                                         '恢复不完整，请撤销本次操作。'))
            return {'FINISHED'}
        return op.reject(context)
    for key, receipt, *_ in rows:
        if restore:
            _PENDING.pop(key, None)
        else:
            _PENDING[key] = receipt
    return {'FINISHED'}


def _reset_choice(self, context):
    self.page = 1
    self.confirmed = False


class ANIM_OT_axismeld_expression_view(bpy.types.Operator):
    bl_idname = 'anim.axismeld_expression_view'
    bl_label = 'Selected Simple Expression Drivers'
    bl_options = {'INTERNAL', 'UNDO'}

    restore: BoolProperty(options={'SKIP_SAVE'}, update=_reset_choice)
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})
    confirmed: BoolProperty(options={'SKIP_SAVE'})

    @classmethod
    def register(cls):
        for hooks, handler in _hooks():
            if handler not in hooks:
                hooks.append(handler)

    @classmethod
    def unregister(cls):
        _reset(None)
        for hooks, handler in _hooks():
            if handler in hooks:
                hooks.remove(handler)

    def reject(self, context):
        self.report({'WARNING'}, _text(context, 'Driver, selection or session changed. Reopen the list.',
                                      '驱动、选择或会话已变化，请重新打开清单。'))
        return {'CANCELLED'}

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        if not self._origin:
            return self.reject(context)
        try:
            self._stamp, batches, self._protected = _plan(context)
            self._labels = tuple(tuple((item[3], ()) for item in rows) for rows in batches)
            self.restore = bool(self._labels[1])
            self.confirmed = False
            self.page = 1
            return context.window_manager.invoke_props_dialog(
                self, title=_text(context, self.bl_label, '所选物体简单表达式驱动'), width=590,
                confirm_text=_text(context, 'Apply', '应用') if any(batches) else _text(context, 'Close', '关闭'),
                translate=False)
        except _ERRORS:
            return self.reject(context)

    def _pages(self):
        return max(1, (len(self._labels[self.restore]) + len(self._protected) + _PAGE - 1) // _PAGE)

    def check(self, context):
        self.page = min(self.page, self._pages())
        return True

    def draw(self, context):
        layout = self.layout
        if all(self._labels):
            layout.prop(self, 'restore', text=_text(context, 'Restore session pauses instead of pausing enabled drivers',
                                                    '恢复本会话暂停项（取消勾选则暂停已启用项）'), translate=False)
        labels = self._labels[self.restore]
        verb = _text(context, 'Restore', '恢复') if self.restore else _text(context, 'Pause', '暂停')
        skip = _text(context, 'Protected', '受保护')
        layout.label(text=f'{verb} ({len(labels)}) · {skip} ({len(self._protected)})', translate=False)
        layout.label(text=_text(context, 'Saved with the file. Motion and renders may change.',
                                '静音随工程保存，可能改变运动和渲染结果。'), translate=False, icon='INFO')
        layout.label(text=_text(context, 'Restore before undo, redo, changing drivers or reopening the file.',
                                '请在撤销、重做、修改驱动或重开文件前恢复。'), translate=False)
        pages = self._pages()
        if pages > 1:
            layout.prop(self, 'page', text=_text(context, 'Page', '页码') + f' / {pages}', translate=False)
        start = (min(pages, self.page) - 1) * _PAGE
        for (owner, path, expression), reason in (labels + self._protected)[start:start + _PAGE]:
            row = layout.row(align=True)
            row.label(text=owner, icon='LOCKED' if reason else 'DRIVER', translate=False)
            row.label(text=path, translate=False)
            layout.label(text=layer._text(context, *reason) if reason else expression, translate=False)
        if labels:
            layout.prop(self, 'confirmed', text=_text(context, 'Confirm listed changes', '确认本次清单变化'),
                        translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not source or not self.confirmed or not hasattr(self, '_stamp'):
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(source):
                ctx = bpy.context
                stamp, batches, _ = _plan(ctx)
                if stamp != self._stamp or not batches[self.restore]:
                    return self.reject(ctx)
                return _write(self, ctx, batches[self.restore])
        except _ERRORS:
            return self.reject(context)


COMMAND_POLLS = {KEY: lambda context: available(context, KEY)[0]}
classes = (ANIM_OT_axismeld_expression_view,)
