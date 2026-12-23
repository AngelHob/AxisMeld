# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed single-key removal and existing Curve modifier retargeting."""
from functools import partial
from math import isfinite

import bpy
from bpy.props import EnumProperty, StringProperty

from . import popup_choices, wire_rest
from .context_history import _identity, _text
from .shape_target_options import _digest
from .target_choice_entries import OPTIONS, REMOVE, WIRE


_ERRORS = (AttributeError, LookupError, ReferenceError, RuntimeError, TypeError, ValueError,
           ArithmeticError, MemoryError)


def _allowed(command, context):
    obj, view = context.active_object, context.space_data
    undo = context.preferences.edit
    if (command not in OPTIONS or context.mode != 'OBJECT' or not obj or obj.type != 'MESH' or
            obj.mode != 'OBJECT' or obj.is_evaluated or obj != context.view_layer.objects.active or
            obj != context.object or not obj.select_get(view_layer=context.view_layer) or
            getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or view.use_local_collections or
            not obj.visible_get(view_layer=context.view_layer, viewport=view) or obj.hide_select or
            not context.scene.is_editable or context.screen.is_animation_playing or
            context.tool_settings.use_keyframe_insert_auto or not undo.use_global_undo or not undo.undo_steps or
            obj.parent or obj.constraints or obj.rigid_body or obj.instance_type != 'NONE' or
            obj.data.is_editmode or obj.data.users != 1 or not 0 < len(obj.data.vertices) <= 1_000_000 or
            any(not wire_rest._local(x) or x.animation_data for x in (obj, obj.data))):
        return False
    selected = context.selected_objects
    keys = obj.data.shape_keys
    if command == REMOVE:
        return bool(tuple(selected) == (obj,) and not obj.modifiers and not obj.show_only_shape_key and
                    keys and wire_rest._local(keys) and not keys.animation_data and keys.use_relative and
                    2 <= len(keys.key_blocks) <= 256 and not obj.is_property_readonly('active_shape_key_index'))
    return (not keys and obj.session_uid not in wire_rest._records and
            2 <= len(selected) <= 33 and obj in selected and all(o == obj or o.type == 'CURVE' for o in selected)
            and 1 <= len(obj.modifiers) <= 32 and all(m.type == 'CURVE' for m in obj.modifiers))


def _keys(context, obj):
    mesh = obj.data
    keys = mesh.shape_keys
    blocks = keys.key_blocks
    basis = keys.reference_key
    if (not basis or basis != blocks[0] or
            len(blocks) * len(mesh.vertices) > 4_000_000):
        raise ValueError
    users = bpy.data.user_map(subset={obj, mesh, keys})
    if (users[keys] - {mesh} or users[mesh] - {obj, keys} or
            users[obj] - set(obj.users_collection) - {context.scene} or
            any(getattr(o, 'animation_data', None) and o.animation_data.drivers for o in users[obj])):
        raise ValueError
    # Native removal would rebase every dependent key to Basis. Exclude those parents.
    referenced = {k.relative_key.as_pointer() for k in blocks if k.relative_key}
    choices, records = [], []
    for i, k in enumerate(blocks):
        if not k.relative_key or len(k.points) != len(mesh.vertices):
            raise ValueError
        records.append((k.as_pointer(), k.name, k.lock_shape, k.mute, k.select, k.value, k.vertex_group,
                        k.relative_key.as_pointer(), _digest(k.points, 'co', 3, 'f')))
        if (i and not k.lock_shape and k.value == 0 and k.relative_key == basis and
                k.as_pointer() not in referenced):
            choices.append((str(i), k.name, ''))
    if not choices:
        raise ValueError
    active = obj.active_shape_key
    return (keys.session_uid, obj.active_shape_key_index, active.as_pointer() if active else 0, records), choices, ()


