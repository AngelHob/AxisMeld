# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Create the first editable relative key without mixing or replacing other keys."""

from array import array
from hashlib import blake2b
from math import isfinite

import bpy
from bpy.props import BoolProperty, StringProperty

from . import menubar_runtime
from .cleanup_selection import _text

_ERRORS = (AttributeError, LookupError, ValueError, RuntimeError, ReferenceError, TypeError,
           ArithmeticError, MemoryError)


def _target(context):
    obj, view = context.active_object, context.space_data
    undo = context.preferences.edit
    if (context.mode != 'OBJECT' or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.is_evaluated or
            context.view_layer.objects.active != obj or context.object != obj or
            not context.scene.is_editable or context.screen.is_animation_playing or
            context.tool_settings.use_keyframe_insert_auto or not undo.use_global_undo or not undo.undo_steps or
            tuple(context.selected_objects) != (obj,) or tuple(context.selected_editable_objects) != (obj,) or
            obj.hide_select or not obj.visible_get(view_layer=context.view_layer, viewport=view)):
        return None
    mesh = obj.data
    if (obj.users != 1 or mesh.users != 1 or mesh.is_editmode or mesh.shape_keys or obj.show_only_shape_key or
            not 0 < len(mesh.vertices) <= 1_000_000 or obj.modifiers or obj.vertex_groups or
            obj.parent or obj.constraints or obj.rigid_body or obj.rigid_body_constraint or
            obj.instance_type != 'NONE' or any(obj.lock_location) or any(obj.lock_rotation) or
            obj.lock_rotation_w or any(obj.lock_scale) or getattr(mesh, 'axismeld_dyntopo_pending', False) or
            any(not block.is_editable or block.library or block.override_library or block.animation_data
                for block in (obj, mesh))):
        return None
    return obj


def _coordinates(points):
    coords = array('f', [0.0]) * (len(points) * 3)
    points.foreach_get('co', coords)
    if not all(map(isfinite, coords)):
        raise ValueError
    return blake2b(coords, digest_size=16).digest()


def _stamp(context, obj):
    mesh = obj.data
    if (obj.children or tuple(obj.users_scene) != (context.scene,) or
            any(o != obj and (o.select_get(view_layer=context.view_layer) or o.mode == 'EDIT')
                for o in context.view_layer.objects) or
            any(o.instance_collection and obj.name in o.instance_collection.all_objects for o in bpy.data.objects)):
        raise ValueError
    refs = bpy.data.user_map(subset={obj, mesh})
    if (refs[mesh] - {obj} or refs[obj] - set(obj.users_collection) - {context.scene} or
            any(getattr(owner, 'animation_data', None) and owner.animation_data.drivers for owner in refs[obj])):
        raise ValueError
    return (obj.session_uid, mesh.session_uid, obj.name, len(mesh.vertices), len(mesh.edges),
            len(mesh.polygons), _coordinates(mesh.vertices))


def _rollback(obj, mesh, created):
    if obj.mode != 'OBJECT' or obj.data != mesh or mesh.is_editmode or mesh.users != 1:
        return False
    keys = mesh.shape_keys
    if not keys:
        return True
    if (keys.animation_data or tuple(keys.key_blocks) != tuple(created) or
            any(k.lock_shape for k in created)):
        return False
    for key in reversed(created):
        obj.shape_key_remove(key)
    return mesh.shape_keys is None


