# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Parameter boxes for native component commands, without modifying settings on invoke."""
from math import pi, radians

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty

from . import edge_flow
from .mesh_parameter_entries import ALIASES, ENTRIES
from .normal_options import selection_signature
from .translations import iface


def _float(name, start, lo, hi, subtype='NONE'):
    return FloatProperty(name=name, default=start, min=lo, max=hi, subtype=subtype, options={'SKIP_SAVE'})


def _integer(name, start, lo, hi):
    return IntProperty(name=name, default=start, min=lo, max=hi, options={'SKIP_SAVE'})


def _switch(name, start=False):
    return BoolProperty(name=name, default=start, options={'SKIP_SAVE'})


def border_poll(context):
    return (bpy.ops.mesh.axismeld_merge_border_edges.poll() and
            tuple(context.objects_in_mode) == (context.edit_object,))


def _border_snapshot(context):
    import bmesh
    from math import hypot, isfinite

    if not border_poll(context):
        return None
    obj = context.edit_object
    bm = bmesh.from_edit_mesh(obj.data)
    matrix = obj.matrix_world.copy()
    linear = matrix.to_3x3()
    if not all(isfinite(x) for row in matrix for x in row) or not abs(linear.determinant()) > 1e-12:
        return None
    ends, stamps = [], []
    for edge in bm.edges:
        if not edge.select:
            continue
        if edge.hide or not edge.is_boundary or len(ends) == 2:
            return None
        loop, = edge.link_loops
        a, b = loop.vert, loop.link_loop_next.vert
        if (loop.face.hide or a.hide or b.hide or not a.is_manifold or not b.is_manifold or
                not all(isfinite(x) for x in (*a.co, *b.co))):
            return None
        ends.append((a, b))
        stamps.append((hash(edge), hash(loop.face), hash(a), hash(b), tuple(a.co), tuple(b.co)))
    if len(ends) != 2 or any(v in ends[1] for v in ends[0]):
        return None
    # Exactly the two directed pairs consumed by weld_edges. Never find a nearest substitute.
    (a, b), (c, d) = ends
    gaps = (a.co - d.co, b.co - c.co)
    distances = tuple((hypot(*v), hypot(*(linear @ v))) for v in gaps)
    if not all(isfinite(d) for pair in distances for d in pair):
        return None
    local, world = map(max, zip(*distances))
    return hash(bm), tuple(map(tuple, matrix)), tuple(stamps), local, world


def _snapshot(context, body):
    from . import modeling_adapter
    # The options can also run Blender's original Relax even when the strip fit is unavailable.
    gate = body + '.options' if body == 'mesh.edge_flow' else body
    if (body not in ENTRIES or not modeling_adapter.available(context, gate)[0] or
            (context.space_data.local_view is not None and context.space_data.axismeld_isolate_counts())):
        return None
    if body == 'mesh.edge_flow':
        selection = selection_signature(context, body)
        return (selection, edge_flow.source_stamp(context)) if selection else None
    if body == 'mesh.merge_border_edges':
        border = _border_snapshot(context)
        return (selection_signature(context, body), border) if border is not None else None
    return selection_signature(context, body)