def _wires(context, obj):
    records, choices, modifiers = [], [], []
    for curve in context.selected_objects:
        if curve == obj:
            continue
        profile = wire_rest._curve(curve)
        if (not profile or curve.hide_select or not curve.data.use_path or
                not curve.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            raise ValueError
        records.append((_identity(curve), profile))
        choices.append((str(curve.session_uid), curve.name, ''))
    for i, mod in enumerate(obj.modifiers):
        target = mod.object
        records.append((mod.as_pointer(), mod.persistent_uid, mod.name, mod.deform_axis, mod.vertex_group,
                        mod.invert_vertex_group, mod.show_viewport, mod.show_render,
                        _identity(target) if target else None))
        if mod.show_viewport and not mod.is_property_readonly('object') and any(
                not target or str(target.session_uid) != uid for uid, _, _ in choices):
            modifiers.append((str(i), mod.name, ''))
    if not modifiers:
        raise ValueError
    return records, choices, modifiers


def _plan(context, command):
    try:
        if not _allowed(command, context):
            return None
        obj = context.active_object
        if (tuple(obj.users_scene) != (context.scene,) or
                any(o.instance_collection and obj.name in o.instance_collection.all_objects
                    for o in bpy.data.objects)):
            return None
        matrix = tuple(map(tuple, obj.matrix_world))
        if (not all(isfinite(x) for row in matrix for x in row) or
                abs(obj.matrix_world.determinant()) < 1e-9):
            return None
        stamp = (command, context.workspace.session_uid, context.space_data.as_pointer(), _identity(obj),
                 matrix, _digest(obj.data.vertices, 'co', 3, 'f'))
        return stamp, *(_keys(context, obj) if command == REMOVE else _wires(context, obj))
    except _ERRORS:
        return None


def _remove(op, context, obj, index):
    # OBJECT_OT_shape_key_remove traverses selected keys too. The RNA method removes exactly one.
    keys = obj.data.shape_keys
    old = obj.active_shape_key_index
    count = len(keys.key_blocks)
    try:
        obj.shape_key_remove(keys.key_blocks[index])
        # BKE decrements the active index even when the removed key followed it.
        keep = 0 if index == old else old - int(index < old)
        if obj.active_shape_key_index != keep:
            obj.active_shape_key_index = keep
        if len(keys.key_blocks) != count - 1 or obj.active_shape_key_index != keep:
            raise RuntimeError
    except _ERRORS:
        if len(keys.key_blocks) == count:
            return {'CANCELLED'}
        op.report({'ERROR'}, _text(context, 'Shape key list changed unexpectedly. Use Undo.',
                                  '形态键列表发生意外变化，请撤销。'))
    return {'FINISHED'}


def _retarget(op, context, mod, curve):
    old = mod.object
    if old == curve:
        return {'CANCELLED'}
    try:
        mod.object = curve
        if mod.object == curve:
            return {'FINISHED'}
    except _ERRORS:
        pass
    try:
        if mod.object != old:
            mod.object = old
        if mod.object == old:
            return {'CANCELLED'}
    except _ERRORS:
        pass
    op.report({'ERROR'}, _text(context, 'Cannot restore the previous curve. Use Undo.',
                              '无法恢复原曲线目标，请撤销。'))
    return {'FINISHED'}


class OBJECT_OT_axismeld_target_choice_options(bpy.types.Operator):
    bl_idname = 'object.axismeld_target_choice_options'
    bl_label = 'Choose Deformation Target'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: EnumProperty(items=popup_choices.items('target'), options={'SKIP_SAVE'})
    modifier: EnumProperty(items=popup_choices.items('modifier'), options={'SKIP_SAVE'})

    def invoke(self, context, event):
        from . import menubar_runtime
        self._token = menubar_runtime.source_token(context)
        self._plan = _plan(context, self.command)
        remove = self.command == REMOVE
        if not self._token or not self._plan:
            hint = (('Choose a static mesh with an unlocked, unreferenced zero-influence relative key.',
                     '请选择静态网格，需有未锁定、未被引用且影响为零的相对形态键。') if remove else
                    ('Select open static 3D curves and an active mesh with an unmanaged Curve modifier.',
                     '请选择静态开放三维曲线，活动网格需有未登记基准的曲线修改器。'))
            self.report({'WARNING'}, _text(context, *hint))
            return {'CANCELLED'}
        self._name = context.active_object.name
        self._choices, self._mods = self._plan[-2:]
        if remove:
            self._choices = [('NONE', _text(context, 'Choose a key…', '请选择形态键…'), ''), *self._choices]
        popup_choices.bind(self, target=self._choices, modifier=self._mods)
        if remove:
            self.target = 'NONE'
        else:
            self.modifier = self._mods[0][0]
            old = context.active_object.modifiers[int(self.modifier)].object
            self.target = next(k for k, _, _ in self._choices if not old or str(old.session_uid) != k)
            self._old = {str(i): m.object.name if m.object else '—'
                         for i, m in enumerate(context.active_object.modifiers)}
        return context.window_manager.invoke_props_dialog(
            self, width=460, translate=False,
            title=(_text(context, 'Remove One Shape Key', '移除一个形态键') if remove else
                   _text(context, 'Choose Curve Deform Target', '选择曲线变形目标')),
            confirm_text=_text(context, 'Remove', '移除') if remove else _text(context, 'Set Target', '设置目标'))

    def draw(self, context):
        ui = self.layout
        ui.label(text=self._name, icon='MESH_DATA', translate=False)
        if self.command == REMOVE:
            ui.prop(self, 'target', text=_text(context, 'Shape Key', '形态键'), translate=False)
            ui.label(text=_text(context, 'Delete this key only, regardless of other highlighted keys.',
                                '仅删除指定键，保留其他高亮的形态键。'), icon='INFO', translate=False)
        else:
            ui.prop(self, 'modifier', text=_text(context, 'Curve Modifier', '曲线修改器'), translate=False)
            ui.label(text=_text(context, 'Current target: ', '当前目标：') + self._old[self.modifier], translate=False)
            ui.prop(self, 'target', text=_text(context, 'New Curve', '新曲线'), translate=False)
            ui.label(text=_text(context, 'Replace the target on this modifier only.',
                                '仅替换此修改器的变形目标。'), icon='INFO', translate=False)

    def execute(self, context):
        from . import menubar_runtime
        owner = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not owner:
            return {'CANCELLED'}
        with menubar_runtime._override(owner):
            ctx = bpy.context
            if self._plan != _plan(ctx, self.command):
                self.report({'WARNING'}, _text(ctx, 'Inputs changed. Reopen the options.', '输入已改变，请重新打开选项。'))
                return {'CANCELLED'}
            if self.target not in {key for key, _, _ in self._plan[-2]}:
                return {'CANCELLED'}
            obj = ctx.active_object
            if self.command == REMOVE:
                return _remove(self, ctx, obj, int(self.target))
            if self.modifier not in {key for key, _, _ in self._mods}:
                return {'CANCELLED'}
            curve = next(o for o in ctx.selected_objects if str(o.session_uid) == self.target)
            return _retarget(self, ctx, obj.modifiers[int(self.modifier)], curve)


COMMAND_POLLS = {key: partial(_allowed, key) for key in OPTIONS}
classes = (OBJECT_OT_axismeld_target_choice_options,)
