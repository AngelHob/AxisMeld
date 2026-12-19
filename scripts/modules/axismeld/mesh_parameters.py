# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Parameter boxes for native component commands, without modifying settings on invoke."""
from math import pi, radians

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty

from .mesh_parameter_entries import ALIASES, ENTRIES
from .normal_options import selection_signature
from .translations import iface


def _float(name, start, lo, hi, subtype='NONE'):
    return FloatProperty(name=name, default=start, min=lo, max=hi, subtype=subtype, options={'SKIP_SAVE'})


def _integer(name, start, lo, hi):
    return IntProperty(name=name, default=start, min=lo, max=hi, options={'SKIP_SAVE'})


def _switch(name, start=False):
    return BoolProperty(name=name, default=start, options={'SKIP_SAVE'})


def _snapshot(context, body):
    from . import modeling_adapter
    if (body not in ENTRIES or not modeling_adapter.available(context, body)[0] or
            (context.space_data.local_view is not None and context.space_data.axismeld_isolate_counts())):
        return None
    return selection_signature(context, body)


class AXISMELD_OT_mesh_parameters(bpy.types.Operator):
    bl_idname = 'axismeld.mesh_parameters'
    bl_label = 'Mesh Operation Options'
    bl_description = 'Adjust the native operation before applying it to selected mesh components'
    bl_options = {'INTERNAL', 'UNDO'}

    body: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    width: _float('Width', 0.1, 0.000001, 1e6, 'DISTANCE')
    segments: _integer('Segments', 1, 1, 100)
    profile: _float('Profile', 0.5, 0.0, 1.0, 'FACTOR')
    clamp_overlap: _switch('Clamp Overlap', True)
    harden_normals: _switch('Harden Normals')
    threshold: _float('Merge Distance', 0.0001, 0.0, 1e6, 'DISTANCE')
    use_centroid: _switch('Use Centroid')
    center_mode: EnumProperty(name='Center', items=(
        ('MEDIAN_WEIGHTED', 'Weighted Median', ''), ('MEDIAN', 'Median', ''),
        ('BOUNDS', 'Bounds', '')), options={'SKIP_SAVE'})
    offset: _float('Poke Offset', 0.0, -1000.0, 1000.0, 'DISTANCE')
    use_relative_offset: _switch('Relative Offset')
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
        for field in ENTRIES[self.body].fields:
            if field == 'custom_radius' and not self.use_custom_radius:
                continue
            if field == 'bridge_smoothness' and not self.bridge_cuts:
                continue
            layout.prop(self, field)

    def execute(self, context):
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source or not getattr(self, '_selection', None):
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            if _snapshot(bpy.context, self.body) != self._selection:
                self.report({'WARNING'}, iface('Selection changed. Reopen the options.'))
                return {'CANCELLED'}
            entry = ENTRIES[self.body]
            operation = getattr(bpy.ops.mesh, entry.operator)
            if not operation.poll():
                return {'CANCELLED'}
            values = {ALIASES.get(field, field): getattr(self, field) for field in entry.fields}
            if entry.operator == 'vertices_smooth' and not (self.xaxis or self.yaxis or self.zaxis):
                self.report({'WARNING'}, iface('Choose at least one axis'))
                return {'CANCELLED'}
            if entry.operator == 'bevel':
                values['affect'] = 'VERTICES' if self.body == 'mesh.bevel_vertices' else 'EDGES'
            return operation('EXEC_DEFAULT', False, **values)


classes = (AXISMELD_OT_mesh_parameters,)
