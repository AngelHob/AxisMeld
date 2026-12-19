# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Generate menu adapters for existing Grease Pencil objects and native brush UI."""

_DRAW = 'paint_effects_tool'
_OPTIONS = _DRAW + '.options'
SUPPORTED = frozenset({_DRAW, _OPTIONS, 'get_brush', 'template_brush_settings'})
_MODE = 'PAINT_GREASE_PENCIL'
_SHELF = 'VIEW3D_AST_brush_gpencil_paint'
_ADVANCED = 'VIEW3D_PT_tools_grease_pencil_v3_brush_advanced'
_PENCIL = 'brushes/essentials_brushes-gp_draw.blend/Brush/Pencil'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError)
classes = ()


def _tool(context):
    return context.workspace.tools.from_space_view3d_mode(_MODE, create=False)


def _brush(context):
    paint = context.tool_settings.gpencil_paint
    brush = paint and paint.brush
    return brush if brush and brush.gpencil_settings and brush.use_paint_grease_pencil else None


def _layer_ready(obj):
    node = obj.data.layers.active
    if not node:
        return False
    while node:
        if node.hide or node.lock:
            return False
        node = node.parent_group
    return True


def available(context, suffix):
    if suffix not in SUPPORTED:
        return False, 'Unsupported Grease Pencil action'
    import bpy
    from .paint_return import _maya

    try:
        if (not _maya(context) or context.window.scene != context.scene or
                context.window.view_layer != context.view_layer or context.window_manager.is_interface_locked or
                context.screen.is_animation_playing or
                any(op.bl_idname.startswith(('GREASE_PENCIL_OT_', 'TRANSFORM_OT_'))
                    for op in context.window.modal_operators)):
            return False, 'Finish the current operation in the Maya 3D viewport'
        obj = context.active_object
        if (not obj or obj != context.object or obj != context.view_layer.objects.active or
                obj.type != 'GREASEPENCIL' or obj.mode != context.mode or context.mode not in {'OBJECT', _MODE} or
                not obj.select_get(view_layer=context.view_layer) or
                not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
                any(not item.is_editable or item.library or item.override_library
                    for item in (context.scene, obj, obj.data)) or
                obj.data.users - int(obj.data.use_fake_user) != 1):
            return False, 'Select an editable local Grease Pencil object with single-user data'
        if suffix in {_DRAW, _OPTIONS}:
            if not _layer_ready(obj):
                return False, 'Choose a visible, unlocked Grease Pencil layer'
            if context.mode == 'OBJECT' and not bpy.ops.grease_pencil.paintmode_toggle.poll():
                return False, 'Grease Pencil Draw Mode is unavailable'
            if suffix == _OPTIONS and not hasattr(bpy.types, _ADVANCED):
                return False, 'Advanced brush settings are unavailable'
        elif context.mode != _MODE:
            return False, 'Enter Grease Pencil Draw Mode first'
        elif suffix == 'get_brush':
            if not hasattr(bpy.types, _SHELF) or not bpy.ops.wm.call_asset_shelf_popover.poll():
                return False, 'Grease Pencil brush assets are unavailable'
        else:
            tool = _tool(context)
            if not tool or not tool.use_brushes or not _brush(context):
                return False, 'Activate a Grease Pencil brush first'
        return True, ''
    except _ERRORS:
        return False, 'Grease Pencil drawing is unavailable'


def _settings(popup, context):
    from bl_ui.properties_paint_common import brush_basic_grease_pencil_paint_settings

    brush = _brush(context)
    layout = popup.layout
    if not brush or context.mode != _MODE or not _tool(context):
        layout.label(text='Activate a Grease Pencil brush first', icon='INFO')
        return
    layout.label(text=brush.name, icon='BRUSH_DATA', translate=False)
    layout.use_property_split = True
    layout.use_property_decorate = False
    brush_basic_grease_pencil_paint_settings(layout, context, brush, None, compact=False)


def _drawing(context):
    tool = _tool(context)
    brush = _brush(context)
    return bool(tool and tool.idname == 'builtin.brush' and tool.use_brushes and
                brush and brush.gpencil_brush_type == 'DRAW')


def _enter(context, options):
    import bpy

    obj = context.active_object
    entering = context.mode == 'OBJECT'
    toggle = bpy.ops.grease_pencil.paintmode_toggle
    previous = ''
    try:
        if entering and 'FINISHED' not in toggle('EXEC_DEFAULT', True):
            return {'CANCELLED'}
        if context.active_object != obj or context.mode != _MODE:
            raise RuntimeError
        tool = _tool(context)
        previous = tool.idname if tool else ''
        if previous != 'builtin.brush':
            bpy.ops.wm.tool_set_by_id('EXEC_DEFAULT', False, name='builtin.brush', space_type='VIEW_3D')
        # The generic tool may have remembered Tint. Preserve an existing Draw
        # brush; otherwise use Blender's own GPencilDraw default asset.
        if not _drawing(context):
            bpy.ops.brush.asset_activate('EXEC_DEFAULT', False, asset_library_type='ESSENTIALS',
                                         relative_asset_identifier=_PENCIL, use_toggle=False)
        if (context.active_object != obj or not _drawing(context) or
                not bpy.ops.grease_pencil.brush_stroke.poll()):
            raise RuntimeError
        if options:
            gp = _brush(context).gpencil_settings
            mat = gp.material if gp.use_material_pin else obj.active_material
            if mat and not mat.grease_pencil:
                raise RuntimeError
            status = bpy.ops.wm.call_panel('EXEC_DEFAULT', False, name=_ADVANCED, keep_open=True)
            if not status.intersection({'INTERFACE', 'FINISHED'}):
                raise RuntimeError
        if entering:
            from . import paint_return
            paint_return.remember(context)
        return {'FINISHED'}
    except _ERRORS:
        if context.active_object == obj and context.mode == _MODE:
            try:
                tool = _tool(context)
                if previous and (not tool or tool.idname != previous):
                    bpy.ops.wm.tool_set_by_id('EXEC_DEFAULT', False, name=previous, space_type='VIEW_3D')
            finally:
                if entering and context.active_object == obj and context.mode == _MODE and toggle.poll():
                    toggle('EXEC_DEFAULT', False)
        return {'CANCELLED'}


def run(context, suffix):
    if not available(context, suffix)[0] or context.window.modal_operators:
        return {'CANCELLED'}
    import bpy

    try:
        if suffix == 'get_brush':
            status = bpy.ops.wm.call_asset_shelf_popover('INVOKE_DEFAULT', False, name=_SHELF)
            return {'FINISHED'} if 'INTERFACE' in status else status
        if suffix == 'template_brush_settings':
            context.window_manager.popover(_settings, ui_units_x=17)
            return {'FINISHED'}
        return _enter(context, suffix == _OPTIONS)
    except _ERRORS:
        return {'CANCELLED'}
