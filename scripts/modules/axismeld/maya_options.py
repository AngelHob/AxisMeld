# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resolve an option box once for both the menu bar and the hotbox."""
from .creation_hotbox import POLYGON_OPTIONS, polygon_option
from .curve_create_entries import CURVE_CREATE_OPTIONS, curve_create_option
from .modeling_common import NURBS_OPTIONS, nurbs_option
from . import edit_by_type, edit_keys, sculpt_targets
from . import file_workflows, mesh_parameter_entries, modeling_tool_entries, sculpt_brushes, window_preview
from . import create_object_entries, pane_renderer, viewport_actions
from . import asset_control_entries, stroke_convert_entries
from .modeling_mesh import NORMAL_OPTIONS, normal_option
from .modeling_registry import SPECS
from .modeling_shapes import CURVE_OPTIONS, curve_option
from .tool_hotbox import OPTION_REASON, TRANSFORM_OPTIONS, transform_option


_EDIT_BOXES = {
    'edit.bake_selected_non_deform': ('maya.common.edit.delete_by_type.non_deformer_history', 'BakeNonDefHistory'),
    'edit.group': ('maya.common.edit.group', 'Group'),
    'edit.ungroup': ('maya.common.edit.ungroup', 'Ungroup'),
    'edit.parent': ('maya.common.edit.parent', 'Parent'),
    'edit.unparent': ('maya.common.edit.unparent', 'Unparent'),
    'object.transfer_scalar_properties': ('maya.common.edit.transfer_attribute_values', 'TransferAttributeValues'),
}


def _edit_option(reference, command):
    if command in _EDIT_BOXES and _fixed_pair(reference, *_EDIT_BOXES[command]):
        return command + '.options'
    if command == 'object.group_lods' and _fixed_pair(
            reference, 'maya.common.edit.lod_level_of_detail.create_lod_group', 'LevelOfDetailGroup'):
        return command + '.options'
    if command == 'object.generate_lods' and _fixed_pair(
            reference, 'maya.common.edit.lod_level_of_detail.generate_lod_meshes', 'LODGenerateMeshes'):
        return command + '.options'
    option = reference.get('options') or {}
    if (command == 'edit.duplicate_special' and reference.get('id') == 'maya.common.edit.duplicate_special' and
            reference.get('maya_command') == 'DuplicateSpecial' and
            option.get('id') == 'maya.common.edit.duplicate_special.options' and
            option.get('maya_command') == 'DuplicateSpecialOptions'):
        return 'edit.duplicate_special.options'
    return None


def _fixed_pair(reference, row, rtc, option_rtc=None):
    option = reference.get('options') or {}
    if option_rtc is None:
        option_rtc = rtc + 'Options'
    return (reference.get('id') == row and reference.get('maya_command') == rtc and
            option.get('id') == row + '.options' and option.get('maya_command') == option_rtc)


_MATCH_BOXES = {
    'transform.match_all': ('match_all_transforms', 'MatchTransform'),
    'transform.match_location': ('match_translation', 'MatchTranslation'),
    'transform.match_rotation': ('match_rotation', 'MatchRotation'),
    'transform.match_scale': ('match_scaling', 'MatchScaling'),
}


