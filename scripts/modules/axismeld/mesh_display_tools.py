# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Mesh Display option boxes for native vertex painting and normal rotation."""

import math

import bpy
from bpy.props import EnumProperty, FloatProperty

from . import vertex_normal
from .custom_axis import text


def _panel(context, *, show=False):
    from . import property_navigation
    return property_navigation.menu_panel(context, 'TOOL', hotbox=True, show=show)[0]


class PAINT_OT_axismeld_vertex_paint_settings(bpy.types.Operator):
    bl_idname = 'paint.axismeld_vertex_paint_settings'
    bl_label = 'Enter Vertex Paint and Show Brush Settings'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        obj = context.active_object
        return bool(
            context.mode == 'OBJECT' and context.scene.is_editable and
            obj and obj.type == 'MESH' and obj.mode == 'OBJECT' and obj.is_editable and
            obj.data.is_editable and obj.data.users == 1 and not obj.override_library and
            not obj.data.override_library and len(obj.data.polygons) and
            obj.data.color_attributes.active_color and tuple(context.selected_objects) == (obj,) and
            _panel(context) and obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) and
            bpy.ops.object.mode_set.poll())

    def execute(self, context):
        from . import paint_return
        if not self.poll(context):
            return {'CANCELLED'}
        obj = context.active_object
        mode_set = bpy.ops.object.mode_set
        errors = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)
        try:
            if obj.users_scene != (context.scene,):
                self.report({'WARNING'}, text(context, 'Object belongs to multiple scenes',
                                             '物体由多个场景共用'))
                return {'CANCELLED'}
            if 'FINISHED' not in mode_set('EXEC_DEFAULT', False, mode='VERTEX_PAINT', toggle=False):
                raise RuntimeError
            tool = context.workspace.tools.from_space_view3d_mode('PAINT_VERTEX', create=False)
            if (context.vertex_paint_object != obj or not tool or not tool.use_brushes or
                    not context.tool_settings.vertex_paint.brush or not _panel(context, show=True)):
                raise RuntimeError
        except errors:
            try:
                if obj.mode == 'VERTEX_PAINT' and context.active_object == obj and mode_set.poll():
                    mode_set('EXEC_DEFAULT', False, mode='OBJECT', toggle=False)
                if obj.mode != 'OBJECT':
                    raise RuntimeError
            except errors:
                self.report({'ERROR'}, text(context, 'Could not leave Vertex Paint. Undo this operation.',
                                           '无法退出顶点绘制，请撤销本次操作。'))
                return {'FINISHED'}
            self.report({'WARNING'}, text(context, 'Vertex Paint brush or Tool Settings unavailable',
                                         '顶点绘制笔刷或工具设置不可用'))
            return {'CANCELLED'}
        paint_return.remember(context)
        return {'FINISHED'}


class MESH_OT_axismeld_rotate_normal_options(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_rotate_normal_options'
    bl_label = 'Rotate Vertex Normals'
    bl_options = {'INTERNAL', 'UNDO'}

    axis: EnumProperty(items=tuple((a, a, '') for a in 'XYZ'), default='X', options={'SKIP_SAVE'})
    angle: FloatProperty(subtype='ANGLE', default=0.0, min=-math.tau, max=math.tau, options={'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return (vertex_normal.MESH_OT_axismeld_set_vertex_normal.poll(context) and
                context.edit_object.data.total_vert_sel > 0 and bpy.ops.transform.rotate_normal.poll())

    def invoke(self, context, event):
        from . import menubar_runtime
        self._source = menubar_runtime.source_token(context)
        self._targets = vertex_normal._targets(context)
        if not self._source or not self._targets:
            self.report({'WARNING'}, text(context, 'Select vertices with all incident faces visible',
                                         '请选择所有相邻面都可见的顶点'))
            return {'CANCELLED'}
        return context.window_manager.invoke_props_dialog(
            self, width=320, title=text(context, 'Rotate Vertex Normals', '旋转顶点法线'), translate=False)

    def draw(self, context):
        self.layout.label(text=text(context, 'Local Axis', '局部轴'), translate=False)
        self.layout.row().prop(self, 'axis', expand=True)
        self.layout.prop(self, 'angle', text=text(context, 'Angle', '角度'), translate=False)

    def execute(self, context):
        from . import menubar_runtime
        if not math.isfinite(self.angle) or abs(self.angle) < 1e-7:
            return {'CANCELLED'}
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if source:
            with menubar_runtime._override(source):
                if self.poll(bpy.context) and self._targets == vertex_normal._targets(bpy.context):
                    # applyNormalRotation directly multiplies mesh-local loop normals.
                    return bpy.ops.transform.rotate_normal(
                        'EXEC_DEFAULT', False, value=self.angle, orient_type='GLOBAL',
                        orient_axis=self.axis, constraint_axis=(False, False, False), mirror=False)
        self.report({'WARNING'}, text(context, 'View or vertex selection changed. Confirm again.',
                                     '视图或顶点选择已变化，请重新确认。'))
        return {'CANCELLED'}


COMMAND_POLLS = {
    'color.paint_mode.options': PAINT_OT_axismeld_vertex_paint_settings.poll,
    'normals.rotate.options': MESH_OT_axismeld_rotate_normal_options.poll,
}
classes = (PAINT_OT_axismeld_vertex_paint_settings, MESH_OT_axismeld_rotate_normal_options)
