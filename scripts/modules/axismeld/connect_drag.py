# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Drag the active Connect setting. Selection and mesh commits remain independent."""

import bpy

from .commands import PRESET_NAME
from .translations import iface


_PARAMS = {'SLIDE': ('slide', 'Slide'), 'SEGMENTS': ('cuts', 'Segments'), 'PINCH': ('pinch', 'Pinch')}
_ERRORS = (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError, KeyError)


def _unclaimed(configs):
    from .keymap import _map_modes
    if not configs.user or not configs.active or configs.active.name != PRESET_NAME:
        return False
    for config in (configs.user, configs.addon):
        if not config:
            continue
        for km in config.keymaps:
            if 'Mesh' not in _map_modes(km):
                continue
            if km.name.startswith('3D View Tool:') and km.name != '3D View Tool: Select Box':
                continue
            for item in km.keymap_items:
                if (not item.active or item.type != 'MIDDLEMOUSE' or item.key_modifier != 'NONE' or
                        (not item.any and 1 in (item.ctrl, item.shift, item.alt, item.oskey, item.hyper))):
                    continue
                if item.idname == 'mesh.axismeld_connect_drag' and km.name == '3D View Tool: Select Box':
                    continue
                if config == configs.addon or item.is_user_defined or item.is_user_modified or item.id <= 0:
                    return False
    return True


def _tool(context):
    from . import connect_tool
    if (context.mode != 'EDIT_MESH' or not context.window or not context.workspace or
            not context.area or context.area.type != 'VIEW_3D' or not context.region or
            context.region.type != 'WINDOW' or not context.region_data or context.screen.is_animation_playing or
            context.window_manager.is_interface_locked or context.window.scene != context.scene or
            context.window.workspace != context.workspace or context.window.screen != context.screen or
            context.window.view_layer != context.view_layer or
            context.window_manager.keyconfigs.active.name != PRESET_NAME):
        return None
    tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
    if not (tool and tool.idname == connect_tool.TOOL and connect_tool.can_activate(context) and
            connect_tool._domain(context) in {'EDGE', 'FACE'} and
            not getattr(context.space_data, 'axismeld_isolate_session', 0)):
        return None
    return tool


def _identity(context, tool):
    mesh = context.edit_object.data
    return (context.workspace.session_uid, context.window.as_pointer(), context.screen.session_uid,
            context.scene.session_uid, context.view_layer.as_pointer(), context.area.as_pointer(),
            context.region.as_pointer(), context.space_data.as_pointer(), tool.as_pointer(),
            context.edit_object.session_uid, mesh.session_uid, tuple(context.tool_settings.mesh_select_mode),
            mesh.total_vert_sel, mesh.total_edge_sel, mesh.total_face_sel)


def _redraw(context, workspace):
    for win in context.window_manager.windows:
        if win.workspace == workspace:
            for area in win.screen.areas:
                if area.type in {'VIEW_3D', 'PROPERTIES'}:
                    area.tag_redraw()


class MESH_OT_axismeld_connect_drag(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_connect_drag'
    bl_label = 'Adjust Connect'
    bl_options = {'INTERNAL', 'BLOCKING'}

    @classmethod
    def poll(cls, context):
        return _tool(context) is not None

    def invoke(self, context, event):
        if (event.type != 'MIDDLEMOUSE' or event.value != 'CLICK_DRAG' or context.window.modal_operators or
                event.alt or event.ctrl or event.shift or event.oskey or event.hyper or
                not _unclaimed(context.window_manager.keyconfigs)):
            return {'PASS_THROUGH'}
        tool = _tool(context)
        if not tool or not bpy.ops.mesh.axismeld_connect_components.poll():
            return {'PASS_THROUGH'}
        props = tool.operator_properties('mesh.axismeld_connect_tool_commit')
        if props.drag_mode == 'PINCH' and props.cuts < 2:
            self.report({'INFO'}, iface('Pinch requires at least two segments'))
            return {'CANCELLED'}
        self._source = _identity(context, tool)
        self._mode = props.drag_mode
        self._field, self._label = _PARAMS[self._mode]
        self._initial = self._last = getattr(props, self._field)
        self._x = event.mouse_prev_press_x
        self._scale = max(0.1, context.preferences.system.ui_scale)
        try:
            self._set(context, props, event.mouse_x)
            context.window_manager.modal_handler_add(self)
            return {'RUNNING_MODAL'}
        except _ERRORS:
            return self._finish(context, False)

    def _set(self, context, props, mouse_x):
        delta = (mouse_x - self._x) / self._scale
        if self._field == 'cuts':
            value = max(1, min(50, self._initial + round(delta / 13.0)))
        elif self._field == 'slide':
            value = max(0.01, min(0.99, self._initial + delta / 280.0))
        else:
            value = max(-0.99, min(10, self._initial + delta / 100.0))
        setattr(props, self._field, value)
        self._last = getattr(props, self._field)
        number = str(self._last) if self._field == 'cuts' else f'{self._last:.3f}'
        context.workspace.status_text_set(iface('Connect') + '   ' + iface(self._label) + '  ' + number +
                                          '      ' + iface('Release to keep · Esc to restore'))
        _redraw(context, context.workspace)

    def _finish(self, context, keep):
        try:
            workspace = next((ws for ws in bpy.data.workspaces if ws.session_uid == self._source[0]), None)
            if workspace:
                workspace.status_text_set(None)
                tool = workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
                if (not keep and tool and tool.as_pointer() == self._source[8]
                        and tool.idname == 'builtin.axismeld_connect'):
                    props = tool.operator_properties('mesh.axismeld_connect_tool_commit')
                    if getattr(props, self._field) == self._last:
                        setattr(props, self._field, self._initial)
                _redraw(context, workspace)
        except _ERRORS:
            pass
        return {'FINISHED'} if keep else {'CANCELLED'}

    def modal(self, context, event):
        try:
            tool = _tool(context)
            if (event.type in {'ESC', 'RIGHTMOUSE', 'WINDOW_DEACTIVATE'} or not tool or event.alt or
                    _identity(context, tool) != self._source):
                return self._finish(context, False)
            props = tool.operator_properties('mesh.axismeld_connect_tool_commit')
            if props.drag_mode != self._mode or getattr(props, self._field) != self._last:
                return self._finish(context, False)
            release = event.type == 'MIDDLEMOUSE' and event.value == 'RELEASE'
            if release or event.type == 'MOUSEMOVE':
                self._set(context, props, event.mouse_x)
            if release:
                return self._finish(context, True)
            if event.value == 'PRESS' and event.type != 'MIDDLEMOUSE':
                # Release keyboard control so a shortcut can switch tools or commit normally.
                self._finish(context, True)
                return {'FINISHED', 'PASS_THROUGH'}
            return {'RUNNING_MODAL'}
        except _ERRORS:
            return self._finish(context, False)

    def cancel(self, context):
        self._finish(context, False)


classes = (MESH_OT_axismeld_connect_drag,)
