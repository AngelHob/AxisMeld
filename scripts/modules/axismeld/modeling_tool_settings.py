# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Use the same active tool settings from Object and Edit mode."""
import bpy
from bpy.props import StringProperty

from . import modeling_tool_entries, property_navigation
from .translations import iface


def available(context, command, *, target_uid='', cache=None):
    from . import modeling_adapter
    from .object_modeling_hotbox import object_modeling_targets, snapshot_targets
    from .object_modeling_ops import entry_available
    body = command.removesuffix('.options')
    entry = modeling_tool_entries.ENTRIES.get(body)
    if not entry or command != body + '.options':
        return False, 'Unknown AxisMeld command'
    ok, reason = property_navigation.menu_panel(context, 'TOOL', hotbox=True)
    if not ok:
        return False, reason
    if context.mode == 'OBJECT':
        from . import shelf_mesh_entry
        if body in shelf_mesh_entry.MENU_TOOLS:
            if target_uid:
                return False, 'Select a mesh before opening the tool settings'
            return shelf_mesh_entry.menu_available(context, body, cache)
        if not entry.object_command:
            return False, 'Enter Mesh Edit Mode'
        targets = object_modeling_targets(context, target_uid) if target_uid else snapshot_targets(context, cache)
        if body == 'tool.mesh_poly_build':
            from .object_modeling_hotbox import quad_entry
            _, reason = quad_entry(context, targets, target_uid)
            return not reason, reason
        if not targets:
            return False, 'Select an eligible Mesh or a valid pointer target'
        if body in {'tool.mesh_crease', 'tool.mesh_connect', 'tool.mesh_target_weld'} and not entry_available(
                context, body, preview=True, target_uid=target_uid):
            return False, 'Use a single local unshared mesh without X-Ray, Local View or shape keys'
        return True, ''
    if target_uid or context.mode != 'EDIT_MESH':
        return False, 'Enter Mesh Edit Mode'
    return modeling_adapter.available(context, body, cache=cache)


class MESH_OT_axismeld_mesh_tool_settings(bpy.types.Operator):
    bl_idname = 'mesh.axismeld_mesh_tool_settings'
    bl_label = 'Modeling Tool Settings'
    bl_description = 'Activate the modeling tool and show its settings in the right sidebar'
    bl_options = {'INTERNAL', 'UNDO'}

    command: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})
    target_uid: StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    @classmethod
    def poll(cls, context):
        return bool(context.mode in {'OBJECT', 'EDIT_MESH'} and context.area and context.region and
                    context.area.type == 'VIEW_3D' and context.region.type == 'WINDOW')

    def execute(self, context):
        from . import object_modeling_ops
        ok, reason = available(context, self.command, target_uid=self.target_uid)
        if not ok:
            self.report({'WARNING'}, iface(reason))
            return {'CANCELLED'}
        body = self.command.removesuffix('.options')
        entry = modeling_tool_entries.ENTRIES[body]
        if context.mode == 'OBJECT':
            result = bpy.ops.object.axismeld_object_modeling_tool('EXEC_DEFAULT', False, command=entry.object_command,
                                                          target_uid=self.target_uid)
            if 'FINISHED' not in result:
                return {'CANCELLED'}
        else:
            try:
                if body == 'tool.mesh_target_weld':
                    object_modeling_ops._activate_weld(context)
                elif body == 'tool.mesh_append':
                    object_modeling_ops._set_tool(context, modeling_tool_entries.append_tool(context))
                else:
                    object_modeling_ops._set_tool(context, entry.tool)
            except (AttributeError, TypeError, RuntimeError, ValueError) as exc:
                self.report({'WARNING'}, str(exc))
                return {'CANCELLED'}
        # A mode change may have switched the sidebar. Preserve the completed
        # activation and its Undo boundary if a detached tab can no longer open.
        ok, reason = property_navigation.menu_panel(context, 'TOOL', hotbox=True, show=True)
        if not ok:
            self.report({'WARNING'}, iface(reason or 'Tool active. Open Tool Settings in the sidebar.'))
        return {'FINISHED'}


classes = (MESH_OT_axismeld_mesh_tool_settings,)
