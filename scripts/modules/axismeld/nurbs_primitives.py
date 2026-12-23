# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Build editable NURBS primitives in one new object, without converting to meshes."""
from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty
from mathutils import Vector

from . import set_management, surface_loft

_NAMES = {
    'CONE': '圆锥', 'SQUARE': '方框', 'CUBE': '立方体', 'PLANE': '平面',
    'CYLINDER': '圆柱', 'CIRCLE': '圆', 'SPHERE': '球体', 'TORUS': '圆环',
}


INTERACTIVE = 'surface.primitive_interactive'
EXIT_AFTER = 'surface.primitive_exit'
SETTINGS = {INTERACTIVE: False, EXIT_AFTER: True}
PLACEMENT = {'surface.create_cube': 'CUBE', 'surface.create_cylinder': 'CYLINDER',
             'surface.create_cone': 'CONE', 'surface.create_sphere': 'SPHERE_UV',
             'surface.create_torus': 'TORUS',
             'surface.create_surface': 'PLANE', 'curve.create_nurbs_square': 'SQUARE',
             'curve.create_nurbs_circle': 'CIRCLE'}
PLANAR = frozenset({'PLANE', 'SQUARE', 'CIRCLE'})


def _maya(context):
    from bl_ui.space_axismeld_layout import is_maya
    from .commands import PRESET_NAME
    config = context.window_manager.keyconfigs.active
    return bool(context.mode == 'OBJECT' and context.window and context.region and
                context.region.type == 'WINDOW' and context.region_data and
                config and config.name == PRESET_NAME and is_maya(context) and
                not context.screen.show_fullscreen)


def placement(context, command):
    if not SETTINGS[INTERACTIVE] or command not in PLACEMENT or not _maya(context):
        return None
    if command in {'surface.create_sphere', 'surface.create_torus'} and context.preferences.edit.object_align == 'VIEW':
        return None
    return PLACEMENT[command]


def can_place(context, primitive):
    from .primitive_workflow import modal_state, placement_args
    state = modal_state(context)
    if state == 'BLOCKED' or ((primitive in PLANAR | {'TORUS'} or state == 'REPLACE') and
                              not placement_args(primitive)):
        return False
    return (available(context, 'SPHERE' if primitive == 'SPHERE_UV' else primitive) and
            bpy.ops.view3d.interactive_add.poll())


