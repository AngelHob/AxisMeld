# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Join independently audited Maya identities to the actual trusted M3 registry."""
import argparse
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
from pprint import pformat
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/modules'))
from axismeld.commands import COMMANDS, baseline_bindings
from axismeld.keymap import binding_events
from axismeld.modeling_registry import SPECS, CATEGORIES
from axismeld.hotbox_catalog import default_catalog
from axismeld import hotbox_sets


out = ROOT / 'docs/maya-mapping/2026-09-14-m3-modeling-coverage.json'
DEFAULT_PARAMETER = 'Edit > Adjust Last Operation / native tool or modifier properties'
RETIRED_TOOLS = (
    'detail_filter', 'clone_target', 'erase_target', 'spray', 'repeat', 'imprint', 'sculpt', 'smooth',
    'relax', 'grab', 'pinch', 'flatten', 'foamy', 'scrape', 'wax', 'knife', 'smear', 'bulge', 'freeze',
    'fill', 'smooth_target', 'mask_target',
)
RETIRED_IDS = {'sculpt.' + tool + suffix for tool in RETIRED_TOOLS for suffix in ('', '.options')}


def reviewed_inventory(document):
    # Keep the original calls, bindings and manual status as evidence, outside the live registry.
    archive = list(document.get('retired_native_commands', ()))
    active = []
    for row in document['native_commands']:
        (archive if row['id'] in RETIRED_IDS else active).append(row)
    if ({row['id'] for row in archive} != RETIRED_IDS or not RETIRED_IDS.isdisjoint(SPECS) or
            not RETIRED_IDS.isdisjoint(COMMANDS)):
        raise ValueError('Unexpected retired Maya sculpting inventory')
    data = json.dumps(archive, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(data).hexdigest() != 'c7aad6f6e7cb6c3ea780de8fc32a978459887dbc4bedb6dd77f107ef7d1352f5':
        raise ValueError('Retired Maya sculpting records changed since 4fdefa296a7')
    return {**native_inventory(active), 'retired_native_commands': archive}


def native_inventory(previous=()):
    old = {row['id']: row for row in previous}
    if len(old) != len(previous) or old.keys() - SPECS.keys():
        raise ValueError('Duplicate or removed IDs require a manual coverage review')
    events = {}
    for identifier, event in binding_events(baseline_bindings()):
        if event is not None:
            events.setdefault(identifier, []).append(event)
    records = []
    for identifier, spec in SPECS.items():
        row = dict(old.get(identifier, {}))
        row.update(asdict(spec))
        row.setdefault('manual_status', '待人工测试')
        row['default_bindings'] = events.get(identifier, [])
        row.setdefault('parameter_entry', DEFAULT_PARAMETER)
        records.append(row)
    return {'command_count': len(records),
            'category_commands': dict(Counter(spec.category for spec in SPECS.values())),
            'native_commands': records}


def encode(document):
    return json.dumps(document, ensure_ascii=False, indent=2,
                      default=lambda value: sorted(value) if isinstance(value, (set, frozenset)) else str(value)) + '\n'


def cell(value):
    return str(value).replace('|', '/').replace('\n', ' ')


def native_table(records):
    lines = []
    by_id = {row['id']: row for row in records}
    for identifier, spec in SPECS.items():
        events = by_id[identifier]['default_bindings']
        key = ' / '.join('+'.join([*(name for name in ('ctrl', 'shift', 'alt') if event.get(name)), event['type']])
                         for event in events) or '无AxisMeld专用绑定'
        if identifier == 'edit.repeat_native':
            key += '；G沿用原生Screen绑定'
        calls = '; '.join(','.join(call.modes) + ' / ' + call.operator +
                          (' INVOKE' if call.invoke else ' EXEC') for call in spec.calls)
        parameter = by_id[identifier]['parameter_entry']
        if parameter == DEFAULT_PARAMETER:
            parameter = 'Edit > Adjust Last Operation 或原生属性'
        lines.append('| ' + ' | '.join(map(cell, (identifier + ' / ' + ' > '.join((spec.category, *spec.section)),
                        spec.label + ' / ' + spec.classification, calls, key + ' / ' + parameter,
                        spec.difference))) + ' |')
    return lines + ['', *retired_table()]


def retired_table():
    lines = ['## 已退役的 Maya 雕刻命令', '',
             '2026-12-21 移除以下 22 项及其独立选项，共 44 条。原声明与人工状态保留在同名 JSON 的 '
             '`retired_native_commands` 中，不计入当前注册或验收。', '',
             '| 原命令 | 原选项 |', '|---|---|']
    lines.extend(f'| sculpt.{name} | sculpt.{name}.options |' for name in RETIRED_TOOLS)
    return lines


def sync_native(check):
    # Re-render only the runtime registry. Never reclassify the audited Maya inputs or generated gaps.
    original = out.read_text(encoding='utf8')
    document = json.loads(original)
    document.update(reviewed_inventory(document))
    markdown = out.with_suffix('.md')
    text = markdown.read_text(encoding='utf8')
    header, tail = text.split('## 已接入命令\n', 1)
    commands, audit = tail.split('\n## Maya 身份覆盖\n', 1)
    header, replaced = re.subn(r'(?:新增|当前注册) [0-9]+ 个语义命令', f'当前注册 {len(SPECS)} 个语义命令', header)
    if replaced != 1:
        raise ValueError('Unexpected coverage heading')
    table_header, rows = commands.split('|---|---|---|---|---|\n', 1)
    rows = rows.removesuffix('\n'.join(retired_table()) + '\n')
    if any(line and not line.startswith('| ') for line in rows.splitlines()):
        raise ValueError('Unexpected notes inside native command table')
    table = '\n'.join(native_table(document['native_commands']))
    rendered = (header + '## 已接入命令\n' + table_header + '|---|---|---|---|---|\n' +
                table + '\n\n## Maya 身份覆盖\n' + audit)
    updated = encode(document)
    if check:
        if updated != original or rendered != text:
            raise SystemExit('Stale command table. Run build_modeling_coverage.py --refresh-native')
    else:
        if updated != original:
            out.write_text(updated, encoding='utf8', newline='\n')
        if rendered != text:
            markdown.write_text(rendered, encoding='utf8', newline='\n')
    print('Native commands:', len(SPECS))


# Explicit action-to-primary-command decisions. Never infer coverage from a
# similar label, a disabled item or an extension entry with no Maya binding.
REVIEWED = {
    'SelectSimilar': 'selection.similar',
    'SelectContiguousEdges': 'selection.contiguous_edges',
    'MatchPivots': 'transform.match_pivots',
    'MakeLive': 'snap.live_target',
    'ShowManipulatorTool': 'transform.show_manipulator',
    'SetDefaultManipNone': 'transform.default_manipulator_none',
    'SetDefaultManipMove': 'transform.default_manipulator_move',
    'SetDefaultManipRotate': 'transform.default_manipulator_rotate',
    'SetDefaultManipScale': 'transform.default_manipulator_scale',
    'SetDefaultManipTransform': 'transform.default_manipulator_transform',
    'ParameterTool': 'measure.parameter',
    'ArcLengthTool': 'measure.arc_length',
    'ToggleBorderEdges': 'display.border_edges',
    'TogglePolygonFaceTrianglesDisplay': 'display.face_triangles',
    'TogglePolyDisplayHardEdges': 'display.hard_edges',
    'TogglePolyDisplaySoftEdges': 'display.soft_hard_edges',
    'ResetDisplay': 'display.reset_polygon_display',
    'SnapPointToPoint': 'snap.point_to_point',
    'Snap2PointsTo2Points': 'snap.two_points',
    'Snap3PointsTo3Points': 'snap.three_points',
    'CreatePolygonPipe': 'mesh.create_pipe',
    'CreatePolygonHelix': 'mesh.create_helix',
    'CreatePolygonGear': 'mesh.create_gear',
    'ToggleCreatePolyPrimitivesAsTool': 'mesh.primitive_interactive',
    'ToggleCreateNurbsPrimitivesAsTool': 'surface.primitive_interactive',
    'ToggleNurbsPrimitivesAsToolExitOnComplete': 'surface.primitive_exit',
    'TogglePolyPrimitivesAsToolExitOnComplete': 'mesh.primitive_exit',
    'CreatePolygonSoccerBall': 'mesh.create_soccer_ball',
    'CreatePolygonPlatonic': 'mesh.create_platonic',
    'CreateConstructionPlane': 'mesh.create_construction_plane',
    'CreatePolygonSuperEllipse': 'mesh.create_super_ellipse',
    'ToggleHulls': 'display.surface_hulls',
    'SetSnapTogetherTool': 'snap.together',
    'TogglePolyDisplayLimitToSelected': 'display.limit_polygon_selected',
    'CustomPolygonDisplay': 'display.custom_polygon',
    'CreateAnnotateNode': 'object.create_annotation',
    'SelectAllClusters': 'selection.hook_targets',
    'CreateQuickSelectSet': 'sets.quick_create',
    'Bevel': 'surface.bevel',
    'BevelPlus': 'surface.bevel_plus',
    'ToggleFastInteraction': 'display.fast_interaction',
    'CreateCreaseSet': 'mesh.create_crease_set',
    'RebuildCurve': 'curve.rebuild',
    'ProjectCurveOnMesh': 'curve.project_mesh',
    'PointOnCurve': 'deform.point_on_curve',
    'ToggleCVs': 'display.surface_cvs',
    'ToggleLatticePoints': 'display.lattice_points',
    'HidePlanes': 'display.hide_construction_planes',
    'ShowPlanes': 'display.show_construction_planes',
    'ToggleRotationPivots': 'display.transform_center',
    'ToggleScalePivots': 'display.transform_center',
    'IntersectCurve': 'curve.intersect_poly',
    'CutCurve': 'curve.cut_poly',
    'Boundary': 'surface.boundary_linear',
    'MakeHoleTool': 'mesh.make_hole_copy',
    'SelectSharedColorInstances': 'color.select_shared_instances',
    'SelectSurfaceBorder': 'selection.surface_border',
    'BakeCustomPivot': 'transform.bake_pivot',
    'LODGenerateMeshes': 'object.generate_lods',
    'ClusterCurve': 'deform.cluster_curve',
    'ToggleSurfaceOrigin': 'display.surface_origin',
    'ToggleTangentDisplay': 'display.tangents',
    'ToggleLatticeShape': 'display.lattice_shape',
    'SelectAllWires': 'selection.curve_deform_targets',
    'SmoothProxy': 'mesh.smooth_proxy',
    'SmoothingDisplayToggle': 'mesh.toggle_smooth_proxy',
    'SmoothingDisplayShowBoth': 'mesh.show_smooth_proxy',
    'HideClusters': 'display.hide_hook_controls',
    'HideNonlinears': 'display.hide_nonlinear_controls',
    'HideDeformers': 'display.hide_deformer_controls',
    'ShowClusters': 'display.show_hook_controls',
    'ShowNonlinears': 'display.show_nonlinear_controls',
    'ShowDeformers': 'display.show_deformer_controls',
    'AlignCurve': 'curve.align',
    'LockNormals': 'normals.store_free',
    'UnlockNormals': 'normals.clear_free',
    'LevelOfDetailGroup': 'object.group_lods',
    'LevelOfDetailUngroup': 'object.ungroup_lods',
    'RebuildSurfaces': 'surface.rebuild',
    'ExtendSurfaces': 'surface.extend',
    'SwapBlendShape': 'deform.shape_key_swap',
    'SquareSurface': 'surface.square',
    'Birail1': 'surface.birail1',
    'Birail2': 'surface.birail2',
    'Birail3': 'surface.birail3',
    'OffsetSurfaces': 'surface.offset_mesh',
    'AlignSurfaces': 'surface.align',
    'StitchEdgesTool': 'surface.stitch_edges',
    'StitchSurfacePoints': 'surface.stitch_corners',
    'ProjectTangent': 'curve.project_tangent',
    'GlobalStitch': 'surface.global_stitch',
    'SoftModTool': 'deform.soft_mod',
    'PolygonSelectionConstraints': 'select.polygon_filter',
    'ReorderRotationDialog': 'transform.reorder_rotation',
    'DuplicateCurve': 'curve.duplicate_surface_curves',
    'EditMembershipTool': 'deform.edit_members',
    'HideWrapInfluences': 'display.hide_wrap_influences',
    'ShowWrapInfluences': 'display.show_wrap_influences',
    'SurfaceBooleanUnionTool': 'surface.boolean_union',
    'SurfaceBooleanSubtractTool': 'surface.boolean_difference',
    'SurfaceBooleanIntersectTool': 'surface.boolean_intersection',
    'IntersectSurfaces': 'surface.intersect_polyline',
    'PolyAssignSubdivHole': 'mesh.subdiv_hole_copy',
    'ToggleEditPoints': 'display.surface_edit_points',
    'ToggleSurfaceFaceCenters': 'display.surface_patch_centers',
    'SelectVertexFaceMask': 'selection.vertex_face_pick',
    'ConvertSelectionToVertexFaces': 'selection.vertex_face_convert',
    'CreatePartition': 'selection.object_partition',
    'UnmirrorSmoothProxy': 'mesh.unmirror_smooth_proxy',
    'SelectHullsMask': 'selection.surface_hull',
    'CreatePolygonSphericalHarmonics': 'mesh.create_spherical_harmonics',
    'CreatePolygonUltraShape': 'mesh.create_ultra_shape',
    'ShowSurfaceCVs': 'display.show_surface_cvs',
    'HideUnselectedCVs': 'display.hide_unselected_surface_cvs',
    'PolyRetopo': 'mesh.retopologize_copy',
    'WedgePolygon': 'mesh.wedge_face',
    'MovePolygonComponent': 'mesh.transform_components',
    'UnsmoothPolygon': 'mesh.object_unsmooth',
    'SplitMeshWithProjectedCurve': 'mesh.split_projected_copy',
    'SubdivSmoothnessHull': 'display.subdiv_hull',
    'SubdivSmoothnessRough': 'display.subdiv_rough',
    'SubdivSmoothnessMedium': 'display.subdiv_medium',
    'SubdivSmoothnessFine': 'display.subdiv_fine',
    'ToggleHoleFaces': 'display.hole_faces',
    'ToggleSelectionHandles': 'display.selection_handles',
    'HideSubdivSurfaces': 'display.hide_subdiv_previews',
    'ShowSubdivSurfaces': 'display.show_subdiv_previews',
    'ToggleMeshPoints': 'display.subdiv_cage_points',
    'ToggleMeshEdges': 'display.subdiv_cage_edges',
    'ToggleMeshFaces': 'display.subdiv_cage_centers',
    'ToggleKeepWireCulling': 'display.keep_wire',
    'ToggleKeepHardEdgeCulling': 'display.keep_hard_edges',
    'ToggleCullingVertices': 'display.keep_vertices',
    'ToggleCustomNURBSComponents': 'display.custom_nurbs',
    'ShowBaseWire': 'deform.wire_reference',
    'ResetWire': 'deform.wire_reset',
    'RemoveWire': 'deform.wire_detach',
    'SelectCurvePointsMask': 'selection.curve_point',
    'SelectPointsMask': 'selection.edit_point',
    'SelectSurfacePointsMask': 'selection.surface_point',
    'SelectLinesMask': 'selection.isoparm',
    'HideMarkers': 'display.hide_position_markers',
    'ShowMarkers': 'display.show_position_markers',
    'AddTweak': 'deform.add_tweak',
    'CreateSubdivSurface': 'surface.subdiv_copy',
    'SubdivToNURBS': 'surface.from_subdiv',
    'AddWrapInfluence': 'deform.wrap_add_influence',
    'RemoveWrapInfluence': 'deform.wrap_remove_influence',
    'DisableAll': 'modify.pause_modifiers',
    'EnableAll': 'modify.resume_modifiers',
    'BreakTangent': 'surface.break_tangent',
    'SmoothTangent': 'surface.smooth_tangent',
    'CVHardness': 'curve.cv_hardness',
    'ProjectCurveOnSurface': 'surface.project_curve',
    'OffsetCurveOnSurface': 'curve.offset_on_surface',
    'ExtendCurveOnSurface': 'curve.extend_on_surface',
    'TrimTool': 'surface.trim',
    'UntrimSurfaces': 'surface.untrim',
    'ImportDeformerWeights': 'deform.import_weights',
    'ExportDeformerWeights': 'deform.export_weights',
    'SurfaceEditingTool': 'surface.edit_handles',
    'CircularFillet': 'surface.circular_fillet',
    'FreeformFillet': 'surface.freeform_fillet',
    'FilletBlendTool': 'surface.fillet_blend',
    'RoundTool': 'surface.round_seam',
    'ToggleMetadata': 'display.attribute_samples',
    'Solidify': 'deform.rigid_translation_copy',
    'ParentBaseWire': 'deform.wire_parent',
    'WireDropoffLocator': 'deform.wire_falloff',
    'SetShrinkWrapInnerObject': 'deform.shrinkwrap_inner',
    'RemoveShrinkWrapInnerObject': 'deform.shrinkwrap_inner_clear',
    'EditNormalizationGroups': 'deform.shape_mask_groups',
    'BakeTopologyToTargets': 'deform.bake_topology_targets',
    'DisplayIntermediateObjects': 'deform.display_input_wire',
    'HideIntermediateObjects': 'deform.hide_input_wire',
    'EnableGlobalStitch': 'surface.evaluate_stitch',
    'Tension': 'deform.tension_copy',
    'AddHolder': 'deform.wire_holder',
    'ZeroPivot': 'transform.reset_d_pivot',
    'ShareColorInstances': 'color.link_preview',
    'HideObjectGeometry': 'display.surface_cage_only',
    'CreateNURBSCone': 'surface.create_cone',
    'CreateNURBSCube': 'surface.create_cube',
    'CreateNURBSSquare': 'curve.create_nurbs_square',
    'EPCurveTool': 'curve.ep_curve',
    'ThreePointArcTool': 'curve.three_point_arc',
    'TwoPointArcTool': 'curve.two_point_arc',
    'PolygonCopy': 'mesh.copy_face_material',
    'PolygonPaste': 'mesh.paste_face_material',
    'PolygonClearClipboard': 'mesh.clear_face_material',
    # Legacy CURVE editing is listed in the native inventory. Do not count that
    # subset as completion of the independent hair / CURVES sculpt workflow.
    'GrowLoopPolygonSelectionRegion': 'selection.grow_along_loop',
    'ShrinkLoopPolygonSelectionRegion': 'selection.shrink_along_loop',
    'PrefixHierarchyNames': 'modify.prefix_hierarchy_names',
    'SearchAndReplaceNames': 'modify.search_replace_names',
    'NurbsCurveToBezier': 'curve.nurbs_to_bezier',
    'BezierCurveToNurbs': 'curve.bezier_to_nurbs',
    'DuplicateSpecial': 'edit.duplicate_special',
    'FrameSelectedInAllViews': 'display.frame_children_all',
    'ToggleVertices': 'display.vertex_dots',
    'ChangeVertexSize': 'display.vertex_size',
    'ChangeEdgeWidth': 'display.edge_width',
    'SeparatePolygon': 'mesh.separate_shells',
    'PolyRemesh': 'mesh.remesh_surface',
    'PolygonBooleanSplitEdges': 'mesh.boolean_split_edges',
    'PolygonBooleanSlice': 'mesh.boolean_slice',
    'PolygonBooleanHolePunch': 'mesh.boolean_hole_punch',
    'PolygonBooleanCutOut': 'mesh.boolean_cut_out',
    'TransferAttributes': 'mesh.transfer_attributes',
    'ConformPolygon': 'mesh.conform',
    'FlipMesh': 'mesh.flip',
    'CleanupPolygon': 'mesh.cleanup_selection',
    'DetachComponent': 'mesh.detach_components',
    'DeletePolyElements': 'mesh.delete_edge_vertex',
    'FlipTriangleEdge': 'mesh.flip_triangle_edge',
    'ToggleModelingToolkit': 'display.modeling_toolkit',
    'EnterConnectTool': 'tool.mesh_connect',
    'PolyCreaseTool': 'tool.mesh_crease',
    'CreatePolygonTool': 'mesh.create_polygon',
    'MergeVertexTool': 'tool.mesh_target_weld',
    'SetVertexNormal': 'normals.set_vector',
    'MoveCurveSeam': 'curve.move_seam',
    'CurveFillet': 'curve.fillet_segments',
    'FitBSpline': 'curve.fit_bspline',
    'BezierSetAnchorEven': 'curve.lock_anchor_tangents',
    'BezierSetAnchorUneven': 'curve.unlock_anchor_tangents',
    'Loft': 'surface.loft_linear',
    'Planar': 'surface.planar_polygon',
    'MoveSurfaceSeam': 'surface.move_seam',
    'OpenCloseSurfaces': 'surface.choose_open_close',
}


def write_reviewed(document, gaps):
    rows = document['maya_actions']
    aliases = document['cross_category_entries']
    by_id = {row['identity']: row for row in rows}
    if len(rows) != len(by_id):
        raise ValueError('Duplicate audited Maya actions')
    pending = [(entry, ()) for group in default_catalog() for entry in group['children']]
    # The fixed selection-set launchers intentionally retain their original menu row IDs.
    provider = {(identity, key): (row, hint) for (_, row, identity), (key, hint) in hotbox_sets.BINDINGS.items()}
    shared_rows = {key: row for (_, key), (row, _) in provider.items()}
    bound = {}
    while pending:
        entry, ancestors = pending.pop()
        path = (*ancestors, entry['label'])
        pending.extend((child, path) for child in entry['children'])
        if (entry['kind'] == 'command' and entry['enabled'] and
                entry['id'] == shared_rows.get(entry['command'], 'm3.' + entry['command'])):
            bound[entry['command']] = path
    retired = set()
    for identity, command in REVIEWED.items():
        row = by_id[identity]
        if (identity, command) in provider:
            _, hint = provider[identity, command]
            declared = (identity,)
        else:
            spec = SPECS[command]
            hint, declared = spec.difference, spec.maya
        if (row['scope'] != 'in_scope' or identity not in declared
                or command not in bound or bound[command][0] != row['menu']
                or row['classification'] not in {'planned', 'adapted'}):
            raise ValueError(f'Recheck the menu binding for {identity} and {command}')
        if row['classification'] == 'planned':
            retired.add(row['plan'])
            row['previous_gap'] = {key: row.pop(key) for key in ('plan', 'reason', 'dependency', 'acceptance')}
        elif row.get('reason') and row.get('primary_command') is None:
            row['previous_reason'] = row['reason']
        row.update(classification='adapted', primary_command=command, reason=hint)
        if identity in {'BezierSetAnchorEven', 'BezierSetAnchorUneven'}:
            # These replace the one-shot match and the historical Free Handles alias.
            row['commands'] = [command]
            row['actual_menu_paths'] = [' > '.join(bound[command])]
            continue
        commands = row.setdefault('commands', [])
        if command not in commands:
            commands.append(command)
        path = ' > '.join(bound[command])
        paths = row.setdefault('actual_menu_paths', [])
        if path not in paths:
            paths.append(path)
    # This one Maya action has a second, separately catalogued Deform placement.
    # Retire only the audited alias. Never bind a generic alias by its label.
    for alias in aliases:
        if (alias['identity'] == 'SoftModTool.Deform' and alias['category'] == 'Deform' and
                alias.get('plan') == 'M3-P-DEFORM-01.SoftModTool' and alias['plan'] in retired and
                by_id['SoftModTool'].get('primary_command') == 'deform.soft_mod'):
            alias.pop('plan')
            alias.pop('reason', None)
            alias.update(command='deform.soft_mod', label=SPECS['deform.soft_mod'].label)
    if any(alias.get('plan') in retired for alias in aliases):
        raise ValueError('A retired gap has a cross-category alias. Review its target first.')
    gaps = [gap for gap in gaps if gap['plan'] not in retired]
    if {gap['plan'] for gap in gaps} != {row['plan'] for row in rows if row['classification'] == 'planned'}:
        raise ValueError('Runtime and documented gaps differ')
    counts = Counter(row['classification'] for row in rows)
    document['counts'] = dict(counts)
    out.write_text(encode(document), encoding='utf8', newline='\n')
    runtime = ROOT / 'scripts/modules/axismeld/modeling_gaps.py'
    runtime.write_text('# SPDX-FileCopyrightText: 2026 AxisMeld Authors\n'
                       '# SPDX-License-Identifier: GPL-2.0-or-later\n'
                       '"""Audited, non-executable Maya capability plans. Generated by build_modeling_coverage.py."""\n'
                       'GAPS = ' + pformat(tuple(gaps), width=110, sort_dicts=False) + '\n\n'
                       'ALIASES = ' + pformat(tuple(aliases), width=110, sort_dicts=False) + '\n', encoding='utf8', newline='\n')

    lines = [
        '# M3 建模功能逐项对照与能力计划', '',
        '日期：2026-09-14。来源为本机 Maya 2026 官方菜单、运行时命令身份与默认键位文件，以及本机 Blender 源码。只整理功能身份和差异，没有复制 Autodesk 实现。', '',
        f'当前注册 {len(SPECS)} 个语义命令。Maya 去重动作分类：' + '；'.join(f'{key} {value}' for key, value in counts.items()) + '。', '',
        'M3 的交付边界是原生能力接入、默认键位核实、逐项映射和确实缺失能力的独立计划；不是 Maya 所有算法完全等价。完整绘制/动画/绑定及 UV 后置。', '',
        '所有本轮人工验证状态仍为待测，集中见 `../compatibility/2026-09-14-manual-test-ledger.md`。下表包含菜单路径、作用模式、原生调用、默认输入、参数与差异；完整机器记录见同名 JSON。', '',
        '## 已接入命令', '',
        '| ID / 菜单 | 标签 / 类型 | 模式 / 原生入口 | 默认输入 / 参数 | 差异 |',
        '|---|---|---|---|---|',
    ]
    lines.extend(native_table(document['native_commands']))
    lines.extend(['', '## Maya 身份覆盖', '', '| 菜单路径 | Maya 动作 | 默认输入 / 释放 | 分类 / 命令或计划 | 差异或边界 | 来源 |', '|---|---|---|---|---|---|'])
    for row in rows:
        target = ', '.join(row.get('commands', [])) or row.get('plan', row.get('scope_reason', ''))
        inputs = '; '.join(item['input'] + ' / ' + item['release'] + ' (' + item['source'] + ')'
                           for item in row['maya_default_inputs']) or row['maya_input_status']
        lines.append('| ' + ' | '.join(map(cell, (' > '.join(row['suggested_group']), row['label'] + ' / ' + row['identity'], inputs,
                                                 row['classification'] + ' / ' + target,
                                                 row.get('reason', row.get('difference', row.get('scope_reason', ''))),
                                                 '; '.join(row['source'])))) + ' |')
    lines.extend(['', '## 尚未交付能力的逐项计划', '', '| 计划 / 动作 | 缺失边界 | 依赖 | 验收目标 |', '|---|---|---|---|'])
    for row in rows:
        if row['classification'] == 'planned':
            lines.append('| ' + ' | '.join(map(cell, (row['plan'] + ' / ' + row['label'], row['reason'], row['dependency'], row['acceptance']))) + ' |')
    out.with_suffix('.md').write_text('\n'.join(lines) + '\n', encoding='utf8')
    print(json.dumps({'commands': len(SPECS), 'classification': dict(counts), 'gaps': len(gaps)}, ensure_ascii=False))


parser = argparse.ArgumentParser(description=__doc__)
mode = parser.add_mutually_exclusive_group(required=True)
mode.add_argument('--source-dir', type=Path, help='Full rebuild using the independent Maya audit')
mode.add_argument('--refresh-reviewed', action='store_true', help='Apply reviewed bindings to the saved audit')
mode.add_argument('--refresh-native', action='store_true', help='Refresh the native commands only')
mode.add_argument('--check-native', action='store_true', help='Verify the native commands without writing')
args = parser.parse_args()
if args.refresh_reviewed:
    from axismeld.modeling_gaps import GAPS
    document = json.loads(out.read_text(encoding='utf8'))
    document.update(reviewed_inventory(document))
    write_reviewed(document, GAPS)
    raise SystemExit(0)
if args.refresh_native or args.check_native:
    sync_native(args.check_native)
    raise SystemExit(0)

actions = json.loads((args.source_dir / 'm3-maya-actions.json').read_text(encoding='utf8'))
catalog = {}
pending = list(default_catalog())
while pending:
    entry = pending.pop()
    catalog[entry['id']] = entry
    pending.extend(entry['children'])
menu_ids = {identifier for identifier, entry in catalog.items() if entry['kind'] == 'menu'}
# Parse the independently verified official Windows default-input table. A miss is
# recorded as unverified, never invented from the Blender binding or personal overlay.
maya_inputs = {}
for line in (args.source_dir / 'm3-maya-inventory.md').read_text(encoding='utf8').splitlines():
    cells = [cell.strip() for cell in line.strip('|').split('|')]
    if len(cells) == 4 and cells[3].startswith('hotkeySetup.mel:'):
        maya_inputs.setdefault(cells[1], []).append({
            'input': cells[0], 'release': cells[2], 'source': cells[3]})
audits = {}
for family in ('common', 'mesh', 'shapes'):
    records = json.loads((args.source_dir / f'm3-{family}-coverage.json').read_text(encoding='utf8'))
    if isinstance(records, dict):
        records = records['records']
    audits[family] = {record['identity']: record for record in records}
    if len(audits[family]) != len(records):
        raise ValueError('Duplicate audited identity in ' + family)


def safe_identity(identity):
    clean = re.sub('[^A-Za-z0-9_.-]', '_', identity)
    if clean != identity or len(clean) > 85:
        clean = clean[:70] + '_' + hashlib.sha256(identity.encode()).hexdigest()[:10]
    return clean


rows, gaps, aliases, unresolved = [], [], [], []
alias_keys = set()
for action in actions:
    if action['scope'] == 'non_action':
        continue
    identity = action['identity']
    family = ('common' if action['menu'] in {'Select', 'Modify', 'Edit', 'Create', 'Display'} else
              'mesh' if action['menu'] in {'Mesh', 'Edit Mesh', 'Mesh Tools', 'Mesh Display'} else 'shapes')
    audit = audits[family].get(identity)
    if audit is None:
        audit = next((records[identity] for records in audits.values() if identity in records), None)
    row = dict(action)
    row['maya_default_inputs'] = maya_inputs.get(identity, [])
    row['maya_input_status'] = 'verified' if row['maya_default_inputs'] else '未核得默认'
    scope = (audit or {}).get('scope_override', action['scope'])
    if scope != action['scope']:
        row['inventory_scope'] = action['scope']
        row['scope'] = scope
        row['scope_reason'] = audit['scope_reason']
    row['manual_status'] = '待人工测试' if scope == 'in_scope' else '本轮范围外或动态依赖'
    if scope != 'in_scope':
        row.update({key: value for key, value in (audit or {}).items()
                    if key in {'plan', 'reason', 'dependency', 'acceptance', 'availability'}})
        row['classification'] = 'deferred' if scope == 'out_of_scope' else 'dynamic_dependency'
        row['commands'] = (audit or {}).get('commands', [])
    elif audit is None:
        unresolved.append(identity)
        continue
    else:
        if audit.get('availability') == 'native_adapter_pending':
            raise ValueError(f'{identity}: available native capability still needs its adapter')
        row.update(audit)
        commands = row.get('commands', [])
        if commands:
            unknown = set(commands) - (menu_ids if row.get('kind') == 'menu' else COMMANDS.keys())
            if unknown:
                raise ValueError(f'{identity}: unknown commands {sorted(unknown)}')
            row['classification'] = 'adapted'
            row.pop('plan', None)
            row['actual_menu_paths'] = []
            for command in commands:
                if command in menu_ids and row.get('kind') == 'menu':
                    row['actual_menu_paths'].append(command)
                    continue
                spec = SPECS.get(command)
                if spec:
                    row['actual_menu_paths'].append(' > '.join((spec.category, *spec.section, spec.label)))
                # Keep cross-category Maya paths usable without duplicating the
                # command implementation, binding, or trusted native allowlist.
                if spec and spec.category != action['menu']:
                    section = action.get('suggested_group', [action['menu']])[1:]
                    alias_key = (action['menu'], tuple(section), command)
                    if alias_key not in alias_keys:
                        alias_keys.add(alias_key)
                        aliases.append({'identity': safe_identity(identity + '.' + command),
                                        'category': action['menu'], 'section': section,
                                        'label': spec.label, 'command': command})
                    row['actual_menu_paths'].append(' > '.join((action['menu'], *section, spec.label)))
        else:
            for field in ('plan', 'reason', 'dependency', 'acceptance'):
                if not row.get(field):
                    raise ValueError(f'{identity}: missing audited {field}')
            row['classification'] = 'planned'
            category = action['menu']
            section = action.get('suggested_group', [category])[1:]
            plan = row['plan']
            if not plan.startswith('M3-P-'):
                # Preserve references to earlier context work in the detailed plan;
                # use one M3 tracking identity for this menu's unimplemented entry.
                row['prior_plan'] = plan
                plan = 'M3-P-CONTEXT.' + safe_identity(identity)
                row['plan'] = plan
            short_reason = 'Not implemented; see the capability plan'
            gaps.append({'identity': safe_identity(identity), 'category': category,
                         'section': section, 'label': action['label'], 'plan': plan,
                         'reason': short_reason[:max(0, 128-len(plan)-2)]})
            for placement in action.get('placements', []):
                if placement['menu'] != category:
                    aliases.append({'identity': safe_identity(identity + '.' + placement['menu']),
                                    'category': placement['menu'],
                                    'section': placement['suggested_group'][1:],
                                    'label': action['label'], 'plan': plan,
                                    'reason': short_reason[:max(0, 128-len(plan)-2)]})
    rows.append(row)

if unresolved:
    raise ValueError('Unresolved in-scope Maya identities: ' + ', '.join(unresolved))
if len({gap['plan'] for gap in gaps}) != len(gaps):
    raise ValueError('Each missing capability requires a unique leaf plan')

counts = Counter(row['classification'] for row in rows)
document = {
    'schema_version': 1, 'date': '2026-09-14',
    'scope': 'M3 modeling menus; UV and independent animation/rigging/painting workflows deferred',
    'verification': 'Developer tests are recorded separately; every new manual scenario remains pending.',
    'counts': dict(counts), **reviewed_inventory(json.loads(out.read_text(encoding='utf8'))),
    'cross_category_entries': aliases,
    'maya_actions': rows,
}
write_reviewed(document, gaps)
