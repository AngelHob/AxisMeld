# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed numeric extrusion using the native edit-mesh macros."""

from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty

from . import menubar_runtime
from .translations import iface


def _weight_armature(modifiers):
    if len(modifiers) != 1:
        return False
    armature = modifiers[0]
    return (armature.type == 'ARMATURE' and armature.object is not None and
            armature.use_vertex_groups and not armature.use_bone_envelopes and not armature.show_on_cage)


def _combined_only(obj):
    return obj.data.shape_keys is not None or bool(obj.modifiers)


def _available(context):
    obj = context.edit_object
    view = context.space_data
    ts = context.tool_settings
    if (context.mode != 'EDIT_MESH' or not obj or obj != context.active_object or
            getattr(view, 'type', '') != 'VIEW_3D' or
            (view.local_view is not None and view.axismeld_isolate_counts()) or
            tuple(context.objects_in_mode) != (obj,) or obj.library or obj.override_library or
            not obj.is_editable or ts.use_mesh_automerge):
        return False
    mesh = obj.data
    mode = tuple(ts.mesh_select_mode)
    keys = mesh.shape_keys
    if _combined_only(obj):
        if mode != (False, False, True) or (keys and not keys.use_relative):
            return False
        if obj.modifiers and not _weight_armature(obj.modifiers):
            return False
        if not bpy.ops.mesh.axismeld_extrude_faces.poll():
            return False
    matrix = obj.matrix_world.to_3x3()
    return (mesh.users == 1 and mesh.is_editable and not mesh.library and not mesh.override_library and
            not (mesh.use_mirror_x or mesh.use_mirror_y or mesh.use_mirror_z) and
            matrix.is_orthogonal and matrix.determinant() > 0 and
            0 < mesh.total_vert_sel <= 65536 and
            ((mode == (False, True, False) and mesh.total_edge_sel > 0) or
             (mode == (False, False, True) and mesh.total_face_sel > 0)))


def _snapshot(context):
    if not _available(context):
        return None
    obj = context.edit_object
    mesh = obj.data
    bm = bmesh.from_edit_mesh(mesh)
    faces = context.tool_settings.mesh_select_mode[2]
    verts = {v for v in bm.verts if v.select}
    edges = {e for e in bm.edges if e.select}
    caps = {f for f in bm.faces if f.select}
    if (not edges or {v for e in edges for v in e.verts} != verts or
            (faces and {e for f in caps for e in f.edges} != edges)):
        return None
    if any(v.hide or not all(map(isfinite, v.co)) or
           any(e.hide for e in v.link_edges) or any(f.hide for f in v.link_faces) for v in verts):
        return None
    if any(not e.calc_length() > 1e-8 or
           not (e.is_wire or e.is_boundary or (faces and e.is_manifold and e.is_contiguous))
           for e in edges):
        return None
    if any(not f.calc_area() > 1e-12 or not f.normal.length_squared > 0.99 for f in caps):
        return None

    boundary = edges
    if faces:
        boundary = {e for e in edges if sum(f.select for f in e.link_faces) == 1}
        # Every selected island needs a rim. Extruding a whole shell can just duplicate it.
        interior = caps.copy()
        pending = [f for e in boundary for f in e.link_faces if f.select]
        while pending:
            face = pending.pop()
            if face in interior:
                interior.remove(face)
                pending.extend(f for e in face.edges for f in e.link_faces if f in interior)
        if interior or any(not v.is_manifold for v in verts):
            return None
    if any(sum(e in boundary for e in v.link_edges) > 2 for v in verts):
        return None

    # Record actual edit elements without assigning BMesh indices. No geometry is held by the dialog.
    keys = mesh.shape_keys
    active = obj.active_shape_key if keys else None
    key_state = (keys.session_uid, obj.active_shape_key_index, active.as_pointer() if active else 0) if keys else None
    armature = obj.modifiers[0] if obj.modifiers else None
    rig = (armature.as_pointer(), armature.object.session_uid) if armature else None
    stamp = (context.view_layer.as_pointer(), obj.session_uid, mesh.session_uid, faces, key_state, rig,
             tuple(map(tuple, obj.matrix_world)), len(bm.verts), len(bm.edges), len(bm.faces),
             frozenset((hash(v), tuple(v.co)) for v in verts),
             frozenset((hash(e), tuple(map(hash, e.verts)), tuple(map(hash, e.link_faces))) for e in edges),
             frozenset((hash(f), tuple(map(hash, f.verts)), tuple(f.normal)) for f in caps))
    # Columns of the inverse rotation give the world axes in mesh space.
    axes = tuple(i for i, direction in enumerate(obj.matrix_world.to_3x3().row)
                 if all((e.verts[1].co - e.verts[0].co).normalized().cross(direction).length > 1e-5
                        for e in boundary)
                 and (not faces or all(abs(f.normal.dot(direction)) > 1e-5 for f in caps)))
    scale = max(abs(x) for v in verts for x in v.co)
    return stamp, axes, scale


