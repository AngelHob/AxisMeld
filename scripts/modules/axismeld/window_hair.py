# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native hair curves data and tools in the originating Maya viewport."""

import bpy
from bpy.props import EnumProperty, StringProperty

from . import paint_return
from .translations import iface


KEY = 'window.hair_curves'
_SCULPT = 'SCULPT_CURVES'
_MODES = {'OBJECT': 'OBJECT', 'EDIT_CURVES': 'EDIT', _SCULPT: _SCULPT}
_SELECT = 'Select one visible local Hair Curves object with single-user data'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)


def target(context, key=KEY):
    try:
        obj = context.active_object
        if (key != KEY or not obj or obj.type != 'CURVES' or obj.mode != _MODES.get(context.mode) or
                obj != context.object or context.view_layer.objects.active != obj or
                obj.is_evaluated or obj.hide_select or tuple(context.selected_objects) != (obj,) or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                any(not item.is_editable or item.library or item.override_library
                    for item in (context.scene, obj, obj.data)) or
                obj.data.users - int(obj.data.use_fake_user) != 1):
            return None
        if context.mode == 'EDIT_CURVES' and tuple(context.objects_in_mode) != (obj,):
            return None
        data = obj.data
        surface = data.surface
        return (context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
                context.area.as_pointer(), context.space_data.as_pointer(), context.scene.session_uid,
                context.view_layer.as_pointer(), context.mode, obj.session_uid, data.session_uid,
                surface.session_uid if surface else 0, data.surface_uv_map)
    except _ERRORS:
        return None


def available(context, key=KEY):
    try:
        win = context.window
        if (not paint_return._maya(context) or win.screen != context.screen or
                win.workspace != context.workspace or win.scene != context.scene or
                win.view_layer != context.view_layer or context.window_manager.is_interface_locked or
                context.screen.is_animation_playing or
                any(op.bl_idname.startswith(('CURVES_OT_', 'SCULPT_CURVES_OT_', 'TRANSFORM_OT_'))
                    for op in win.modal_operators)):
            return False, 'Finish the current operation in the Maya 3D viewport'
        if not target(context, key):
            return False, _SELECT
        if not bpy.ops.wm.call_panel.poll():
            return False, 'Native operation is unavailable'
        return True, ''
    except _ERRORS:
        return False, 'Source window is unavailable'