_MODIFY_BOXES = {
    **asset_control_entries.BOXES,
    'modify.paint_spheres': ('paint_scripts_tool', 'ScriptPaintTool'),
    'modify.paint_color_attribute': ('paint_attributes_tool', 'ArtPaintAttrTool'),
    'asset.add_members': ('asset.add_to_asset', 'AddToContainer'),
    'asset.remove_members': ('asset.remove_from_asset', 'RemoveFromContainer'),
    **stroke_convert_entries.MODIFY_BOXES,
    'snap.together': ('snap_together_tool', 'SetSnapTogetherTool'),
    'snap.point_to_point': ('snap_align_objects.point_to_point', 'SnapPointToPoint'),
    'snap.two_points': ('snap_align_objects.2_points_to_2_points', 'Snap2PointsTo2Points'),
    'snap.three_points': ('snap_align_objects.3_points_to_3_points', 'Snap3PointsTo3Points'),
    'transform.universal_tool': ('transformation_tools.universal_manipulator', 'UniversalManip'),
    'transform.shrink_fatten': ('transformation_tools.move_normal_tool', 'MoveNormalTool'),
    'object.replace_data': ('replace_objects', 'ReplaceObjects'),
    'transform.match_pivots': ('match_transformations.match_pivots', 'MatchPivots'),
    'transform.bake_pivot': ('bake_pivot', 'BakeCustomPivot'),
    'object.geometry_to_bounds': ('convert.geometry_to_bounding_box', 'GeometryToBoundingBox'),
    'object.texture_to_geometry': ('convert.texture_to_geometry', 'TextureToGeometry'),
    'object.convert_curve': ('convert.polygon_edges_to_curve', 'CreateCurveFromPoly'),
    'object.convert_mesh': ('convert.nurbs_to_polygons', 'NURBSToPolygons'),
    'object.subdiv_to_polygons': ('convert.subdiv_to_polygons', 'TesselateSubdivSurface'),
    'mesh.subdivision_modifier': ('convert.polygons_to_subdiv', 'CreateSubdivSurfacePoly'),
}


def _modify_option(reference, command):
    if command == 'object.hair_to_polygons' and _fixed_pair(
            reference, 'maya.common.modify.convert.convert_xgen_primitives_to_polygons', '', ''):
        return command + '.options'
    if command == 'transform.proportional' and _fixed_pair(
            reference, 'maya.common.modify.transformation_tools.proportional_modification_tool',
            'ProportionalModificationTool', ''):
        return command + '.options'
    if command in _MODIFY_BOXES:
        leaf, rtc = _MODIFY_BOXES[command]
        if _fixed_pair(reference, 'maya.common.modify.' + leaf, rtc):
            return command + '.options'
        return None
    if command == 'transform.align':
        # Maya's Align Objects option cell has no named runtime command.
        row = 'maya.common.modify.snap_align_objects.align_objects'
        if _fixed_pair(reference, row, 'AlignObjects', ''):
            return command + '.options'
        return None
    if command in _MATCH_BOXES:
        leaf, rtc = _MATCH_BOXES[command]
        if _fixed_pair(reference, 'maya.common.modify.match_transformations.' + leaf, rtc):
            return command + '.options'
        return None
    if command == 'transform.apply_all' and _fixed_pair(
            reference, 'maya.common.modify.freeze_transformations', 'FreezeTransformations'):
        return command + '.options'
    if command == 'transform.reset_all' and _fixed_pair(
            reference, 'maya.common.modify.reset_transformations', 'ResetTransformations'):
        return command + '.options'
    return transform_option(reference, command)


def _primitive_option(reference, command):
    if command == 'object.assembly_definition' and _fixed_pair(
            reference, 'maya.common.create.scene_assembly.assembly_definition', '', ''):
        return command + '.options'
    if command == 'curve.sweep_copy' and _fixed_pair(reference, 'maya.common.create.sweep_mesh', '', ''):
        return command + '.options'
    entry = create_object_entries.resolve(reference, command) or curve_create_option(reference, command)
    if entry:
        return entry
    if command == 'object.create_asset' and _fixed_pair(
            reference, 'maya.common.create.asset.create_asset', 'CreateContainer'):
        return command + '.options'
    if command == 'object.create_asset_with_transform' and _fixed_pair(
            reference, 'maya.common.create.asset.create_asset_with_transform', 'CreateDagContainer'):
        return command + '.options'
    if command == 'selection.object_partition' and _fixed_pair(
            reference, 'maya.common.create.sets.partition', 'CreatePartition'):
        return command + '.options'
    if command == 'mesh.create_construction_plane' and _fixed_pair(
            reference, 'maya.common.create.construction_plane', 'CreateConstructionPlane'):
        return command + '.options'
    return polygon_option(reference, command) or nurbs_option(reference, command)


