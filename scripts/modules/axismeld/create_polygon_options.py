# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Single-use drawing options for the existing native polygon gesture."""

import bpy
from bpy.props import BoolProperty, EnumProperty, IntProperty

from .make_hole_copy import _text


class MESH_OT_axismeld_create_polygon_options(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_create_polygon_options'
    bl_label = 'Create Polygon Options'
    bl_options = {'INTERNAL'}

    placement: EnumProperty(items=(
        ('VIEW', 'View', 'View plane through the 3D cursor'),
        ('XY', 'XY', 'World XY through the 3D cursor'),
        ('XZ', 'XZ', 'World XZ through the 3D cursor'),
        ('YZ', 'YZ', 'World YZ through the 3D cursor'),
        ('SURFACE', 'Mesh Surface', 'Project each corner onto the same visible mesh on confirmation'),
    ), default='VIEW', options={'SKIP_SAVE'})
    reverse: BoolProperty(default=False, options={'SKIP_SAVE'})
    auto_close: BoolProperty(default=False, options={'SKIP_SAVE'})
    corners: IntProperty(default=4, min=3, max=512, options={'SKIP_SAVE'})
    divisions: IntProperty(default=1, min=1, max=64, options={'SKIP_SAVE'})
    uv_mode: EnumProperty(items=(
        ('NONE', 'None', 'Do not create UVs'),
        ('NORMALIZE', 'Normalize', 'Fit the face to the UV square while keeping its proportions'),
        ('UNITIZE', 'Unitize', 'Map corners to the unit boundary or an equilateral triangle'),
    ), default='NONE', options={'SKIP_SAVE'})

    def _corner_limit(self):
        return min(512, 2048 // self.divisions)

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT' and bpy.ops.mesh.axismeld_create_polygon.poll()

    def invoke(self, context, _event):
        from . import menubar_runtime as runtime
        self._source = runtime.source_token(context)
        if not self._source or not context.collection:
            return {'CANCELLED'}
        self._collection = context.collection.session_uid
        return context.window_manager.invoke_props_dialog(
            self, title=_text(context, 'Create Polygon Options', '创建多边形选项'), width=430,
            confirm_text=_text(context, 'Start Drawing', '开始绘制'), translate=False)

    def draw(self, context):
        layout = self.layout
        layout.prop(self, 'placement', text=_text(context, 'Placement', '落点方式'), translate=False)
        if self.placement == 'SURFACE':
            layout.label(text=_text(context, 'On finish, all corners must hit the same mesh.',
                                    '确认时所有角点必须落在同一个网格上。'), translate=False)
            layout.label(text=_text(context, 'Only corners are projected. The face can be non-planar.',
                                    '只投射角点，生成的面可能不共面。'), translate=False)
        else:
            layout.label(text=_text(context, 'The drawing plane passes through the 3D cursor.',
                                    '绘制平面经过三维游标。'), translate=False)
        layout.prop(self, 'reverse', text=_text(context, 'Reverse Normal', '反转法线'), translate=False)
        row = layout.row(align=True)
        row.prop(self, 'auto_close', text=_text(context, 'Close After', '按点数闭合'), translate=False)
        count = row.row(align=True)
        count.enabled = self.auto_close
        count.prop(self, 'corners', text=_text(context, 'Corners', '角点数'), translate=False)
        layout.prop(self, 'divisions', text=_text(context, 'Divisions per Edge', '每边划分数'), translate=False)
        if self.divisions > 1:
            limit = self._corner_limit()
            hint = layout.row()
            hint.alert = self.auto_close and self.corners > limit
            hint.label(text=_text(context, f'One face, up to {limit} drawn corners before division.',
                                  f'只等分边，不拆面。最多放置 {limit} 个原始角点。'), translate=False)
        row = layout.row(align=True)
        row.label(text=_text(context, 'Initial UVs', '初始 UV'), translate=False)
        for mode, en, zh in (('NONE', 'None', '无'), ('NORMALIZE', 'Normalize', '归一化'),
                             ('UNITIZE', 'Unitize', '单位化')):
            row.prop_enum(self, 'uv_mode', mode, text=_text(context, en, zh), translate=False)

    def execute(self, context):
        from . import menubar_runtime as runtime
        source = runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        if self.auto_close and self.corners > self._corner_limit():
            self.report({'WARNING'}, _text(context, 'Reduce corners or divisions to stay within 2048 vertices.',
                                           '请减少角点数或每边划分数，生成的顶点不能超过 2048 个。'))
            return {'CANCELLED'}
        with runtime._override(source):
            ctx = bpy.context
            if not ctx.collection or ctx.collection.session_uid != self._collection or not self.poll(ctx):
                return {'CANCELLED'}
            # The native operator owns the handler, handoff, cursor and undo step.
            status = bpy.ops.mesh.axismeld_create_polygon(
                'INVOKE_DEFAULT', True, placement=self.placement, reverse=self.reverse,
                divisions=self.divisions, uv_mode=self.uv_mode,
                close_after=self.corners if self.auto_close else 0)
            return {'FINISHED'} if 'RUNNING_MODAL' in status else status


classes = (MESH_OT_axismeld_create_polygon_options,)
