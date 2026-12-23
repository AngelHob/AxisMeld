# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Set selected vertex normals using Blender's edit-mode normal tools."""

from hashlib import sha256
import math

import bmesh
import bpy
from bpy.props import EnumProperty, FloatVectorProperty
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


class MESH_OT_axismeld_set_vertex_normal(Operator):
    bl_idname = 'mesh.axismeld_set_vertex_normal'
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


def _linear(context):
    return tuple(tuple(row) for row in context.edit_object.matrix_world.to_3x3())


def _unit(direction, minimum=1e-4):
    length = math.hypot(*direction)
    if not math.isfinite(length) or length < minimum:
        return None
    return tuple(value / length for value in direction)


def _world_to_local(rows, direction):
    from mathutils import Matrix
    if not all(math.isfinite(value) for row in rows for value in row):
        return None
    norm = max(sum(map(abs, row)) for row in rows)
    if not norm:
        return None
    # Scaling the entire matrix leaves the final unit direction unchanged.
    linear = Matrix(tuple(tuple(value / norm for value in row) for row in rows))
    try:
        inverse = linear.inverted()
    except ValueError:
        return None
    if not all(sum(map(abs, row)) <= 1e6 for row in inverse):
        return None
    # World normal = inverse(A).T @ local normal, so use A.T for the reverse.
    return _unit(tuple(math.fsum(rows[i][j] / norm * direction[i] for i in range(3))
                       for j in range(3)), 1e-12)


class MESH_OT_axismeld_set_vertex_normal_options(Operator):
    bl_idname = 'mesh.axismeld_set_vertex_normal_options'
    bl_label = 'Set Vertex Normal Options'
    bl_options = {'INTERNAL', 'UNDO'}

    space: EnumProperty(items=(('LOCAL', 'Local', ''), ('WORLD', 'World', '')),
                        default='LOCAL', options={'SKIP_SAVE'})
    direction: FloatVectorProperty(
        name='Direction', size=3, subtype='XYZ', default=(1.0, 0.0, 0.0),
        min=-10000.0, max=10000.0, precision=4, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (MESH_OT_axismeld_set_vertex_normal.poll(context) and
                context.edit_object.data.total_vert_sel > 0)

    def invoke(self, context, event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        self._original = _targets(context)
        if not self._source or not self._original:
            self.report({'WARNING'}, _text(context, 'Select vertices with all incident faces visible',
                                           '请选择所有相邻面都可见的顶点'))
            return {'CANCELLED'}
        self._linear = _linear(context)
        return context.window_manager.invoke_props_dialog(
            self, width=340, title=_text(context, 'Set Vertex Normal Options', '设置顶点法线选项'),
            translate=False, confirm_text=_text(context, 'Set Normal', '设置法线'))

    def draw(self, context):
        row = self.layout.row(align=True)
        row.prop_enum(self, 'space', 'LOCAL', text=_text(context, 'Local', '局部'), translate=False)
        row.prop_enum(self, 'space', 'WORLD', text=_text(context, 'World', '世界'), translate=False)
        self.layout.prop(self, 'direction', text=_text(context, 'Direction', '方向'), translate=False)
        unit = _unit(self.direction)
        if unit:
            label = _text(context, 'Normalized', '归一化')
            self.layout.label(text=label + '  ' + ', '.join(f'{v:.4f}' for v in unit), translate=False)
        else:
            self.layout.label(text=_text(context, 'Invalid direction', '方向无效'), icon='ERROR', translate=False)

    def execute(self, context):
        from . import menubar_runtime
        unit = _unit(self.direction)
        if not unit:
            self.report({'WARNING'}, _text(context, 'Enter a finite direction of length at least 0.0001',
                                           '请输入长度至少为 0.0001 的有限方向向量'))
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if source:
            with menubar_runtime._override(source):
                ctx = bpy.context
                if (self.poll(ctx) and self._original == _targets(ctx) and
                        (self.space == 'LOCAL' or self._linear == _linear(ctx))):
                    if self.space == 'WORLD':
                        unit = _world_to_local(self._linear, unit)
                        if not unit:
                            self.report({'WARNING'}, _text(context, 'Singular or unstable world transform',
                                                           '世界变换不可逆或数值不稳定'))
                            return {'CANCELLED'}
                    return bpy.ops.mesh.axismeld_set_vertex_normal('EXEC_DEFAULT', False, direction=unit)
        self.report({'WARNING'}, _text(context, 'View, selection or transform changed. Confirm again.',
                                       '视图、选择或变换已变化，请重新确认。'))
        return {'CANCELLED'}


classes = (MESH_OT_axismeld_set_vertex_normal, MESH_OT_axismeld_set_vertex_normal_options)
