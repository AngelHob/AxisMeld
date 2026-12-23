# SPDX-License-Identifier: GPL-2.0-or-later
"""Independent clamped NURBS endpoint controlled by a native Hook."""
from math import isfinite

import bpy
from bpy.props import EnumProperty
from mathutils import Vector

from .translations import iface


def _curve(context):
    obj = context.active_object
    if (context.mode != 'OBJECT' or not context.area or context.area.type != 'VIEW_3D'
            or context.space_data.local_view or not context.space_data.show_object_viewport_empty
            or not context.space_data.show_object_select_empty
            or not obj or obj.type != 'CURVE' or obj.mode != 'OBJECT'
            or obj != context.view_layer.objects.active or tuple(context.selected_objects) != (obj,)
            or not context.collection or not context.collection.is_editable or not context.scene.is_editable
            or not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)
            or obj.instance_type != 'NONE' or obj.parent or obj.modifiers or obj.constraints):
        return None
    data = obj.data
    if (any(not item.is_editable or item.library or item.override_library or item.animation_data
            for item in (obj, data)) or data.shape_keys or data.dimensions != '3D'
            or data.bevel_object or data.taper_object or data.bevel_depth or data.extrude or data.offset
            or len(data.splines) != 1 or any(slot.link == 'OBJECT' for slot in obj.material_slots)):
        return None
    row = data.splines[0]
    if (row.type != 'NURBS' or row.hide or row.use_cyclic_u or not row.use_endpoint_u
            or row.use_bezier_u or not 2 <= row.order_u <= len(row.points)):
        return None
    return obj


def _identity(context, obj):
    row = obj.data.splines[0]
    matrix = obj.matrix_world
    det = matrix.to_3x3().determinant()
    if not det or not isfinite(det) or not all(isfinite(x) for axis in matrix for x in axis):
        return None
    if any(p.hide or not all(map(isfinite, p.co)) or not isfinite(p.weight) or p.weight <= 0
           for p in row.points):
        return None
    return (context.scene.session_uid, context.collection.session_uid, obj.session_uid,
            obj.data.session_uid, obj.name, matrix.copy(), len(row.points), row.order_u,
            (tuple(row.points[0].co), row.points[0].weight),
            (tuple(row.points[-1].co), row.points[-1].weight))


class CURVE_OT_axismeld_point_on_curve(bpy.types.Operator):
    bl_idname = 'curve.axismeld_point_on_curve'
    bl_label = 'Curve Endpoint Hook'
    bl_options = {'INTERNAL', 'UNDO'}

    endpoint: EnumProperty(
        name='Curve Endpoint', options={'SKIP_SAVE'},
        items=(('START', 'Start', ''), ('END', 'End', '')), default='START')

    @classmethod
    def poll(cls, context):
        return not bpy.app.background and _curve(context) is not None

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        obj = _curve(context)
        self._source = runtime.source_token(context)
        self._state = _identity(context, obj) if obj else None
        if not self._source or not self._state:
            self.report({'WARNING'}, 'Use an open clamped NURBS curve with visible points and positive weights')
            return {'CANCELLED'}
        self._name = obj.name
        return context.window_manager.invoke_props_dialog(self, width=390)

    def draw(self, _context):
        self.layout.label(text=self._name, icon='CURVE_DATA', translate=False)
        self.layout.prop(self, 'endpoint', expand=True)
        self.layout.label(text='Move the new Empty to shape a copy of the curve.', icon='INFO')
        self.layout.label(text='Only the chosen endpoint is bound to the Hook.')

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if source is None:
            return {'CANCELLED'}
        with runtime._override(source):
            obj = _curve(context)
            if not obj or _identity(context, obj) != self._state:
                self.report({'WARNING'}, 'Curve changed. Open Curve Endpoint Hook again.')
                return {'CANCELLED'}
            return self._create(context, obj)

    def _create(self, context, obj):
        layer = context.view_layer
        data = copy = control = None
        try:
            data = obj.data.copy()
            points = data.splines[0].points
            index = 0 if self.endpoint == 'START' else len(points) - 1
            co = Vector(points[index].co[:3])
            copy = bpy.data.objects.new(obj.name + ' Hook', data)
            copy.matrix_world = obj.matrix_world
            control = bpy.data.objects.new('Curve Endpoint', None)
            control.location = obj.matrix_world @ co
            context.collection.objects.link(copy)
            context.collection.objects.link(control)
            layer.update()
            if not all(ob.visible_get(view_layer=layer, viewport=context.space_data)
                       for ob in (copy, control)):
                raise RuntimeError('Cannot display the curve copy and controller in this collection')
            hook = copy.modifiers.new('Endpoint', 'HOOK')
            hook.object = control
            hook.center = co
            hook.vertex_indices_set((index,))
            hook.falloff_type = 'NONE'
            hook.strength = 1.0
            hook.matrix_inverse = control.matrix_world.inverted() @ copy.matrix_world
            control.select_set(True, view_layer=layer)
            layer.objects.active = control
            if not control.select_get(view_layer=layer) or layer.objects.active != control:
                raise RuntimeError('Cannot select the endpoint controller')
            obj.select_set(False, view_layer=layer)
        except Exception as error:
            try:
                for item in (copy, control):
                    if item is not None:
                        bpy.data.objects.remove(item, do_unlink=True)
                if data is not None and not data.users:
                    bpy.data.curves.remove(data)
                obj.select_set(True, view_layer=layer)
                layer.objects.active = obj
            except Exception as cleanup:
                self.report({'WARNING'}, f'Endpoint cleanup incomplete, undo required: {cleanup}')
                return {'FINISHED'}
            self.report({'WARNING'}, iface(str(error)))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (CURVE_OT_axismeld_point_on_curve,)
