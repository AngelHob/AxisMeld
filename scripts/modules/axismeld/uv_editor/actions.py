# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Operator entry points. The view operator never adds a geometry undo step."""
from bpy.props import IntProperty, StringProperty
from bpy.types import Operator

from axismeld.workflows import uv
from . import can_edit, in_editor, translate as t
from . import (
    align, arrange, border, display, isolate, materials, navigation, options, projection, rectangle,
    seams, selection, sets, transform, unfold,
)


def view(context, key, value):
    space = context.space_data
    editor = space.uv_editor
    if key == 'view_bar':
        space.show_region_tool_header = not space.show_region_tool_header
    elif key == 'toggle_tools':
        from .header import show_toolkit
        show_toolkit(context.area, toggle=True)
    elif key == 'pixel_snap':
        mode = 'CENTER' if context.window_manager.axismeld_uv_fields.pixel_center else 'CORNER'
        editor.pixel_round_mode = mode if editor.pixel_round_mode == 'DISABLED' else 'DISABLED'
    elif key == 'hotkeys':
        from .shortcuts import show_reference
        show_reference(context)
    elif key == 'help':
        def draw(menu, ctx):
            menu.layout.label(text=t(ctx, 'Edit a mesh with an active UV map.', '请先编辑带有 UV 图层的网格。'))
            menu.layout.label(text=t(ctx, 'Double-click a UV or face with Box Select to select its shell.',
                                     '使用框选工具双击 UV 或面，选择整个壳。'))
            menu.layout.label(text=t(ctx, 'Double-click edges for shell borders or interior loops.',
                                     '双击边选择壳边界或内部循环。'))
            menu.layout.label(text=t(ctx, 'Insert edits the pivot. Hold X for grid or V for points.',
                                     '按 Insert 编辑枢轴。按住 X 吸附网格，V 吸附 UV 点。'))
            menu.layout.label(text=t(ctx, 'Drag on edges to cut or sew. Esc cancels.', '沿边拖刷切割或缝合，Esc 取消。'))
            menu.layout.label(text=t(ctx, 'Shift unpins with the Pin Tool.', '固定工具按住 Shift 取消固定。'))
            menu.layout.label(text=t(ctx, 'Rip by dragging on the side to move.', '拖动撕开时在要移动的一侧拖动。'))
            menu.layout.label(text=t(ctx, 'Stitch preview uses Enter or Esc.', '缝合预览按回车确认，Esc 取消。'))
        context.window_manager.popup_menu(draw, title=t(context, 'UV Toolkit', 'UV 工具包'), icon='HELP')
    else:
        return {'CANCELLED'}
    return {'FINISHED'}


VIEWS = dict.fromkeys(('view_bar', 'toggle_tools', 'pixel_snap', 'hotkeys', 'help'), view)
VIEWS.update(display.VIEWS | navigation.VIEWS | transform.VIEWS | materials.VIEWS)
VIEWS['copy_layer'] = sets.copy_layer
COMMANDS = dict.fromkeys(uv.MASKS, selection.select_mask)
for module in (align, arrange, border, isolate, materials, options, projection, rectangle,
               seams, selection, transform, unfold):
    COMMANDS.update(module.COMMANDS)


class _Action:
    @classmethod
    def description(cls, context, properties):
        if properties.action == 'mat_filter':
            return t(context, 'Filter visible UVs and 3D faces by the material slot number',
                     '按材质槽编号过滤可见 UV 和 3D 面')
        if properties.action == 'mat_shells':
            return t(context, 'Clear the ID filter and select complete shells touching this ID',
                     '退出 ID 过滤，选择包含此材质 ID 的完整 UV 壳')
        if properties.action == 'mat_assign':
            return t(context, 'Assign an existing material slot to complete selected UV faces',
                     '将选中的完整 UV 面指定到已有材质槽')
        if properties.action == 'rectangularize':
            return t(context, 'Straighten an open shell, keeping its UV area. Cut the pipe lengthwise first',
                     '将切开的 UV 壳拉直成矩形，保持 UV 面积。管壁请先沿长度方向切开')
        entry = uv.TOOLKIT_ACTIONS.get(properties.action)
        return t(context, *entry[:2]) if entry else ''

    def execute(self, context):
        fn = self.handlers.get(self.action)
        if fn is None or (self.action in transform.VIEWS and not can_edit(context)):
            return {'CANCELLED'}
        try:
            result = fn(context, self.action, self.value)
        except ValueError as error:
            self.report({'WARNING'}, str(error))
            return {'CANCELLED'}
        context.area.tag_redraw()
        return result


class UV_OT_axismeld_uv_view(_Action, Operator):
    bl_idname = 'uv.axismeld_uv_view'
    bl_label = 'UV Editor View'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'INTERNAL'}
    handlers = VIEWS

    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    value: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return in_editor(context)


class UV_OT_axismeld_uv_command(_Action, Operator):
    bl_idname = 'uv.axismeld_uv_command'
    bl_label = 'UV Toolkit'
    bl_translation_context = 'AxisMeldUV'
    bl_options = {'REGISTER', 'UNDO'}
    handlers = COMMANDS | {'overlap': selection.overlap, 'pin': selection.pin, 'unpin': selection.pin}

    action: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    value: IntProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return can_edit(context)