class MESH_OT_axismeld_extrude_options(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_extrude_options'
    bl_label = 'Extrude Options'
    # The chosen native extrusion must own both undo and the adjustable last operation.
    bl_options = {'INTERNAL'}

    method: EnumProperty(name='Extrude', items=(
        ('REGION', 'Region Along Normals', ''),
        ('INDIVIDUAL', 'Individual Face Normals', ''),
        ('AXIS', 'Region Along World Axis', ''),
        ('COMBINED', 'Face Extrusion (Offset and Divisions)', ''),
    ), options={'SKIP_SAVE'})
    axis: EnumProperty(name='World Axis', items=(
        ('X', 'X', ''), ('Y', 'Y', ''), ('Z', 'Z', ''),
    ), default='Z', options={'SKIP_SAVE'})
    distance: FloatProperty(name='Distance', subtype='DISTANCE', default=0.1,
                            min=-1e6, max=1e6, precision=5, options={'SKIP_SAVE'})
    keep_faces_together: BoolProperty(name='Keep Faces Together', default=True, options={'SKIP_SAVE'})
    thickness: FloatProperty(name='Thickness', subtype='DISTANCE', default=0.1,
                             min=-1e6, max=1e6, precision=5, options={'SKIP_SAVE'})
    offset: FloatProperty(name='Offset', subtype='DISTANCE', default=0.0,
                          min=-1e6, max=1e6, precision=5, options={'SKIP_SAVE'})
    divisions: IntProperty(name='Divisions', min=1, max=64, default=1, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _available(context)

    def invoke(self, context, _event):
        self._source = menubar_runtime.source_token(context)
        self._snapshot = _snapshot(context)
        self._faces = context.tool_settings.mesh_select_mode[2]
        if not self._source or not self._snapshot or (not self._faces and not self._snapshot[1]):
            self.report({'WARNING'}, iface('Select a visible open face region, boundary edges or loose edges.'))
            return {'CANCELLED'}
        self._combined_only = _combined_only(context.edit_object)
        if self._combined_only:
            self.method = 'COMBINED'
        if self._snapshot[1]:
            self.axis = 'XYZ'[self._snapshot[1][-1]]
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        if self._faces:
            if self._combined_only:
                self.layout.label(text='Face Extrusion (Offset and Divisions)')
            else:
                self.layout.prop(self, 'method')
            if self.method == 'COMBINED':
                self.layout.prop(self, 'keep_faces_together')
                self.layout.prop(self, 'thickness')
                self.layout.prop(self, 'offset')
                self.layout.prop(self, 'divisions')
                if not self.keep_faces_together and self.offset == 0.0:
                    self.layout.label(text='Adjacent faces can have coincident side walls.', icon='INFO')
                if self.thickness == self.offset == 0.0:
                    self.layout.label(text='Set a nonzero thickness or offset.', icon='ERROR')
                else:
                    self.layout.label(text='Positive offset insets, negative offset expands.')
                return
        if not self._faces or self.method == 'AXIS':
            self.layout.prop(self, 'axis', expand=True)
        self.layout.prop(self, 'distance')

    def execute(self, context):
        owner = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not owner:
            return {'CANCELLED'}
        self._source = ''
        with menubar_runtime._override(owner):
            if _snapshot(bpy.context) != self._snapshot:
                self.report({'WARNING'}, iface('Selection changed. Reopen the options.'))
                return {'CANCELLED'}
            # The other macros do not transfer shape offsets through the native topology map.
            if _combined_only(bpy.context.edit_object) and self.method != 'COMBINED':
                return {'CANCELLED'}
            if self._faces and self.method == 'COMBINED':
                if (not isfinite(self.thickness) or not isfinite(self.offset) or
                        self.thickness == self.offset == 0.0):
                    self.report({'WARNING'}, iface('Set a nonzero thickness or offset.'))
                    return {'CANCELLED'}
                op = bpy.ops.mesh.axismeld_extrude_faces
                if not op.poll():
                    return {'CANCELLED'}
                return op('EXEC_DEFAULT', True, thickness=self.thickness, offset=self.offset,
                          divisions=self.divisions, keep_faces_together=self.keep_faces_together)
            _, axes, scale = self._snapshot
            if not isfinite(self.distance) or abs(self.distance) <= max(1e-8, scale * 2e-7):
                self.report({'WARNING'}, iface('Choose a nonzero distance large enough for this mesh.'))
                return {'CANCELLED'}
            options = dict(mirror=False, use_proportional_edit=False, snap=False)
            if self._faces and self.method != 'AXIS':
                op = (bpy.ops.mesh.extrude_faces_move if self.method == 'INDIVIDUAL' else
                      bpy.ops.mesh.extrude_region_shrink_fatten)
                if not op.poll() or not bpy.ops.transform.shrink_fatten.poll():
                    return {'CANCELLED'}
                return op('EXEC_DEFAULT', True, TRANSFORM_OT_shrink_fatten=dict(
                    options, value=self.distance, use_even_offset=False))
            index = 'XYZ'.index(self.axis)
            if index not in axes:
                self.report({'WARNING'}, iface('This axis would produce a flat extrusion. Choose another axis.'))
                return {'CANCELLED'}
            op = bpy.ops.mesh.extrude_region_move if self._faces else bpy.ops.mesh.extrude_edges_move
            if not op.poll() or not bpy.ops.transform.translate.poll():
                return {'CANCELLED'}
            delta = [0.0, 0.0, 0.0]
            delta[index] = self.distance
            return op('EXEC_DEFAULT', True, TRANSFORM_OT_translate=dict(
                options, value=delta, orient_type='GLOBAL', use_automerge_and_split=False))


COMMAND_POLLS = {'mesh.extrude_region.options': _available}
classes = (MESH_OT_axismeld_extrude_options,)
