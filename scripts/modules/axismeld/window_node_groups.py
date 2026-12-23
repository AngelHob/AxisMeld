# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native geometry modifiers and independent pinned node editors."""

import bpy
from bpy.props import EnumProperty, StringProperty

from . import menubar_runtime, popup_choices
from .translations import iface


CREATE = 'create.geometry_nodes_modifier'
GROUPS = {'editor.geometry_groups': ('GeometryNodeTree', 'editor.geometry_nodes'),
          'editor.shader_groups': ('ShaderNodeTree', 'editor.shader')}
_ERRORS = (AttributeError, IndexError, ReferenceError, RuntimeError, TypeError, ValueError)
_MESH = 'Select an editable local object that supports Geometry Nodes in Object Mode'


def target(context, key):
    if key != CREATE:
        return None
    obj = context.object
    if (not obj or context.mode != 'OBJECT' or obj != context.view_layer.objects.active or
            context.area.type != 'VIEW_3D' or context.region.type != 'WINDOW' or
            not obj.select_get(view_layer=context.view_layer) or not obj.is_editable or
            obj.library or obj.override_library or not context.scene.is_editable or
            not obj.visible_get(view_layer=context.view_layer, viewport=context.space_data) or
            not bpy.ops.node.new_geometry_nodes_modifier.poll()):
        return None
    return (context.scene.session_uid, context.view_layer.as_pointer(), obj.session_uid)


def available(context, key):
    try:
        if context.window_manager.is_interface_locked or context.screen.is_animation_playing:
            return False, 'Stop playback and finish other operations first'
        if key == CREATE:
            return (True, '') if target(context, key) else (False, _MESH)
        if key in GROUPS and not bpy.app.background and bpy.ops.wm.window_new.poll():
            if not bpy.data.node_groups:
                return False, 'No node groups in this file'
            return True, ''
    except _ERRORS:
        pass
    return False, 'Source window is unavailable'


def _groups(key):
    kind, _ = GROUPS[key]
    for group in bpy.data.node_groups:
        if (group.bl_idname == kind and not group.is_missing and not group.is_embedded_data and
                (kind != 'GeometryNodeTree' or group.is_modifier)):
            yield group


def _identity(group):
    lib = group.library
    return (group.session_uid, group.name_full, lib.session_uid if lib else 0, group.bl_idname)


def resolve(key, record):
    return next((group for group in _groups(key) if _identity(group) == record), None)


class NODE_OT_axismeld_browse_node_group(bpy.types.Operator):
    bl_idname = 'node.axismeld_browse_node_group'
    bl_label = 'Open Node Group in New Window'
    bl_options = {'INTERNAL'}
    bl_property = 'group'

    kind: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    choice_request: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    group: EnumProperty(name='Node Group', items=popup_choices.items('group'), options={'SKIP_SAVE'})

    def invoke(self, context, _event):
        if self.kind not in GROUPS or not available(context, self.kind)[0]:
            return {'CANCELLED'}
        token = menubar_runtime.source_token(context)
        if not token:
            return {'CANCELLED'}
        rows = tuple(sorted((_identity(group) for group in _groups(self.kind)),
                            key=lambda row: (row[1].casefold(), row[0])))
        if not rows:
            self.report({'INFO'}, iface('No geometry modifier groups in this file' if
                                        self.kind == 'editor.geometry_groups' else
                                        'No shader node groups in this file'))
            return {'CANCELLED'}
        return popup_choices.search(self, context, (token, self.kind, rows),
                                    group=[(str(i), record[1], '') for i, record in enumerate(rows)])

    def execute(self, context):
        from . import menubar_actions

        try:
            request = popup_choices.take_search(self, context)
            if not request:
                return {'CANCELLED'}
            (token, kind, rows), choice = request
            if self.kind != kind or not choice.isdecimal():
                return {'CANCELLED'}
            source = menubar_runtime._from_token(context, token, False)
            record = rows[int(choice)]
            if source:
                with menubar_runtime._override(source):
                    ctx = bpy.context
                    if available(ctx, self.kind)[0] and resolve(self.kind, record):
                        return menubar_actions._open_editor(ctx, GROUPS[self.kind][1],
                                                            group=(self.kind, record))
        except _ERRORS:
            pass
        self.report({'WARNING'}, iface('Node group or source changed. Reopen the browser.'))
        return {'CANCELLED'}


def run(context, key):
    if not available(context, key)[0]:
        return {'CANCELLED'}
    if key == CREATE:
        return bpy.ops.node.new_geometry_nodes_modifier('EXEC_DEFAULT', True)
    return bpy.ops.node.axismeld_browse_node_group('INVOKE_DEFAULT', False, kind=key)


classes = (NODE_OT_axismeld_browse_node_group,)
