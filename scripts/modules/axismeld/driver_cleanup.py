# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Review and remove explicit object-level scripted driver F-Curves only."""

from collections import Counter

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import channel_cleanup, context_view, layer_cleanup as layer, menubar_runtime


SELECTED = 'edit.clear_object_expressions'
OPTIONS = SELECTED + '.options'
SCENE = 'edit.clear_scene_expressions'
COMMANDS = frozenset((SELECTED, OPTIONS, SCENE))
_PAGE = 5
_ERRORS = layer._ERRORS + (LookupError, ArithmeticError)
_text = layer._text


def _scripted(obj):
    ad = obj.animation_data
    if ad:
        for fc in ad.drivers:
            if fc.driver and fc.driver.type == 'SCRIPTED':
                yield fc


def available(context, command):
    try:
        reason = layer._reason(context, layer.PATHS)
        if command not in COMMANDS or reason or context.tool_settings.use_keyframe_insert_auto:
            return False, reason or 'Disable Auto Keying before removing drivers'
        if command != SCENE and not any(next(_scripted(o), None) is not None for o in context.selected_objects):
            return False, 'Select objects with scripted drivers'
        return True, ''
    except _ERRORS:
        return False, 'Source view unavailable'


def target(context, command):
    if not available(context, command)[0]:
        return None
    scene = context.scene
    return (command, context.workspace.session_uid, scene.session_uid, context.view_layer.as_pointer(),
            context.space_data.as_pointer(), scene.frame_current, scene.frame_subframe,
            layer._id(context.active_object), tuple(sorted(layer._id(o) for o in context.selected_objects)))


def _blocked(obj, selectable, shared):
    if (obj.mode != 'OBJECT' or obj.is_evaluated or obj.library or obj.override_library or
            obj.asset_data or not obj.is_editable):
        return '只读、覆盖或资产', 'Read-only, override or asset'
    if obj not in selectable or obj.hide_select:
        return '本视区隐藏或禁选', 'Hidden or not selectable here'
    if obj in shared or obj.is_instancer or obj.instance_collection:
        return '跨场景或实例共享', 'Shared across scenes or instances'
    ad = obj.animation_data
    if ad.action or ad.nla_tracks or ad.use_tweak_mode or ad.action_tweak_storage:
        return '动作或非线性动画', 'Action or NLA'
    if obj.rigid_body or obj.rigid_body_constraint or obj.constraints:
        return '刚体或约束', 'Rigid body or constraints'
    return ()


def _skip(obj, fc, paths, counts):
    path, i = fc.data_path, fc.array_index
    if path not in paths or not 0 <= i < paths[path]:
        return '非直接变换或公开数值属性', 'Not a direct transform or public scalar property'
    if counts[path, i] != 1 or not fc.driver.expression.strip():
        return '通道重复或空表达式', 'Duplicate channel or empty expression'
    if fc.lock or fc.mute or fc.hide or (fc.group and (fc.group.lock or fc.group.mute)):
        return '通道锁定、隐藏或静音', 'Locked, hidden or muted channel'
    if path in channel_cleanup._TRANSFORMS:
        if obj.is_property_readonly(path):
            return '只读属性', 'Read-only property'
        if 'rotation' in path:
            locked = any(obj.lock_rotation) or (obj.lock_rotations_4d and obj.lock_rotation_w)
        else:
            locked = (obj.lock_scale if 'scale' in path else obj.lock_location)[i]
        if locked:
            return '变换已锁定', 'Locked transform'
    if (fc.keyframe_points or fc.sampled_points or fc.group or
            any(m.type != 'GENERATOR' for m in fc.modifiers)):
        return '含映射键、分组或其它修改器', 'Mapping keys, group or other modifiers'
    return ()


def _settings(item):
    values = []
    for prop in item.bl_rna.properties:
        if prop.is_readonly or prop.type not in {'BOOLEAN', 'INT', 'FLOAT', 'ENUM', 'STRING'}:
            continue
        value = getattr(item, prop.identifier)
        if getattr(prop, 'is_array', False):
            value = tuple(value)
        elif isinstance(value, set):
            value = frozenset(value)
        values.append((prop.identifier, value))
    return tuple(values)


