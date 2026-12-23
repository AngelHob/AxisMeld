# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Round sweep on a separate editable 3D curve."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, FloatProperty, IntProperty

from . import curve_hardness, curve_shape_options
from .custom_axis import text


def _allowed(context):
    if not curve_shape_options._geometry(context, False, tube=True):
        return False
    obj, layer, view = context.active_object, context.view_layer, context.space_data
    data, collection = obj.data, context.collection
    if (obj.mode != 'OBJECT' or obj != layer.objects.active or obj.hide_select or
            view.use_local_collections or not view.show_object_select_curve or
            not context.scene.is_editable or not collection or not collection.is_editable or
            collection.library or collection.override_library or collection.hide_select or
            collection != layer.active_layer_collection.collection or
            not layer.active_layer_collection.visible_get() or data.offset or
            data.bevel_factor_start != 0 or data.bevel_factor_end != 1 or
            any(slot.link == 'OBJECT' for slot in obj.material_slots)):
        return False
    row = data.splines[0]
    if (row.point_count_v != 1 or (row.use_cyclic_u and row.point_count_u < 3) or
            (row.type == 'NURBS' and not 2 <= row.order_u <= row.point_count_u)):
        return False
    steps = 1 if row.type == 'POLY' else max(1, data.resolution_u, row.resolution_u, data.render_resolution_u)
    return row.point_count_u * steps * 20 <= 1_000_000


def _state(context):
    if not _allowed(context):
        return None
    obj = context.active_object
    matrix = obj.matrix_world
    if not all(isfinite(x) for axis in matrix for x in axis) or not abs(matrix.determinant()) > 1e-10:
        return None
    data = obj.data
    row = data.splines[0]
    bezier = row.type == 'BEZIER'
    points = row.bezier_points if bezier else row.points
    first = previous = None
    for point in points:
        xyz = tuple(point.co[:3])
        if (point.hide or not all(map(isfinite, (*xyz, point.tilt))) or not 0 < point.radius <= 1e6 or
                (bezier and not all(map(isfinite, (*point.handle_left, *point.handle_right)))) or
                (row.type == 'NURBS' and not 1e-6 <= point.weight <= 1e6) or xyz == previous):
            return None
        if first is None:
            first = xyz
        previous = xyz
    if first is None or (row.use_cyclic_u and first == previous):
        return None
    return (context.scene.session_uid, context.view_layer.as_pointer(), obj.hide_render, data.twist_mode,
            data.resolution_u, data.render_resolution_u, curve_shape_options._stamp(context, 'TUBE'))


class CURVE_OT_axismeld_sweep_curve(bpy.types.Operator):
    bl_idname = 'curve.axismeld_sweep_curve'
    bl_label = 'Sweep Tube (Curve Copy)'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    radius: FloatProperty(name='Radius', subtype='DISTANCE', min=0.00001, max=10000,
                          default=0.15, precision=5, options={'SKIP_SAVE'})
    resolution: IntProperty(name='Bevel Resolution', min=0, max=8, default=3, options={'SKIP_SAVE'})
    caps: BoolProperty(name='Fill Caps', default=False, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _allowed(context)

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        self._snapshot = _state(context)
        if not self._source or not self._snapshot:
            return {'CANCELLED'}
        self._path = context.active_object.name
        self._open = not context.active_object.data.splines[0].use_cyclic_u
        return context.window_manager.invoke_props_dialog(self, width=400)

    def draw(self, context):
        layout = self.layout
        layout.label(text=self._path, icon='CURVE_DATA', translate=False)
        layout.label(text=text(context, 'Independent editable curve, no live link.',
                               '独立可编辑曲线，不跟随原路径。'), translate=False)
        layout.prop(self, 'radius', text=text(context, 'Local Radius', '局部半径'), translate=False)
        layout.prop(self, 'resolution', text=text(context, 'Bevel Resolution', '倒角分辨率'), translate=False)
        if self._open:
            layout.prop(self, 'caps', text=text(context, 'Fill Caps', '封闭两端'), translate=False)

    def execute(self, context):
        if not isfinite(self.radius) or self.radius <= 0:
            return {'CANCELLED'}

        def prepare(data):
            data.bevel_mode = 'ROUND'
            data.fill_mode = 'FULL'
            data.bevel_depth = self.radius
            data.bevel_resolution = self.resolution
            data.use_fill_caps = self.caps and not data.splines[0].use_cyclic_u

        if not self.show_options:
            if not _state(context):
                return {'CANCELLED'}
            return curve_hardness.publish_copy(self, context, 'Sweep Tube', prepare, copy_render_visibility=True)
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            if self._snapshot != _state(bpy.context):
                self.report({'WARNING'}, text(context, 'Curve or destination changed', '曲线或目标集合已变化'))
                return {'CANCELLED'}
            return curve_hardness.publish_copy(self, bpy.context, 'Sweep Tube', prepare, copy_render_visibility=True)


COMMAND_POLLS = {'curve.sweep_copy': _allowed, 'curve.sweep_copy.options': _allowed}
classes = (CURVE_OT_axismeld_sweep_curve,)