def _selection_option(reference, command):
    if command == 'selection.similar' and _fixed_pair(
            reference, 'maya.common.select.similar', 'SelectSimilar'):
        return command + '.options'
    if command == 'selection.contiguous_edges' and _fixed_pair(
            reference, 'maya.common.select.contiguous_edges', 'SelectContiguousEdges'):
        return command + '.options'
    if command == 'selection.surface_border' and _fixed_pair(
            reference, 'maya.common.select.surface_border', 'SelectSurfaceBorder'):
        return command + '.options'
    return None


_MESH_BOXES = {
    'mesh.boolean_slice': ('booleans.slice', 'PolygonBooleanSlice'),
    'mesh.boolean_hole_punch': ('booleans.hole_punch', 'PolygonBooleanHolePunch'),
    'mesh.boolean_cut_out': ('booleans.cut_out', 'PolygonBooleanCutOut'),
    'mesh.boolean_split_edges': ('booleans.split_edges', 'PolygonBooleanSplitEdges'),
    'mesh.boolean_union': ('booleans.union', 'PolygonBooleanUnion'),
    'mesh.boolean_difference': ('booleans.difference_a_b', 'PolygonBooleanDifference'),
    'mesh.boolean_difference_reverse': ('booleans.difference_b_a', 'PolygonBooleanDifferenceBA'),
    'mesh.boolean_intersection': ('booleans.intersection', 'PolygonBooleanIntersection'),
    'mesh.subdivision_modifier': ('smooth', 'SmoothPolygon'),
    'mesh.reduce_modifier': ('reduce', 'ReducePolygon'),
    'mesh.mirror_geometry': ('mirror_29515ee364_1', 'MirrorPolygonGeometry'),
    'mesh.unmirror_smooth_proxy': ('smooth_proxy.remove_subdiv_proxy_mirror', 'UnmirrorSmoothProxy'),
    'mesh.smooth_proxy': ('smooth_proxy.subdiv_proxy', 'SmoothProxy'),
    'mesh.combine_objects': ('combine_51244e77af_1', 'CombinePolygons'),
    'mesh.transfer_attributes': ('transfer_attributes', 'TransferAttributes', ''),
    'mesh.transfer_materials': ('transfer_shading_sets', 'TransferShadingSets', ''),
    'mesh.copy_face_material': ('clipboard_actions.copy_attributes', 'PolygonCopy'),
    'mesh.paste_face_material': ('clipboard_actions.paste_attributes', 'PolygonPaste'),
    'mesh.clear_face_material': ('clipboard_actions.clear_clipboard', 'PolygonClearClipboard'),
}


def _mesh_option(reference, command):
    if command in _MESH_BOXES:
        leaf, *commands = _MESH_BOXES[command]
        if _fixed_pair(reference, 'maya.modeling.mesh.' + leaf, *commands):
            return command + '.options'
        return None
    if command == 'mesh.conform' and _fixed_pair(
            reference, 'maya.modeling.mesh.conform', 'ConformPolygon'):
        return command + '.options'
    if command == 'tool.mesh_crease' and _fixed_pair(
            reference, 'maya.modeling.mesh.smooth_proxy.crease_tool', 'PolyCreaseTool'):
        return command + '.options'
    if command == 'mesh.object_unsmooth' and _fixed_pair(
            reference, 'maya.modeling.mesh.unsmooth', 'UnsmoothPolygon'):
        return command + '.options'
    if command == 'mesh.cleanup_selection' and _fixed_pair(
            reference, 'maya.modeling.mesh.cleanup', 'CleanupPolygon'):
        return command + '.options'
    if command == 'mesh.remesh_surface' and _fixed_pair(
            reference, 'maya.modeling.mesh.remesh_dd7546c78c_1', 'PolyRemesh'):
        return command + '.options'
    if command == 'mesh.retopologize_copy' and _fixed_pair(
            reference, 'maya.modeling.mesh.retopologize', 'PolyRetopo'):
        return command + '.options'
    return None


