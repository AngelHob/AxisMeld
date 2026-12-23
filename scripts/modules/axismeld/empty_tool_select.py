# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pass an uncuttable interactive Bisect drag to the native Box or Lasso gesture."""

import bpy

from .commands import PRESET_NAME

_BISECT = '3D View Tool: Edit Mesh, Bisect'
_BOX = '3D View Tool: Select Box (fallback)'
_LASSO = '3D View Tool: Select Lasso (fallback)'
_ID = 'mesh.axismeld_empty_tool_select'
_LASSO_ID = 'mesh.axismeld_empty_tool_lasso'


def _ordinary(item):
    return (item.type == 'LEFTMOUSE' and item.key_modifier == 'NONE' and
            (item.any or not any(getattr(item, key) == 1 for key in
                                 ('ctrl', 'shift', 'alt', 'oskey', 'hyper'))))


def _original_drag(config, name, expected, companion=None):
    km = config.keymaps.get(name)
    if not km or km.space_type != 'VIEW_3D' or km.region_type != 'WINDOW':
        return False
    found = set()
    for item in km.keymap_items:
        if item.idname in expected and (item.is_user_modified or item.is_user_defined):
            return False
        if not item.active or item.value not in {'ANY', 'PRESS', 'CLICK_DRAG'} or not _ordinary(item):
            continue
        if item.idname == companion and not (item.is_user_modified or item.is_user_defined):
            # The other stock macro has a mutually exclusive poll.
            continue
        if item.idname == 'mesh.bisect':
            props = item.properties
            if (props.axismeld_plane != 'OFF' or
                    (props.is_property_set('plane_co') and props.is_property_set('plane_no'))):
                return False
        if item.idname not in expected or item.value != 'CLICK_DRAG' or item.idname in found:
            return False
        found.add(item.idname)
    return found == expected


def _fallback(context, tool):
    if tool.idname_fallback:
        return tool.idname_fallback
    # Bisect has no fallback gizmo. Read the same Q group as tool activation,
    # without storing the implicit default or changing the next Q cycle.
    from bl_ui.space_toolsystem_common import ToolSelectPanelHelper
    from bl_ui.space_axismeld_menubar import enabled
    cls = ToolSelectPanelHelper._tool_class_from_space_type('VIEW_3D')
    if not cls or cls.tool_fallback_id != 'builtin.select' or not enabled(context):
        return None
    if cls.tool_fallback_id not in cls._tool_group_active:
        return 'builtin.select_box'
    item, _, _ = cls._tool_get_by_id_active_with_group(context, cls.tool_fallback_id)
    return item.idname if item else None


def _can_select(context, *, lasso):
    from bl_ui.space_axismeld_layout import is_maya_panel

    configs = context.window_manager.keyconfigs
    if (context.mode != 'EDIT_MESH' or getattr(context.area, 'type', '') != 'VIEW_3D' or
            getattr(context.region, 'type', '') != 'WINDOW' or context.region_data is None or
            getattr(configs.active, 'name', '') != PRESET_NAME or not is_maya_panel(context) or
            context.tool_settings.workspace_tool_type != 'FALLBACK' or
            sum(context.tool_settings.mesh_select_mode) != 1):
        return False
    tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
    expected = 'builtin.select_lasso' if lasso else 'builtin.select_box'
    if not tool or tool.idname != 'builtin.bisect' or _fallback(context, tool) != expected:
        return False

    # mesh_bisect_invoke accepts any edit mesh with selected edges. A few
    # isolated points alone are not a cut target. Do not inspect geometry.
    obj = context.edit_object
    if not obj or obj != context.active_object:
        return False
    objects = context.objects_in_mode_unique_data
    if not objects or any(ob.type != 'MESH' or ob.data.total_edge_sel or ob.data.total_face_sel
                          for ob in objects):
        return False
    macro, companion = (_LASSO_ID, _ID) if lasso else (_ID, _LASSO_ID)
    name, action = (_LASSO, 'view3d.select_lasso') if lasso else (_BOX, 'view3d.select_box')
    return bool(configs.user and
                _original_drag(configs.user, _BISECT, {macro, 'mesh.bisect'}, companion) and
                _original_drag(configs.user, name, {action}))


class MESH_OT_axismeld_empty_tool_select(bpy.types.Macro):
    bl_idname = _ID
    bl_label = 'Box Select Before Bisect'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def register(cls):
        cls.define('VIEW3D_OT_select_box')

    @classmethod
    def poll(cls, context):
        return _can_select(context, lasso=False)


class MESH_OT_axismeld_empty_tool_lasso(bpy.types.Macro):
    bl_idname = _LASSO_ID
    bl_label = 'Lasso Select Before Bisect'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def register(cls):
        cls.define('VIEW3D_OT_select_lasso')

    @classmethod
    def poll(cls, context):
        return _can_select(context, lasso=True)


classes = (MESH_OT_axismeld_empty_tool_select, MESH_OT_axismeld_empty_tool_lasso)
