# SPDX-License-Identifier: GPL-2.0-or-later
# SPDX-FileCopyrightText: 2026 AxisMeld Authors
"""Confirmed curve output settings. Existing geometry builders own publication and cleanup."""

from math import isfinite

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty

from . import curve_intersections, surface_boundary, surface_loft, surface_planar
from .custom_axis import text

_TITLES = {
    'LOFT': ('Linear Loft', '线性放样'),
    'BOUNDARY': ('Four-Curve Boundary', '四曲线边界曲面'),
    'PLANAR': ('Planar Polygon', '平面多边形'),
    'MARK': ('Mark Intersection', '标记交点'),
    'CUT': ('Cut Curve Copies', '切割曲线副本'),
    'OFFSET': ('2D Curve Geometry Offset', '二维曲线几何偏移'),
    'SWEEP': ('Sweep Selected Curve Profile', '沿路径扫掠所选截面'),
}


def _geometry(context, sweep, *, tube=False):
    obj, view = context.active_object, context.space_data
    if (context.mode != 'OBJECT' or not obj or getattr(view, 'type', '') != 'VIEW_3D' or view.local_view or
            obj not in context.selected_objects or len(context.selected_objects) != (2 if sweep else 1)):
        return None
    sources = (obj, *(o for o in context.selected_objects if o != obj))
    for item in sources:
        if (item.type != 'CURVE' or item.parent or item.constraints or item.modifiers or item.is_instancer or
                not item.visible_get(view_layer=context.view_layer, viewport=view) or
                any(not x.is_editable or x.library or x.override_library or x.animation_data
                    for x in (item, item.data))):
            return None
        data = item.data
        if (data.shape_keys or data.bevel_depth or data.extrude or data.taper_object or
                len(data.splines) != 1 or data.splines[0].hide or not 2 <= data.splines[0].point_count_u <= 8192):
            return None
    path = obj.data
    if path.users != 1 or len(obj.users_scene) != 1:
        return None
    if not sweep:
        return sources if path.dimensions == ('3D' if tube else '2D') and not path.bevel_object else None
    profile = sources[1].data
    if (path.dimensions != '3D' or path.bevel_object not in (None, sources[1]) or profile.bevel_object or
            path.splines[0].use_cyclic_u or not profile.splines[0].use_cyclic_u or
            profile.splines[0].point_count_u < 3 or not sources[1].scale.x or not sources[1].scale.y or
            path.bevel_factor_start != 0 or path.bevel_factor_end != 1):
        return None
    samples = 1
    for data in (path, profile):
        row = data.splines[0]
        samples *= row.point_count_u * (1 if row.type == 'POLY' else
                                        max(1, row.resolution_u, data.render_resolution_u))
    return sources if samples <= 1_000_000 else None


def _inputs(context, action):
    if action in {'LOFT', 'BOUNDARY'}:
        build = surface_loft._profiles if action == 'LOFT' else surface_boundary._boundary
        inputs = build(context)
        if (not inputs or any(obj.mode == 'EDIT' or (obj.type == 'SURFACE' and obj.select_get())
                              for obj in context.view_layer.objects)):
            return None
        return inputs[0]
    if action == 'PLANAR':
        source = surface_planar._source(context)
        return (source,) if source else None
    if action in {'CUT', 'MARK'}:
        return curve_intersections._sources(context, action == 'CUT')
    return _geometry(context, action == 'SWEEP', tube=action == 'TUBE')


def _stamp(context, action):
    sources = _inputs(context, action)
    if not sources or not context.collection:
        return None
    records = []
    for obj in sources:
        data = obj.data
        row = data.splines[0]
        if row.point_count_u > 8192:
            return None
        if row.type == 'BEZIER':
            points = tuple((tuple(p.co), tuple(p.handle_left), tuple(p.handle_right), p.radius, p.tilt, p.hide)
                           for p in row.bezier_points)
        else:
            points = tuple((tuple(p.co), p.weight, p.radius, p.tilt, p.hide) for p in row.points)
        records.append((obj.session_uid, obj.name, data.session_uid, tuple(map(tuple, obj.matrix_world)),
                        data.dimensions, data.offset, data.bevel_mode, data.use_fill_caps,
                        data.bevel_object.session_uid if data.bevel_object else 0,
                        row.type, row.order_u, row.use_cyclic_u, row.use_endpoint_u, row.use_bezier_u,
                        row.resolution_u, row.material_index, points,
                        tuple(slot.material.session_uid if slot.material else 0 for slot in obj.material_slots)))
    return (action, context.workspace.session_uid, context.space_data.as_pointer(), context.collection.session_uid,
            context.view_layer.active_layer_collection.as_pointer(), records)


