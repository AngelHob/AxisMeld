# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""NURBS modeling commands and migration keys. No viewport or kernel imports."""

DEFAULT_CURVES = (
    'cad_draw_curve', 'cad_draw_line', 'cad_draw_arc', 'cad_draw_ellipse', '|',
    'cad_rebuild_curve', 'cad_smooth_curve', 'cad_extend_curve', 'cad_offset_curve', '|',
    'cad_trim_curves', 'cad_join_curves', 'cad_unjoin_curves',
)
DEFAULT_SURFACES = (
    'cad_loft', 'cad_sweep', 'cad_revolve', 'cad_network', 'cad_pipe', '|',
    'cad_edit_cvs', 'cad_rebuild_surface', 'cad_trim', 'cad_untrim', 'cad_join', '|',
    'cad_fillet', 'cad_thicken',
)

ITEMS = {'cad_' + key: (en, zh, icon, 'nproto.' + key) for key, en, zh, icon in (
    ('draw_curve', 'Draw CV Curve', '绘制控制点曲线', 'CURVE_PATH'),
    ('draw_line', 'Draw Line', '绘制直线', 'IPO_LINEAR'),
    ('draw_arc', 'Draw Arc', '绘制圆弧', 'IPO_CIRC'),
    ('draw_ellipse', 'Draw Ellipse', '绘制椭圆', 'SURFACE_NCIRCLE'),
    ('rebuild_curve', 'Rebuild Curve', '重建曲线', 'FILE_REFRESH'),
    ('smooth_curve', 'Smooth Curve', '平滑曲线', 'SMOOTHCURVE'),
    ('extend_curve', 'Extend Curve', '延伸曲线', 'HANDLE_VECTOR'),
    ('offset_curve', 'Offset Curve', '偏移曲线', 'MOD_OFFSET'),
    ('trim_curves', 'Trim Curves', '修剪曲线', 'MOD_DASH'),
    ('join_curves', 'Join Curves', '连接曲线', 'AUTOMERGE_ON'),
    ('unjoin_curves', 'Unjoin Curves', '分离曲线', 'AUTOMERGE_OFF'),
    ('loft', 'Loft', '放样', 'SURFACE_DATA'),
    ('sweep', 'Sweep', '扫掠', 'MOD_CURVE'),
    ('revolve', 'Revolve', '旋转成面', 'SURFACE_NTORUS'),
    ('network', 'Curve Network', '曲线网络成面', 'MOD_LATTICE'),
    ('pipe', 'Pipe', '管道', 'MOD_CURVE_TO_TUBE'),
    ('edit_cvs', 'Edit Control Points', '编辑控制点', 'HANDLE_FREE'),
    ('rebuild_surface', 'Rebuild Surface', '重建曲面', 'MOD_REMESH'),
    ('trim', 'Trim Surface', '裁剪曲面', 'SELECT_DIFFERENCE'),
    ('untrim', 'Untrim Surface', '取消裁剪', 'RECOVER_LAST'),
    ('join', 'Join Surfaces', '连接曲面', 'LINKED'),
    ('fillet', 'Surface Fillet', '曲面圆角', 'SPHERECURVE'),
    ('thicken', 'Thicken Surface', '曲面加厚', 'MOD_THICKNESS'),
    ('align_curve', 'Align Curve Ends', '对齐曲线端点', 'SNAP_MIDPOINT'),
    ('blend_curve', 'Blend Curve', '过渡曲线', 'IPO_EASE_IN_OUT'),
    ('fillet_curves', 'Fillet Curves', '曲线圆角', 'IPO_QUAD'),
    ('split_curves', 'Split at Intersections', '按交点分割曲线', 'MOD_EDGESPLIT'),
    ('offset_on_surface', 'Offset on Surface', '沿曲面偏移', 'MOD_OFFSET'),
    ('iso_curve', 'Extract Isoparm', '提取等参线', 'CURVE_PATH'),
    ('dup_edge', 'Duplicate Surface Edge', '复制曲面边线', 'DUPLICATE'),
    ('loft_rails', 'Loft with Rails', '导轨放样', 'MOD_SIMPLEDEFORM'),
    ('extrude', 'Extrude', '挤出成面', 'MOD_SOLIDIFY'),
    ('planar', 'Planar Surface', '平面成面', 'MESH_PLANE'),
    ('boundary', 'Boundary Surface', '边界成面', 'MESH_GRID'),
    ('square', 'Square Surface', '四边连续曲面', 'SURFACE_NSURFACE'),
    ('smooth_surface', 'Smooth Surface', '平滑曲面', 'MOD_SMOOTH'),
    ('surface_align', 'Align Surfaces', '对齐曲面', 'SNAP_FACE'),
    ('extend', 'Extend Surface', '延伸曲面', 'FORWARD'),
    ('offset', 'Offset Surface', '偏移曲面', 'MOD_OFFSET'),
    ('project_curve', 'Project Curve on Surface', '投影曲线到曲面', 'MOD_SHRINKWRAP'),
    ('intersect', 'Intersect Surfaces', '曲面求交', 'SELECT_INTERSECT'),
    ('split', 'Split Surface', '分割曲面', 'MOD_EDGESPLIT'),
    ('unjoin', 'Unjoin Surfaces', '分离曲面', 'AUTOMERGE_OFF'),
    ('edge_fillet', 'Edge Fillet', '共边圆角', 'MOD_BEVEL'),
    ('from_blender_surface', 'Convert Blender Surface to CAD', '将 Blender 曲面转换为 CAD 曲面', 'SURFACE_NSURFACE'),
)}
ITEMS['cad_draw_ep'] = ('Draw EP Curve', '绘制编辑点曲线', 'CURVE_NCURVE', 'nproto.draw_curve')