class OBJECT_OT_axismeld_hair_curves_mode(bpy.types.Operator):
    bl_idname = 'object.axismeld_hair_curves_mode'
    bl_label = 'Switch Hair Curves Mode'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    mode: EnumProperty(items=(('OBJECT', 'Object Mode', ''), ('EDIT', 'Edit Mode', ''),
                              (_SCULPT, 'Sculpt Mode', '')), options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        if (not self.properties.is_property_set('mode') or not available(context)[0] or
                self.source != repr(target(context)) or
                (context.mode == 'OBJECT') == (self.mode == 'OBJECT') or
                not bpy.ops.object.mode_set.poll()):
            return {'CANCELLED'}
        return bpy.ops.object.mode_set('EXEC_DEFAULT', True, mode=self.mode, toggle=False)


def _surface(layout, data, editable):
    col = layout.column()
    col.enabled = editable
    col.use_property_split = True
    col.prop(data, 'surface')
    surface = data.surface
    if not surface or surface.type != 'MESH' or not surface.data:
        return
    col.prop_search(data, 'surface_uv_map', surface.data, 'uv_layers', text='UV Map', icon='GROUP_UVS')
    if not surface.data.uv_layers.get(data.surface_uv_map):
        layout.label(text=iface('Choose a UV map on the surface mesh'), icon='INFO', translate=False)


def _resources(layout, obj, editable):
    col = layout.column()
    col.enabled = editable
    if obj.material_slots:
        if len(obj.material_slots) > 1:
            col.template_list('AXISMELD_UL_hair_slots', 'hair', obj, 'material_slots',
                              obj, 'active_material_index', rows=2, maxrows=3)
        if 0 <= obj.active_material_index < len(obj.material_slots):
            slot = obj.material_slots[obj.active_material_index]
            col.prop_search(slot, 'material', bpy.data, 'materials', text='Material', icon='MATERIAL')
    else:
        col.label(text=iface('No material slots'), icon='MATERIAL', translate=False)
    if obj.modifiers:
        row = col.row(align=True)
        row.prop_search(obj.modifiers, 'active', obj, 'modifiers', text='Modifier', icon='MODIFIER')
        mod = obj.modifiers.active
        if mod:
            row.prop(mod, 'show_viewport', text='')
            if mod.type == 'NODES' and mod.node_group:
                col.label(text=mod.node_group.name, icon='NODETREE', translate=False)


def _sculpt(layout, context, data):
    row = layout.row(align=True)
    row.label(text='Symmetry')
    for axis in 'xyz':
        row.prop(data, 'use_mirror_' + axis, toggle=True)
    row = layout.row(align=True)
    row.enabled = bool(data.surface)
    row.prop(data, 'use_sculpt_collision')
    if data.use_sculpt_collision:
        row.prop(data, 'surface_collision_distance', text='Distance')
    if context.mode != _SCULPT:
        return

    from bl_ui.properties_paint_common import BrushAssetShelf, UnifiedPaintPanel

    tool = context.workspace.tools.from_space_view3d_mode(_SCULPT, create=False)
    paint = context.tool_settings.curves_sculpt
    if not tool or not tool.use_brushes or not paint:
        return
    brush = paint.brush
    BrushAssetShelf.draw_popup_selector(layout, context, brush)
    if brush:
        UnifiedPaintPanel.prop_unified(layout, context, brush, 'size', unified_name='use_unified_size',
                                       pressure_name='use_pressure_size', text='Size', slider=True, header=True)
        kind = brush.curves_sculpt_brush_type
        if kind not in {'ADD', 'DELETE'}:
            UnifiedPaintPanel.prop_unified(
                layout, context, brush, 'strength', unified_name='use_unified_strength',
                pressure_name=None if kind == 'SLIDE' else 'use_pressure_strength', header=True)


class AXISMELD_UL_hair_slots(bpy.types.UIList):
    def draw_item(self, _context, layout, _data, item, icon, _active_data, _active_propname, index):
        # Keep shared material names read-only in the slot selector.
        name = item.material.name if item.material else iface('Empty')
        layout.label(text=f'{index + 1}   {name}', icon_value=icon, translate=False)


class VIEW3D_PT_axismeld_hair_curves(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Hair Curves Editor'
    bl_ui_units_x = 25

    @classmethod
    def poll(cls, context):
        return available(context)[0]

    def draw(self, context):
        source = target(context)
        if not source:
            return
        obj = context.active_object
        data = obj.data
        layout = self.layout
        layout.use_property_decorate = False
        layout.label(text=obj.name, icon='CURVES_DATA', translate=False)
        layout.label(text=f"{iface('Curves')}  {len(data.curves):,}    {iface('Points')}  {len(data.points):,}",
                     translate=False)
        editable = context.mode == 'OBJECT'
        row = layout.row(align=True)
        row.operator_context = 'EXEC_REGION_WIN'
        modes = (('EDIT', 'Edit Mode'), (_SCULPT, 'Sculpt Mode')) if editable else (
            ('OBJECT', 'Return to Object Mode'),)
        for mode, text in modes:
            op = row.operator('object.axismeld_hair_curves_mode', text=iface(text), translate=False)
            op.mode = mode
            op.source = repr(source)

        _surface(layout, data, editable)
        row = layout.row(align=True)
        row.prop(obj, 'display_type', text='')
        row.prop(obj, 'show_wire', text='Wireframe')
        row.prop(obj, 'show_in_front')
        _resources(layout, obj, editable)
        layout.separator()
        _sculpt(layout, context, data)


def run(context, key=KEY):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False,
                                   name=VIEW3D_PT_axismeld_hair_curves.__name__, keep_open=True)
    return {'FINISHED'} if 'INTERFACE' in result else result


classes = (OBJECT_OT_axismeld_hair_curves_mode, AXISMELD_UL_hair_slots, VIEW3D_PT_axismeld_hair_curves)
