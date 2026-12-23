# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bridge only two selected closed ends. The native operator stages cap removal."""

import bmesh
import bpy
from bpy.props import BoolProperty, IntProperty

from .cleanup_selection import _text


def _eligible(context):
    obj = context.edit_object
    view = context.space_data
    if (context.mode != 'EDIT_MESH' or not obj or obj != context.active_object or
            getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            tuple(context.objects_in_mode) != (obj,) or obj.modifiers or
            tuple(context.tool_settings.mesh_select_mode) != (False, False, True) or
            context.tool_settings.use_mesh_automerge or not obj.is_editable or obj.override_library):
        return False
    mesh = obj.data
    return (mesh.users == 1 and mesh.is_editable and not mesh.override_library and not mesh.shape_keys and
            not (mesh.use_mirror_x or mesh.use_mirror_y or mesh.use_mirror_z) and
            mesh.total_face_sel == 2 and mesh.total_edge_sel == mesh.total_vert_sel and
            6 <= mesh.total_vert_sel <= 128 and mesh.total_vert_sel % 2 == 0)


def _capture(context):
    if not _eligible(context):
        return None
    obj = context.edit_object
    bm = bmesh.from_edit_mesh(obj.data)
    faces = tuple((face, tuple((loop.vert, loop.edge, tuple(loop.vert.co)) for loop in face.loops))
                  for face in bm.faces if face.select and not face.hide)
    if len(faces) != 2 or len(faces[0][1]) != len(faces[1][1]):
        return None
    # Keep the owning Python wrapper alive with the borrowed cap handles until confirmation.
    return (context.window.as_pointer(), context.screen.session_uid, context.area.as_pointer(),
            context.space_data.as_pointer(), context.view_layer.as_pointer(), context.scene.session_uid,
            obj.session_uid, obj.data.session_uid, len(bm.verts), len(bm.edges), len(bm.faces), bm, faces)


class MESH_OT_axismeld_bridge_faces_options(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_bridge_faces_options'
    bl_label = 'Bridge Faces'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    cuts: IntProperty(default=0, min=0, max=32, options={'SKIP_SAVE'})
    twist: IntProperty(default=0, min=-32, max=32, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _eligible(context)

    def invoke(self, context, event):
        if not self.show_options:
            return self.execute(context)
        self._source = _capture(context)
        if not self._source:
            self.report({'WARNING'}, _text(context, 'Select two caps of equal edge count', '请选择边数相同的两个端面'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=410, title=_text(context, 'Bridge Faces Options', '桥接面选项'),
            confirm_text=_text(context, 'Bridge', '桥接'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.label(text=_text(context, 'Replace two facing convex caps · Linear',
                                '替换两个相向凸端面 · 线性桥接'), translate=False)
        layout.prop(self, 'cuts', text=_text(context, 'Intermediate Rings', '中间插环数'), translate=False)
        layout.prop(self, 'twist', text=_text(context, 'Pair Offset (Vertices)', '配对偏移（顶点数）'), translate=False)

    def execute(self, context):
        if self.show_options:
            previous = getattr(self, '_source', None)
            if (not previous or not all(face.is_valid for face, _ in previous[-1]) or
                    _capture(context) != previous):
                self.report({'WARNING'}, _text(context, 'Selected caps changed', '所选端面已变化'))
                return {'CANCELLED'}
            self._source = None
        if not _eligible(context):
            return {'CANCELLED'}
        return bpy.ops.mesh.axismeld_bridge_faces('EXEC_DEFAULT', False,
                                                  cuts=self.cuts if self.show_options else 0,
                                                  twist=self.twist if self.show_options else 0)


classes = (MESH_OT_axismeld_bridge_faces_options,)