class CURVE_OT_axismeld_nurbs_workflow(bpy.types.Operator):
    bl_idname = 'curve.axismeld_nurbs_workflow'
    bl_label = 'NURBS Creation Workflow'
    bl_options = {'INTERNAL'}

    setting: EnumProperty(items=((INTERACTIVE, 'Interactive Creation', ''),
                                 (EXIT_AFTER, 'Exit On Completion', '')),
                          options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return _maya(context)

    def execute(self, context):
        if self.setting == EXIT_AFTER and not SETTINGS[INTERACTIVE]:
            return {'CANCELLED'}
        SETTINGS[self.setting] = not SETTINGS[self.setting]
        return {'FINISHED'}


def available(context, kind):
    view, col = context.space_data, context.collection
    if not (context.mode == 'OBJECT' and getattr(view, 'type', '') == 'VIEW_3D'
            and view.local_view is None and not view.use_local_collections and col
            and set_management.writable(context.scene) and set_management.writable(col)
            and not col.hide_select and not col.hide_viewport
            and (col == context.scene.collection or context.layer_collection.is_visible)):
        return False
    if kind in {'SQUARE', 'CIRCLE'}:
        return view.show_object_viewport_curve and view.show_object_select_curve
    return view.show_object_viewport_surf and view.show_object_select_surf


def _square(data, width, depth):
    corners = [Vector((x * width, y * depth, 0.0)) for x, y in
               ((-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5))]
    for start, end in zip(corners, corners[1:] + corners[:1]):
        edge = data.splines.new('NURBS')
        edge.points.add(3)
        edge.order_u = 4
        edge.use_endpoint_u = True
        for index, point in enumerate(edge.points):
            point.co[:3] = start.lerp(end, index / 3)
            point.weight = point.radius = 1.0
            point.select = True


def _patch(row, dimensions, axis, side):
    if (row.type != 'NURBS' or row.point_count_u != 4 or row.point_count_v != 4
            or row.order_u != 4 or row.order_v != 4 or row.use_cyclic_u or row.use_cyclic_v):
        raise ValueError('Unexpected native NURBS patch')
    row.use_endpoint_u = row.use_endpoint_v = True
    # Native surface tessellation emits V cross U. Reverse V on the opposite wall.
    for index, point in enumerate(row.points):
        v, u = divmod(index, 4)
        co = [0.0, 0.0, 0.0]
        co[axis] = side * 0.5
        co[(axis + 1) % 3] = (side or 1) * (v / 3 - 0.5)
        co[(axis + 2) % 3] = u / 3 - 0.5
        point.co[:3] = tuple(value * length for value, length in zip(co, dimensions))
        point.weight = 1.0
        point.select = True


def _tube(row, op):
    if (row.type != 'NURBS' or row.point_count_u != 8 or row.point_count_v != 2
            or row.order_u != 3 or row.order_v != 2 or not row.use_cyclic_u or row.use_cyclic_v):
        raise ValueError('Unexpected native NURBS cylinder')
    # Preserve the native rational weights, including the coincident cone tip.
    for point in row.points:
        x, y, z = point.co[:3]
        radius = 0.0 if op.kind == 'CONE' and z > 0 else op.radius
        point.co[:3] = (x * radius, y * radius, op.height * (0.5 if z > 0 else -0.5))


def _native_splines(context, obj, op):
    count = 6 if op.kind == 'CUBE' else 1
    tube = op.kind in {'CONE', 'CYLINDER'}
    add = (bpy.ops.curve.primitive_nurbs_circle_add if op.kind == 'CIRCLE' else
           bpy.ops.surface.primitive_nurbs_surface_sphere_add if op.kind == 'SPHERE' else
           bpy.ops.surface.primitive_nurbs_surface_torus_add if op.kind == 'TORUS' else
           bpy.ops.surface.primitive_nurbs_surface_cylinder_add if tube else
           bpy.ops.surface.primitive_nurbs_surface_surface_add)
    layer = context.view_layer
    if any(other != obj and other.type == obj.type and other.select_get(view_layer=layer)
           for other in layer.objects):
        raise ValueError('Another curve is selected' if op.kind == 'CIRCLE' else 'Another surface is selected')
    surface_loft._mode(obj, 'EDIT')
    for _ in range(count):
        if context.edit_object != obj or tuple(context.objects_in_mode) != (obj,):
            raise ValueError('Active curve changed' if op.kind == 'CIRCLE' else 'Active surface changed')
        if add('EXEC_DEFAULT', False, align='WORLD', location=(0, 0, 0),
               rotation=(0, 0, 0), radius=1.0) != {'FINISHED'}:
            raise ValueError('Cannot add native NURBS primitive')
    surface_loft._mode(obj, 'OBJECT')
    rows = obj.data.splines
    if len(rows) != count:
        raise ValueError('Unexpected NURBS spline count')
    if op.kind == 'CIRCLE':
        row = rows[0]
        if row.type != 'NURBS' or len(row.points) != 8 or row.order_u != 3 or not row.use_cyclic_u:
            raise ValueError('Unexpected native NURBS circle')
    elif op.kind == 'TORUS':
        row = rows[0]
        if (row.type != 'NURBS' or min(row.point_count_u, row.point_count_v) < 2
                or not row.use_cyclic_u or not row.use_cyclic_v):
            raise ValueError('Unexpected native NURBS torus')
    elif op.kind == 'SPHERE':
        if rows[0].type != 'NURBS' or min(rows[0].point_count_u, rows[0].point_count_v) < 2:
            raise ValueError('Unexpected native NURBS sphere')
    elif tube:
        _tube(rows[0], op)
    else:
        for i, row in enumerate(rows):
            axis, side = (i // 2, (-1, 1)[i % 2]) if count == 6 else (2, 0)
            _patch(row, (op.width, op.depth, op.height), axis, side)


def _create(context, op):
    if not available(context, op.kind):
        return {'CANCELLED'}
    placed = op.properties.is_property_set('placement_scale')
    location = tuple(op.placement_location if placed else context.scene.cursor.location)
    if placed:
        if (op.show_options or not _maya(context)
                or op.kind not in PLANAR | {'SPHERE', 'TORUS', 'CONE', 'CYLINDER', 'CUBE'}
                or (op.kind in PLANAR and op.placement_scale[2] != 1.0)
                or not op.properties.is_property_set('placement_location')
                or not op.properties.is_property_set('placement_rotation')
                or not all(map(isfinite, op.placement_rotation))
                or not all(isfinite(s) and s > 0.0 for s in op.placement_scale)
                or (op.kind in {'SPHERE', 'TORUS'} and context.preferences.edit.object_align == 'VIEW')):
            return {'CANCELLED'}
        op.width = op.depth = op.height = 2.0
        op.radius = 1.0
    if not all(map(isfinite, location)):
        return {'CANCELLED'}
    single = {
        'CIRCLE': bpy.ops.curve.primitive_nurbs_circle_add,
        'SPHERE': bpy.ops.surface.primitive_nurbs_surface_sphere_add,
        'TORUS': bpy.ops.surface.primitive_nurbs_surface_torus_add,
    }
    if op.kind in single and not placed:
        return single[op.kind]('EXEC_DEFAULT', False, align='WORLD', location=location,
                               rotation=(0, 0, 0), enter_editmode=False, radius=op.radius)

    layer = context.view_layer
    previous, active = tuple(context.selected_objects), layer.objects.active
    square = op.kind == 'SQUARE'
    object_type = 'CURVE' if op.kind in {'SQUARE', 'CIRCLE'} else 'SURFACE'
    data = obj = None
    try:
        data = bpy.data.curves.new('NURBS ' + op.kind.title(), object_type)
        data.dimensions = '3D'
        if square:
            _square(data, op.width, op.depth)
        obj = bpy.data.objects.new(data.name, data)
        context.collection.objects.link(obj)
        layer.update()
        if (tuple(obj.users_scene) != (context.scene,) or
                not obj.visible_get(view_layer=layer, viewport=context.space_data)):
            raise ValueError('Cannot use the destination collection')
        for item in previous:
            item.select_set(False, view_layer=layer)
        obj.select_set(True, view_layer=layer)
        layer.objects.active = obj
        if layer.objects.active != obj or not obj.select_get(view_layer=layer):
            raise ValueError('Cannot activate the new object')
        if obj.type != object_type:
            raise ValueError('Unexpected NURBS object type')
        if not square:
            _native_splines(context, obj, op)
        obj.location = location
        if placed:
            obj.rotation_euler = op.placement_rotation
            obj.scale = op.placement_scale
    except Exception as error:
        try:
            if obj is not None:
                if obj.mode == 'EDIT':
                    surface_loft._mode(obj, 'OBJECT')
                bpy.data.objects.remove(obj, do_unlink=True)
            if data is not None and not data.users:
                bpy.data.curves.remove(data)
            for item in previous:
                item.select_set(True, view_layer=layer)
            layer.objects.active = active
        except Exception as cleanup:
            op.report({'WARNING'}, f'NURBS cleanup incomplete, undo required: {cleanup}')
            return {'FINISHED'}
        op.report({'WARNING'}, str(error))
        return {'CANCELLED'}
    return {'FINISHED'}


class CURVE_OT_axismeld_nurbs_primitive(bpy.types.Operator):
    bl_idname = 'curve.axismeld_nurbs_primitive'
    bl_label = 'Create NURBS Primitive'
    bl_options = {'INTERNAL', 'UNDO'}

    kind: EnumProperty(items=tuple((name, name.title(), '') for name in _NAMES),
                       options={'HIDDEN', 'SKIP_SAVE'})
    show_options: BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})
    placement_location: FloatVectorProperty(size=3, options={'HIDDEN', 'SKIP_SAVE'})
    placement_rotation: FloatVectorProperty(size=3, options={'HIDDEN', 'SKIP_SAVE'})
    placement_scale: FloatVectorProperty(size=3, options={'HIDDEN', 'SKIP_SAVE'})
    radius: FloatProperty(default=1.0, min=0.001, max=10000, subtype='DISTANCE', options={'SKIP_SAVE'})
    width: FloatProperty(default=1.0, min=0.001, max=10000, subtype='DISTANCE', options={'SKIP_SAVE'})
    depth: FloatProperty(default=1.0, min=0.001, max=10000, subtype='DISTANCE', options={'SKIP_SAVE'})
    height: FloatProperty(default=1.0, min=0.001, max=10000, subtype='DISTANCE', options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and getattr(context.area, 'type', '') == 'VIEW_3D'

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        if not available(context, self.kind):
            return {'CANCELLED'}
        from . import menubar_runtime
        from bl_ui.space_axismeld_layout import _t
        self._token = menubar_runtime.source_token(context)
        self._destination = (self.kind, context.collection.session_uid, tuple(context.scene.cursor.location))
        if self.kind in {'CONE', 'CYLINDER'}:
            self.height = 2.0
        return context.window_manager.invoke_props_dialog(
            self, width=300, title='NURBS ' + _t(context, self.kind.title(), _NAMES[self.kind]),
            confirm_text=_t(context, 'Create', '创建'), translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        def field(key, text, zh):
            self.layout.prop(self, key, text=_t(context, text, zh), translate=False)
        if self.kind in {'SQUARE', 'CUBE', 'PLANE'}:
            field('width', 'Width', '宽度')
            field('depth', 'Depth', '深度')
        elif self.kind == 'TORUS':
            field('radius', 'Outer Radius', '外半径')
        else:
            field('radius', 'Radius', '半径')
        if self.kind in {'CUBE', 'CONE', 'CYLINDER'}:
            field('height', 'Height', '高度')

    def execute(self, context):
        if not self.show_options:
            if self.kind == 'CONE' and not self.properties.is_property_set('height'):
                self.height = 2.0
            return _create(context, self)
        from . import menubar_runtime
        source = menubar_runtime._from_token(context, getattr(self, '_token', None), True)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            current = bpy.context
            if (not available(current, self.kind) or self._destination !=
                    (self.kind, current.collection.session_uid, tuple(current.scene.cursor.location))):
                return {'CANCELLED'}
            return _create(current, self)