def _identity(fc):
    driver = fc.driver
    variables = tuple((var.name, var.type, tuple((layer._id(t.id), _settings(t)) for t in var.targets))
                      for var in driver.variables)
    return (fc.as_pointer(), fc.data_path, fc.array_index, fc.extrapolation, driver.type,
            driver.expression, driver.use_self, variables, tuple(_settings(m) for m in fc.modifiers))


def _plan(context, command):
    token = target(context, command)
    if not token:
        raise ValueError
    objects = context.scene.objects if command == SCENE else context.selected_objects
    candidates = {}
    for obj in objects:
        curves = tuple(_scripted(obj))
        if curves:
            candidates[obj] = curves
    if not candidates:
        return token, (), ()
    shared = layer._shared(context, set(candidates))
    selectable = context_view.selectable(context)
    rows, items = [], []
    for obj in sorted(candidates, key=lambda item: (item.name_full.casefold(), item.session_uid)):
        block = _blocked(obj, selectable, shared)
        paths = dict(channel_cleanup._TRANSFORMS)
        if not block:
            for key, value in obj.items():
                if (key and not key.startswith('_') and not obj.bl_rna.properties.get(key) and
                        isinstance(value, (float, int, bool))):
                    paths['["' + bpy.utils.escape_identifier(key) + '"]'] = 1
        counts = Counter((fc.data_path, fc.array_index) for fc in obj.animation_data.drivers)
        for fc in candidates[obj]:
            reason = block or _skip(obj, fc, paths, counts)
            row = (obj == context.active_object, layer._id(obj), fc.data_path, fc.array_index,
                   fc.driver.expression, reason, () if reason else _identity(fc))
            rows.append(row)
            items.append(None if reason else (obj, fc))
    return token, tuple(rows), items


def _remove(op, context, items):
    # Native from_existing copies the full curve (including targets and modifiers).
    # The backup owner is never linked into any scene or evaluated.
    scratch = None
    rollback = []
    failed = incomplete = False
    try:
        scratch = bpy.data.objects.new('Driver Recovery', None)
        backup = scratch.animation_data_create().drivers
        copies = []
        for obj, fc in items:
            saved = backup.from_existing(src_driver=fc)
            if saved is None:
                raise ValueError
            copies.append((obj, fc, saved))
        for obj, fc, saved in copies:
            obj.animation_data.drivers.remove(fc)
            rollback.append((obj, saved))
        for obj in {o for o, _ in rollback}:
            obj.update_tag()
    except Exception:
        failed = True
        for obj, saved in rollback:
            try:
                if obj.animation_data.drivers.from_existing(src_driver=saved) is None:
                    incomplete = True
                obj.update_tag()
            except Exception:
                incomplete = True
    finally:
        if scratch is not None:
            try:
                bpy.data.objects.remove(scratch, do_unlink=False)
            except Exception:
                incomplete = True
    if incomplete or (failed and rollback):
        op.report({'WARNING'}, _text(context, '操作异常，请撤销本次操作以恢复完整状态和顺序。',
                                    'Interrupted. Undo to restore the complete state and order.'))
        return {'FINISHED'}
    if failed:
        return op.reject(context)
    op.report({'INFO'}, _text(context, f'已移除 {len(items)} 条脚本表达式驱动',
                             f'Removed {len(items)} scripted drivers'))
    return {'FINISHED'}


def _scope_changed(self, context):
    self.confirmed = False
    self.page = 1


