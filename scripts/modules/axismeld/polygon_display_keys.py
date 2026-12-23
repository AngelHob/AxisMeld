# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Stable menu identities shared by the polygon context menus and the current viewport."""

POLYGON_ROWS = {
    'border_edges': 'display.border_edges',
    'face_normals': 'display.face_normals',
    'vertex_normals': 'display.vertex_normals',
    'face_centers': 'display.face_centers',
    'hidden_triangles': 'display.face_triangles',
    'vertices': 'display.vertex_dots',
    'reset': 'display.reset_polygon_display',
}
CULLING_ACTIONS = {
    'display.keep_wire': ('Keep Wire', 'ToggleKeepWireCulling'),
    'display.keep_hard_edges': ('Keep Hard Edges', 'ToggleKeepHardEdgeCulling'),
    'display.keep_vertices': ('Keep Vertices', 'ToggleCullingVertices'),
}
CULLING_FLAGS = frozenset(command[8:] for command in CULLING_ACTIONS)
CULLING_HINT = ('Show extra guides for back-facing components in Solid Object Mode with back-face '
                'culling enabled. Native overlays and selection stay unchanged.')
ATTRIBUTE_SAMPLES = 'display.attribute_samples'
ATTRIBUTE_HINT = ('Show up to 96 color samples of the active public point, edge or face scalar on '
                  'the selected active mesh. Switch off and on again to change meshes.')
POLYGON_ACTIONS = {
    ATTRIBUTE_SAMPLES: ('Active Mesh Attribute Samples', 'ToggleMetadata'),
    **CULLING_ACTIONS,
    'display.hole_faces': ('Subdivision Hole Faces', 'ToggleHoleFaces'),
    'display.tangents': ('Tangents', 'ToggleTangentDisplay'),
    'display.border_edges': ('Border Edges', 'ToggleBorderEdges'),
    'display.face_triangles': ('Face Triangles', 'TogglePolygonFaceTrianglesDisplay'),
    'display.hard_edges': ('Hard Edges', 'TogglePolyDisplayHardEdges'),
    'display.soft_hard_edges': ('Soft/Hard Edges', 'TogglePolyDisplaySoftEdges'),
    'display.reset_polygon_display': ('Reset Polygon Display', 'ResetDisplay'),
}
# Existing custom menus and profiles may use either ID for the same stroke style.
EDGE_STYLE_ALIAS = 'display.sharp_edges'
POLYGON_COMMANDS = frozenset(POLYGON_ROWS.values()).union(POLYGON_ACTIONS, {EDGE_STYLE_ALIAS})
RESET = 'display.reset_polygon_display'
LIMIT = 'display.limit_polygon_selected'
CUSTOM = 'display.custom_polygon'
CUSTOM_OPTION = CUSTOM + '.options'
POLYGON_HINT = 'Toggle guides for the current polygon display scope in this viewport.'
LIMIT_HINT = 'Limit Display > Polygons to selected meshes. Right-click menus keep their own scope.'
CUSTOM_HINT = 'Apply the last combination of polygon guides in this viewport. Use the option box to edit it.'
CUSTOM_OPTION_HINT = 'Keep, show or hide each polygon guide and remember the combination for this viewport.'
RESET_HINT = 'Clear only the additional polygon guides in this view. Native edit overlays are unchanged.'