def _apply_geometry(op, context):
    data = context.active_object.data
    if op.action == 'OFFSET':
        if not isfinite(op.distance) or data.offset == op.distance:
            return {'CANCELLED'}
        data.offset = op.distance
        return {'FINISHED'}
    _, profile = _geometry(context, True)
    previous = data.bevel_mode, data.bevel_object, data.use_fill_caps
    desired = 'OBJECT', profile, op.caps
    if previous == desired:
        return {'CANCELLED'}
    try:
        data.bevel_mode, data.bevel_object, data.use_fill_caps = desired
        if data.bevel_object != profile:
            raise ValueError('Cannot assign bevel profile')
    except (AttributeError, RuntimeError, TypeError, ValueError):
        data.bevel_object, data.use_fill_caps, data.bevel_mode = previous[1], previous[2], previous[0]
        raise
    return {'FINISHED'}


class CURVE_OT_axismeld_curve_shape_options(bpy.types.Operator):
    bl_idname = 'curve.axismeld_curve_shape_options'
    bl_label = 'Curve and Surface Options'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=tuple((k, label, '') for k, (label, _) in _TITLES.items()),
                         options={'HIDDEN', 'SKIP_SAVE'})
    resolution_u: IntProperty(default=12, min=1, max=1024, soft_max=64, options={'SKIP_SAVE'})
    resolution_v: IntProperty(default=12, min=1, max=1024, soft_max=64, options={'SKIP_SAVE'})
    reverse: BoolProperty(options={'SKIP_SAVE'})
    active_only: BoolProperty(options={'SKIP_SAVE'})
    marker: EnumProperty(items=(('PLAIN_AXES', 'Plain Axes', ''), ('SPHERE', 'Sphere', ''),
                                ('CUBE', 'Cube', '')), options={'SKIP_SAVE'})
    size: FloatProperty(default=1, min=.001, max=1000, subtype='DISTANCE', options={'SKIP_SAVE'})
    distance: FloatProperty(default=.15, soft_min=-1, soft_max=1, subtype='DISTANCE', options={'SKIP_SAVE'})
    caps: BoolProperty(options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        from . import menubar_runtime
        self._token = menubar_runtime.source_token(context)
        self._state = _stamp(context, self.action)
        if not self._token or not self._state:
            return {'CANCELLED'}
        obj = context.active_object
        row = obj.data.splines[0]
        self._active = obj.name
        self._poly = row.type == 'POLY'
        self._count = row.point_count_u
        if self.action == 'PLANAR':
            self.resolution_u = row.resolution_u
        elif self.action == 'SWEEP':
            self.caps = obj.data.use_fill_caps
            self._profile = next(item.name for item in context.selected_objects if item != obj)
        elif self.action == 'OFFSET' and obj.data.offset:
            self.distance = obj.data.offset
        return context.window_manager.invoke_props_dialog(
            self, width=400, title=text(context, *_TITLES[self.action]), translate=False)

    def draw(self, context):
        layout = self.layout

        def prop(key, en, zh):
            layout.prop(self, key, text=text(context, en, zh), translate=False)

        layout.label(text=self._active, icon='OUTLINER_OB_CURVE', translate=False)
        if self.action in {'LOFT', 'BOUNDARY'}:
            prop('resolution_u', 'Resolution U', 'U 分辨率')
            prop('resolution_v', 'Resolution V', 'V 分辨率')
            prop('reverse', 'Reverse V (Swap Output Rows)', '反转 V（交换输出控制行）')
        elif self.action == 'PLANAR':
            if not self._poly:
                prop('resolution_u', 'Boundary Resolution U', '边界 U 分辨率')
            prop('reverse', 'Flip Mesh Normals', '翻转网格法线')
        elif self.action == 'MARK':
            row = layout.row(align=True)
            for key, en, zh in (('PLAIN_AXES', 'Axes', '坐标轴'), ('SPHERE', 'Sphere', '球体'),
                                ('CUBE', 'Cube', '立方体')):
                row.prop_enum(self, 'marker', key, text=text(context, en, zh), translate=False)
            prop('size', 'Empty Display Size', '空物体显示大小')
        elif self.action == 'CUT':
            prop('active_only', 'Cut Only the Active Curve Copy', '仅切割活动曲线的副本')
            layout.label(text=text(context, 'Keep both originals.', '保留两条原曲线。'), translate=False)
        else:
            if self.action == 'OFFSET':
                prop('distance', 'Local Offset', '局部偏移')
            else:
                layout.label(text=text(context, 'Profile (Local XY)  ', '截面（局部 XY）  ') + self._profile,
                             translate=False)
                prop('caps', 'Fill Caps', '两端封口')
            layout.label(text=text(context, 'Changes the active curve in the viewport and render.',
                                   '直接修改活动曲线，影响视图和渲染。'), translate=False, icon='INFO')

    def execute(self, context):
        from . import menubar_runtime
        owner = menubar_runtime._from_token(context, getattr(self, '_token', ''), True)
        self._token = ''
        if not owner:
            return {'CANCELLED'}
        with menubar_runtime._override(owner):
            ctx = bpy.context
            if self._state != _stamp(ctx, self.action):
                self.report({'WARNING'}, text(ctx, 'Inputs changed. Reopen the options.',
                                              '输入已改变，请重新打开选项。'))
                return {'CANCELLED'}
            if self.action in {'LOFT', 'BOUNDARY'}:
                if 2 * self._count * self.resolution_u * self.resolution_v > 1_000_000:
                    self.report({'WARNING'}, text(ctx, 'Lower the output resolution.', '请降低输出分辨率。'))
                    return {'CANCELLED'}
                loft = self.action == 'LOFT'
                sources, order, rows = (surface_loft._profiles if loft else surface_boundary._boundary)(ctx)
                if self.reverse:
                    rows = rows[::-1]
                return surface_loft.build_rows(self, ctx, (sources, order, rows),
                                               'Linear Loft' if loft else 'Four-Curve Boundary',
                                               resolution=(self.resolution_u, self.resolution_v))
            native = bpy.ops.curve
            if self.action == 'PLANAR':
                return native.axismeld_surface_planar_polygon('EXEC_DEFAULT', False, flip_normals=self.reverse,
                                                     resolution=0 if self._poly else self.resolution_u)
            if self.action in {'MARK', 'CUT'}:
                return native.axismeld_poly_crossing('EXEC_DEFAULT', False, action=self.action, marker=self.marker,
                                            size=self.size, active_only=self.active_only)
            try:
                return _apply_geometry(self, ctx)
            except (AttributeError, RuntimeError, TypeError, ValueError) as error:
                self.report({'WARNING'}, str(error))
                return {'CANCELLED'}


COMMAND_POLLS = {
    'surface.loft_linear.options': surface_loft.COMMAND_POLLS['surface.loft_linear'],
    'surface.boundary_linear.options': surface_boundary.COMMAND_POLLS['surface.boundary_linear'],
    'surface.planar_polygon.options': surface_planar.COMMAND_POLLS['surface.planar_polygon'],
    'curve.cut_poly.options': curve_intersections.COMMAND_POLLS['curve.cut_poly'],
    'curve.intersect_poly.options': curve_intersections.COMMAND_POLLS['curve.intersect_poly'],
    'curve.offset_geometry.options': lambda c: bool(_geometry(c, False)),
    'surface.sweep_profile.options': lambda c: bool(_geometry(c, True)),
}
classes = (CURVE_OT_axismeld_curve_shape_options,)
