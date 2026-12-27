# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Confirmed numeric extrusion using the native edit-mesh macros."""

from math import isfinite

import bmesh
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty

from . import edit_session, menubar_runtime
from .modeling_schema import NativeCall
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


_SETTINGS = {True: edit_session.Settings(), False: edit_session.Settings()}


def _settings(context):
    if context.mode == 'EDIT_MESH':
        mode = tuple(context.tool_settings.mesh_select_mode)
        if mode in {(False, False, True), (False, True, False)}:
            return _SETTINGS[mode[2]]
    return None


def saved_call(context):
    settings = _settings(context)
    if settings is not None and settings.values is not None:
        return NativeCall('mesh.axismeld_extrude_saved', ('EDIT_MESH',))
    return None


def _values(dialog):
    if dialog._faces and dialog.method == 'COMBINED':
        return dict(method=dialog.method, thickness=dialog.thickness, offset=dialog.offset,
                    divisions=dialog.divisions, keep_faces_together=dialog.keep_faces_together)
    values = dict(distance=dialog.distance)
    if dialog._faces:
        values['method'] = dialog.method
    if not dialog._faces or dialog.method == 'AXIS':
        values['axis'] = dialog.axis
    return values


def _plan(context, snapshot, values):
    _, axes, scale = snapshot
    faces = context.tool_settings.mesh_select_mode[2]
    method = values.get('method') if faces else 'AXIS'
    if _combined_only(context.edit_object) and method != 'COMBINED':
        raise ValueError(
            'Extrude faces along normals or a world axis. Boundary and loose edges use a world axis. '
            'For relative shape keys or a supported armature, use Face Extrusion (Offset and Divisions).')
    if method == 'COMBINED':
        if (not all(isfinite(values[k]) and abs(values[k]) <= 1e6 for k in ('thickness', 'offset')) or
                values['thickness'] == values['offset'] == 0.0 or not 1 <= values['divisions'] <= 64):
            raise ValueError('Set a nonzero thickness or offset.')
        return bpy.ops.mesh.axismeld_extrude_faces, {k: v for k, v in values.items() if k != 'method'}

    distance = values['distance']
    if not isfinite(distance) or not max(1e-8, scale * 2e-7) < abs(distance) <= 1e6:
        raise ValueError('Choose a nonzero distance large enough for this mesh.')
    options = dict(mirror=False, use_proportional_edit=False, snap=False)
    if method in {'REGION', 'INDIVIDUAL'}:
        op = (bpy.ops.mesh.extrude_faces_move if method == 'INDIVIDUAL' else
              bpy.ops.mesh.extrude_region_shrink_fatten)
        if bpy.ops.transform.shrink_fatten.poll():
            return op, dict(TRANSFORM_OT_shrink_fatten=dict(options, value=distance, use_even_offset=False))
    elif method == 'AXIS':
        index = 'XYZ'.index(values['axis'])
        if index not in axes:
            raise ValueError('This axis would produce a flat extrusion. Choose another axis.')
        op = bpy.ops.mesh.extrude_region_move if faces else bpy.ops.mesh.extrude_edges_move
        if bpy.ops.transform.translate.poll():
            delta = [0.0, 0.0, 0.0]
            delta[index] = distance
            return op, dict(TRANSFORM_OT_translate=dict(
                options, value=delta, orient_type='GLOBAL', use_automerge_and_split=False))
    raise ValueError('Selection changed. Reopen the options.')


def _run(operator, context, snapshot, values, operation):
    if not snapshot:
        operator.report({'WARNING'}, iface('Select a visible open face region, boundary edges or loose edges.'))
        return {'CANCELLED'}
    try:
        op, kwargs = _plan(context, snapshot, values)
    except ValueError as error:
        operator.report({'WARNING'}, iface(str(error)))
        return {'CANCELLED'}
    if not op.poll():
        return {'CANCELLED'}

    obj = context.edit_object
    mesh = obj.data
    # Combined extrusion preflights its staged edit internally. The macros have no such check.
    if ((operation == 'SAVE' or values.get('method') != 'COMBINED') and
            (mesh.shape_keys or obj.vertex_groups or obj.animation_data or mesh.animation_data)):
        if bpy.ops.mesh.axismeld_check_point_data('EXEC_DEFAULT', False) != {'FINISHED'}:
            return {'CANCELLED'}
    settings = _settings(context)
    if operation == 'SAVE':
        settings.remember(**values)
        return {'FINISHED'}

    old_count = len(bmesh.from_edit_mesh(mesh).faces)
    result = op('EXEC_DEFAULT', True, **kwargs)
    if result == {'FINISHED'} and operation == 'APPLY' and len(bmesh.from_edit_mesh(mesh).faces) > old_count:
        settings.remember(**values)
    return result


class MESH_OT_axismeld_extrude_saved(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_extrude_saved'
    bl_label = 'Extrude'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return saved_call(context) is not None and _available(context)

    def execute(self, context):
        settings = _settings(context)
        values = settings.values if settings is not None else None
        if values is None:
            return {'CANCELLED'}
        return _run(self, context, _snapshot(context), values, 'REPEAT')


class MESH_OT_axismeld_extrude_options(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_extrude_options'
    bl_label = 'Extrude Options'
    # The chosen native extrusion must own both undo and the adjustable last operation.
    bl_options = {'INTERNAL'}

    operation: edit_session.operation_property()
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
        _SETTINGS[self._faces].begin(self)
        self._combined_only = _combined_only(context.edit_object)
        if self._combined_only:
            self.method = 'COMBINED'
        if self._snapshot[1] and not self.properties.is_property_set('axis'):
            self.axis = 'XYZ'[self._snapshot[1][-1]]
        return context.window_manager.invoke_props_dialog(self, width=360)

    def draw(self, context):
        if edit_session.draw_actions(context, self.layout, self):
            return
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
            settings = _SETTINGS[self._faces]
            if not settings.current(self) or _snapshot(bpy.context) != self._snapshot:
                self.report({'WARNING'}, iface('Selection changed. Reopen the options.'))
                return {'CANCELLED'}
            if self.operation == 'RESET':
                settings.reset()
                return {'FINISHED'}
            return _run(self, bpy.context, self._snapshot, _values(self), self.operation)


COMMAND_POLLS = {'mesh.extrude_region.options': _available}
classes = (MESH_OT_axismeld_extrude_options, MESH_OT_axismeld_extrude_saved)
