# SPDX-License-Identifier: GPL-2.0-or-later
import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty


def _patch(context):
    obj = context.active_object
    if not (obj and obj.type == 'SURFACE' and context.collection and context.mode == 'OBJECT'):
        return None
    cu = obj.data
    if (obj.parent or obj.animation_data or obj.modifiers or obj.constraints or obj.is_instancer or
            cu.animation_data or cu.shape_keys or cu.bevel_object or cu.taper_object or
            any(i.library or i.override_library for i in (obj, cu)) or len(cu.splines) != 1):
        return None
    s = cu.splines[0]
    if (s.type != 'NURBS' or s.hide or s.use_cyclic_u or s.use_cyclic_v or s.use_bezier_u or
            s.use_bezier_v or not 2 <= s.order_u <= min(s.point_count_u, 6) or
            not 2 <= s.order_v <= min(s.point_count_v, 6) or max(s.point_count_u, s.point_count_v) > 64):
        return None
    return s


def _snapshot(context):
    s = _patch(context)
    if s is None:
        return None
    obj = context.active_object
    return (context.scene.session_uid, context.collection.session_uid,
            context.view_layer.active_layer_collection.as_pointer(), obj.session_uid, obj.data.session_uid,
            tuple(map(tuple, obj.matrix_world)), s.point_count_u, s.point_count_v,
            s.use_endpoint_u, s.use_endpoint_v, s.order_u, s.order_v,
            tuple((tuple(p.co), p.weight, p.radius, p.tilt, p.weight_softbody, p.hide) for p in s.points))


_DEGREES = (('1', '1', ''), ('3', '3', ''))


