# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Enter native sculpting for one resolved Object marking-menu target."""

import bpy

from . import sculpt_brushes
from .object_modeling_hotbox import object_modeling_targets


_ERRORS = (AttributeError, KeyError, ReferenceError, RuntimeError, TypeError, ValueError)


def _tool(context):
    return context.workspace.tools.from_space_view3d_mode('SCULPT', create=False)


def allowed(context, obj):
    try:
        if not obj or obj.type != 'MESH' or context.mode != 'OBJECT':
            return False
        uid = '' if obj.select_get(view_layer=context.view_layer) else str(obj.session_uid)
        if object_modeling_targets(context, uid) != (obj,):
            return False
        mesh = obj.data
        # Object.use_dynamic_topology_sculpting alone cannot see pending re-entry.
        if (getattr(mesh, 'axismeld_dyntopo_pending', True) or obj.use_dynamic_topology_sculpting or
                obj.library or mesh.library or mesh.users != 1 or obj.users_scene != (context.scene,) or
                obj.modifiers or mesh.shape_keys or mesh.is_editmode or not mesh.polygons or
                obj.display_type not in {'SOLID', 'TEXTURED'} or obj.instance_type != 'NONE' or
                mesh.attributes.get('.sculpt_face_set') is not None):
            return False
        tool = _tool(context)
        if tool and tool.idname and tool.idname != 'builtin.brush' and not tool.idname.startswith('builtin_brush.'):
            return False
        paint = context.tool_settings.sculpt
        return not paint or not paint.brush or paint.brush.use_paint_sculpt
    except _ERRORS:
        return False


def _brush_ready(context, allow_default):
    if not sculpt_brushes.available(context, 'sculpt.sculpt'):
        return False
    paint = context.tool_settings.sculpt
    if not paint:
        return False
    tool = _tool(context)
    if paint.brush:
        return bool(tool and tool.use_brushes and paint.brush.use_paint_sculpt)
    if not allow_default or paint.brush_asset_reference:
        return False
    _, name, _ = sculpt_brushes.BRUSHES['sculpt.sculpt']
    result = bpy.ops.brush.asset_activate(
        'EXEC_DEFAULT', False, asset_library_type='ESSENTIALS',
        relative_asset_identifier=sculpt_brushes.ASSET_PATH + name, use_toggle=False)
    return 'FINISHED' in result and sculpt_brushes.active(context, 'sculpt.sculpt')


def _brush_reference(context):
    paint = context.tool_settings.sculpt
    ref = paint and paint.brush_asset_reference
    if not ref:
        if paint and paint.brush:
            raise ValueError
        return None
    if ref.asset_library_type != 'ESSENTIALS' or not ref.relative_asset_identifier:
        raise ValueError
    return (ref.asset_library_type, ref.asset_library_identifier, ref.relative_asset_identifier)


def can_replace_brush(context):
    try:
        _brush_reference(context)
        return True
    except _ERRORS:
        return False


def _restore_brush(context, tool_id, reference):
    tool = _tool(context)
    if tool_id and (not tool or tool.idname != tool_id):
        bpy.ops.wm.tool_set_by_id('EXEC_DEFAULT', False, name=tool_id, space_type='VIEW_3D')
    if reference:
        try:
            unchanged = _brush_reference(context) == reference and context.tool_settings.sculpt.brush
        except _ERRORS:
            unchanged = False
        if not unchanged:
            library, identifier, asset = reference
            bpy.ops.brush.asset_activate(
                'EXEC_DEFAULT', False, asset_library_type=library, asset_library_identifier=identifier,
                relative_asset_identifier=asset, use_toggle=False)
        if _brush_reference(context) != reference or not context.tool_settings.sculpt.brush:
            raise RuntimeError
    if tool_id and _tool(context).idname != tool_id:
        raise RuntimeError


def run(context, obj, operator, *, options=False, brush_command=''):
    from bl_ui.space_axismeld_dock import menu_panel
    from bl_ui.space_axismeld_layout import _t

    if not allowed(context, obj):
        return {'CANCELLED'}
    if options and not menu_panel(context, 'TOOL', show=False)[0]:
        operator.report({'WARNING'}, _t(context, 'Tool Settings unavailable in this view',
                                      '当前视图无法打开工具设置'))
        return {'CANCELLED'}
    layer = context.view_layer
    previous = layer.objects.active
    selected = obj.select_get(view_layer=layer)
    if brush_command:
        if (brush_command not in sculpt_brushes.BRUSHES or not selected or previous != obj or
                not can_replace_brush(context)):
            return {'CANCELLED'}
        reference = _brush_reference(context)
        tool = _tool(context)
        tool_id = tool.idname if tool else ''
    paint = context.tool_settings.sculpt
    allow_default = not paint or not (paint.brush or paint.brush_asset_reference)
    toggle = bpy.ops.sculpt.sculptmode_toggle
    try:
        if not selected:
            obj.select_set(True, view_layer=layer)
        if previous != obj:
            layer.objects.active = obj
        if (context.active_object != obj or not obj.select_get(view_layer=layer) or
                not allowed(context, obj) or not toggle.poll()):
            raise RuntimeError
        if ('FINISHED' not in toggle('EXEC_DEFAULT', False) or obj.mode != 'SCULPT' or
                context.sculpt_object != obj):
            raise RuntimeError
        if brush_command:
            from . import modeling_adapter
            # On first entry Blender may initialize the active brush and the tool.
            if not reference:
                reference = _brush_reference(context)
            if not reference or not context.tool_settings.sculpt.brush:
                raise RuntimeError
            if not tool_id:
                tool = _tool(context)
                tool_id = tool.idname if tool else ''
            if not sculpt_brushes.active(context, brush_command):
                result = modeling_adapter.run(context, brush_command, invoke=False)
                if 'FINISHED' not in result or not sculpt_brushes.active(context, brush_command):
                    raise RuntimeError
        elif not _brush_ready(context, allow_default):
            raise RuntimeError
        if options and not menu_panel(context, 'TOOL', show=True)[0]:
            raise RuntimeError
    except _ERRORS:
        restored = True
        if brush_command and obj.mode == 'SCULPT' and context.active_object == obj:
            try:
                _restore_brush(context, tool_id, reference)
            except _ERRORS:
                # A failed asset lookup must not prevent restoring Object Mode.
                restored = False
        try:
            if obj.mode == 'SCULPT' and context.active_object == obj and toggle.poll():
                toggle('EXEC_DEFAULT', False)
            if obj.mode != 'OBJECT':
                raise RuntimeError
            if obj.select_get(view_layer=layer) != selected:
                obj.select_set(selected, view_layer=layer)
            if layer.objects.active != previous:
                layer.objects.active = previous
            if not restored or layer.objects.active != previous or obj.select_get(view_layer=layer) != selected:
                raise RuntimeError
        except _ERRORS:
            operator.report({'ERROR'}, _t(context, 'Incomplete rollback. Undo this operation.',
                                         '回滚未完成，请撤销本次操作。'))
            return {'FINISHED'}
        operator.report({'WARNING'}, _t(context, 'Could not activate the sculpt brush or its settings',
                                        '无法启用雕刻笔刷或打开工具设置'))
        return {'CANCELLED'}
    # Only here has entry succeeded, including any requested sidebar. The earlier
    # FINISHED return is reserved for recovery via Undo and is not a new session.
    from . import paint_return
    paint_return.remember(context)
    return {'FINISHED'}
