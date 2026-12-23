# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Wait for either the stock Tab search or one transient mesh selection stroke."""

import bpy

from .commands import PRESET_NAME
from .empty_tool_select import _original_drag
from .virtual_time import _inside


_ID = 'screen.axismeld_tab_stroke'
_BOX = '3D View Tool: Select Box'
_FALLBACK = _BOX + ' (fallback)'
_TRANSFORMS = {'builtin.move': '3D View Tool: Move', 'builtin.rotate': '3D View Tool: Rotate',
               'builtin.scale': '3D View Tool: Scale'}
_MODS = ('ctrl', 'shift', 'alt', 'oskey', 'hyper')


def _source(context):
    from bl_ui.space_axismeld_layout import is_maya_panel

    win, wm = context.window, context.window_manager
    area, region = context.area, context.region
    obj = context.edit_object
    if (context.mode != 'EDIT_MESH' or not win or not obj or obj.type != 'MESH' or
            not area or area.type != 'VIEW_3D' or not region or region.type != 'WINDOW' or
            not context.region_data or context.space_data != area.spaces.active or
            getattr(context.space_data, 'axismeld_drag_selection', True) or
            wm.is_interface_locked or getattr(wm.keyconfigs.active, 'name', '') != PRESET_NAME or
            win.screen != context.screen or win.scene != context.scene or
            win.workspace != context.workspace or win.view_layer != context.view_layer or
            not is_maya_panel(context)):
        return None
    tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
    if not tool:
        return None
    if tool.idname != 'builtin.select_box' and (
            tool.idname not in _TRANSFORMS or context.tool_settings.workspace_tool_type != 'FALLBACK' or
            tool.idname_fallback != 'builtin.select_box'):
        return None
    return (win.as_pointer(), context.screen.session_uid, context.workspace.session_uid,
            context.scene.session_uid, context.view_layer.as_pointer(), area.as_pointer(),
            context.space_data.as_pointer(), region.as_pointer(), obj.session_uid, obj.data.session_uid,
            tuple(context.tool_settings.mesh_select_mode), tool.idname)


def _free(context, tool):
    from .keymap import _map_modes
    from .quad_guard import tab_free

    if not tab_free(context):
        return False
    configs = context.window_manager.keyconfigs
    box = _BOX if tool == 'builtin.select_box' else _FALLBACK
    if not _original_drag(configs.user, box, {'view3d.select_box'}):
        return False
    tools = {box, _TRANSFORMS.get(tool)}
    found = False
    for config in (configs.user, configs.addon):
        if not config:
            continue
        for km in config.keymaps:
            if ('Mesh' not in _map_modes(km) or
                    (km.name.startswith('3D View Tool:') and km.name not in tools)):
                continue
            for item in km.keymap_items:
                if not item.active or item.type not in {'TAB', 'LEFTMOUSE'}:
                    continue
                if not item.any and any(getattr(item, m) == 1 for m in _MODS):
                    continue
                if item.type == 'LEFTMOUSE':
                    if item.key_modifier == 'TAB':
                        return False
                    continue
                if item.key_modifier != 'NONE':
                    continue
                # tab_free already requires the ordinary unmodified search in the merged 3D map.
                if config == configs.user and not km.name.startswith('3D View Tool:'):
                    continue
                if (found or config != configs.user or km.name != box or item.idname != _ID or
                        item.id <= 0 or item.is_user_modified or item.is_user_defined or
                        item.value != 'PRESS' or item.repeat or item.any or any(getattr(item, m) for m in _MODS)):
                    return False
                found = True
    return found


class SCREEN_OT_axismeld_tab_stroke(bpy.types.Operator):
    bl_idname = _ID
    bl_label = 'Temporary Drag Selection'
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        return _source(context) is not None

    def invoke(self, context, event):
        if (event.type != 'TAB' or event.value != 'PRESS' or event.is_repeat or
                any(getattr(event, m) for m in _MODS) or context.window.modal_operators or
                not _inside(context, event)):
            return {'PASS_THROUGH'}
        self._owner = _source(context)
        if (not self._owner or 'axismeld_tab_drag' not in bpy.ops.view3d.select_box.get_rna_type().properties or
                not _free(context, self._owner[-1]) or not bpy.ops.wm.search_menu.poll()):
            return {'PASS_THROUGH'}
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def modal(self, context, event):
        if event.type == 'WINDOW_DEACTIVATE':
            return {'CANCELLED', 'PASS_THROUGH'}
        if event.type == 'TAB' and event.value == 'PRESS':
            return {'RUNNING_MODAL'}
        if event.type in {'MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'} or event.type.startswith('TIMER'):
            return {'PASS_THROUGH'}
        search = event.type == 'TAB' and event.value == 'RELEASE'
        stroke = event.type == 'LEFTMOUSE' and event.value == 'PRESS'
        if (not (search or stroke) or any(getattr(event, m) for m in _MODS) or
                self._owner != _source(context) or not _inside(context, event) or
                not _free(context, self._owner[-1])):
            return {'CANCELLED', 'PASS_THROUGH'}
        if search:
            if bpy.ops.wm.search_menu.poll():
                bpy.ops.wm.search_menu('INVOKE_DEFAULT')
            return {'CANCELLED'}
        if not bpy.ops.view3d.select_box.poll():
            return {'CANCELLED', 'PASS_THROUGH'}
        status = bpy.ops.view3d.select_box('INVOKE_DEFAULT', True, wait_for_input=False,
                                         mode='XOR', axismeld_tab_drag=True)
        # The native gesture owns further events, release and undo.
        if 'PASS_THROUGH' in status:
            return {'CANCELLED', 'PASS_THROUGH'}
        return {'FINISHED'} if status & {'RUNNING_MODAL', 'FINISHED'} else {'CANCELLED'}


classes = (SCREEN_OT_axismeld_tab_stroke,)
