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
    'tool.mesh_poly_build': Entry('Poly Build', 'builtin.poly_build', 'tool.object_mesh_poly_build',
                                  (('append_to_polygon', 'AppendToPolygonTool', 'AppendToPolygonToolOptions'),
                                   ('quad_draw', 'QuadDrawTool', ''))),
    'tool.mesh_knife': Entry('Multi-Cut', 'builtin.knife', 'tool.object_mesh_knife',
                             (('multi_cut', 'MultiCutTool', ''),)),
    'tool.mesh_loopcut': Entry('Insert Edge Loop', 'builtin.loop_cut', 'tool.object_mesh_loopcut',
                               (('insert_edge_loop', 'SplitEdgeRingTool', 'SplitEdgeRingToolOptions'),)),
    'tool.mesh_offset_loop': Entry('Offset Edge Loop', 'builtin.offset_edge_loop_cut', 'tool.object_mesh_offset_loop',
                                   (('offset_edge_loop', 'DuplicateEdges', 'DuplicateEdgesOptions'),)),
    'tool.mesh_edge_slide': Entry('Slide Edge', 'builtin.edge_slide', '',
                                  (('slide_edge', 'SlideEdgeTool', 'SlideEdgeToolOptions'),)),
    'tool.mesh_target_weld': Entry('Target Weld', 'builtin.axismeld_target_weld', 'tool.mesh_target_weld',
                                   (('target_weld', 'MergeVertexTool', 'MergeVertexToolOptions'),)),
}
BY_OBJECT = {entry.object_command: body + '.options' for body, entry in ENTRIES.items() if entry.object_command}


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
