# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""UV-only entry points for native operators that read mesh edge marks."""
from math import radians

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, StringProperty
from bpy.types import Operator

from . import can_edit
from .boundaries import solver_input
from .chain import UV_OT_axismeld_uv_straight_chain


def solve(context, operator, **args):
    # Never keep temporary flags while an options dialog or F9 panel is open.
    with solver_input(context):
        return getattr(bpy.ops.uv, operator)('EXEC_REGION_WIN', False, **args)


class _Solve:
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return can_edit(context)

    def execute(self, context):
        args = self.as_keywords()
        if self.operation == 'unwrap':
            # Native unwrap syncs only explicit operator arguments back to
            # ToolSettings. Preserve existing scene options on a simple click.
            args = {key: val for key, val in args.items() if self.properties.is_property_set(key)}
        try:
            return solve(context, self.operation, **args)
        except RuntimeError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}


class UV_OT_axismeld_uv_unwrap(_Solve, Operator):
    bl_idname = 'uv.axismeld_uv_unwrap'
    bl_label = 'Unfold UV Shells'
    operation = 'unwrap'

    method: EnumProperty(name='Method', items=(
        ('ANGLE_BASED', 'Angle Based', ''), ('CONFORMAL', 'Conformal', ''),
        ('MINIMUM_STRETCH', 'Minimum Stretch', '')))
    fill_holes: BoolProperty(name='Fill Holes')
    correct_aspect: BoolProperty(name='Correct Aspect', default=True)
    use_subsurf_data: BoolProperty(name='Use Subdivision Surface')
    use_original_bounds: BoolProperty(name='Use Original Bounds')
    margin_method: EnumProperty(name='Margin Method', items=(
        ('SCALED', 'Scaled', ''), ('ADD', 'Add', ''), ('FRACTION', 'Fraction', '')))
    margin: FloatProperty(name='Margin', default=.001, min=0, max=1, precision=4)
    no_flip: BoolProperty(name='No Flip')
    iterations: IntProperty(name='Iterations', default=10, min=1, max=10000)
    use_weights: BoolProperty(name='Use Weights')
    weight_group: StringProperty(name='Vertex Group', default='uv_importance')
    weight_factor: FloatProperty(name='Weight Factor', default=1)

    def draw(self, context):
        row = self.layout
        row.prop(self, 'method')
        if self.method == 'MINIMUM_STRETCH':
            row.prop(self, 'iterations')
            row.prop(self, 'no_flip')
            row.prop(self, 'use_weights')
            if self.use_weights:
                row.prop_search(self, 'weight_group', context.edit_object, 'vertex_groups')
                row.prop(self, 'weight_factor')
        for field in ('fill_holes', 'correct_aspect', 'use_subsurf_data', 'use_original_bounds',
                      'margin_method', 'margin'):
            row.prop(self, field)


class UV_OT_axismeld_uv_automatic(_Solve, Operator):
    bl_idname = 'uv.axismeld_uv_automatic'
    bl_label = 'Automatic UV Projection'
    operation = 'smart_project'

    angle_limit: FloatProperty(name='Angle Limit', subtype='ANGLE', default=radians(66), min=0, max=radians(90))
    margin_method: EnumProperty(name='Margin Method', items=(
        ('SCALED', 'Scaled', ''), ('ADD', 'Add', ''), ('FRACTION', 'Fraction', '')))
    rotate_method: EnumProperty(name='Rotation Method', items=(
        ('AXIS_ALIGNED', 'Axis-Aligned', ''), ('AXIS_ALIGNED_X', 'Horizontal', ''),
        ('AXIS_ALIGNED_Y', 'Vertical', '')), default='AXIS_ALIGNED_Y')
    island_margin: FloatProperty(name='Island Margin', min=0, max=1, precision=4)
    area_weight: FloatProperty(name='Area Weight', min=0, max=1)
    correct_aspect: BoolProperty(name='Correct Aspect', default=True)
    scale_to_bounds: BoolProperty(name='Scale to Bounds')

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)


class UV_OT_axismeld_uv_follow_quads(_Solve, Operator):
    bl_idname = 'uv.axismeld_uv_follow_quads'
    bl_label = 'Follow Active Quads'
    operation = 'follow_active_quads'

    mode: EnumProperty(name='Edge Length Mode', items=(
        ('EVEN', 'Even', ''), ('LENGTH', 'Length', ''), ('LENGTH_AVERAGE', 'Length Average', '')),
        default='LENGTH_AVERAGE')

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)


class UV_OT_axismeld_uv_arrange(_Solve, Operator):
    bl_idname = 'uv.axismeld_uv_arrange'
    bl_label = 'Arrange UV Shells'
    operation = 'arrange_islands'

    axis: EnumProperty(name='Axis', items=(('X', 'U', ''), ('Y', 'V', '')))
    align: EnumProperty(name='Align', items=(('MIN', 'Min', ''), ('MAX', 'Max', ''),
                                             ('CENTER', 'Center', ''), ('NONE', 'None', '')))
    order: EnumProperty(name='Order', items=(('LARGE_TO_SMALL', 'Large to Small', ''),
                                             ('SMALL_TO_LARGE', 'Small to Large', ''), ('Fixed', 'Fixed', '')))
    margin: FloatProperty(name='Margin', min=0, default=.05, precision=4)
    initial_position: EnumProperty(name='Initial Position', items=(
        ('BOUNDING_BOX', 'Bounding Box', ''), ('UV_GRID', 'UV Tile Grid', ''),
        ('ACTIVE_UDIM', 'Active UDIM', ''), ('CURSOR', 'Cursor', '')))


class UV_OT_axismeld_uv_stitch(Operator):
    bl_idname = 'uv.axismeld_uv_stitch'
    bl_label = 'Stitch UV Borders'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return can_edit(context) and bpy.ops.uv.stitch.poll()

    def _start(self, context, mode):
        # Native stitch builds its UV element map at startup. Its own modal
        # handler owns the preview, cancellation and single undo step.
        with solver_input(context):
            f = context.window_manager.axismeld_uv_fields
            result = bpy.ops.uv.stitch(mode, True, clear_seams=False, snap_islands=f.stitch_snap,
                                       midpoint_snap=f.stitch_midpoint, use_limit=f.stitch_limit,
                                       limit=f.stitch_distance)
        return {'FINISHED'} if 'RUNNING_MODAL' in result else result

    def invoke(self, context, event):
        return self._start(context, 'INVOKE_REGION_WIN')

    def execute(self, context):
        return self._start(context, 'EXEC_REGION_WIN')


class UV_OT_axismeld_uv_linear(Operator):
    bl_idname = 'uv.axismeld_uv_linear'
    bl_label = 'Linear Align'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return can_edit(context)

    def execute(self, context):
        return solve(context, 'align', axis='ALIGN_S')


classes = (UV_OT_axismeld_uv_unwrap, UV_OT_axismeld_uv_automatic, UV_OT_axismeld_uv_follow_quads,
           UV_OT_axismeld_uv_arrange, UV_OT_axismeld_uv_stitch, UV_OT_axismeld_uv_linear,
           UV_OT_axismeld_uv_straight_chain)
