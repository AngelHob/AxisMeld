# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Trusted shelf and menu buttons that activate an Edit tool and wait for a component pick."""

from types import MappingProxyType

from .object_modeling_hotbox import snapshot_targets


# The command passed between operators is independent of the label or user customization.
TOOLS = MappingProxyType({
    'extrude_region': 'FACE',
    'extrude_manifold': 'FACE',
    'extrude_along_normals': 'FACE',
    'extrude_individual': 'FACE',
    'inset_faces': 'FACE',
    'bevel': 'EDGE',
    'edge_slide': 'EDGE',
    'vertex_slide': 'VERT',
    'spin': 'EDGE',
    'bisect': 'FACE',
})
MENU_TOOLS = MappingProxyType({
    'tool.mesh_' + slug: key for key, slug in (
        ('extrude_region', 'extrude'), ('extrude_manifold', 'extrude_manifold'),
        ('extrude_along_normals', 'extrude_normals'), ('extrude_individual', 'extrude_individual'),
        ('inset_faces', 'inset'), ('bevel', 'bevel'), ('edge_slide', 'edge_slide'),
        ('vertex_slide', 'vertex_slide'), ('spin', 'spin'), ('bisect', 'bisect'),
    )
})
KEYS = MappingProxyType({'shelf.mesh.' + key: key for key in TOOLS})


def allowed(context, key, cache=None):
    from .commands import PRESET_NAME
    if (key not in TOOLS or context.mode != 'OBJECT' or not context.workspace or
            context.workspace.get('axismeld_maya_layout') != 1 or
            context.preferences.view.use_axismeld_blender_ui or
            getattr(context.window_manager.keyconfigs.active, 'name', '') != PRESET_NAME or
            getattr(context.space_data, 'type', '') != 'VIEW_3D' or context.space_data.local_view or
            context.window_manager.is_interface_locked or context.screen.is_animation_playing):
        return False
    targets = snapshot_targets(context, cache)
    if len(targets) != 1:
        return False
    obj = targets[0]
    mesh = obj.data
    if (obj != context.active_object or obj.is_instancer or obj.library or mesh.library or
            mesh.users != 1 or mesh.is_editmode):
        return False
    if TOOLS[key] == 'FACE' or key == 'edge_slide':
        return bool(mesh.polygons)
    return bool(mesh.edges)


def menu_available(context, command, cache=None):
    key = MENU_TOOLS[command]
    if allowed(context, key, cache):
        return True, ''
    if TOOLS[key] == 'FACE' or key == 'edge_slide':
        return False, 'Select one local, single-user mesh with faces in the Maya layout'
    return False, 'Select one local, single-user mesh with edges in the Maya layout'


def activate(context, key, obj, set_tool):
    import bpy
    if context.edit_object != obj or tuple(context.objects_in_mode) != (obj,):
        raise RuntimeError('Mesh selection changed before tool activation')
    name = 'builtin.' + key
    set_tool(context, name)
    domain = TOOLS[key]
    if key == 'bevel':
        tool = context.workspace.tools.from_space_view3d_mode('EDIT_MESH', create=False)
        if tool and tool.operator_properties('mesh.bevel').affect == 'VERTICES':
            domain = 'VERT'
    # The previous Edit selection can include every vertex (e.g. a new cube).
    # Starting this shelf tool in Object Mode should wait for an explicit pick.
    bpy.ops.mesh.select_all('EXEC_DEFAULT', False, action='DESELECT')
    mode = tuple(domain == value for value in ('VERT', 'EDGE', 'FACE'))
    if tuple(context.tool_settings.mesh_select_mode) != mode:
        bpy.ops.mesh.select_mode('EXEC_DEFAULT', False, type=domain, use_extend=False, use_expand=False)
    mesh = obj.data
    if (tuple(context.tool_settings.mesh_select_mode) != mode or
            mesh.total_vert_sel or mesh.total_edge_sel or mesh.total_face_sel):
        raise RuntimeError('Unable to enter the requested component mode with an empty selection')
