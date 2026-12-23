# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Connect a preselected run of opposite quad edges with native equal cuts."""
import bmesh
import bpy
from bpy.props import IntProperty

from . import connect_tool


def _text(context, en, zh):
    view = context.preferences.view
    return zh if view.use_translate_interface and view.language.startswith('zh') else en


def _eligible(context):
    obj = context.edit_object
    return bool(context.mode == 'EDIT_MESH' and obj and obj == context.active_object
                and getattr(context.space_data, 'type', '') == 'VIEW_3D' and not context.space_data.local_view
                and context.scene.is_editable and tuple(context.objects_in_mode) == (obj,)
                and tuple(context.tool_settings.mesh_select_mode) == (False, True, False)
                and obj.data.users == 1 and not obj.data.shape_keys
                and all(item.is_editable and not item.library and not item.override_library
                        for item in (obj, obj.data))
                and obj.data.total_edge_sel >= 2 and not obj.data.total_face_sel)


def _strip(context):
    if not _eligible(context):
        return None
    obj = context.edit_object
    bm = bmesh.from_edit_mesh(obj.data)
    if bm.select_mode != {'EDGE'}:
        return None
    selected = [e for e in bm.edges if e.select]
    if len(selected) < 2:
        return None
    adjacent = {e: set() for e in selected}
    for edge in selected:
        if (edge.hide or not (edge.is_boundary or edge.is_manifold)
                or any(v.hide for v in edge.verts)):
            return None
        for face in edge.link_faces:
            if face.hide or face.select:
                return None
            others = [e for e in face.edges if e != edge and e.select]
            if not others:
                continue  # A strip end also splits the neighboring face boundary.
            if len(face.verts) != 4 or len(others) != 1:
                return None
            other = others[0]
            if other in adjacent[edge] or any(v in other.verts for v in edge.verts):
                return None
            adjacent[edge].add(other)
    pending = [selected[0]]
    reached = set()
    while pending:
        edge = pending.pop()
        if edge not in reached:
            reached.add(edge)
            pending.extend(adjacent[edge] - reached)
    if len(reached) != len(selected):
        return None
    # Do not retain BM elements across the dialog, or assign mesh indices.
    snapshot = tuple((e.index, tuple((v.index, tuple(v.co)) for v in e.verts),
                      tuple((f.index, tuple(v.index for v in f.verts)) for f in e.link_faces))
                     for e in selected)
    return obj.session_uid, obj.data.session_uid, snapshot


class MESH_OT_axismeld_connect_edges(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_connect_edges'
    bl_label = 'Connect Selected Edges'
    bl_options = {'UNDO', 'INTERNAL'}

    cuts: IntProperty(name='Cuts', default=1, min=1, max=32, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _eligible(context)

    def invoke(self, context, event):
        self._strip = _strip(context)
        if not self._strip:
            self.report({'WARNING'}, _text(context, 'Select opposite edges along one visible quad strip',
                                           '请选择同一条可见四边面带上的对边'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=300, title=_text(context, 'Connect Selected Edges', '连接选中的边'))

    def draw(self, context):
        self.layout.prop(self, 'cuts', text=_text(context, 'Equal Cuts', '等分切线数'), translate=False)

    def execute(self, context):
        current = _strip(context)
        if not current or current != getattr(self, '_strip', current):
            return {'CANCELLED'}
        return bpy.ops.mesh.subdivide('EXEC_DEFAULT', False, number_cuts=self.cuts,
                                      ngon=True, smoothness=0.0, fractal=0.0)


classes = (MESH_OT_axismeld_connect_edges, *connect_tool.classes)
