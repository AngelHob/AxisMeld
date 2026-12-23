# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Choose a native node editor in a separate window, without replacing the source area."""

import bpy
from bpy.props import StringProperty

from . import menubar_actions, menubar_runtime
from .translations import iface


KEY = 'editor.nodes'
_CHOICES = ('editor.geometry_nodes', 'editor.compositor')


def _origin(context):
    try:
        source = menubar_runtime._base(context)
        if not source or source.screen != context.screen or source.window.workspace != context.workspace:
            return ''
        return ':'.join(map(str, (source.window.as_pointer(), source.screen.session_uid,
                                  context.workspace.session_uid, source.scene.session_uid,
                                  source.view_layer.as_pointer())))
    except (AttributeError, ReferenceError, RuntimeError):
        return ''


def available(context):
    if not _origin(context):
        return False, 'Source window is unavailable'
    for key in _CHOICES:
        allowed, reason = menubar_actions.available(context, key)
        if allowed:
            return True, ''
    return False, reason


def run(context):
    origin = _origin(context)
    if not origin:
        return {'CANCELLED'}
    return bpy.ops.screen.axismeld_window_node_choice('EXEC_DEFAULT', False, origin=origin, target='')


class SCREEN_OT_axismeld_window_node_choice(bpy.types.Operator):
    bl_idname = 'screen.axismeld_window_node_choice'
    bl_label = 'Node Editor'
    bl_options = {'INTERNAL'}

    origin: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        origin = self.origin
        if not origin or origin != _origin(context):
            return {'CANCELLED'}
        if self.target:
            if self.target not in _CHOICES:
                return {'CANCELLED'}
            return menubar_actions.run(context, self.target)
        if not available(context)[0]:
            return {'CANCELLED'}

        def draw(menu, ctx):
            if origin != _origin(ctx):
                return
            menu.layout.operator_context = 'EXEC_DEFAULT'
            for key in _CHOICES:
                action = menubar_actions.ACTIONS[key]
                row = menu.layout.row()
                row.enabled = menubar_actions.available(ctx, key)[0]
                op = row.operator('screen.axismeld_window_node_choice', text=action['label'], icon=action['icon'])
                op.origin, op.target = origin, key

        context.window_manager.popup_menu(draw, title=iface('Node Editor'))
        return {'FINISHED'}


classes = (SCREEN_OT_axismeld_window_node_choice,)
