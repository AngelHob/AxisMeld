# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Pass the actual Bisect drag to Blender's Box Select when nothing can be cut."""

import bpy

from .commands import PRESET_NAME

_BISECT = '3D View Tool: Edit Mesh, Bisect'
_BOX = '3D View Tool: Select Box (fallback)'
_ID = 'axismeld.empty_tool_select'


def _ordinary(item):
    return (item.type == 'LEFTMOUSE' and item.key_modifier == 'NONE' and
            (item.any or not any(getattr(item, key) == 1 for key in
                                 ('ctrl', 'shift', 'alt', 'oskey', 'hyper'))))


def _original_drag(config, name, expected):
    km = config.keymaps.get(name)
    if not km or km.space_type != 'VIEW_3D' or km.region_type != 'WINDOW':
        return False
    found = set()
    for item in km.keymap_items:
        if item.idname in expected and (item.is_user_modified or item.is_user_defined):
            return False
        if not item.active or item.value not in {'ANY', 'PRESS', 'CLICK_DRAG'} or not _ordinary(item):
            continue
        if item.idname not in expected or item.value != 'CLICK_DRAG' or item.idname in found:
            return False
        found.add(item.idname)
    return found == expected


def _box_fallback(context, tool):
    if tool.idname_fallback:
        return tool.idname_fallback == 'builtin.select_box'
    # wm_toolsystem discards the fallback name for tools without a fallback
    # gizmo. Resolve the same selection group used on tool activation.
    from bl_ui.space_toolsystem_common import ToolSelectPanelHelper
    from bl_ui.space_axismeld_menubar import enabled
    cls = ToolSelectPanelHelper._tool_class_from_space_type('VIEW_3D')
    if not cls or cls.tool_fallback_id != 'builtin.select' or not enabled(context):
        return False
    if cls.tool_fallback_id not in cls._tool_group_active:
        return True
    item, _, _ = cls._tool_get_by_id_active_with_group(context, cls.tool_fallback_id)
    return bool(item and item.idname == 'builtin.select_box')


class AXISMELD_OT_empty_tool_select(bpy.types.Macro):
    bl_idname = _ID
    bl_label = 'Box Select Before Bisect'
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def register(cls):
        cls.define('VIEW3D_OT_select_box')

    @classmethod
    def poll(cls, context):
        from bl_ui.space_axismeld_layout import is_maya_panel

        configs = context.window_manager.keyconfigs
        if (context.mode != 'EDIT_MESH' or getattr(context.area, 'type', '') != 'VIEW_3D' or
                getattr(context.region, 'type', '') != 'WINDOW' or
                getattr(configs.active, 'name', '') != PRESET_NAME or not is_maya_panel(context) or
                context.tool_settings.workspace_tool_type != 'FALLBACK' or
                sum(context.tool_settings.mesh_select_mode) != 1):
            return False
        tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
        if not tool or tool.idname != 'builtin.bisect' or not _box_fallback(context, tool):
            return False
        obj = context.edit_object
        if not obj or obj != context.active_object or tuple(context.objects_in_mode) != (obj,):
            return False
        mesh = obj.data
        if mesh.total_vert_sel or mesh.total_edge_sel or mesh.total_face_sel:
            return False
        return bool(configs.user and
                    _original_drag(configs.user, _BISECT, {_ID, 'mesh.bisect'}) and
                    _original_drag(configs.user, _BOX, {'view3d.select_box'}))


classes = (AXISMELD_OT_empty_tool_select,)