_COMPONENT_BOXES = {
    'mesh.duplicate_faces': ('duplicate', 'DuplicateFace'),
    'mesh.extract_faces': ('extract', 'ExtractFace'),
    'mesh.connect_path': ('connect', 'ConnectComponents'),
    'mesh.extrude_region': ('extrude', 'PolyExtrude', ''),
}


def _edit_mesh_option(reference, command):
    if command in _COMPONENT_BOXES:
        leaf, *commands = _COMPONENT_BOXES[command]
        if _fixed_pair(reference, 'maya.modeling.edit_mesh.' + leaf, *commands):
            return command + '.options'
        return None
    if command == 'mesh.split_projected_copy' and _fixed_pair(
            reference, 'maya.modeling.edit_mesh.split_mesh_with_projected_curve', 'SplitMeshWithProjectedCurve'):
        return command + '.options'
    if command == 'mesh.transform_components' and _fixed_pair(
            reference, 'maya.modeling.edit_mesh.transform', 'MovePolygonComponent'):
        return command + '.options'
    if command == 'mesh.wedge_face' and _fixed_pair(
            reference, 'maya.modeling.edit_mesh.wedge', 'WedgePolygon'):
        return command + '.options'
    if command == 'mesh.subdiv_hole_copy' and _fixed_pair(
            reference, 'maya.modeling.edit_mesh.assign_invisible_faces', 'PolyAssignSubdivHole'):
        return command + '.options'
    return curve_option(reference, command)


def _mesh_tools_option(reference, command):
    if command in sculpt_brushes.STROKES:
        stem = sculpt_brushes.STROKES[command][0]
        if _fixed_pair(reference, 'maya.modeling.mesh_tools.sculpting_tools.' + stem.lower() + '_tool',
                       'SetMesh' + stem + 'Tool', 'ShowMesh' + stem + 'ToolOptions'):
            return command + '.options'
        return None
    if command == 'sculpt.detail_filter' and _fixed_pair(
            reference, 'maya.modeling.mesh_tools.sculpting_tools.amplify_tool',
            'SetMeshAmplifyTool', 'ShowMeshAmplifyToolOptions'):
        return command + '.options'
    if command in sculpt_targets.ROWS or command in sculpt_targets.VERTEX_ROWS:
        slug, stem, *_ = (sculpt_targets.ROWS.get(command) or sculpt_targets.VERTEX_ROWS[command])
        if _fixed_pair(reference, 'maya.modeling.mesh_tools.sculpting_tools.' + slug,
                       'SetMesh' + stem + 'Tool', 'ShowMesh' + stem + 'ToolOptions'):
            return command + '.options'
        return None
    if command == 'mesh.make_hole_copy' and _fixed_pair(
            reference, 'maya.modeling.mesh_tools.make_hole', 'MakeHoleTool'):
        return command + '.options'
    if command == 'mesh.paint_transfer_attributes':
        # Maya binds this cell to a brush-settings script, without a named RTC.
        target = reference.get('options') or {}
        row = 'maya.modeling.mesh_tools.paint_transfer_attributes'
        if (reference.get('id') == row and reference.get('maya_command') == 'PaintTransferAttributes' and
                target.get('id') == row + '.options' and target.get('maya_command') == ''):
            return command + '.options'
        return None
    if command == 'mesh.paint_reduce_weights' and _fixed_pair(
            reference, 'maya.modeling.mesh_tools.paint_reduce_weights', 'PaintReduceWeightsTool'):
        return command + '.options'
    if command in sculpt_brushes.BRUSHES:
        return sculpt_brushes.resolve(reference, command)
    if command == 'mesh.create_polygon' and _fixed_pair(
            reference, 'maya.modeling.mesh_tools.create_polygon', 'CreatePolygonTool'):
        return command + '.options'
    return modeling_tool_entries.resolve(reference, command)


