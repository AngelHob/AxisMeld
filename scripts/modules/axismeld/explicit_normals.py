# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed object-wide free corner normals. No component lock state is implied."""
from hashlib import sha256

import bpy
from bpy.props import BoolProperty

from .vertex_normal import _text


def _target(context, clear):
    obj = context.active_object
    undo = context.preferences.edit
    if (context.mode != 'OBJECT' or not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or
            getattr(context.space_data, 'type', '') != 'VIEW_3D' or context.space_data.local_view or
            not context.scene.is_editable or context.screen.is_animation_playing or
            not undo.use_global_undo or not undo.undo_steps or obj.modifiers or
            tuple(context.selected_editable_objects) != (obj,) or tuple(context.selected_objects) != (obj,) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return None
    mesh = obj.data
    if (mesh.is_editmode or mesh.users != 1 or mesh.shape_keys or not mesh.loops or
            any(not item.is_editable or item.library or item.override_library or item.animation_data
                for item in (obj, mesh))):
        return None
    attr = mesh.attributes.get('custom_normal')
    if clear:
        if (not attr or attr.domain != 'CORNER' or attr.data_type != 'FLOAT_VECTOR' or
                len(attr.data) != len(mesh.loops) or not bpy.ops.mesh.customdata_custom_splitnormals_clear.poll()):
            return None
    elif attr is not None or mesh.has_custom_normals:
        return None
    return obj


def _snapshot(context, clear):
    import numpy as np
    from .menubar_runtime import source_token

    obj = _target(context, clear)
    token = source_token(context)
    if not obj or not token:
        return None
    mesh = obj.data
    for name in ('.hide_vert', '.hide_edge', '.hide_poly'):
        mask = mesh.attributes.get(name)
        if mask is not None:
            if mask.data_type != 'BOOLEAN':
                return None
            hidden = np.empty(len(mask.data), dtype=np.bool_)
            mask.data.foreach_get('value', hidden)
            if hidden.any():
                return None
    attr = mesh.attributes.get('custom_normal')
    source = attr.data if clear else mesh.corner_normals
    count = len(mesh.loops)
    if len(source) != count:
        return None
    vectors = np.empty(count * 3, dtype=np.float32)
    source.foreach_get('vector', vectors)
    if not clear:
        xyz = vectors.reshape(-1, 3)
        lengths = np.einsum('ij,ij->i', xyz, xyz)
        if not np.all(np.abs(lengths - 1.0) < 1e-4):
            return None
    digest = sha256(vectors)
    for data, field, width, dtype in ((mesh.vertices, 'co', 3, np.float32),
                                      (mesh.loops, 'vertex_index', 1, np.int32),
                                      (mesh.polygons, 'loop_start', 1, np.int32)):
        values = np.empty(len(data) * width, dtype=dtype)
        data.foreach_get(field, values)
        digest.update(values)
    stamp = (token, clear, obj.session_uid, mesh.session_uid, obj.name, mesh.name, count,
             len(mesh.vertices), len(mesh.polygons), attr.as_pointer() if clear else 0, digest.digest())
    return stamp, mesh, vectors


class MESH_OT_axismeld_explicit_normals(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_explicit_normals'
    bl_label = 'Whole Mesh Free Corner Normals'
    bl_options = {'INTERNAL', 'UNDO'}

    clear: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def invoke(self, context, event):
        data = _snapshot(context, self.clear)
        if data is None:
            self.report({'WARNING'}, _text(context, 'Select one complete static mesh with compatible normals.',
                                           '请选择一个完整、静态且法线类型兼容的网格。'))
            return {'CANCELLED'}
        self._stamp = data[0]
        title = (_text(context, 'Clear Free Corner Normals on Entire Mesh', '清除整网自由面角法线')
                 if self.clear else _text(context, 'Store Free Corner Normals on Entire Mesh', '存储整网自由面角法线'))
        return context.window_manager.invoke_props_dialog(self, title=title, width=540, translate=False)

    def draw(self, context):
        obj, mesh, count = self._stamp[4:7]
        self.layout.label(text=f'{obj}   /   {mesh}', translate=False)
        self.layout.label(text=_text(context, 'All face corners', '全部面角') + f'   {count:,}   ·   custom_normal',
                          translate=False)
        if self.clear:
            message = _text(context, 'Remove all free corner normals, including imported data. Use automatic shading.',
                            '移除全部自由面角法线，包括导入数据，恢复自动法线。')
        else:
            message = _text(context, 'Store local directions. Later normal edits can convert this layer.',
                            '保存局部方向。后续法线编辑可能转换此层，不提供逐角锁定。')
        self.layout.label(text=message, icon='ERROR' if self.clear else 'INFO', translate=False)

    def execute(self, context):
        original = getattr(self, '_stamp', None)
        self._stamp = None
        data = _snapshot(context, self.clear) if original else None
        if not data or original != data[0]:
            self.report({'WARNING'}, _text(context, 'Reopen and confirm the current mesh and normals.',
                                           '请重新打开并确认当前网格与法线。'))
            return {'CANCELLED'}
        _, mesh, vectors = data
        if self.clear:
            with context.temp_override(mesh=mesh, object=context.active_object):
                return bpy.ops.mesh.customdata_custom_splitnormals_clear('EXEC_DEFAULT', False)
        created = None
        try:
            created = mesh.attributes.new('custom_normal', 'FLOAT_VECTOR', 'CORNER')
            if not created or created.name != 'custom_normal':
                raise RuntimeError('Cannot create the custom_normal attribute')
            created.data.foreach_set('vector', vectors)
            mesh.update()
        except (RuntimeError, ValueError, TypeError, MemoryError) as error:
            if created is not None:
                mesh.attributes.remove(created)
                mesh.update()
            self.report({'ERROR'}, str(error))
            return {'CANCELLED'}
        return {'FINISHED'}


COMMAND_POLLS = {
    'normals.store_free': lambda context: _target(context, False) is not None,
    'normals.clear_free': lambda context: _target(context, True) is not None,
}
classes = (MESH_OT_axismeld_explicit_normals,)
