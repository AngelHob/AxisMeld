# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Review local object data in the current layer before one native clear operation."""

import bpy
from bpy.props import BoolProperty, IntProperty, StringProperty

from . import context_view, menubar_runtime
from .commands import PRESET_NAME


PATHS = 'edit.clear_layer_motion_paths'
CONSTRAINTS = 'edit.clear_layer_constraints'
COMMANDS = frozenset((PATHS, CONSTRAINTS))
_PAGE = 7
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, KeyError)
_STALE = ('来源或清单已变化，请重新打开', 'Source or list changed. Reopen the command.')


def _text(context, zh, en):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _reason(context, command):
    from bl_ui.space_axismeld_layout import is_maya_panel

    win, area, view = context.window, context.area, context.space_data
    wm = context.window_manager
    scene = context.scene
    if (command not in COMMANDS or not win or not is_maya_panel(context) or
            wm.keyconfigs.active.name != PRESET_NAME or win.scene != scene or
            win.workspace != context.workspace or win.view_layer != context.view_layer or
            not area or area.type != 'VIEW_3D' or area.spaces.active != view or
            context.region.type != 'WINDOW' or context.mode != 'OBJECT' or
            wm.is_interface_locked or context.screen.is_animation_playing or
            not scene.is_editable or scene.library or scene.override_library):
        return 'Requires an idle Maya 3D Viewport in Object Mode and a local scene'
    if view.local_view or view.use_local_collections or view.axismeld_isolate_session:
        return 'Leave isolation, Local View and Local Collections first'
    edit = context.preferences.edit
    if not edit.use_global_undo or not edit.undo_steps:
        return 'Enable Global Undo before clearing object data'
    return ''


def _candidates(context, command):
    for obj in context.view_layer.objects:
        if (obj.motion_path if command == PATHS else obj.constraints):
            yield obj


def available(context, command):
    try:
        reason = _reason(context, command)
        if reason:
            return False, reason
        return True, ''
    except _ERRORS:
        return False, 'Source view layer is unavailable'


def _id(item):
    return (item.session_uid, item.as_pointer(), item.name) if item else ()


def _record(obj):
    anim = obj.animation_data
    action = (_id(anim.action), anim.action_slot_handle, len(anim.nla_tracks),
              len(anim.drivers)) if anim else ()
    path = obj.motion_path
    cache = (path.as_pointer(), path.frame_start, path.frame_end, path.length,
             path.points[0].as_pointer() if path.length else 0) if path else ()
    constraints = tuple((c.as_pointer(), c.name, c.type, c.mute, c.influence,
                         _id(getattr(c, 'target', None)), getattr(c, 'subtarget', ''))
                        for c in obj.constraints)
    return _id(obj), action, cache, constraints


def _stamp(context, command, objects):
    return (command, menubar_runtime.source_token(context), context.workspace.session_uid,
            context.space_data.as_pointer(), context.scene.session_uid, context.view_layer.name,
            context.region_data.as_pointer(), tuple(_record(obj) for obj in objects))


def target(context, command):
    try:
        if not _reason(context, command):
            objects = tuple(_candidates(context, command))
            return _stamp(context, command, objects)
    except _ERRORS:
        pass
    return None


def _shared(context, objects):
    """Walk other scenes and collection instances once, not once per candidate."""
    shared = set()
    for scene in bpy.data.scenes:
        if scene != context.scene:
            shared.update(objects.intersection(scene.objects))
    instances = {obj.instance_collection for obj in bpy.data.objects if obj.instance_collection}
    for collection in instances:
        shared.update(objects.intersection(collection.all_objects))
    return shared


def _reads_driver(owner, obj):
    anim = getattr(owner, 'animation_data', None)
    return anim and any(target.id == obj for fc in anim.drivers for var in fc.driver.variables
                        for target in var.targets)


