# SPDX-License-Identifier: GPL-2.0-or-later
"""Grease Pencil drawing tools shared by Windows and Panels."""

import bpy
from bpy.props import StringProperty

from . import generate_draw, paint_return
from .translations import iface


KEY = 'window.stroke_paint'
_DRAW = 'PAINT_GREASE_PENCIL'
_SELECT = 'Select an editable local Grease Pencil object with single-user data'
_BUSY = 'Finish the current operation in the Maya 3D viewport'


def target(context, key):
    obj = context.active_object
    if (key != KEY or context.mode not in {'OBJECT', _DRAW} or not obj or
            obj != context.object or obj != context.view_layer.objects.active or
            obj.type != 'GREASEPENCIL' or obj.mode != context.mode or
            not obj.select_get(view_layer=context.view_layer) or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
            any(not item.is_editable or item.library or item.override_library
                for item in (context.scene, obj, obj.data)) or
            obj.data.users - int(obj.data.use_fake_user) != 1):
        return None
    layer = obj.data.layers.active
    return (context.window.as_pointer(), context.workspace.session_uid, context.screen.session_uid,
            context.area.as_pointer(), context.space_data.as_pointer(), context.scene.session_uid,
            context.view_layer.as_pointer(), context.mode, obj.session_uid, obj.data.session_uid,
            layer.as_pointer() if layer else 0)


def available(context, key):
    try:
        win = context.window
        if (not paint_return._maya(context) or win.screen != context.screen or
                win.workspace != context.workspace or win.scene != context.scene or
                win.view_layer != context.view_layer or context.window_manager.is_interface_locked or
                context.screen.is_animation_playing or
                any(op.bl_idname.startswith(('GREASE_PENCIL_OT_', 'TRANSFORM_OT_'))
                    for op in win.modal_operators)):
            return False, _BUSY
        if not target(context, key):
            return False, _SELECT
        if not bpy.ops.wm.call_panel.poll():
            return False, 'Native operation is unavailable'
        return True, ''
    except generate_draw._ERRORS:
        return False, 'Source window is unavailable'


class PAINT_OT_axismeld_stroke_paint_mode(bpy.types.Operator):
    bl_idname = 'paint.axismeld_stroke_paint_mode'
    bl_label = 'Switch Grease Pencil Drawing Mode'
    bl_options = {'INTERNAL'}

    source: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        if not available(context, KEY)[0] or self.source != repr(target(context, KEY)):
            return {'CANCELLED'}
        entering = context.mode == 'OBJECT'
        if entering and not generate_draw._layer_ready(context.active_object):
            return {'CANCELLED'}
        toggle = bpy.ops.grease_pencil.paintmode_toggle
        if not toggle.poll():
            return {'CANCELLED'}
        result = toggle('EXEC_DEFAULT', True, back=False)
        if entering and 'FINISHED' in result:
            paint_return.remember(context)
        return result


def _brush_settings(layout, context, brush):
    from bl_ui.properties_paint_common import (
        BrushAssetShelf,
        brush_basic_grease_pencil_paint_settings,
    )

    tool = generate_draw._tool(context)
    if hasattr(bpy.types, generate_draw._SHELF):
        if brush and tool and tool.use_brushes:
            BrushAssetShelf.draw_popup_selector(layout, context, brush)
        else:
            layout.template_asset_shelf_popover(
                generate_draw._SHELF, name=iface('Choose Grease Pencil Brush…'), icon='BRUSH_DATA')
    if not brush or not tool or not tool.use_brushes:
        layout.label(text=iface('Activate a Grease Pencil brush first'), icon='INFO', translate=False)
        return
    col = layout.column()
    col.use_property_split = True
    col.use_property_decorate = False
    brush_basic_grease_pencil_paint_settings(col, context, brush, None, compact=False)


class VIEW3D_PT_axismeld_stroke_paint(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'HEADER'
    bl_label = 'Grease Pencil Drawing Tools'
    bl_ui_units_x = 24

    @classmethod
    def poll(cls, context):
        return available(context, KEY)[0]

    def draw(self, context):
        from bl_ui.space_view3d import draw_topbar_grease_pencil_layer_panel

        source = target(context, KEY)
        if not source:
            return
        layout = self.layout
        obj = context.active_object
        drawing = context.mode == _DRAW
        ready = generate_draw._layer_ready(obj)
        layout.label(text=obj.name, icon='OBJECT_DATA', translate=False)
        row = layout.row()
        row.operator_context = 'EXEC_REGION_WIN'
        row.enabled = drawing or ready
        label = 'Return to Object Mode' if drawing else 'Enter Grease Pencil Draw Mode'
        row.operator('paint.axismeld_stroke_paint_mode', text=iface(label), translate=False).source = repr(source)
        if not ready:
            layout.label(text=iface('Choose a visible, unlocked Grease Pencil layer'),
                         icon='INFO', translate=False)

        draw_topbar_grease_pencil_layer_panel(context, layout)
        paint = context.tool_settings.gpencil_paint
        brush = generate_draw._brush(context)
        # The native materials popover consults the stored GP brush, even in Object Mode.
        if not paint or not paint.brush or paint.brush.gpencil_settings:
            gp = brush.gpencil_settings if brush else None
            pinned = bool(gp and gp.use_material_pin)
            material = gp.material if pinned else obj.active_material
            name = material.name if material else iface('Materials')
            layout.popover(panel='TOPBAR_PT_grease_pencil_materials', text=name,
                           icon='PINNED' if pinned else 'MATERIAL', translate=False)
        if drawing:
            layout.separator()
            _brush_settings(layout, context, brush)


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    result = bpy.ops.wm.call_panel('EXEC_DEFAULT', False,
                                   name=VIEW3D_PT_axismeld_stroke_paint.__name__, keep_open=True)
    return {'FINISHED'} if 'INTERFACE' in result else result


classes = (PAINT_OT_axismeld_stroke_paint_mode, VIEW3D_PT_axismeld_stroke_paint)
