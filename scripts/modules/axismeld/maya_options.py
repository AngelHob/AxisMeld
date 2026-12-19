# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resolve an option box once for both the menu bar and the hotbox."""
from .creation_hotbox import POLYGON_OPTIONS, polygon_option
from .modeling_common import NURBS_OPTIONS, nurbs_option
from . import mesh_parameter_entries, modeling_tool_entries, sculpt_brushes, window_preview
from .modeling_mesh import NORMAL_OPTIONS, normal_option
from .modeling_registry import SPECS
from .modeling_shapes import CURVE_OPTIONS, curve_option
from .tool_hotbox import OPTION_REASON, TRANSFORM_OPTIONS, transform_option


def _edit_option(reference, command):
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


def _fixed_pair(reference, row, rtc):
    option = reference.get('options') or {}
    return (reference.get('id') == row and reference.get('maya_command') == rtc and
            option.get('id') == row + '.options' and option.get('maya_command') == rtc + 'Options')


def _modify_option(reference, command):
    if command == 'transform.apply_all' and _fixed_pair(
            reference, 'maya.common.modify.freeze_transformations', 'FreezeTransformations'):
        return command + '.options'
    if command == 'transform.reset_all' and _fixed_pair(
            reference, 'maya.common.modify.reset_transformations', 'ResetTransformations'):
        return command + '.options'
    return transform_option(reference, command)


def _primitive_option(reference, command):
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


def _mesh_option(reference, command):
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


def _edit_mesh_option(reference, command):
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
    if command == 'mesh.paint_reduce_weights' and _fixed_pair(
            reference, 'maya.modeling.mesh_tools.paint_reduce_weights', 'PaintReduceWeightsTool'):
        return command + '.options'
    if command in sculpt_brushes.BRUSHES:
        return sculpt_brushes.resolve(reference, command)
    if command == 'mesh.create_polygon' and _fixed_pair(
            reference, 'maya.modeling.mesh_tools.create_polygon', 'CreatePolygonTool'):
        return command + '.options'
    return modeling_tool_entries.resolve(reference, command)


def _display_option(reference, command):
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
    'modeling.mesh_display': normal_option,
}
DIALOGS = frozenset({
    'mesh.conform.options', 'mesh.paint_reduce_weights.options', *sculpt_brushes.OPTIONS,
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
    'selection.object_partition.options',
    'selection.contiguous_edges.options', 'mesh.subdiv_hole_copy.options',
    'mesh.create_construction_plane.options', 'display.custom_polygon.options', 'selection.surface_border.options',
    *POLYGON_OPTIONS.values(), *NURBS_OPTIONS, *CURVE_OPTIONS, 'edit.duplicate_special.options',
    'object.generate_lods.options', 'object.group_lods.options', 'deform.soft_mod.options',
    *(body + '.options' for body in NORMAL_OPTIONS),
})
OPTION_COMMANDS = DIALOGS.union(TRANSFORM_OPTIONS, {window_preview.OPTIONS})


def extension_options(used):
    """Keep unbound Blender commands and their option cells on one row, in either source order."""
    return {key[:-8]: SPECS[key] for key in DIALOGS
            if key.endswith('.options') and key in SPECS and key not in used and
            key[:-8] in SPECS and key[:-8] not in used}


def resolve(root, reference, command):
    if root == 'common.windows' and window_preview.option(reference, command):
        return window_preview.OPTIONS, window_preview.OPTION_HINT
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