class OBJECT_OT_axismeld_add_tweak(bpy.types.Operator):
    bl_idname = 'object.axismeld_add_tweak'
    bl_label = 'Add Relative Tweak Shape Key'
    bl_options = {'INTERNAL', 'UNDO'}

    layer_name: StringProperty(default='Tweak', options={'SKIP_SAVE'})
    edit_now: BoolProperty(default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _target(context) is not None

    def _reject(self, context):
        self.report({'WARNING'}, _text(context, 'Use one independent static mesh without shape keys',
                                      '请选择一个无形态键、无绑定的独立静态网格'))
        return {'CANCELLED'}

    def invoke(self, context, event):
        self._token = menubar_runtime.source_token(context)
        obj = _target(context)
        if not self._token or not obj:
            return self._reject(context)
        try:
            self._source = _stamp(context, obj)
        except _ERRORS:
            return self._reject(context)
        return context.window_manager.invoke_props_dialog(
            self, width=435, title=_text(context, 'Add Relative Tweak Shape Key', '添加相对微调形态键'),
            confirm_text=_text(context, 'Create', '创建'), translate=False)

    def draw(self, context):
        ui = self.layout
        ui.label(text=self._source[2], icon='MESH_DATA', translate=False)
        ui.prop(self, 'layer_name', text=_text(context, 'New Key', '新形态键'), translate=False)
        ui.label(text=_text(context, 'Basis + active relative key at weight 1 · Zero initial offset',
                            '创建 Basis 与活动相对键 · 权重 1 · 初始偏移为零'), translate=False)
        ui.prop(self, 'edit_now', text=_text(context, 'Enter Edit Mode on the new key',
                                            '在新形态键上进入编辑模式'), translate=False)
        ui.label(text=_text(context, 'Move vertices only. Topology edits affect all keys.',
                            '仅移动顶点。拓扑编辑将影响包括 Basis 在内的全部键。'), icon='INFO', translate=False)
        ui.label(text=_text(context, 'In Object Mode set the new weight to 0 to see Basis.',
                            '在物体模式将新键权重调至 0 即可查看 Basis。'), translate=False)

    def execute(self, context):
        source = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        if not source or not hasattr(self, '_source'):
            return {'CANCELLED'}
        name = self.layer_name.strip()
        if not name or not name.isprintable() or name.casefold() == 'basis' or len(name.encode('utf-8')) > 63:
            self.report({'WARNING'}, _text(context, 'Use a valid name other than Basis (up to 63 UTF-8 bytes)',
                                          '请使用不同于 Basis 的有效名称，最多 63 个 UTF-8 字节'))
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            obj = _target(context)
            try:
                if not obj or _stamp(context, obj) != self._source:
                    return self._reject(context)
            except _ERRORS:
                return self._reject(context)
            if self.edit_now and (context.tool_settings.use_mesh_automerge or not bpy.ops.object.mode_set.poll()):
                self.report({'WARNING'}, _text(context, 'Disable auto merge or create in Object Mode',
                                              '请关闭自动合并，或留在物体模式创建'))
                return {'CANCELLED'}
            mesh, created = obj.data, []
            try:
                for label in ('Basis', name):
                    created.append(obj.shape_key_add(name=label, from_mix=False))
                basis, tweak = created
                keys = mesh.shape_keys
                if (not keys.use_relative or keys.reference_key != basis or tweak.relative_key != basis or
                        tuple(keys.key_blocks) != tuple(created) or tweak.name != name or
                        any(_coordinates(key.points) != self._source[-1] for key in created)):
                    raise ValueError
                basis.select = False
                tweak.select = True
                tweak.value = 1.0
                obj.active_shape_key_index = 1
                if obj.active_shape_key != tweak or tweak.value != 1.0 or tweak.lock_shape or tweak.mute:
                    raise ValueError
                if self.edit_now:
                    if (bpy.ops.object.mode_set('EXEC_DEFAULT', False, mode='EDIT') != {'FINISHED'} or
                            context.edit_object != obj or obj.active_shape_key != tweak):
                        raise RuntimeError
            except _ERRORS:
                try:
                    if _rollback(obj, mesh, created):
                        return self._reject(context)
                except _ERRORS:
                    pass
                self.report({'WARNING'}, _text(context, 'Incomplete shape key change. Undo to restore.',
                                              '形态键操作未完成，请撤销恢复。'))
                return {'FINISHED'}
        return {'FINISHED'}


classes = (OBJECT_OT_axismeld_add_tweak,)