class MESH_OT_axismeld_mesh_parameters(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_mesh_parameters'
    bl_label = 'Mesh Operation Options'
    bl_description = 'Adjust the native operation before applying it to selected mesh components'
    bl_options = {'INTERNAL', 'UNDO'}

    body: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    width: _float('Width', 0.1, 0.000001, 1e6, 'DISTANCE')
    segments: _integer('Segments', 1, 1, 100)
    profile: _float('Profile', 0.5, 0.0, 1.0, 'FACTOR')
    clamp_overlap: _switch('Clamp Overlap', True)
    harden_normals: _switch('Harden Normals')
    border_limit: FloatProperty(name='Maximum Endpoint Gap', default=0.0001, min=0.0, max=1e6,
                                subtype='DISTANCE', precision=6, options={'SKIP_SAVE'})
    world_space: _switch('Measure in World Space', True)
    threshold: _float('Merge Distance', 0.0001, 0.0, 1e6, 'DISTANCE')
    use_centroid: _switch('Use Centroid')
    center_mode: EnumProperty(name='Center', items=(
        ('MEDIAN_WEIGHTED', 'Weighted Median', ''), ('MEDIAN', 'Median', ''),
        ('BOUNDS', 'Bounds', '')), options={'SKIP_SAVE'})
    offset: _float('Poke Offset', 0.0, -1000.0, 1000.0, 'DISTANCE')
    use_relative_offset: _switch('Relative Offset')
    flow_method: EnumProperty(name='Method', items=(
        ('FIT', 'Edit Edge Flow', 'Fit across a regular quad strip'),
        ('RELAX', 'Relax Edge Loops', 'Smooth along the selected loops with Blender')),
        default='FIT', options={'SKIP_SAVE'})
    flow_strength: _float('Flow Strength', 1.0, 0.0, 1.0, 'FACTOR')
    iterations: _integer('Iterations', 1, 1, 25)
    even_spacing: _switch('Space Evenly', True)
    average_factor: _float('Smoothing', 0.5, 0.0001, 1.0, 'FACTOR')
    repeat: _integer('Repeat', 1, 1, 100)
    xaxis: _switch('X-Axis', True)
    yaxis: _switch('Y-Axis', True)
    zaxis: _switch('Z-Axis', True)
    factor: _float('Factor', 1.0, 0.0, 1.0, 'FACTOR')
    angle: _float('Rotation', 0.0, -2 * pi, 2 * pi, 'ANGLE')
    fit_method: EnumProperty(name='Method', items=(
        ('LEAST_SQUARE', 'Best Fit', ''), ('CONTRACT', 'Interior Fit', '')), options={'SKIP_SAVE'})
    use_custom_radius: _switch('Use Custom Radius')
    custom_radius: _float('Radius', 1.0, 0.000001, 1e6, 'DISTANCE')
    number_cuts: _integer('Number of Cuts', 1, 1, 100)
    smoothness: _float('Smoothness', 0.0, 0.0, 1.0, 'FACTOR')
    bridge_cuts: _integer('Number of Cuts', 0, 0, 100)
    twist_offset: _integer('Twist', 0, -1000, 1000)
    bridge_smoothness: _float('Smoothness', 1.0, 0.0, 2.0)
    face_threshold: _float('Max Face Angle', radians(40), 0.0, pi, 'ANGLE')
    shape_threshold: _float('Max Shape Angle', radians(40), 0.0, pi, 'ANGLE')
    materials: _switch('Compare Materials')
    sharp: _switch('Compare Sharp')
    seam: _switch('Compare Seam')
    uvs: _switch('Compare UVs')
    ratio: _float('Ratio', 0.5, 0.0001, 1.0, 'FACTOR')

    @classmethod
    def poll(cls, context):
        view = context.space_data
        return bool(context.mode == 'EDIT_MESH' and getattr(view, 'type', None) == 'VIEW_3D'
                    and not (view.local_view is not None and view.axismeld_isolate_counts()))

    def invoke(self, context, _event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        self._selection = _snapshot(context, self.body)
        if not self._source or not self._selection:
            return {'CANCELLED'}
        if self.body == 'mesh.unsubdivide':
            self.iterations = 2
        if self.body == 'mesh.smooth_subdivide':
            self.smoothness = 1.0
        return context.window_manager.invoke_props_dialog(
            self, width=330, title=iface(ENTRIES[self.body].title), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        if self.body == 'mesh.edge_flow':
            layout.prop(self, 'flow_method')
            if self.flow_method == 'RELAX':
                layout.prop(self, 'iterations')
                layout.prop(self, 'even_spacing')
                return
            if not bpy.ops.mesh.axismeld_edge_flow.poll():
                layout.label(text=iface('Use edge mode on one unshared mesh without shape keys'), icon='INFO',
                             translate=False)
            else:
                layout.label(text=iface('Select one continuous edge loop in a visible regular quad strip'),
                             translate=False, icon='INFO')
        for field in ENTRIES[self.body].fields:
            if field == 'custom_radius' and not self.use_custom_radius:
                continue
            if field == 'bridge_smoothness' and not self.bridge_cuts:
                continue
            layout.prop(self, field)

        if self.body == 'mesh.merge_border_edges':
            gap = self._selection[1][-1 if self.world_space else -2]
            units = context.scene.unit_settings
            amount = (bpy.utils.units.to_string(units.system, 'LENGTH', gap * units.scale_length, precision=6)
                      if units.system != 'NONE' else f'{gap:.6g}')
            layout.label(text=iface('Larger Endpoint Gap') + '  ' + amount, translate=False,
                         icon='ERROR' if gap > self.border_limit else 'INFO')

    def execute(self, context):
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source or not getattr(self, '_selection', None):
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            if _snapshot(bpy.context, self.body) != self._selection:
                self.report({'WARNING'}, iface('Selection changed. Reopen the options.'))
                return {'CANCELLED'}
            if self.body == 'mesh.edge_flow' and self.flow_method == 'RELAX':
                if not bpy.ops.mesh.relax_edge_loops.poll():
                    return {'CANCELLED'}
                return bpy.ops.mesh.relax_edge_loops('EXEC_DEFAULT', False, iterations=self.iterations,
                                                     even_spacing=self.even_spacing)
            entry = ENTRIES[self.body]
            operation = getattr(bpy.ops.mesh, entry.operator)
            if not operation.poll():
                return {'CANCELLED'}
            if self.body == 'mesh.merge_border_edges':
                gap = self._selection[1][-1 if self.world_space else -2]
                if not gap <= self.border_limit:
                    self.report({'WARNING'}, iface('Endpoint gap exceeds the limit. Neither edge was merged.'))
                    return {'CANCELLED'}
                return operation('EXEC_DEFAULT', False)
            values = {ALIASES.get(field, field): getattr(self, field) for field in entry.fields}
            if entry.operator == 'vertices_smooth' and not (self.xaxis or self.yaxis or self.zaxis):
                self.report({'WARNING'}, iface('Choose at least one axis'))
                return {'CANCELLED'}
            if entry.operator == 'bevel':
                values['affect'] = 'VERTICES' if self.body == 'mesh.bevel_vertices' else 'EDGES'
            return operation('EXEC_DEFAULT', False, **values)


classes = (edge_flow.MESH_OT_axismeld_edge_flow, MESH_OT_axismeld_mesh_parameters)
