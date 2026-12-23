# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed bindings shared by the Mesh Tools menu and Shift-RMB."""
from typing import NamedTuple


class Entry(NamedTuple):
    name: str
    tool: str
    object_command: str
    rows: tuple


ENTRIES = {
    'tool.mesh_connect': Entry('Connect', 'builtin.axismeld_connect', 'tool.mesh_connect',
                               (('connect', 'EnterConnectTool', ''),)),
    'tool.mesh_crease': Entry('Crease', 'builtin.axismeld_crease', 'tool.mesh_crease',
                              (('crease_tool', 'PolyCreaseTool', 'PolyCreaseToolOptions'),)),
    'tool.mesh_poly_build': Entry('Quad Draw', 'builtin.axismeld_quad_draw', 'tool.object_mesh_poly_build',
                                  (('quad_draw', 'QuadDrawTool', ''),)),
    'tool.mesh_append': Entry('Append to Polygon', 'builtin.axismeld_append', 'tool.object_mesh_append',
                              (('append_to_polygon', 'AppendToPolygonTool', 'AppendToPolygonToolOptions'),)),
    'tool.mesh_knife': Entry('Multi-Cut', 'builtin.knife', 'tool.object_mesh_knife',
                             (('multi_cut', 'MultiCutTool', ''),)),
    'tool.mesh_loopcut': Entry('Insert Edge Loop', 'builtin.loop_cut', 'tool.object_mesh_loopcut',
                               (('insert_edge_loop', 'SplitEdgeRingTool', 'SplitEdgeRingToolOptions'),)),
    'tool.mesh_offset_loop': Entry('Offset Edge Loop', 'builtin.offset_edge_loop_cut', 'tool.object_mesh_offset_loop',
                                   (('offset_edge_loop', 'DuplicateEdges', 'DuplicateEdgesOptions'),)),
    'tool.mesh_edge_slide': Entry('Slide Edge', 'builtin.edge_slide', 'shelf.mesh.edge_slide',
                                  (('slide_edge', 'SlideEdgeTool', 'SlideEdgeToolOptions'),)),
    'tool.mesh_target_weld': Entry('Target Weld', 'builtin.axismeld_target_weld', 'tool.mesh_target_weld',
                                   (('target_weld', 'MergeVertexTool', 'MergeVertexToolOptions'),)),
}
BY_OBJECT = {entry.object_command: body + '.options' for body, entry in ENTRIES.items() if entry.object_command}
LAYOUT_HINT = 'This tool is available in the Maya layout.'
QUAD_HINT = 'Quad Draw requires one editable local mesh with single-user data and no shape keys'
APPEND_HINT = 'Click an open edge, add corners or boundary edges, then press Enter to append a face'


def maya_tools_visible(context):
    """The tools are registered per workspace, independently of the active keymap."""
    return bool(not context.preferences.view.use_axismeld_blender_ui and context.workspace and
                context.workspace.get('axismeld_maya_layout') == 1)


def quad_target(objects):
    if len(objects) != 1:
        return False
    obj = objects[0]
    return bool(obj and obj.type == 'MESH' and obj.data and obj.data.users == 1 and
                not obj.data.shape_keys and all(item.is_editable and not item.library and
                                                not item.override_library for item in (obj, obj.data)))


def append_tool(context):
    """Keep the original tool for native layouts and meshes outside the single-cage gesture."""
    from .commands import PRESET_NAME
    from bl_ui.space_axismeld_layout import is_maya_panel
    objects = tuple(context.objects_in_mode) if context.mode == 'EDIT_MESH' else ()
    if (quad_target(objects) and is_maya_panel(context)
            and context.window_manager.keyconfigs.active.name == PRESET_NAME
            and not getattr(context.region_data, 'use_clip_planes', False)
            and not any(mod.show_viewport and mod.show_in_editmode and mod.show_on_cage
                        for mod in objects[0].modifiers)):
        return ENTRIES['tool.mesh_append'].tool
    return 'builtin.poly_build'


def resolve(reference, command):
    entry = ENTRIES.get(command)
    option = reference.get('options') or {}
    if entry:
        for slug, rtc, option_rtc in entry.rows:
            row = 'maya.modeling.mesh_tools.' + slug
            if (reference.get('id') == row and reference.get('maya_command') == rtc and
                    option.get('id') == row + '.options' and option.get('maya_command') == option_rtc):
                return command + '.options'
    return None