# Explicit modes avoid inheriting the last F9 choice from an unrelated button.
PARAMETERS = {
    'cad_draw_curve': {'mode': 'CV'},
    'cad_draw_ep': {'mode': 'THROUGH'},
    'cad_draw_arc': {'mode': 'THREE'},
    'cad_fillet_curves': {'trim': False, 'join': False},
    'cad_rebuild_curve': {'keep_originals': True},
}
for _operation, _en, _zh, _icon in (
        ('UNION', 'Union', '并集', 'SELECT_EXTEND'),
        ('DIFFERENCE', 'Difference', '差集', 'SELECT_SUBTRACT'),
        ('INTERSECTION', 'Intersection', '交集', 'SELECT_INTERSECT')):
    _key = 'cad_boolean_' + _operation.lower()
    ITEMS[_key] = (_en, _zh, _icon, 'nproto.boolean')
    PARAMETERS[_key] = {'operation': _operation, 'keep_tools': True}


def _keys(names):
    return tuple('cad_' + name for name in names.split())


SECTIONS = {
    'curves': (
        ('Draw', '绘制', _keys('draw_curve draw_ep draw_line draw_arc draw_ellipse')),
        ('Shape', '形状', _keys('rebuild_curve smooth_curve extend_curve offset_curve align_curve blend_curve')),
        ('Trim and Join', '修剪与连接', _keys('trim_curves split_curves fillet_curves join_curves unjoin_curves')),
        ('From Surfaces', '从曲面生成', _keys('iso_curve dup_edge offset_on_surface')),
    ),
    'surfaces': (
        ('From Curves', '从曲线生成', _keys('loft loft_rails sweep revolve network pipe extrude')),
        ('Fill', '填充', _keys('planar boundary square')),
        ('Edit Surface', '编辑曲面', _keys('edit_cvs rebuild_surface smooth_surface surface_align extend offset thicken')),
        ('Project and Trim', '投影与修剪', _keys('project_curve intersect trim untrim split')),
        ('Join and Fillet', '连接与圆角', _keys('join unjoin fillet edge_fillet')),
        ('Solid Booleans', '实体布尔', _keys('boolean_union boolean_difference boolean_intersection')),
        ('Convert', '转换', _keys('from_blender_surface')),
    ),
}

NATIVE_CAPTIONS = {
    'curve.pen': 'Curve Pen',
    'curve.extrude': 'Extrude Control Points',
    'curve.smooth': 'Smooth Control Points',
    'curve.offset_geometry': '2D Geometry Offset',
    'surface.revolve': 'Spin Selected NURBS Row',
    'surface.attach_segments': 'Connect Control Rows',
    'surface.edit_handles': 'Edit Point and Tangent',
}


# These names are persisted in earlier shelves and hotboxes. Keep the strings,
# never transfer old approximation parameters to a differently typed operator.
REPLACEMENTS = {
    'curve.ep_curve': 'cad_draw_ep',
    'curve.three_point_arc': 'cad_draw_arc',
    'curve.align': 'cad_align_curve',
    'curve.smooth_span': 'cad_smooth_curve',
    'curve.rebuild': 'cad_rebuild_curve',
    'curve.fillet_segments': 'cad_fillet_curves',
    'curve.cut_poly': 'cad_split_curves',
    'curve.duplicate_surface_curves': 'cad_iso_curve',
    'curve.offset_on_surface': 'cad_offset_on_surface',
    'curve.sweep_copy': 'cad_pipe',
    'surface.loft_linear': 'cad_loft',
    'surface.sweep_profile': 'cad_sweep',
    'surface.birail1': 'cad_sweep',
    'surface.birail2': 'cad_loft_rails',
    'surface.birail3': 'cad_loft_rails',
    'surface.planar_polygon': 'cad_planar',
    'surface.boundary_linear': 'cad_boundary',
    'surface.square': 'cad_square',
    'surface.align': 'cad_surface_align',
    'surface.extend': 'cad_extend',
    'surface.offset_mesh': 'cad_offset',
    'surface.rebuild': 'cad_rebuild_surface',
    'surface.intersect_polyline': 'cad_intersect',
    'surface.project_curve': 'cad_project_curve',
    'surface.trim': 'cad_trim',
    'surface.untrim': 'cad_untrim',
    'surface.round_seam': 'cad_edge_fillet',
    'surface.circular_fillet': 'cad_fillet',
    'surface.freeform_fillet': 'cad_loft',
    'surface.boolean_union': 'cad_boolean_union',
    'surface.boolean_difference': 'cad_boolean_difference',
    'surface.boolean_intersection': 'cad_boolean_intersection',
}
# The old commands only touched copies or a subset of CVs. A persisted shortcut
# must not silently switch to an in-place kernel edit.
CHANGED_INPUTS = frozenset({
    'curve.align', 'curve.smooth_span', 'curve.cut_poly', 'surface.align', 'surface.rebuild',
    'surface.extend', 'surface.trim', 'surface.untrim', 'surface.circular_fillet',
    'surface.round_seam', 'surface.boolean_union', 'surface.boolean_difference',
    'surface.boolean_intersection',
})

# These two actions require obsolete session data created by the old projector.
RETIRED = frozenset({'curve.extend_on_surface', 'surface.fillet_blend'})
HIDDEN_ROWS = frozenset({
    'maya.common.create.curve_tools.cv_curve_tool',
    'maya.modeling.curves.edit_curve_tool',
    'maya.modeling.curves.add_points_tool',
    'maya.modeling.curves.bezier_curves.anchor_presets.bezier_corner',
    'maya.modeling.surfaces.attach_without_moving',
})
