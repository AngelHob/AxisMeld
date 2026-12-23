# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Cross-section fitting for a single existing quad strip. No topology changes."""

import bmesh
import bpy
from bpy.props import FloatProperty

from .translations import iface


def fit_points(bm, edges, strength=1.0):
    """Return a read-only plan for a visible quad strip."""
    return bmesh.axismeld_edge_flow(bm, tuple(edges), strength)


def source_stamp(context):
    """Augment the options dialog's selection signature with both rows of supports."""
    stamps = []
    for obj in context.objects_in_mode_unique_data:
        bm = bmesh.from_edit_mesh(obj.data)
        edges = tuple(edge for edge in bm.edges if edge.select)
        vertices = {v for edge in edges for v in edge.verts}
        near = vertices | {e.other_vert(v) for v in vertices for e in v.link_edges}
        around = near | {e.other_vert(v) for v in near for e in v.link_edges}
        faces = {face for pt in near for face in pt.link_faces}
        stamps.append((obj.data.session_uid, tuple(hash(edge) for edge in edges),
                       frozenset((hash(v), tuple(v.co)) for v in around),
                       frozenset(tuple(hash(v) for v in face.verts) for face in faces)))
    return tuple(stamps)


class MESH_OT_axismeld_edge_flow(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_edge_flow'
    bl_label = 'Edit Edge Flow'
    bl_description = 'Fit selected edges to the curvature across a regular quad strip'
    bl_options = {'UNDO', 'INTERNAL'}

    flow_strength: FloatProperty(name='Flow Strength', subtype='FACTOR', default=1.0,
                                 min=0.0, max=1.0, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        obj = context.edit_object
        view = context.space_data
        return bool(context.mode == 'EDIT_MESH' and getattr(view, 'type', '') == 'VIEW_3D'
                    and obj and obj == context.active_object and tuple(context.objects_in_mode) == (obj,)
                    and context.scene.is_editable and obj.data.users == 1 and not obj.data.shape_keys
                    and all(x.is_editable and not x.library and not x.override_library for x in (obj, obj.data))
                    and tuple(context.tool_settings.mesh_select_mode) == (False, True, False)
                    and obj.data.total_edge_sel >= 2 and not obj.data.total_face_sel
                    and not (view.local_view is not None and view.axismeld_isolate_counts()))

    def execute(self, context):
        mesh = context.edit_object.data
        bm = bmesh.from_edit_mesh(mesh)
        try:
            targets = fit_points(bm, (e for e in bm.edges if e.select), self.flow_strength)
        except ValueError as exc:
            self.report({'WARNING'}, iface(str(exc)))
            return {'CANCELLED'}
        original = {v: v.co.copy() for v in targets}
        if all(original[v] == co for v, co in targets.items()):
            self.report({'INFO'}, iface('No edge flow adjustment needed'))
            return {'CANCELLED'}

        def apply(points):
            for v, co in points.items():
                v.co = co
            bm.normal_update()
            bmesh.update_edit_mesh(mesh, loop_triangles=True, destructive=False)

        try:
            apply(targets)
        except (RuntimeError, ValueError, ReferenceError) as exc:
            apply(original)
            self.report({'WARNING'}, str(exc))
            return {'CANCELLED'}
        return {'FINISHED'}
