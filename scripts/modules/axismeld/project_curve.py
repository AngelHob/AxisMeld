# SPDX-License-Identifier: GPL-2.0-or-later
"""Project a legacy curve's evaluated samples with an editable Shrinkwrap."""
from math import isfinite

import bpy
from bpy.props import EnumProperty

from .translations import iface


def _pair(context):
    if (context.mode != 'OBJECT' or not context.area or context.area.type != 'VIEW_3D'
            or context.space_data.local_view or not context.scene.is_editable
            or not context.collection or not context.collection.is_editable):
        return None
    selected = context.selected_objects
    if (len(selected) != 2 or {ob.type for ob in selected} != {'CURVE', 'MESH'}
            or context.view_layer.objects.active not in selected):
        return None
    for obj in selected:
        if (obj.mode != 'OBJECT' or obj.instance_type != 'NONE' or obj.parent or obj.constraints
                or obj.modifiers or obj.data.shape_keys
                or any(not x.is_editable or x.library or x.override_library or x.animation_data
                       for x in (obj, obj.data))
                or not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data)):
            return None
        matrix = obj.matrix_world
        det = matrix.to_3x3().determinant()
        if not det or not isfinite(det) or not all(isfinite(v) for row in matrix for v in row):
            return None
    curve, target = sorted(selected, key=lambda ob: ob.type)
    data = curve.data
    if (not target.data.polygons or data.dimensions != '3D' or len(data.splines) != 1
            or data.bevel_object or data.bevel_depth or data.taper_object or data.offset or data.extrude
            or any(slot.link == 'OBJECT' for slot in curve.material_slots)):
        return None
    spline = data.splines[0]
    count = len(spline.bezier_points if spline.type == 'BEZIER' else spline.points)
    if spline.hide or count < 2 or (spline.type == 'NURBS' and spline.order_u > count):
        return None
    return curve, target


def _identity(context, curve, target):
    return tuple(item.session_uid for item in (context.scene, context.collection,
                                               context.view_layer.objects.active, curve,
                                               curve.data, target, target.data))


class CURVE_OT_axismeld_project_curve(bpy.types.Operator):
    bl_idname = 'curve.axismeld_project_curve'
    bl_label = 'Curve Shrinkwrap Projection'
    bl_options = {'INTERNAL', 'UNDO'}

    direction: EnumProperty(
        name='Curve Local Direction',
        items=(('POS_X', '+X', ''), ('NEG_X', '-X', ''),
               ('POS_Y', '+Y', ''), ('NEG_Y', '-Y', ''),
               ('POS_Z', '+Z', ''), ('NEG_Z', '-Z', '')),
        default='NEG_Z', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return not bpy.app.background and _pair(context) is not None

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        pair = _pair(context)
        self._source = runtime.source_token(context)
        if not pair or not self._source:
            return {'CANCELLED'}
        self._ids = _identity(context, *pair)
        self._names = tuple(obj.name for obj in pair)
        return context.window_manager.invoke_props_dialog(self, width=410)

    def draw(self, _context):
        curve, mesh = self._names
        self.layout.label(text=curve, icon='CURVE_DATA', translate=False)
        self.layout.label(text=mesh, icon='MESH_DATA', translate=False)
        self.layout.prop(self, 'direction')
        self.layout.label(text='Projects evaluated samples on a new curve copy.', icon='INFO')
        self.layout.label(text='Missed samples stay in place. Segments may leave the surface.')

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if source is None:
            return {'CANCELLED'}
        with runtime._override(source):
            pair = _pair(context)
            if (not pair or _identity(context, *pair) != self._ids
                    or tuple(obj.name for obj in pair) != self._names):
                self.report({'WARNING'}, 'Curve or target changed. Open Curve Shrinkwrap Projection again.')
                return {'CANCELLED'}
            return self._create(context, *pair)

    def _create(self, context, curve, target):
        layer = context.view_layer
        active = layer.objects.active
        data = result = None
        try:
            data = curve.data.copy()
            result = bpy.data.objects.new(curve.name + ' Projection', data)
            result.matrix_world = curve.matrix_world
            mod = result.modifiers.new('Projection', 'SHRINKWRAP')
            mod.wrap_method = 'PROJECT'
            mod.wrap_mode = 'ON_SURFACE'
            mod.use_apply_on_spline = False
            mod.use_project_x = self.direction.endswith('X')
            mod.use_project_y = self.direction.endswith('Y')
            mod.use_project_z = self.direction.endswith('Z')
            mod.use_positive_direction = self.direction.startswith('POS')
            mod.use_negative_direction = not mod.use_positive_direction
            mod.offset = 0.0
            mod.target = target
            context.collection.objects.link(result)
            layer.update()
            if not result.visible_get(view_layer=layer, viewport=context.space_data):
                raise RuntimeError('Cannot display the projected curve in this collection')
            result.select_set(True, view_layer=layer)
            layer.objects.active = result
            if layer.objects.active != result or not result.select_get(view_layer=layer):
                raise RuntimeError('Cannot select the projected curve')
            curve.select_set(False, view_layer=layer)
            target.select_set(False, view_layer=layer)
        except Exception as error:
            try:
                if result is not None:
                    bpy.data.objects.remove(result, do_unlink=True)
                if data is not None and not data.users:
                    bpy.data.curves.remove(data)
                for obj in (curve, target):
                    obj.select_set(True, view_layer=layer)
                layer.objects.active = active
            except Exception as cleanup:
                self.report({'WARNING'}, f'Projection cleanup incomplete, undo required: {cleanup}')
                return {'FINISHED'}
            self.report({'WARNING'}, iface(str(error)))
            return {'CANCELLED'}
        return {'FINISHED'}


classes = (CURVE_OT_axismeld_project_curve,)
