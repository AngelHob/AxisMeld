# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Audit #83 calculation paths. With Blender, also query the changed and computed IDs."""
import csv
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
KERNELS = 'AXM_mesh_kernels.hh'
GLYPHS = 'AXM_corner_glyphs.hh'
GEOM = 'AXM_curve_geometry.hh'
ORDER = 'intern/vertex_order.cc'
KEYS = 'AXM_scale_keys.hh'
WEIGHTS = 'AXM_skin_weights.hh'
# Issue group, Python module, binding source, exposed method, core implementation, core function.
PATHS = (
    (1, 'edge_flow', 'kernels', 'edge_flow', KERNELS, 'edge_flow'),
    (2, 'transform_components', 'kernels', 'transform_components', KERNELS, 'transform_components'),
    (3, 'quad_geometry', 'kernels', 'quad_relax', KERNELS, 'quad_relax'),
    (4, 'mesh_flip', 'kernels', 'flip_mesh', KERNELS, 'flip_mesh'),
    (5, 'face_corners', 'kernels', 'project_corners', KERNELS, 'project_corner'),
    (5, 'face_corners', 'kernels', 'pick_corner', GLYPHS, 'pick_corner'),
    (5, 'face_corners', 'kernels', 'box_corners', GLYPHS, 'box_corner'),
    (5, 'face_corners', 'kernels', 'corner_glyphs', GLYPHS, 'corner_glyphs'),
    (6, 'pick_walk', 'kernels', 'pick_walk_loop', KERNELS, 'adjacent_loop'),
    (7, 'normal_toolkit', 'kernels', 'face_directions', KERNELS, 'face_directions'),
    (7, 'normal_toolkit', 'kernels', 'face_directions', KERNELS, 'edge_directions'),
    (8, 'normal_transfer', 'kernels', 'sample_normals', KERNELS, 'sample_normals'),
    (8, 'normal_transfer', 'kernels', 'mirror_corners', KERNELS, 'mirror_normals'),
    (9, 'curve_intersections', 'curve', 'poly_crossing', GEOM, 'poly_crossing'),
    (10, 'curve_fillet', 'curve', 'fillet_segments', GEOM, 'fillet_segments'),
    (11, 'stroke_nurbs', 'grease_pencil', 'stroke_tube', GEOM, 'stroke_tube'),
    (12, 'cad_pick', 'curve', 'hull_candidates', 'AXM_curve_hull.hh', 'hull_candidates'),
    (13, 'surface_blend', 'curve', 'blend_net', GEOM, 'blend_net'),
    (14, 'edges_to_curve', 'mesh', 'edge_curve_paths', 'AXM_edge_curve.hh', 'edge_curve_paths'),
    (15, 'reorder_vertices', 'order', 'reorder_vertices', ORDER, 'reorder_vertices'),
    (16, 'transfer_vertex_order', 'order', 'transfer_vertex_order', ORDER, 'transfer_vertex_order'),
    (17, 'uv_editor/warp', 'order', 'uv_warp', 'intern/uv_warp.cc', 'uv_warp'),
    (18, 'skin_weight_ops', 'object', 'skin_weights', WEIGHTS, 'skin_weights'),
    (19, 'skin_weight_ops', 'object', 'skin_weights', WEIGHTS, 'skin_weights'),
    (20, 'scale_keys', 'scene', 'scaled_key_times', KEYS, 'scale_key_times'),
    (20, 'scale_keys', 'fcurve', 'scale_selected_times', KEYS, 'scale_key_times'),
)
EDITORS = (
    ('mesh/editmesh_axismeld_weld', 'MESH_OT_axismeld_target_weld', 'mesh/editmesh_axismeld_weld_plan', 'target_weld'),
    ('curve/curve_axismeld_arc', 'CURVE_OT_axismeld_create_arc', 'curve/curve_axismeld_fit', 'fit_arc'),
)
RNA = dict(curve='Curve', grease_pencil='GreasePencilDrawing', mesh='Mesh', object='Object',
           scene='Scene', fcurve='FCurve')


def locate(path, pattern, *, core=False):
    source = (ROOT / path).read_text(encoding='utf8')
    if core:
        assert 'namespace blender::axismeld {' in source and 'Python.h' not in source
    match = re.search(pattern, source)
    assert match, (path, pattern)
    return path + ':' + str(source.count('\n', 0, match.start()) + 1)


def static(out):
    rows = []
    assert {row[0] for row in PATHS} == set(range(1, 21))
    for group, module, binding, method, core, function in PATHS:
        api = 'axismeld_' + method
        script = 'scripts/modules/axismeld/' + module + '.py'
        if group in (18, 19):
            action = 'NORMALIZE' if group == 18 else 'PRUNE'
            locate(script, "operation = '" + action + "'")
        if binding in RNA:
            bridge = f'source/blender/makesrna/intern/rna_{binding}_api.cc'
            registration = rf'RNA_def_function\(srna, "{api}", "rna_{RNA[binding]}_{api}"'
        else:
            bridge = f'source/blender/python/bmesh/bmesh_py_axismeld_{binding}.cc'
            registration = r'\{"' + api + r'",\s*py_\w+,\s*METH_'
        rows.append((group, api, function, locate(script, rf'\.{api}\b'), locate(bridge, registration),
                     locate(bridge, rf'axismeld::{function}\('),
                     locate('source/blender/axismeld/' + core, rf'\b{function}\(', core=True)))
    for editor, op, impl, function in EDITORS:
        src = 'source/blender/editors/' + editor + '.cc'
        rows.append(('layer', op, function, '', locate(src, f'ot->idname = "{op}"'),
                     locate(src, rf'axismeld::{function}\('),
                     locate('source/blender/editors/' + impl + '.cc', rf'bool {function}\(', core=True)))
    with (out / 'paths.csv').open('w', encoding='utf-8-sig', newline='') as file:
        writer = csv.writer(file)
        writer.writerow('group api core_function script registration call implementation'.split())
        writer.writerows(rows)
    print('OPERATOR_PATHS012_PASS', len(rows))


def live():
    import bmesh
    import bpy

    added = """graph.key_step wm.mcp_start wm.mcp_stop wm.mcp_copy wm.application_shortcut
               screen.dismiss_free_view view3d.view_camera_switch view3d.view_camera_button mesh.select_face_shell"""
    computed = """mesh.empty_tool_select mesh.empty_tool_lasso view3d.mask_return view3d.control_clear
                  view3d.control_select pose.bone_invert object.object_mesh_entry node.node_collapse
                  node.node_connected node.node_all node.node_upstream node.node_downstream node.node_both
                  node.node_zoom_in node.node_zoom_out node.node_link render.previous_render_slot
                  render.next_render_slot screen.tab_stroke"""
    for item in added.split() + computed.split():
        category, suffix = item.split('.')
        identifier = 'axismeld_' + suffix
        operator = getattr(getattr(bpy.ops, category), identifier)
        assert operator.get_rna_type().identifier == category.upper() + '_OT_' + identifier, item
    methods = {(binding, 'axismeld_' + method) for _, _, binding, method, _, _ in PATHS}
    for binding, method in methods:
        if binding in RNA:
            assert method in getattr(bpy.types, RNA[binding]).bl_rna.functions, (binding, method)
        else:
            assert callable(getattr(bmesh, method)), method
    print('OPERATOR_RNA012_PASS', len(added.split()), len(computed.split()), len(methods))


if __name__ == '__main__':
    if 'bpy' in sys.modules:
        live()
    else:
        static(Path(sys.argv[1]))
