# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Choose an existing mesh color before entering native Vertex Paint."""

import bpy
from bpy.props import StringProperty

from . import context_colors, menubar_runtime


def _search(_self, context, _text):
    obj = context.active_object
    if obj and obj.type == 'MESH':
        return [layer.name for layer in obj.data.color_attributes if context_colors.paintable(layer)]
    return []


def _stamp(context):
    obj = context.active_object
    mesh = obj.data
    colors = mesh.color_attributes
    return (context.screen.session_uid, context.workspace.session_uid, context.scene.session_uid,
            context.space_data.as_pointer(), obj.session_uid, mesh.session_uid,
            colors.active_color_name, colors.default_color_name,
            tuple((layer.name, layer.domain, layer.data_type, layer.as_pointer()) for layer in colors))


def _active(colors):
    layer = colors.active_color
    return layer.name if layer is not None else ''


class AXISMELD_OT_paint_color_attribute(bpy.types.Operator):
    bl_idname = 'axismeld.paint_color_attribute'
    bl_label = 'Vertex Paint Color Attribute'
    bl_options = {'INTERNAL', 'UNDO'}

    attribute: StringProperty(search=_search, options={'SKIP_SAVE'})
    show_settings: bpy.props.BoolProperty(default=False, options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return context_colors.available(context, context_colors.PAINT)[0]

    def invoke(self, context, event):
        from bl_ui.space_axismeld_layout import _t
        if self.show_settings:
            from .mesh_display_tools import _panel
            if not _panel(context):
                return {'CANCELLED'}
        self._source = menubar_runtime.source_token(context)
        if not self._source:
            return {'CANCELLED'}
        self._before = _stamp(context)
        self._object_name = context.active_object.name
        colors = context.active_object.data.color_attributes
        self.attribute = _active(colors) if context_colors.paintable(colors.active_color) else ''
        title = _t(context, 'Vertex Paint Color Attribute', '顶点绘制颜色属性')
        return context.window_manager.invoke_props_dialog(self, width=380, title=title, translate=False)

    def draw(self, context):
        from bl_ui.space_axismeld_layout import _t
        layout = self.layout
        layout.label(text=self._object_name, icon='MESH_DATA', translate=False)
        layout.prop(self, 'attribute', text=_t(context, 'Color Attribute', '颜色属性'), translate=False)
        if self.show_settings:
            layout.label(text=_t(context, 'Show Tool Settings after confirmation', '确认后显示工具设置'),
                         translate=False)
        for name, domain, storage, _pointer in self._before[-1]:
            if name != self.attribute:
                continue
            where = _t(context, 'Vertex', '顶点') if domain == 'POINT' else _t(context, 'Face Corner', '面角')
            kind = _t(context, 'Byte Color', '字节颜色') if storage == 'BYTE_COLOR' else _t(context, 'Float Color', '浮点颜色')
            layout.label(text=f'{where} · {kind}', translate=False)
            break

    def execute(self, context):
        from bl_ui.space_axismeld_layout import _t
        source = menubar_runtime._from_token(context, getattr(self, '_source', ''), True)
        if not source:
            return {'CANCELLED'}
        with menubar_runtime._override(source):
            if not self.poll(bpy.context) or _stamp(bpy.context) != getattr(self, '_before', None):
                self.report({'WARNING'}, _t(context, 'Object or colors changed. Reopen the menu.',
                                           '物体或颜色属性已变更，请重新打开菜单。'))
                return {'CANCELLED'}
            if self.show_settings:
                from .mesh_display_tools import _panel
                if not _panel(bpy.context):
                    return {'CANCELLED'}
            obj = bpy.context.active_object
            mesh = obj.data
            colors = mesh.color_attributes
            target = colors.get(self.attribute)
            if not context_colors.paintable(target):
                self.report({'WARNING'}, _t(context, 'Choose an existing color attribute.',
                                           '请选择已有的颜色属性。'))
                return {'CANCELLED'}

            # ED_mesh_color_ensure creates a new default layer when the active color is missing.
            old = _active(colors)
            toggle = bpy.ops.paint.vertex_paint_toggle
            try:
                if self.attribute != old:
                    colors.active_color = target
                if _active(colors) != self.attribute or not toggle.poll():
                    raise RuntimeError
                if ('FINISHED' not in toggle('EXEC_DEFAULT', False) or obj.mode != 'VERTEX_PAINT' or
                        _active(colors) != self.attribute):
                    raise RuntimeError
                if self.show_settings:
                    ctx = bpy.context
                    tool = ctx.workspace.tools.from_space_view3d_mode('PAINT_VERTEX', create=False)
                    if (ctx.vertex_paint_object != obj or not tool or not tool.use_brushes or
                            not ctx.tool_settings.vertex_paint.brush or not _panel(ctx, show=True)):
                        raise RuntimeError
            except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
                try:
                    if obj.mode == 'VERTEX_PAINT' and bpy.context.active_object == obj and toggle.poll():
                        toggle('EXEC_DEFAULT', False)
                    if _active(colors) != old:
                        colors.active_color = colors[old] if old else None
                    if obj.mode != 'OBJECT' or _active(colors) != old:
                        raise RuntimeError
                except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, KeyError):
                    self.report({'ERROR'}, _t(context, 'Incomplete rollback. Undo this operation.',
                                              '回滚未完成，请撤销本次操作。'))
                    return {'FINISHED'}
                self.report({'WARNING'}, _t(context, 'Could not enter Vertex Paint.', '无法进入顶点绘制模式。'))
                return {'CANCELLED'}
            from . import paint_return
            paint_return.remember(bpy.context)
            return {'FINISHED'}


classes = (AXISMELD_OT_paint_color_attribute,)
