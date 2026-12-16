# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Two viewport rows, backed by the active area's native SpaceView3D."""
import bpy
from bpy.types import Menu, Operator
from axismeld.modeling_common import ISOLATE_ACTIONS, VIEWPORT_FILTERS
from axismeld.translations_maya import MENU_CONTEXT
from axismeld.modeling_common_ops import viewport_filter_checked, viewport_grid_property
from .space_axismeld_layout import is_maya_panel, _source, _t


def compact(context):
    # Hiding one row must not turn the other into the compatibility interface.
    return is_maya_panel(context)


class AXISMELD_OT_view_header(Operator):
    bl_idname = 'axismeld.view_header'
    bl_label = 'Restore Maya Viewport Bars'
    bl_options = {'INTERNAL'}

    token: bpy.props.StringProperty(options={'SKIP_SAVE', 'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return is_maya_panel(context)

    def execute(self, context):
        from .space_axismeld_dock import _panel_token
        area = context.area
        if self.token:
            area = next((a for a in context.screen.areas if _panel_token(context, a) == self.token), None)
        if not area or area.type != 'VIEW_3D':
            return {'CANCELLED'}
        with context.temp_override(area=area):
            view = area.spaces.active
            view.show_region_header = True
            view.show_region_tool_header = True
            area.tag_redraw()
        return {'FINISHED'}


def header_choice(layout, context):
    from .space_axismeld_dock import _panel_token
    source = _source(context)
    if source:
        view = source.area.spaces.active
        if not view.show_region_header or not view.show_region_tool_header:
            label = _t(context, 'Restore Maya Viewport Bars', '恢复 Maya 视图栏')
            layout.operator('axismeld.view_header', text=label, icon='WORKSPACE',
                            translate=False).token = _panel_token(context, source.area)


class AXISMELD_OT_isolate_members(Operator):
    bl_idname = 'axismeld.isolate_members'
    bl_label = 'Isolate Select'
    bl_options = {'INTERNAL'}
    action: bpy.props.EnumProperty(items=[(name, name, '') for name in ('LOAD', 'ADD', 'REMOVE')])

    @classmethod
    def poll(cls, context):
        return (context.area and context.area.type == 'VIEW_3D' and context.mode == 'OBJECT'
                and context.space_data.local_view is not None
                and any(ob.select_get(view_layer=context.view_layer) for ob in context.view_layer.objects))

    def execute(self, context):
        view = context.space_data
        # Outliner selections may be outside this panel. Do not change their scene visibility.
        objects = context.view_layer.objects
        selected = [ob for ob in objects if ob.select_get(view_layer=context.view_layer)]
        if not selected:
            return {'CANCELLED'}
        if self.action == 'LOAD':
            members = set(selected)
            for ob in objects:
                ob.local_view_set(view, ob in members)
        else:
            for ob in selected:
                ob.local_view_set(view, self.action == 'ADD')
        context.area.tag_redraw()
        return {'FINISHED'}


def isolate(layout, context, *, icon_only=False):
    active = context.space_data.local_view is not None
    label = _t(context, 'View Selected', '查看选定对象')
    icon = 'SELECT_SET' if icon_only else ('CHECKBOX_HLT' if active else 'CHECKBOX_DEHLT')
    op = layout.operator('view3d.localview', text='' if icon_only else label, translate=False,
                         icon=icon, depress=active and icon_only)
    op.frame_selected = False
    op.allow_empty = True


class VIEW3D_MT_axismeld_isolate(Menu):
    bl_label = 'Isolate Select'

    def draw(self, context):
        self.layout.operator_context = 'INVOKE_REGION_WIN'
        isolate(self.layout, context)
        self.layout.separator()
        for action, (_, label) in ISOLATE_ACTIONS.items():
            self.layout.operator('axismeld.isolate_members', text=label).action = action


def _filter_item(layout, context, action):
    label, attribute = VIEWPORT_FILTERS[action]
    checked = viewport_filter_checked(context.space_data, action)
    if attribute:
        icon = 'CHECKBOX_HLT' if checked else 'CHECKBOX_DEHLT'
    else:
        icon = 'RADIOBUT_ON' if checked else 'RADIOBUT_OFF'
    layout.operator('axismeld.viewport_filter', text=label, icon=icon).action = action


class VIEW3D_MT_axismeld_viewport(Menu):
    bl_label = 'Viewport'
    bl_translation_context = MENU_CONTEXT

    def draw(self, context):
        layout = self.layout
        for action, (_, attribute) in VIEWPORT_FILTERS.items():
            if attribute:
                if action in {'CAMERA', 'GRID'}:
                    layout.separator()
                _filter_item(layout, context, action)
        layout.separator()
        layout.popover(panel='VIEW3D_PT_object_type_visibility', text=_t(context, 'Object Types', '对象类型'))


class VIEW3D_MT_axismeld_show(Menu):
    bl_label = 'Show'

    def draw(self, context):
        layout = self.layout
        layout.menu('VIEW3D_MT_axismeld_isolate', text=_t(context, 'Isolate Select', '隔离选择（独立显示）'),
                    translate=False, icon='SELECT_SET')
        layout.separator()
        layout.menu('VIEW3D_MT_axismeld_viewport', text=_t(context, 'Viewport', '视口'), translate=False)
        layout.separator()
        layout.label(text=_t(context, 'Viewport Presets', '视口预设'), translate=False)
        _filter_item(layout, context, 'ALL')
        _filter_item(layout, context, 'NONE')
        layout.separator()
        layout.popover(panel='VIEW3D_PT_overlay', text=_t(context, 'Overlays', '叠加层'))
        view = context.space_data
        layout.prop(view.overlay, 'show_text')
        layout.prop(view.overlay, 'show_stats')
        layout.prop(view.overlay, 'show_relationship_lines')


class VIEW3D_MT_axismeld_shading(Menu):
    bl_label = 'Shading'

    def draw(self, context):
        self.layout.prop(context.space_data.shading, 'type', expand=True)
        self.layout.separator()
        self.layout.popover(panel='VIEW3D_PT_shading', text=_t(context, 'Shading Settings', '着色设置'))


class VIEW3D_MT_axismeld_lighting(Menu):
    bl_label = 'Lighting'

    def draw(self, context):
        shading = context.space_data.shading
        if shading.type == 'SOLID':
            self.layout.prop(shading, 'light', expand=True)
        elif shading.type == 'MATERIAL':
            self.layout.prop(shading, 'use_scene_lights')
            self.layout.prop(shading, 'use_scene_world')
        elif shading.type == 'RENDERED':
            self.layout.prop(shading, 'use_scene_lights_render')
            self.layout.prop(shading, 'use_scene_world_render')
        else:
            self.layout.label(text=_t(context, 'Wireframe uses no lights', '线框模式不使用灯光'))
        self.layout.popover(panel='VIEW3D_PT_shading_lighting', text=_t(context, 'Lighting Settings', '照明设置'))


def draw_menus(layout, context):
    row = layout.row(align=True)
    for menu, en, zh in (('view', 'View', '视图'), ('axismeld_shading', 'Shading', '着色'),
                         ('axismeld_lighting', 'Lighting', '照明'), ('axismeld_show', 'Show', '显示'),
                         ('axismeld_renderer', 'Renderer', '渲染器'), ('axismeld_panels', 'Panels', '面板')):
        row.menu('VIEW3D_MT_' + menu, text=_t(context, en, zh), translate=False)


def draw_buttons(layout, context):
    from .space_view3d import VIEW3D_HT_header, _toggle_xray_operator
    view = context.space_data
    overlay = view.overlay
    shading = view.shading
    row = layout.row(align=True)
    row.operator_context = 'INVOKE_REGION_WIN'
    row.context_string_set('axismeld_help', _t(context, 'Camera View', '相机视图'))
    row.operator('view3d.view_camera', text='', icon='VIEW_CAMERA',
                 depress=view.region_3d.view_perspective == 'CAMERA')
    row.context_string_set('axismeld_help', _t(context, 'Toggle Perspective / Orthographic', '切换透视和正交视图'))
    row.operator('view3d.view_persportho', text='', icon='VIEW_ORTHO',
                 depress=view.region_3d.view_perspective == 'ORTHO')
    row.separator(type='LINE', factor=1.6)
    row.context_string_set('axismeld_help', _t(context, 'Grid', '栅格'))
    row.prop(overlay, viewport_grid_property(view), text='', icon='GRID')
    row.context_string_set('axismeld_help', _t(context, 'Overlays', '叠加层'))
    row.prop(overlay, 'show_overlays', text='', icon='OVERLAY')
    row.context_string_set('axismeld_help', _t(context, 'Show Manipulators', '显示操纵器'))
    row.prop(view, 'show_gizmo', text='', icon='GIZMO')
    row.separator(type='LINE', factor=1.6)
    row.context_string_set('axismeld_help', _t(context, 'Viewport Shading', '视图着色'))
    row.prop(shading, 'type', text='', expand=True)
    xray = row.row(align=True)
    xray.active = context.mode in {'EDIT_MESH', 'POSE'} or shading.type in {'WIREFRAME', 'SOLID'}
    xray.context_string_set('axismeld_help', _t(context, 'X-Ray', '透视显示'))
    _toggle_xray_operator(xray, context, text='')
    row.context_string_set('axismeld_help', _t(context, 'Wireframe on Shaded', '着色时显示线框'))
    row.prop(overlay, 'show_wireframes', text='', icon='MOD_WIREFRAME')
    row.separator(type='LINE', factor=1.6)
    row.context_string_set('axismeld_help', _t(context, 'Isolate Select', '独立显示'))
    isolate(row, context, icon_only=True)
    row.separator(type='LINE', factor=1.6)
    obj = context.active_object
    mode = obj.mode if obj else 'OBJECT'
    icon = bpy.types.Object.bl_rna.properties['mode'].enum_items[mode].icon
    row.context_string_set('axismeld_help', _t(context, 'Interaction Mode', '交互模式'))
    row.operator_menu_enum('object.mode_set', 'mode', text='', icon=icon)
    # The native template dispatches mesh.select_mode with Ctrl/Shift and includes paint masks.
    row.context_string_set('axismeld_help', '')
    row.template_header_3D_mode()
    # Use the header's own layout so orientation names, mixed snapping and falloff
    # retain their native widths, popovers and mode-specific availability.
    VIEW3D_HT_header.draw_xform_template(layout, context)
    layout.separator(type='LINE', factor=1.6)
    layout.template_header()


classes = (AXISMELD_OT_view_header, AXISMELD_OT_isolate_members, VIEW3D_MT_axismeld_isolate,
           VIEW3D_MT_axismeld_viewport, VIEW3D_MT_axismeld_show, VIEW3D_MT_axismeld_shading, VIEW3D_MT_axismeld_lighting)