_MESH_DISPLAY_BOXES = {
    'color.set_value': ('apply_color', 'PolygonApplyColor'),
    'color.attribute_add': ('create_empty_set', 'CreateEmptySet'),
    'color.paint_mode': ('paint_vertex_color_tool', 'PaintVertexColorTool'),
    'normals.set_vector': ('set_vertex_normal', 'SetVertexNormal'),
    'normals.rotate': ('vertex_normal_edit_tool', 'PolygonNormalEditTool', ''),
}


def _mesh_display_option(reference, command):
    if command not in _MESH_DISPLAY_BOXES:
        return normal_option(reference, command)
    leaf, *commands = _MESH_DISPLAY_BOXES[command]
    if _fixed_pair(reference, 'maya.modeling.mesh_display.' + leaf, *commands):
        return command + '.options'
    return None


_DISPLAY_BOXES = {
    'display.toggle_visibility': ('toggle_show_hide', 'ToggleVisibilityAndKeepSelection'),
    **{'display.nurbs_' + name: ('nurbs.' + name, 'NURBSSmoothness' + name.title())
       for name in ('hull', 'rough', 'medium', 'fine')},
    'display.nurbs_custom_smoothness': ('nurbs.custom_smoothness', 'CustomNURBSSmoothness'),
}


def _display_option(reference, command):
    if command == 'display.attribute_samples' and _fixed_pair(
            reference, 'maya.common.display.polygons.metadata.visualize_metadata',
            'ToggleMetadata', 'VisualizeMetadataOptions'):
        return command + '.options'
    if command in _DISPLAY_BOXES:
        leaf, rtc = _DISPLAY_BOXES[command]
        if _fixed_pair(reference, 'maya.common.display.' + leaf, rtc):
            return command + '.options'
        return None
    if command == 'display.custom_nurbs' and _fixed_pair(
            reference, 'maya.common.display.nurbs.custom', 'ToggleCustomNURBSComponents',
            'CustomNURBSComponentsOptions'):
        return command + '.options'
    if command == 'display.grid' and _fixed_pair(
            reference, 'maya.common.display.grid', 'ToggleGrid', 'GridOptions'):
        return command + '.options'
    if command == 'display.hud_poly_count' and _fixed_pair(
            reference, 'maya.common.display.heads_up_display.poly_count', 'TogglePolyCount', ''):
        return command + '.options'
    if command == 'display.custom_polygon' and _fixed_pair(
            reference, 'maya.common.display.polygons.custom_polygon_display', 'CustomPolygonDisplay'):
        return command + '.options'
    return None


