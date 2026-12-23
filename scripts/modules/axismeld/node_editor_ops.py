# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Node editor commands for the Maya layout. Operate only on the current edit tree."""

import bpy

from . import node_attributes, node_flow_select
from .editor_keys import NODE_OPS, owns_event


_ATTRIBUTES = ('COLLAPSE', 'CONNECTED', 'ALL')
_SELECT = ('UPSTREAM', 'DOWNSTREAM', 'BOTH')
_ZOOM = ('ZOOM_IN', 'ZOOM_OUT')
_TREES = {'ShaderNodeTree', 'GeometryNodeTree', 'CompositorNodeTree'}


def _enabled(context):
    from bl_ui.space_axismeld_layout import is_maya_panel
    area, space = context.area, context.space_data
    return bool(area and area.type == 'NODE_EDITOR' and area.spaces.active == space and
                space.tree_type in _TREES and space.edit_tree and
                space.tree_type == space.edit_tree.bl_idname and is_maya_panel(context))


def _available(context, action):
    if not _enabled(context) or context.window_manager.is_interface_locked:
        return False
    if action in _ATTRIBUTES:
        return node_attributes.available(context, action)
    if action in _SELECT:
        return node_flow_select.available(context, action)
    if action in _ZOOM:
        return bpy.ops.view2d.zoom_in.poll() if action == 'ZOOM_IN' else bpy.ops.view2d.zoom_out.poll()
    if action == 'LINK' and bpy.ops.node.link_make.poll():
        nodes = (n for n in context.space_data.edit_tree.nodes if n.select and n.bl_idname != 'NodeFrame')
        return next(nodes, None) is not None and next(nodes, None) is not None
    return False


class _NodeAction:
    bl_options = {'INTERNAL', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return _available(context, cls.action)

    def invoke(self, context, event):
        if ((event.is_repeat and self.action not in _ZOOM) or
                not owns_event(context, NODE_OPS[self.action], event)):
            return {'PASS_THROUGH'}
        return self.execute(context)

    def execute(self, context):
        if not _available(context, self.action):
            return {'CANCELLED'}
        if self.action in _ATTRIBUTES:
            result = node_attributes.run(context, self.action)
        elif self.action in _SELECT:
            result = node_flow_select.run(context, self.action)
        elif self.action == 'LINK':
            return bpy.ops.node.link_make('EXEC_DEFAULT', True, replace=False)
        elif self.action == 'ZOOM_IN':
            return bpy.ops.view2d.zoom_in('EXEC_DEFAULT', False)
        elif self.action == 'ZOOM_OUT':
            return bpy.ops.view2d.zoom_out('EXEC_DEFAULT', False)
        else:
            return {'CANCELLED'}
        if 'FINISHED' in result:
            context.area.tag_redraw()
        return result


class NODE_OT_axismeld_node_collapse(_NodeAction, bpy.types.Operator):
    action = 'COLLAPSE'
    bl_idname = NODE_OPS[action]
    bl_label = 'Hide Node Attributes'
    bl_description = 'Collapse selected nodes without changing their socket display choices'


class NODE_OT_axismeld_node_connected(_NodeAction, bpy.types.Operator):
    action = 'CONNECTED'
    bl_idname = NODE_OPS[action]
    bl_label = 'Show Connected Attributes'
    bl_description = 'Expand selected nodes and hide their unused sockets'


class NODE_OT_axismeld_node_all(_NodeAction, bpy.types.Operator):
    action = 'ALL'
    bl_idname = NODE_OPS[action]
    bl_label = 'Show All Attributes'
    bl_description = 'Expand selected nodes and show all available sockets'


class NODE_OT_axismeld_node_upstream(_NodeAction, bpy.types.Operator):
    action = 'UPSTREAM'
    bl_idname = NODE_OPS[action]
    bl_label = 'Select Upstream Nodes'
    bl_description = 'Extend selection through all upstream links in this node tree'


class NODE_OT_axismeld_node_downstream(_NodeAction, bpy.types.Operator):
    action = 'DOWNSTREAM'
    bl_idname = NODE_OPS[action]
    bl_label = 'Select Downstream Nodes'
    bl_description = 'Extend selection through all downstream links in this node tree'


class NODE_OT_axismeld_node_both(_NodeAction, bpy.types.Operator):
    action = 'BOTH'
    bl_idname = NODE_OPS[action]
    bl_label = 'Select Connected Nodes'
    bl_description = 'Select all upstream and downstream nodes from the original selection'


class NODE_OT_axismeld_node_zoom_in(_NodeAction, bpy.types.Operator):
    action = 'ZOOM_IN'
    bl_idname = NODE_OPS[action]
    bl_label = 'Zoom In'
    bl_options = {'INTERNAL'}


class NODE_OT_axismeld_node_zoom_out(_NodeAction, bpy.types.Operator):
    action = 'ZOOM_OUT'
    bl_idname = NODE_OPS[action]
    bl_label = 'Zoom Out'
    bl_options = {'INTERNAL'}


class NODE_OT_axismeld_node_link(_NodeAction, bpy.types.Operator):
    action = 'LINK'
    bl_idname = NODE_OPS[action]
    bl_label = 'Connect Selected Nodes'
    bl_description = 'Make links using Blender socket matching without replacing existing links'
    bl_options = {'INTERNAL'}


def draw(layout, context, *, attributes=False):
    if not _enabled(context):
        return
    layout.separator()
    group = layout.column(align=True)
    group.operator_context = 'EXEC_REGION_WIN'
    for action in (_ATTRIBUTES if attributes else _SELECT):
        group.operator(NODE_OPS[action])


classes = (NODE_OT_axismeld_node_collapse, NODE_OT_axismeld_node_connected, NODE_OT_axismeld_node_all,
           NODE_OT_axismeld_node_upstream, NODE_OT_axismeld_node_downstream, NODE_OT_axismeld_node_both,
           NODE_OT_axismeld_node_zoom_in, NODE_OT_axismeld_node_zoom_out, NODE_OT_axismeld_node_link)