def _skip(context, obj, command, selectable, shared, owners):
    if (obj.library or obj.override_library or not obj.is_editable or obj.asset_data or
            obj.mode != 'OBJECT' or obj.is_evaluated):
        return ('只读、资产或非物体模式', 'Read-only, asset or not in Object Mode')
    if (obj not in selectable or obj.hide_select or obj.hide_viewport or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return ('隐藏或不可选', 'Hidden or not selectable')
    if (any(obj.lock_location) or any(obj.lock_rotation) or any(obj.lock_scale) or
            (obj.lock_rotations_4d and obj.lock_rotation_w)):
        return ('变换锁定', 'Locked transform')
    if obj in shared or obj.is_instancer or obj.instance_collection:
        return ('跨场景或实例共享', 'Shared across scenes or instances')
    anim = obj.animation_data
    if anim and (anim.drivers or anim.use_tweak_mode):
        return ('驱动或条带编辑中', 'Drivers or NLA tweak mode')
    if command == CONSTRAINTS:
        if anim and (anim.action or anim.nla_tracks):
            return ('有动作或非线性动画', 'Action or NLA tracks')
        if obj.rigid_body or obj.rigid_body_constraint:
            return ('刚体或刚体约束', 'Rigid body or rigid body constraint')
    for owner in owners:
        if _reads_driver(owner, obj) or _reads_driver(getattr(owner, 'node_tree', None), obj):
            return ('外部驱动引用', 'Referenced by a driver')
        if command == CONSTRAINTS and owner != context.scene and not (
                isinstance(owner, bpy.types.Collection) and obj.name in owner.objects):
            return ('其它数据引用', 'Referenced by other data')
    return ()


def _plan(context, command):
    if _reason(context, command):
        return None, (), ()
    objects = tuple(_candidates(context, command))
    if not objects:
        return None, (), ()
    stamp = _stamp(context, command, objects)
    selectable = context_view.selectable(context)
    members = set(objects)
    shared = _shared(context, members)
    users = bpy.data.user_map(subset=members)
    targets, rows = [], []
    for obj in objects:
        reason = _skip(context, obj, command, selectable, shared, users[obj])
        if not reason:
            targets.append(obj)
        path = obj.motion_path
        info = ((path.frame_start, path.frame_end, path.length) if command == PATHS
                else (len(obj.constraints),))
        rows.append((obj.name_full, info, reason))
    rows.sort(key=lambda row: (bool(row[2]), row[0].casefold(), row[0]))
    return (stamp, tuple(rows)), targets, tuple(rows)


def _clear(context, command, objects):
    # Both native execs use CTX_DATA_BEGIN(selected_editable_objects). The poll uses
    # context_object first. Do not modify real selection flags, bases or active object.
    op = bpy.ops.object.paths_clear if command == PATHS else bpy.ops.object.constraints_clear
    with context.temp_override(object=objects[0], active_object=objects[0],
                               selected_editable_objects=objects):
        if tuple(context.selected_editable_objects) != tuple(objects) or not op.poll():
            return False
        try:
            if command == PATHS:
                return 'FINISHED' in op('EXEC_DEFAULT', False, only_selected=True)
            return 'FINISHED' in op('EXEC_DEFAULT', False)
        except _ERRORS:
            return False


class OUTLINER_OT_axismeld_layer_cleanup(bpy.types.Operator):
    bl_idname = 'outliner.axismeld_layer_cleanup'
    bl_label = 'Review View Layer Cleanup'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    confirmed: BoolProperty(default=False, options={'SKIP_SAVE'})
    page: IntProperty(default=1, min=1, options={'SKIP_SAVE'})

    def invoke(self, context, event):
        try:
            self._source = menubar_runtime.source_token(context)
            if not menubar_runtime._from_token(context, self._source, True):
                return {'CANCELLED'}
            self._signature, objects, self._rows = _plan(context, self.command)
            if not self._rows:
                message = (_text(context, '当前视图层没有物体运动路径缓存', 'No cached object motion paths in this view layer')
                           if self.command == PATHS else
                           _text(context, '当前视图层没有物体约束', 'No object constraints in this view layer'))
                self.report({'INFO'}, message)
                return {'CANCELLED'}
            self.page = 1
            self.confirmed = False
            self._count = len(objects)
            self._layer = context.view_layer.name
            title = (_text(context, '清除物体运动路径缓存', 'Clear Object Motion Path Caches')
                     if self.command == PATHS else
                     _text(context, '清除物体约束', 'Clear Object Constraints'))
            return context.window_manager.invoke_props_dialog(
                self, width=585, title=title, translate=False,
                confirm_text=_text(context, '清除', 'Clear') if objects else _text(context, '关闭', 'Close'))
        except _ERRORS:
            self.report({'WARNING'}, _text(context, *_STALE))
            return {'CANCELLED'}

    def draw(self, context):
        layout = self.layout
        total = len(self._rows)
        skipped = total - self._count
        pages = (total + _PAGE - 1) // _PAGE
        page = min(self.page, pages)
        layout.label(text=_text(context,
                                f'{self._layer}    清除 {self._count} 个物体    跳过 {skipped} 个',
                                f'{self._layer}    Clear {self._count} objects    Skip {skipped}'),
                     translate=False, icon='RENDERLAYERS')
        layout.label(text=_text(context, '包含未选物体，修改也会影响同场景中的其他视图层',
                                'Includes unselected objects. Other layers in this scene see the changes.'),
                     translate=False, icon='ERROR')
        if self.command == PATHS:
            layout.label(text=_text(context, '仅清缓存，保留关键帧、骨骼路径和跟随路径约束',
                                    'Keeps keyframes, bone paths and Follow Path constraints.'),
                         translate=False)
        else:
            layout.label(text=_text(context, '移除全部物体约束，保留骨约束。不烘焙，姿态可能改变。',
                                    'Removes all object constraints. Keeps bone constraints. No baking, poses may change.'),
                         translate=False)
        if pages > 1:
            layout.prop(self, 'page', text=_text(context, f'页（共 {pages} 页）', f'Page of {pages}'),
                        translate=False)
        box = layout.box()
        for name, info, reason in self._rows[(page - 1) * _PAGE:page * _PAGE]:
            row = box.split(factor=0.50)
            row.label(text=name, translate=False, icon='CANCEL' if reason else 'CHECKMARK')
            if reason:
                detail = _text(context, '跳过 · ', 'Skip · ') + _text(context, *reason)
            elif self.command == PATHS:
                detail = _text(context, f'起始帧 {info[0]}，{info[2]} 个采样',
                               f'Start frame {info[0]}, {info[2]} samples')
            else:
                detail = _text(context, f'{info[0]} 个物体约束', f'{info[0]} object constraints')
            row.label(text=detail, translate=False)
        if self._count:
            layout.prop(self, 'confirmed', text=_text(context, '确认清除所有页中标记为清除的物体数据',
                                                      'Clear the checked objects on all pages'),
                        translate=False)

    def execute(self, context):
        signature = getattr(self, '_signature', None)
        self._signature = None
        if not signature or not self._count:
            return {'CANCELLED'}
        if not self.confirmed:
            self.report({'WARNING'}, _text(context, '未确认清除', 'Cleanup was not confirmed'))
            return {'CANCELLED'}
        started = False
        try:
            source = menubar_runtime._from_token(context, self._source, True)
            if source:
                with menubar_runtime._override(source):
                    current, objects, _rows = _plan(bpy.context, self.command)
                    if objects and current == signature:
                        started = True
                        success = _clear(bpy.context, self.command, objects)
                        if success and not any(
                                obj.motion_path if self.command == PATHS else obj.constraints
                                for obj in objects):
                            return {'FINISHED'}
                        started = current != _plan(bpy.context, self.command)[0]
        except _ERRORS:
            pass
        if started:
            # An exception after the native call may already have freed data. Preserve undo.
            self.report({'WARNING'}, _text(context, '清理未能完全确认，请撤销本次操作',
                                           'Cleanup could not be confirmed. Undo this operation.'))
            return {'FINISHED'}
        self.report({'WARNING'}, _text(context, *_STALE))
        return {'CANCELLED'}


def run(context, command):
    if not available(context, command)[0]:
        return {'CANCELLED'}
    return bpy.ops.outliner.axismeld_layer_cleanup('INVOKE_DEFAULT', True, command=command)


classes = (OUTLINER_OT_axismeld_layer_cleanup,)
