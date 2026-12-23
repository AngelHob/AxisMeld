# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native full/simple interior knots on a separate five- or seven-point NURBS."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty
from mathutils import Vector


def _state(context):
    obj = context.active_object
    view = context.space_data
    layer = context.view_layer
    collection = context.collection
    if (context.mode != 'OBJECT' or not obj or obj.type != 'CURVE' or obj.mode != 'OBJECT' or
            obj != layer.objects.active or tuple(context.selected_objects) != (obj,) or
            getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or view.use_local_collections or
            not view.show_object_select_curve or not context.scene.is_editable or not collection or
            collection != layer.active_layer_collection.collection or collection.hide_select or
            not layer.active_layer_collection.visible_get() or
            not obj.visible_get(view_layer=layer, viewport=view) or
            obj.hide_select or obj.parent or obj.constraints or obj.modifiers or obj.is_instancer or
            obj.animation_data or any(slot.link == 'OBJECT' for slot in obj.material_slots)):
        return None
    data = obj.data
    if (any(item.library or item.override_library or not item.is_editable
            for item in (collection, obj, data)) or data.animation_data or data.shape_keys or
            data.dimensions != '3D' or data.bevel_object or data.taper_object or data.extrude or
            data.bevel_depth or data.offset or len(data.splines) != 1):
        return None
    row = data.splines[0]
    if (row.type != 'NURBS' or row.hide or row.use_cyclic_u or not row.use_endpoint_u or
            row.point_count_v != 1 or (row.order_u, len(row.points)) not in ((3, 5), (4, 7))):
        return None
    if any(p.hide or not 1e-6 <= p.weight <= 1e6 or not all(map(isfinite, p.co)) for p in row.points):
        return None
    matrix = obj.matrix_world
    if not all(isfinite(x) for axis in matrix for x in axis) or not abs(matrix.determinant()) > 1e-10:
        return None
    i = row.order_u - 1
    a, b, c = (matrix @ Vector(row.points[j].co[:3]) for j in (i - 1, i, i + 1))
    left, right = b - a, c - b
    if (not min(left.length, right.length) > 1e-8 or
            not left.normalized().cross(right.normalized()).length > 1e-5):
        return None
    return (row.order_u, row.use_bezier_u, context.scene.session_uid, layer.as_pointer(),
            collection.session_uid, obj.session_uid, data.session_uid, obj.name,
            tuple(map(tuple, matrix)), tuple((tuple(p.co), p.weight, p.radius, p.tilt) for p in row.points))


def _create(op, context, hard):
    def prepare(data):
        # RNA rebuilds the endpoint-clamped knot vector on this data-block only.
        data.splines[0].use_bezier_u = hard

    return publish_copy(op, context, 'Hard Center CV' if hard else 'Simple Interior Knots', prepare)


def publish_copy(op, context, name, prepare, *, copy_render_visibility=False):
    source = context.active_object
    layer = context.view_layer
    data = result = None
    try:
        data = source.data.copy()
        data.use_fake_user = False
        prepare(data)
        result = bpy.data.objects.new(name, data)
        if copy_render_visibility:
            result.hide_render = source.hide_render
        result.rotation_mode = source.rotation_mode
        result.matrix_world = source.matrix_world
        context.collection.objects.link(result)
        layer.update()
        if (not result.visible_get(view_layer=layer, viewport=context.space_data) or
                any(abs(x - y) > 1e-5 * max(1.0, abs(y))
                    for a, b in zip(result.matrix_world, source.matrix_world) for x, y in zip(a, b))):
            raise ValueError('Cannot place the curve copy in this collection')
        result.select_set(True, view_layer=layer)
        if not result.select_get(view_layer=layer):
            raise ValueError('Cannot select the curve copy')
        layer.objects.active = result
        source.select_set(False, view_layer=layer)
    except Exception as error:
        try:
            if result is not None:
                bpy.data.objects.remove(result, do_unlink=True)
            if data is not None and not data.users:
                bpy.data.curves.remove(data)
            source.select_set(True, view_layer=layer)
            layer.objects.active = source
        except Exception:
            op.report({'WARNING'}, 'Curve cleanup incomplete. Undo this operation.')
            return {'FINISHED'}
        op.report({'WARNING'}, str(error))
        return {'CANCELLED'}
    return {'FINISHED'}


class CURVE_OT_axismeld_cv_hardness(bpy.types.Operator):
    bl_idname = 'curve.axismeld_cv_hardness'
    bl_label = 'Center CV Hardness on a Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(options={'HIDDEN', 'SKIP_SAVE'})
    hardness: EnumProperty(name='Center CV', options={'SKIP_SAVE'},
                           items=(('FULL', 'Full', 'Repeat the interior knot to the curve degree'),
                                  ('OFF', 'Off', 'Use uniform simple interior knots')))

    @classmethod
    def poll(cls, context):
        return _state(context) is not None

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        self._snapshot = _state(context)
        if not self._snapshot or not self._source:
            return {'CANCELLED'}
        self.hardness = 'OFF' if self._snapshot[1] else 'FULL'
        return context.window_manager.invoke_props_dialog(self, width=410)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        order = self._snapshot[0]
        self.layout.label(text=self._snapshot[7], translate=False, icon='CURVE_DATA')
        self.layout.label(text=_t(context, 'Center CV', '中央控制点') + f'  {order} / {2 * order - 1}',
                          translate=False)
        self.layout.prop(self, 'hardness', expand=True)
        self.layout.label(text='The copy changes shape. Control points and weights stay fixed.')
        if self._snapshot[1] == (self.hardness == 'FULL'):
            self.layout.label(text='Already set. No copy will be created.', icon='INFO')

    def execute(self, context):
        if not self.show_options:
            state = _state(context)
            if not state or state[1]:
                return {'CANCELLED'}
            return _create(self, context, True)
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            state = _state(bpy.context)
            if not state or self._snapshot != state:
                self.report({'WARNING'}, 'Curve or destination changed. Reopen the options.')
                return {'CANCELLED'}
            hard = self.hardness == 'FULL'
            if hard == state[1]:
                return {'CANCELLED'}
            return _create(self, bpy.context, hard)


def _can_harden(context):
    state = _state(context)
    return bool(state and not state[1])


COMMAND_POLLS = {
    'curve.cv_hardness': _can_harden,
    'curve.cv_hardness.options': CURVE_OT_axismeld_cv_hardness.poll,
}
classes = (CURVE_OT_axismeld_cv_hardness,)