class ANIM_OT_axismeld_driver_cleanup(bpy.types.Operator):
    bl_idname = 'anim.axismeld_driver_cleanup'
    bl_label = 'Review Object Scripted Drivers'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    active_only: BoolProperty(options={'SKIP_SAVE'}, update=_scope_changed)
    confirmed: BoolProperty(options={'SKIP_SAVE'})
    page: IntProperty(min=1, default=1, options={'SKIP_SAVE'})

    def reject(self, context):
        self.report({'WARNING'}, _text(context, '来源或驱动已变化，未能移除。请重新打开清单。',
                                      'Source or drivers changed. Reopen the list.'))
        return {'CANCELLED'}

    def invoke(self, context, event):
        self._origin = menubar_runtime.source_token(context)
        if not self._origin:
            return self.reject(context)
        try:
            token, rows, _ = _plan(context, self.command)
            if not rows:
                self.report({'INFO'}, _text(context, '范围内无物体脚本表达式驱动。',
                                            'No scripted object drivers in this scope.'))
                return {'CANCELLED'}
            self._stamp = token, rows
            self._scope_name = context.scene.name
            self.active_only = False
            self.confirmed = False
            self.page = 1
            return context.window_manager.invoke_props_dialog(
                self, width=640, title=_text(context, '物体脚本表达式驱动清单', self.bl_label),
                confirm_text=_text(context, '确认', 'Confirm'), translate=False)
        except _ERRORS:
            return self.reject(context)

    def _indices(self):
        current = self.command == OPTIONS and self.active_only
        return tuple(i for i, row in enumerate(self._stamp[1]) if not current or row[0])

    def check(self, context):
        self.page = min(self.page, max(1, (len(self._indices()) + _PAGE - 1) // _PAGE))
        return True

    def draw(self, context):
        ui = self.layout
        if self.command == OPTIONS:
            ui.prop(self, 'active_only', text=_text(context, '仅所选中的活动物体',
                                                   'Active selected object only'), translate=False)
        indices = self._indices()
        rows = self._stamp[1]
        count = sum(not rows[i][5] for i in indices)
        scope = (_text(context, '当前场景', 'Current scene') + ' · ' + self._scope_name
                 if self.command == SCENE else _text(context, '所选物体', 'Selected objects'))
        ui.label(text=scope + ' · ' + _text(context, f'移除 {count} 条，跳过 {len(indices)-count} 条',
                                          f'Remove {count}, skip {len(indices)-count}'), translate=False)
        ui.label(text=_text(context, '仅直接变换和公开标量属性。移除驱动及其变量，保留属性和数据块。',
                            'Direct transforms and public scalar properties only. Removes drivers and variables.'),
                 translate=False)
        ui.label(text=_text(context, '物体运动、外观和其它依赖结果可能变化。只处理本视区可选物体。',
                            'Motion, appearance and dependent results may change. Selectable objects here only.'),
                 icon='INFO', translate=False)
        pages = (len(indices) + _PAGE - 1) // _PAGE
        if pages > 1:
            ui.prop(self, 'page', text=_text(context, '页码', 'Page') + f' / {pages}', translate=False)
        start = (min(self.page, pages) - 1) * _PAGE
        for i in indices[start:start + _PAGE]:
            _, owner, path, index, expression, reason, _ = rows[i]
            row = ui.row(align=True)
            row.label(text=owner[2], icon='LOCKED' if reason else 'DRIVER', translate=False)
            row.label(text=f'{path}[{index}]', translate=False)
            ui.label(text=_text(context, *reason) if reason else expression, translate=False)
        if count:
            ui.prop(self, 'confirmed', text=_text(context, '确认移除清单中未跳过的全部表达式驱动',
                                                 'Remove all listed scripted drivers except skipped entries'),
                    translate=False)

    def execute(self, context):
        origin = menubar_runtime._from_token(context, getattr(self, '_origin', ''), True)
        self._origin = ''
        if not origin or not self.confirmed or not hasattr(self, '_stamp'):
            return {'CANCELLED'}
        try:
            with menubar_runtime._override(origin):
                ctx = bpy.context
                token, rows, items = _plan(ctx, self.command)
                if (token, rows) != self._stamp:
                    return self.reject(ctx)
                chosen = [items[i] for i in self._indices() if items[i] is not None]
                if chosen:
                    return _remove(self, ctx, chosen)
        except _ERRORS:
            return self.reject(context)
        return {'CANCELLED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.anim.axismeld_driver_cleanup('INVOKE_DEFAULT', True, command=command)


COMMAND_POLLS = {cmd: (lambda context, command=cmd: available(context, command)[0]) for cmd in COMMANDS}
classes = (ANIM_OT_axismeld_driver_cleanup,)