_RESOLVERS = {
    'common.display': _display_option,
    'common.select': _selection_option,
    'common.create': _primitive_option,
    'common.modify': _modify_option,
    'common.edit': _edit_option,
    'modeling.deform': curve_option,
    'modeling.mesh': _mesh_option,
    'modeling.mesh_tools': _mesh_tools_option,
    'modeling.edit_mesh': _edit_mesh_option,
    'modeling.curves': curve_option,
    'modeling.surfaces': curve_option,
    'modeling.mesh_display': _mesh_display_option,
}
DIALOGS = frozenset({
    'deform.ml_deformer.options',
    'deform.sculpt.options', 'deform.wrinkle.options',
    'deform.jiggle_cache.options',
    'deform.pose_interpolator.options', 'deform.jiggle.options', 'deform.paint_jiggle.options',
    'object.hair_to_polygons.options',
    'object.assembly_definition.options',
    'curve.sweep_copy.options', 'curve.radius.options', 'curve.weight.options',
    *create_object_entries.OPTIONS, *CURVE_CREATE_OPTIONS,
    'transform.proportional.options', 'display.attribute_samples.options',
    'mesh.make_hole_copy.options',
    *(body + '.options' for body in _MESH_DISPLAY_BOXES),
    *(body + '.options' for body in _DISPLAY_BOXES),
    'mesh.conform.options', 'mesh.paint_reduce_weights.options', 'mesh.paint_transfer_attributes.options',
    'sculpt.detail_filter.options',
    *sculpt_targets.OPTIONS, *(body + '.options' for body in sculpt_targets.VERTEX_ROWS),
    *sculpt_brushes.OPTIONS, *sculpt_brushes.STROKE_OPTIONS,
    'transform.apply_all.options', 'transform.reset_all.options',
    'surface.subdiv_copy.options',
    'mesh.create_polygon.options', 'mesh.interactive_crease_edges.options',
    'mesh.interactive_crease_vertices.options',
    'mesh.object_unsmooth.options', 'mesh.split_projected_copy.options',
    'mesh.cleanup_selection.options', 'mesh.transform_components.options',
    'mesh.mirror_faces.options', 'mesh.remesh_surface.options', 'mesh.remesh_faces.options',
    'mesh.retopologize_copy.options', 'mesh.bridge_faces.options',
    'mesh.wedge_face.options', 'mesh.extrude_vertex_faces.options', 'mesh.bevel_region_boundary.options',
    *(body + '.options' for body in mesh_parameter_entries.ENTRIES),
    *(body + '.options' for body in modeling_tool_entries.ENTRIES),
    'surface.from_subdiv.options',
    'selection.similar.options',
    'selection.object_partition.options', 'object.create_asset.options', 'object.create_asset_with_transform.options',
    'selection.contiguous_edges.options', 'mesh.subdiv_hole_copy.options',
    'mesh.create_construction_plane.options', 'display.custom_polygon.options', 'selection.surface_border.options',
    *POLYGON_OPTIONS.values(), *NURBS_OPTIONS, *CURVE_OPTIONS, 'edit.duplicate_special.options',
    'object.generate_lods.options', 'object.group_lods.options', 'deform.soft_mod.options',
    *(body + '.options' for body in _EDIT_BOXES),
    *(body + '.options' for body in _MATCH_BOXES),
    *(body + '.options' for body in _MODIFY_BOXES),
    *(body + '.options' for body in _MESH_BOXES),
    *(body + '.options' for body in _COMPONENT_BOXES),
    'display.grid.options', 'display.hud_poly_count.options', 'display.custom_nurbs.options',
    'transform.align.options',
    *(body + '.options' for body in NORMAL_OPTIONS),
})
OPTION_COMMANDS = DIALOGS.union(
    TRANSFORM_OPTIONS, {'color.prelight_options', window_preview.OPTIONS, *edit_by_type.OPTIONS.values(),
                        *edit_keys.OPTIONS.values()}, file_workflows.OPTIONS)


def extension_options(used):
    """Keep unbound Blender commands and their option cells on one row, in either source order."""
    return {key[:-8]: SPECS[key] for key in DIALOGS
            if key.endswith('.options') and key in SPECS and key not in used and
            key[:-8] in SPECS and key[:-8] not in used}


