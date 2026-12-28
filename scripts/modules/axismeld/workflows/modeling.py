# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Modeling contributions to the Maya workspace. No bpy or registration side effects."""

MENU_SET = ('MODELING', 'Modeling', '建模', 'Show Mesh, Edit Mesh, Mesh Tools, Surfaces and UV in the 3D View')

ROOTS = (
    'modeling.mesh',
    'modeling.edit_mesh',
    'modeling.mesh_tools',
    'modeling.mesh_display',
    'modeling.curves',
    'modeling.surfaces',
)

# A shelf slot keeps its geometry icon even without an active ToolDef.
SHELF_TOOL_ICONS = {
    'annotate': 'ops.gpencil.draw',
    'bevel': 'ops.mesh.bevel',
    'bisect': 'ops.mesh.bisect',
    'edge_slide': 'ops.transform.edge_slide',
    'extrude_region': 'ops.mesh.extrude_region_move',
    'inset_faces': 'ops.mesh.inset',
    'knife': 'ops.mesh.knife_tool',
    'loop_cut': 'ops.mesh.loopcut_slide',
    'measure': 'ops.view3d.ruler',
    'move': 'ops.transform.translate',
    'poly_build': 'ops.mesh.polybuild_hover',
    'rotate': 'ops.transform.rotate',
    'scale': 'ops.transform.resize',
    'select_box': 'ops.generic.select_box',
    'select_circle': 'ops.generic.select_circle',
    'select_lasso': 'ops.generic.select_lasso',
    'spin': 'ops.mesh.spin',
    'transform': 'ops.transform.transform',
    'vertex_slide': 'ops.transform.vert_slide',
}

CAD_PAGES = {'Curves': 'DEFAULT_CURVES', 'Surfaces': 'DEFAULT_SURFACES'}

# Reuse the same menu rows in both Object and Edit modes.
SOFTEN = '#maya.modeling.mesh_display.soften_edge'
HARDEN = '#maya.modeling.mesh_display.harden_edge'
BY_ANGLE = '#maya.modeling.mesh_display.soften_harden_edges'
SHELF_COMMAND_ICONS = {
    SOFTEN: 'NORMALS_VERTEX',
    HARDEN: 'NORMALS_FACE',
    BY_ANGLE: 'NORMALS_VERTEX_FACE',
    '#menubar.command.mesh.smart_extrude': 'MOD_SOLIDIFY',
    '#menubar.command.mesh.smart_bevel': 'MOD_BEVEL',
    '#menubar.command.mesh.arrange_vertices': 'ALIGN_JUSTIFY',
    '#menubar.command.mesh.match_vertex_pairs': 'SNAP_PERPENDICULAR',
    '#menubar.command.mesh.smart_bevel_sharp': 'EDGESEL',
    '#menubar.command.mesh.smart_bevel_angle': 'DRIVER_ROTATIONAL_DIFFERENCE',
}

SHELVES = {
    10: ('Curves', '曲线', 'bezier bezier_circle nurbs nurbs_circle'),
    20: ('Surfaces', '曲面', 'surface surface_sphere surface_cylinder'),
    30: ('Poly Modeling', '多边形建模', 'sphere cube cylinder cone torus plane circle ico grid | text | '
         'extrude_region inset_faces bevel loop_cut knife poly_build edge_slide vertex_slide spin bisect | '
         f'{SOFTEN} {HARDEN} {BY_ANGLE} | measure annotate'),
}

PRIMITIVES = {
    'sphere': ('Sphere', '球体', 'MESH_UVSPHERE', 'mesh.primitive_uv_sphere_add'),
    'cube': ('Cube', '立方体', 'MESH_CUBE', 'mesh.primitive_cube_add'),
    'cylinder': ('Cylinder', '圆柱体', 'MESH_CYLINDER', 'mesh.primitive_cylinder_add'),
    'cone': ('Cone', '圆锥体', 'MESH_CONE', 'mesh.primitive_cone_add'),
    'torus': ('Torus', '圆环', 'MESH_TORUS', 'mesh.primitive_torus_add'),
    'plane': ('Plane', '平面', 'MESH_PLANE', 'mesh.primitive_plane_add'),
    'circle': ('Circle', '圆', 'MESH_CIRCLE', 'mesh.primitive_circle_add'),
    'ico': ('Icosphere', '棱角球', 'MESH_ICOSPHERE', 'mesh.primitive_ico_sphere_add'),
    'grid': ('Grid', '网格', 'MESH_GRID', 'mesh.primitive_grid_add'),
    'bezier': ('Bezier Curve', '贝塞尔曲线', 'CURVE_BEZCURVE', 'curve.primitive_bezier_curve_add'),
    'bezier_circle': ('Bezier Circle', '贝塞尔圆', 'CURVE_BEZCIRCLE', 'curve.primitive_bezier_circle_add'),
    'nurbs': ('NURBS Curve', 'NURBS 曲线', 'CURVE_NCURVE', 'curve.primitive_nurbs_curve_add'),
    'nurbs_circle': ('NURBS Circle', 'NURBS 圆', 'CURVE_NCIRCLE', 'curve.primitive_nurbs_circle_add'),
    'surface': ('NURBS Surface', 'NURBS 曲面', 'SURFACE_NSURFACE', 'surface.primitive_nurbs_surface_surface_add'),
    'surface_sphere': ('NURBS Sphere', 'NURBS 球体', 'SURFACE_NSPHERE', 'surface.primitive_nurbs_surface_sphere_add'),
    'surface_cylinder': ('NURBS Cylinder', 'NURBS 圆柱体', 'SURFACE_NCYLINDER', 'surface.primitive_nurbs_surface_cylinder_add'),
    'text': ('Text', '文本', 'OUTLINER_OB_FONT', 'object.text_add'),
}

TOOLS = {
    'measure': ('Measure', '测量', 'DRIVER_DISTANCE'),
    'extrude_region': ('Extrude', '挤出', 'MOD_SOLIDIFY'),
    'inset_faces': ('Inset Faces', '内插面', 'FACE_MAPS'),
    'bevel': ('Bevel', '倒角', 'MOD_BEVEL'),
    'loop_cut': ('Insert Edge Loop', '插入循环边', 'MOD_SUBSURF'),
    'knife': ('Multi-Cut', '多切割', 'MOD_BOOLEAN'),
    'poly_build': ('Quad Draw', '四边形绘制', 'MOD_BUILD'),
    'edge_slide': ('Slide Edge', '滑动边', 'MOD_EDGESPLIT'),
    'vertex_slide': ('Slide Vertex', '滑动顶点', 'SNAP_NORMAL'),
    'spin': ('Spin', '旋绕', 'MOD_SCREW'),
    'bisect': ('Bisect', '切分', 'MOD_MIRROR'),
    'annotate': ('Annotate', '标注', 'GREASEPENCIL'),
}

CREATES = {
    70: ('metaball', 'Metaball', 'metaball_add', {'type': 'BALL'}, 'Metaballs', 'OUTLINER_OB_META', ''),
    90: ('grease_pencil', 'Empty Grease Pencil', 'grease_pencil_add', {'type': 'EMPTY'}, 'Grease Pencil', 'OUTLINER_OB_GREASEPENCIL', ''),
}