class CURVE_OT_axismeld_surface_copy_options(bpy.types.Operator):
    bl_idname = 'curve.axismeld_surface_copy_options'
    bl_label = 'Fit or Extend Surface Copy'
    bl_options = {'INTERNAL', 'UNDO'}

    action: EnumProperty(items=(('REBUILD', 'Fit', ''), ('EXTEND', 'Extend', '')),
                         options={'SKIP_SAVE', 'HIDDEN'})
    show_options: BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})
    spans_u: IntProperty(default=4, min=1, max=32, options={'SKIP_SAVE'})
    spans_v: IntProperty(default=4, min=1, max=32, options={'SKIP_SAVE'})
    degree_u: EnumProperty(items=_DEGREES, default='3', options={'SKIP_SAVE'})
    degree_v: EnumProperty(items=_DEGREES, default='3', options={'SKIP_SAVE'})
    axis: EnumProperty(items=(('U', 'U', ''), ('V', 'V', '')), default='U', options={'SKIP_SAVE'})
    side: EnumProperty(items=(('START', 'Start', ''), ('END', 'End', ''), ('BOTH', 'Both', '')),
                       default='END', options={'SKIP_SAVE'})
    distance: FloatProperty(default=1, min=1e-6, max=1e6, precision=5, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(context.area and context.area.type == 'VIEW_3D' and
                    _patch(context) is not None and bpy.ops.curve.axismeld_surface_copy.poll())

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        from . import menubar_runtime as runtime
        from bl_ui.space_axismeld_layout import _t
        self._source = runtime.source_token(context)
        self._state = _snapshot(context)
        if not self._source or self._state is None:
            return {'CANCELLED'}
        title = (_t(context, 'Linear Surface Extension', '线性延展曲面') if self.action == 'EXTEND'
                 else _t(context, 'Fit Rebuilt Surface Copy', '拟合重建曲面副本'))
        return context.window_manager.invoke_props_dialog(self, title=title, width=365, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        if self.action == 'EXTEND':
            layout.prop(self, 'axis', expand=True, text='')
            layout.prop(self, 'side', expand=True, text='')
            layout.prop(self, 'distance', text=_t(context, 'Local CV Distance', '控制点局部延展距离'), translate=False)
            if self._state[10 if self.axis == 'U' else 11] > 2:
                note = _t(context, 'Separate strips, original kept', '生成独立延展带，保留原曲面')
            else:
                note = _t(context, 'Extend a copy, original kept', '延展完整副本，保留原曲面')
        else:
            for axis in ('u', 'v'):
                row = layout.row(align=True)
                row.prop(self, 'spans_' + axis, text=axis.upper() + _t(context, ' Spans', ' 跨数'), translate=False)
                row.label(text=_t(context, 'Degree', '次数'), translate=False)
                row.prop(self, 'degree_' + axis, expand=True, text='')
            note = _t(context, 'Approximation, original kept', '拟合会有偏差，保留原曲面')
        layout.label(text=note, translate=False)

    def execute(self, context):
        if not self.show_options:
            return self._apply()
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            if not self.poll(bpy.context) or getattr(self, '_state', None) != _snapshot(bpy.context):
                self.report({'WARNING'}, 'Surface or destination changed. Reopen the options.')
                return {'CANCELLED'}
            return self._apply()

    def _apply(self):
        return bpy.ops.curve.axismeld_surface_copy(
            'EXEC_DEFAULT', False, extend=self.action == 'EXTEND', along_v=self.axis == 'V',
            start=self.side != 'END', end=self.side != 'START', distance=self.distance,
            spans_u=self.spans_u, spans_v=self.spans_v, degree_u=int(self.degree_u), degree_v=int(self.degree_v))


class CURVE_OT_axismeld_duplicate_surface_curves(bpy.types.Operator):
    bl_idname = 'curve.axismeld_duplicate_surface_curves'
    bl_label = 'Duplicate Surface Curves'
    bl_options = {'INTERNAL', 'UNDO'}

    show_options: BoolProperty(default=False, options={'SKIP_SAVE', 'HIDDEN'})
    fixed: EnumProperty(items=(('ALL', 'U + V', ''), ('U', 'U', ''), ('V', 'V', '')),
                        default='U', options={'SKIP_SAVE'})
    parameter: FloatProperty(default=0.5, min=0, max=1, precision=6, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        s = _patch(context)
        return bool(s and s.use_endpoint_u and s.use_endpoint_v and
                    bpy.ops.curve.axismeld_duplicate_isoparm.poll())

    def invoke(self, context, _event):
        if not self.show_options:
            return self.execute(context)
        from . import menubar_runtime as runtime
        from bl_ui.space_axismeld_layout import _t
        self._source = runtime.source_token(context)
        self._state = _snapshot(context)
        if not self._source or self._state is None:
            return {'CANCELLED'}
        from .parameter_pick import last_isoparm
        picked = last_isoparm(context)
        if picked and not self.properties.is_property_set('fixed') and not self.properties.is_property_set('parameter'):
            self.fixed, self.parameter = picked
        title = _t(context, 'Duplicate Surface Curves', '复制曲面曲线')
        return context.window_manager.invoke_props_dialog(self, title=title, width=370, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        row = self.layout.row(align=True)
        for value, en, zh in (('ALL', 'Four Boundaries', '四条边界'), ('U', 'Fixed U', '固定 U'),
                              ('V', 'Fixed V', '固定 V')):
            row.prop_enum(self, 'fixed', value, text=_t(context, en, zh), translate=False)
        if self.fixed != 'ALL':
            self.layout.prop(self, 'parameter', slider=True, translate=False,
                             text=_t(context, 'Normalized Parameter', '归一化参数'))
        self.layout.label(text=_t(context, 'Create one independent 3D curve object. Keep the surface.',
                                  '新建一个独立的三维曲线物体，保留原曲面。'), translate=False)

    def execute(self, context):
        if not self.show_options:
            return bpy.ops.curve.axismeld_duplicate_isoparm('EXEC_DEFAULT', False, boundaries=True)
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with runtime._override(source):
            if not self.poll(bpy.context) or getattr(self, '_state', None) != _snapshot(bpy.context):
                self.report({'WARNING'}, 'Surface or destination changed. Reopen the options.')
                return {'CANCELLED'}
            return bpy.ops.curve.axismeld_duplicate_isoparm(
                'EXEC_DEFAULT', False, boundaries=self.fixed == 'ALL',
                fixed_v=self.fixed == 'V', parameter=self.parameter)


classes = (CURVE_OT_axismeld_surface_copy_options, CURVE_OT_axismeld_duplicate_surface_curves)
COMMAND_POLLS = {key + suffix: CURVE_OT_axismeld_surface_copy_options.poll
                 for key in ('surface.extend', 'surface.rebuild') for suffix in ('', '.options')}
for _suffix in ('', '.options'):
    COMMAND_POLLS['curve.duplicate_surface_curves' + _suffix] = CURVE_OT_axismeld_duplicate_surface_curves.poll
