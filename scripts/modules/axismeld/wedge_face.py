# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirm a face-local, directed hinge before invoking the native edit transaction."""

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty

from .cleanup_selection import _text


def _source(context):
    obj = context.edit_object
    view = context.space_data
    if (context.mode != 'EDIT_MESH' or not obj or context.active_object != obj or
            getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            tuple(context.objects_in_mode) != (obj,) or obj.modifiers or
            tuple(context.tool_settings.mesh_select_mode) != (False, False, True) or
            context.tool_settings.use_mesh_automerge or not obj.is_editable or obj.override_library):
        return None
    mesh = obj.data
    if (mesh.users != 1 or not mesh.is_editable or mesh.override_library or mesh.shape_keys or
            mesh.use_mirror_x or mesh.use_mirror_y or mesh.use_mirror_z or
            (mesh.total_vert_sel, mesh.total_edge_sel, mesh.total_face_sel) != (4, 4, 1)):
        return None
    matrix = obj.matrix_world.to_3x3()
    lengths = [col.length for col in matrix.col]
    if (not matrix.is_orthogonal_axis_vectors or not matrix.determinant() > 0 or
            max(lengths) - min(lengths) > 1e-5 * max(lengths)):
        return None
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.scene.session_uid, context.view_layer.as_pointer(), view.as_pointer(),
            obj.session_uid, mesh.session_uid, tuple(map(tuple, obj.matrix_world)))


def _snapshot(context):
    source = _source(context)
    if not source:
        return None
    bm = bmesh.from_edit_mesh(context.edit_object.data)
    face = next((face for face in bm.faces if face.select), None)
    if not face or face.hide or len(face.verts) != 4 or not face.is_valid:
        return None
    # Local ordinal numbers do not rely on writable element indices.
    corners = tuple((loop.vert, loop.edge, tuple(loop.vert.co), loop.edge.calc_length())
                    for loop in face.loops)
    # The borrowed face and corner handles expire when the edit BMesh wrapper is freed.
    return source, (len(bm.verts), len(bm.edges), len(bm.faces)), face, corners, bm


class MESH_OT_axismeld_wedge_face_options(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_wedge_face_options'
    bl_label = 'Wedge Face'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    hinge: EnumProperty(items=(('0', '1', ''), ('1', '2', ''), ('2', '3', ''), ('3', '4', '')),
                        options={'SKIP_SAVE'})
    angle: FloatProperty(default=90.0, min=1.0, max=170.0, options={'SKIP_SAVE'})
    steps: IntProperty(default=4, min=1, max=10, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _source(context) is not None

    def invoke(self, context, event):
        self._original = _snapshot(context)
        if not self._original:
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=510, title=_text(context, 'Wedge Face', '楔形面'),
            confirm_text=_text(context, 'Extrude', '挤出'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=_text(context, 'Pivot edge · Local endpoints and length',
                                '枢轴边 · 局部端点坐标与长度'), translate=False)
        corners = self._original[3]
        for index, (_, _, start, length) in enumerate(corners):
            end = corners[(index + 1) % 4][2]
            a, b = (', '.join(f'{x:.5g}' for x in p) for p in (start, end))
            row = layout.row(align=True)
            row.prop_enum(self, 'hinge', str(index))
            row.label(text=f'({a}) → ({b})   ·   {length:.5g}', translate=False)
        if self.show_options:
            layout.prop(self, 'angle', text=_text(context, 'Outward Arc (°)', '向外弧角 (°)'), translate=False)
            layout.prop(self, 'steps', text=_text(context, 'Divisions', '分段'), translate=False)
        else:
            layout.label(text=_text(context, 'Outward 90° · 4 divisions', '向外 90° · 4 段'), translate=False)

    def execute(self, context):
        original = getattr(self, '_original', None)
        if not original or not original[2].is_valid or _snapshot(context) != original:
            self.report({'WARNING'}, _text(context, 'View or selected face changed', '视图或所选面已变化'))
            return {'CANCELLED'}
        self._original = None
        return bpy.ops.mesh.axismeld_wedge_face(
            'EXEC_DEFAULT', False, hinge=int(self.hinge), degrees=self.angle if self.show_options else 90.0,
            steps=self.steps if self.show_options else 4)


classes = (MESH_OT_axismeld_wedge_face_options,)
