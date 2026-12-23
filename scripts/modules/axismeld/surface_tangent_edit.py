# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Choose one exact midpoint knot operation on a static NURBS surface copy."""

import bpy
from bpy.props import BoolProperty, EnumProperty


def _axes(context, smooth):
    obj = context.active_object
    if (not obj or obj.type != 'SURFACE' or context.mode != 'OBJECT' or not context.area or
            context.area.type != 'VIEW_3D' or not bpy.ops.curve.axismeld_surface_tangent_edit.poll() or
            obj.library or obj.override_library or obj.parent or obj.constraints or obj.modifiers or
            obj.animation_data or obj.is_instancer or obj.material_slots or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
        return ()
    data = obj.data
    if (data.library or data.override_library or data.shape_keys or data.animation_data or
            data.bevel_object or data.taper_object or len(data.splines) != 1):
        return ()
    row = data.splines[0]
    if (row.type != 'NURBS' or row.hide or row.use_cyclic_u or row.use_cyclic_v or
            not row.use_endpoint_u or not row.use_endpoint_v or
            not 2 <= row.point_count_u <= 64 or not 2 <= row.point_count_v <= 64):
        return ()
    count = 7 if smooth else 4
    result = []
    if (row.order_u == 4 and row.point_count_u == count and row.use_bezier_u == smooth
            and not row.use_bezier_v):
        result.append('U')
    if (row.order_v == 4 and row.point_count_v == count and row.use_bezier_v == smooth
            and not row.use_bezier_u):
        result.append('V')
    return tuple(result)


def _snapshot(context, smooth):
    axes = _axes(context, smooth)
    if not axes:
        return None
    obj = context.active_object
    row = obj.data.splines[0]
    return (axes, smooth, context.scene.session_uid, context.view_layer.as_pointer(),
            context.collection.session_uid, obj.session_uid, obj.data.session_uid,
            tuple(map(tuple, obj.matrix_world)), row.order_u, row.order_v,
            row.point_count_u, row.point_count_v,
            tuple((tuple(p.co), p.weight, p.radius, p.tilt, p.weight_softbody, p.hide)
                  for p in row.points))


class CURVE_OT_axismeld_surface_tangent_edit_options(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_tangent_edit_options'
    bl_label = 'Cubic Surface Midpoint Tangent Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    smooth: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    fixed: EnumProperty(items=(('U', 'U = 0.5', ''), ('V', 'V = 0.5', '')), options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(_axes(context, False) or _axes(context, True))

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        self._state = _snapshot(context, self.smooth)
        if not self._source or not self._state:
            return {'CANCELLED'}
        self.fixed = self._state[0][0]
        return context.window_manager.invoke_props_dialog(self, width=400)

    def draw(self, context):
        layout = self.layout
        layout.label(text='Remove the triple knot only if shape is preserved' if self.smooth else
                     'Insert a triple knot without changing the surface shape')
        row = layout.row(align=True)
        for axis in self._state[0]:
            row.prop_enum(self, 'fixed', axis)
        layout.label(text='Create a separate surface. Keep the original.')

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            state = _snapshot(bpy.context, self.smooth)
            if not state or self._state != state or self.fixed not in state[0]:
                self.report({'WARNING'}, 'Surface or destination changed. Reopen the command.')
                return {'CANCELLED'}
            return bpy.ops.curve.axismeld_surface_tangent_edit(
                'EXEC_DEFAULT', False, smooth=self.smooth, fixed_v=self.fixed == 'V')


COMMAND_POLLS = {
    'surface.break_tangent': lambda c: bool(_axes(c, False)),
    'surface.smooth_tangent': lambda c: bool(_axes(c, True)),
}
classes = (CURVE_OT_axismeld_surface_tangent_edit_options,)
