# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Set selected vertex normals using Blender's edit-mode normal tools."""

from hashlib import sha256
import math

import bmesh
import bpy
from bpy.props import FloatVectorProperty
from bpy.types import Operator


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _targets(context):
    obj = context.edit_object
    bm = bmesh.from_edit_mesh(obj.data)
    if bm.select_mode != {'VERT'}:
        return None
    view = context.space_data
    scope = None
    if view.local_view and hasattr(view, 'axismeld_isolate_faces'):
        indices = view.axismeld_isolate_faces()
        if indices:
            bm.faces.index_update()
            scope = set(indices)

    # PASTE in vertex mode writes every fan at the vertex, including hidden faces.
    selected = bytearray(len(bm.verts))
    for index, vert in enumerate(bm.verts):
        if not vert.select:
            continue
        faces = vert.link_faces
        if vert.hide or not faces or any(
                face.hide or (scope is not None and face.index not in scope) for face in faces):
            return None
        selected[index] = 1
    if not any(selected):
        return None
    return obj.session_uid, obj.data.session_uid, len(bm.faces), sha256(selected).digest()


class AXISMELD_OT_set_vertex_normal(Operator):
    bl_idname = 'axismeld.set_vertex_normal'
    bl_label = 'Set Vertex Normal'
    bl_options = {'REGISTER', 'UNDO'}

    direction: FloatVectorProperty(
        name='Local Direction', size=3, subtype='XYZ', default=(0.0, 0.0, 1.0),
        min=-10000.0, max=10000.0, precision=4, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        obj = context.edit_object
        return bool(
            context.mode == 'EDIT_MESH' and context.area and context.area.type == 'VIEW_3D' and
            context.scene.is_editable and obj and obj == context.active_object and
            obj.is_editable and obj.data.is_editable and obj.data.users == 1 and
            not obj.override_library and not obj.data.override_library and tuple(context.objects_in_mode) == (obj,) and
            tuple(context.tool_settings.mesh_select_mode) == (True, False, False) and
            bpy.ops.mesh.normals_tools.poll())

    def draw(self, context):
        self.layout.prop(self, 'direction', text=_text(context, 'Local Direction', '局部方向'),
                         translate=False)

    def invoke(self, context, _event):
        self._original = _targets(context)
        if self._original is None:
            return self._invalid(context)
        if not self.properties.is_property_set('direction'):
            self.direction = (0.0, 0.0, 1.0)
        title = _text(context, 'Set Vertex Normal', '设置顶点法线')
        return context.window_manager.invoke_props_dialog(self, width=300, title=title, translate=False)

    def _invalid(self, context):
        self.report({'WARNING'}, _text(context, 'Reselect vertices with all incident faces visible',
                                       '请重新选择顶点，确保所有相邻面都可见'))
        return {'CANCELLED'}

    def execute(self, context):
        if not self.properties.is_property_set('direction'):
            return {'CANCELLED'}
        length = math.hypot(*self.direction)
        if not math.isfinite(length) or length < 1e-4:
            self.report({'WARNING'}, _text(context, 'Enter a finite direction of length at least 0.0001',
                                           '请输入长度至少为 0.0001 的有限方向向量'))
            return {'CANCELLED'}
        current = _targets(context) if type(self).poll(context) else None
        if current is None or current != getattr(self, '_original', current):
            return self._invalid(context)
        settings = context.tool_settings
        saved = tuple(settings.normal_vector)
        try:
            settings.normal_vector = tuple(component / length for component in self.direction)
            return bpy.ops.mesh.normals_tools('EXEC_DEFAULT', False, mode='PASTE', absolute=False)
        finally:
            settings.normal_vector = saved


classes = (AXISMELD_OT_set_vertex_normal,)