def resolve(root, reference, command):
    if (root == 'modeling.deform' and command == 'deform.ml_deformer' and
            _fixed_pair(reference, 'maya.modeling.deform.ml_deformer', 'MLDeformer')):
        return command + '.options', SPECS[command + '.options'].difference
    if (root == 'modeling.deform' and command == 'deform.wrinkle' and
            _fixed_pair(reference, 'maya.modeling.deform.wrinkle', 'WrinkleTool')):
        return command + '.options', SPECS[command + '.options'].difference
    if (root == 'modeling.deform' and command == 'deform.sculpt' and
            _fixed_pair(reference, 'maya.modeling.deform.sculpt', 'CreateSculptDeformer')):
        return command + '.options', SPECS[command + '.options'].difference
    if (root == 'modeling.deform' and command == 'deform.jiggle_cache' and
            _fixed_pair(reference, 'maya.modeling.deform.jiggle.jiggle_disk_cache', 'CreateDiskCache')):
        return command + '.options', SPECS[command + '.options'].difference
    if root == 'modeling.deform' and command in {'deform.jiggle', 'deform.paint_jiggle'}:
        if command == 'deform.jiggle':
            match = _fixed_pair(reference, 'maya.modeling.deform.jiggle.jiggle_deformer',
                                'CreateJiggleDeformer', 'CreateJiggleOptions')
        else:
            match = _fixed_pair(reference, 'maya.modeling.deform.paint_weights.jiggle', 'PaintJiggleWeightsTool')
        return (command + '.options', SPECS[command + '.options'].difference) if match else None
    if (root == 'modeling.deform' and command == 'deform.pose_interpolator' and
            _fixed_pair(reference, 'maya.modeling.deform.pose_space_deformation.create_pose_interpolator',
                        'CreatePoseInterpolator')):
        return command + '.options', SPECS[command + '.options'].difference
    if (root == 'modeling.mesh_display' and command == 'color.prelight' and
            _fixed_pair(reference, 'maya.modeling.mesh_display.prelight_maya', 'PreflightPolygon')):
        return 'color.prelight_options', SPECS['color.prelight_options'].difference
    if (root == 'common.edit' and command == edit_by_type.EXPRESSIONS and
            _fixed_pair(reference, edit_by_type.ROWS[command], 'DeleteExpressions')):
        return edit_by_type.EXPRESSION_OPTIONS, 'Review selected expression drivers or only the active object'
    if (root == 'common.edit' and command == edit_by_type.CHANNELS and
            _fixed_pair(reference, edit_by_type.ROWS[command], 'DeleteChannels')):
        return edit_by_type.CHANNEL_OPTIONS, 'Review selected actions or only the active selected object'
    if (root == 'common.edit' and command == edit_by_type.STATIC and
            _fixed_pair(reference, edit_by_type.ROWS[command], 'DeleteStaticChannels')):
        return edit_by_type.STATIC_OPTIONS, 'Preview static transform channels and optionally limit to Channel Box rows'
    if root == 'common.edit' and command in edit_keys.OPTIONS:
        rtc = {edit_keys.CUT: 'CutKeys', edit_keys.COPY: 'CopyKeys', edit_keys.DELETE: 'DeleteKeys',
               edit_keys.PASTE: 'PasteKeys'}.get(command)
        if rtc and _fixed_pair(reference, edit_keys.ROWS[command], rtc):
            if command == edit_keys.PASTE:
                return edit_keys.PASTE_OPTIONS, 'Choose a start frame and paste without replacing existing keys'
            return edit_keys.OPTIONS[command], 'Limit the selected keys to a time range'
    if (root == 'common.edit' and command == edit_keys.BAKE and
            _fixed_pair(reference, edit_keys.ROWS[edit_keys.BAKE], 'BakeSimulation')):
        return edit_keys.BAKE_OPTIONS, 'Choose a range and frame step for baking selected visual transforms'
    if (root == 'common.edit' and command == edit_keys.SCALE and
            _fixed_pair(reference, edit_keys.ROWS[edit_keys.SCALE], 'ScaleKeys')):
        return edit_keys.SCALE_OPTIONS, 'Scale selected Graph Editor key times around a chosen frame'
    if (root == 'common.edit' and command == edit_keys.SNAP and
            _fixed_pair(reference, edit_keys.ROWS[edit_keys.SNAP], 'SnapKeys')):
        return edit_keys.SNAP_OPTIONS, 'Snap selected Graph Editor keys to whole frames or whole seconds'
    if root == 'common.file':
        return file_workflows.option(reference, command)
    if root == 'common.windows' and window_preview.option(reference, command):
        return window_preview.OPTIONS, window_preview.OPTION_HINT
    if (root == 'pane.show' and command == viewport_actions.BOOKMARK and
            _fixed_pair(reference, viewport_actions.BOOKMARK_ROW, '', '')):
        return viewport_actions.BOOKMARK_OPTIONS, 'Name the bookmark before saving the isolated objects or faces.'
    if (root == 'pane.renderer' and command == pane_renderer.MENU and
            _fixed_pair(reference, pane_renderer.ROW, 'ActivateViewport20', '')):
        return pane_renderer.OPTIONS, 'Open Render Properties without switching the active engine.'
    if (root == 'pane.panels' and command == 'view.look_through_selected' and
            _fixed_pair(reference, 'maya.pane.panels.look_through_selected', '', '')):
        return command + '.options', 'Set the viewport clipping range for a selected light or object.'
    if (root == 'pane.show' and command == 'display.viewport_grid' and
            _fixed_pair(reference, 'maya.pane.show.viewport.grid', '', 'GridOptions')):
        key = 'display.grid.options'
        return key, SPECS[key].difference
    if (root == 'pane.view' and command in viewport_actions.NAVIGATION_RTC and
            _fixed_pair(reference, viewport_actions.NAVIGATION_ROWS[command],
                        viewport_actions.NAVIGATION_RTC[command], '')):
        if command in {'view.azimuth_elevation', 'view.yaw_pitch'}:
            return command + '.options', 'Choose the rotation center and angle scale for this tool session'
        if command == 'view.walk':
            return command + '.options', 'Show global walk navigation preferences without starting a walk'
        return command + '.options', 'Perform one navigation step without changing drag settings'
    if (root == 'pane.shading' and command == viewport_actions.FOG and
            _fixed_pair(reference, viewport_actions.FOG_ROW, '', '')):
        key = viewport_actions.FOG_OPTIONS
        return key, viewport_actions.COMMANDS[key][2]
    if root == 'pane.view' and command == 'view.camera_pan_zoom':
        identifier = 'maya.pane.view.camera_tools.2d_pan_zoom_tool'
        options = reference.get('options') or {}
        if (reference.get('id') == identifier and reference.get('maya_command') == 'PanZoomTool' and
                options.get('id') == identifier + '.options' and options.get('maya_command') == ''):
            return ('view.camera_pan_zoom_values',
                    'Set or reset the viewport offset and zoom in a single unlocked camera view. Camera data stays unchanged.')
        return None
    mesh_option = mesh_parameter_entries.resolve(root, reference, command)
    if mesh_option:
        return mesh_option, SPECS[mesh_option].difference
    factory = _RESOLVERS.get(root)
    if not factory or not command or not reference.get('options'):
        return None
    if command == 'surface.subdiv_copy':
        if root == 'common.modify' and _fixed_pair(
                reference, 'maya.common.modify.convert.nurbs_to_subdiv', 'CreateSubdivSurface'):
            return command + '.options', SPECS[command].difference
        return None
    if command == 'deform.soft_mod':
        row = {'common.modify': 'maya.common.modify.transformation_tools.soft_modification_tool',
               'modeling.deform': 'maya.modeling.deform.soft_modification_tool'}.get(root)
        if row and _fixed_pair(reference, row, 'SoftModTool'):
            return command + '.options', SPECS[command].difference
        return None
    if command == 'surface.from_subdiv':
        if root == 'common.modify' and _fixed_pair(
                reference, 'maya.common.modify.convert.subdiv_to_nurbs', 'SubdivToNURBS'):
            return command + '.options', SPECS[command].difference
        return None
    key = factory(reference, command)
    if key in TRANSFORM_OPTIONS:
        return key, OPTION_REASON
    if key in DIALOGS and key in SPECS:
        return key, SPECS[key].difference
    return None
