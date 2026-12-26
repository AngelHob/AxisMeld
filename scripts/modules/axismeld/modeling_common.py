# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed Common menu commands; executable names and RNA paths never come from profiles."""
from dataclasses import replace

from . import muscle_entries
from . import asset_control_entries
from . import create_object_entries, curve_create_entries, gizmo_entries
from . import stroke_convert_entries
from . import pixel_move_entries, select_bones_entries, visibility_family_entries, volume_entries
from .modeling_schema import NativeCall, op
from .selection_by_type import TYPES as SELECTION_TYPES, TYPE_ALIASES
from .viewport_roles import VIEWPORT_ROLES
from . import view_target_filters

O = ('OBJECT',)
M = ('EDIT_MESH',)
C = ('EDIT_CURVE', 'EDIT_SURFACE')
EDIT = M + C + ('EDIT_LATTICE',)
ALL = O + EDIT

PICKING_PRESETS = {
    'MESH': ('Meshes Only', ('mesh',)),
    'CURVE_SURFACE': ('Curves and Surfaces Only', ('curve', 'surf')),
    'ANIMATION': ('Armatures Only', ('armature',)),
    'DEFORM': ('Lattices and Curves Only', ('lattice', 'curve')),
    'FX': ('Point Clouds, Volumes and Hair Curves Only', ('pointcloud', 'volume', 'curves')),
    'RENDERING': ('Lights and Cameras Only', ('light', 'camera')),
    'ALL': ('All Object Types', ()),
}

MANIPULATOR_TOOLS = {
    'NONE': None,
    'MOVE': 'builtin.move',
    'ROTATE': 'builtin.rotate',
    'SCALE': 'builtin.scale',
    'TRANSFORM': 'builtin.transform',
}


def _entry(identifier, label, category, operator, *, maya=(), line=None, **kwargs):
    kwargs.setdefault('difference', 'Uses Blender native selection, geometry and parameter semantics.')
    kwargs.setdefault('classification', 'adapted' if maya else 'blender')
    source = ('scripts/modules/axismeld/modeling_shapes_ops.py' if operator == 'curve.axismeld_m3_curve_geometry' else
              'scripts/modules/axismeld/modeling_common_ops.py') if '.axismeld_m3_' in operator else (
              'scripts/startup/bl_ui/space_view3d.py' + (':' + str(line) if line else ''))
    if operator in {'mesh.axismeld_loop_step', 'mesh.axismeld_contiguous_edges'}:
        source = 'source/blender/editors/mesh/editmesh_select.cc'
    if operator == 'mesh.axismeld_loop_action':
        source = 'source/blender/editors/mesh/editmesh_axismeld_loop.cc'
    if operator == 'curve.axismeld_nurbs_primitive':
        source = 'scripts/modules/axismeld/nurbs_primitives.py'
    if operator in {'view3d.axismeld_m3_construction_visibility', 'view3d.axismeld_m3_control_visibility',
                    'view3d.axismeld_m3_wrap_visibility'}:
        source = 'scripts/modules/axismeld/construction_visibility.py'
    if operator == 'view3d.axismeld_position_markers':
        source = 'scripts/modules/axismeld/position_markers.py'
    if operator == 'view3d.axismeld_m3_object_annotation':
        source = 'scripts/modules/axismeld/object_annotation.py'
    if operator == 'mesh.axismeld_m3_polygon_extra':
        source = 'scripts/modules/axismeld/polygon_extras.py'
    if operator == 'view3d.axismeld_m3_object_picking':
        source = 'scripts/modules/axismeld/object_picking.py'
    if operator == 'view3d.axismeld_m3_default_manipulator':
        source = 'scripts/modules/axismeld/default_manipulator.py'
    if operator in {'view3d.axismeld_live', 'view3d.axismeld_snap_together'}:
        source = 'source/blender/editors/space_view3d/view3d_axismeld_views.cc'
    if operator in {'object.axismeld_m3_reorder_rotation', 'object.axismeld_m3_rotation_order'}:
        source = 'scripts/modules/axismeld/euler_order.py'
    if operator == 'object.axismeld_m3_duplicate_special':
        source = 'scripts/modules/axismeld/duplicate_special.py'
    if operator == 'transform.axismeld_m3_match_pivots':
        source = 'scripts/modules/axismeld/match_pivots.py'
    if operator == 'object.axismeld_similar_options':
        source = 'scripts/modules/axismeld/similar_options.py'
    if operator == 'transform.axismeld_reset_pivot':
        source = 'source/blender/editors/transform/transform_axismeld_pivot.cc'
    if operator == 'transform.axismeld_m3_bake_pivot':
        source = 'scripts/modules/axismeld/bake_pivot.py'
    if operator in {'transform.axismeld_m3_point_to_point', 'transform.axismeld_m3_two_points', 'transform.axismeld_m3_three_points'}:
        source = 'scripts/modules/axismeld/point_to_point.py'
    return op(identifier, label, category, operator, maya=maya,
              source=(source + '; native ' + operator +
                      ('; Maya ' + ', '.join(maya) if maya else '; Blender extension')), **kwargs)


def _multi(identifier, label, category, calls, **kwargs):
    first = calls[0]
    item = _entry(identifier, label, category, first.operator, **kwargs)
    return replace(item, calls=tuple(calls))


def _call(operator, modes, **kwargs):
    return NativeCall(operator, modes, tuple(kwargs.items()))


_specs = [
    _multi('selection.invert', 'Invert', 'Select', (
        _call('object.select_all', O, action='INVERT'), _call('mesh.select_all', M, action='INVERT'),
        _call('curve.select_all', C, action='INVERT'),
        _call('lattice.select_all', ('EDIT_LATTICE',), action='INVERT')),
        maya=('InvertSelection',), key='I', ctrl=True, shift=True, section=('Selection',)),
    _entry('selection.hierarchy', 'Hierarchy', 'Select', 'object.axismeld_m3_select',
           kwargs={'action': 'HIERARCHY'}, maya=('SelectHierarchy',), requires='selection',
           section=('Hierarchy',), difference='Selects visible selectable Blender descendants; no Maya UFE/DAG nodes.'),
    op('selection.loaded_brushes', 'Select Loaded Brushes in Outliner', 'Select',
       'outliner.axismeld_select_brushes', modes=O, invoke=False, undo=False, replayable=False,
       section=('All by Type',), maya=('SelectAllBrushes',),
       source='source/blender/editors/space_outliner/outliner_edit.cc',
       difference='Select loaded brush data-blocks in a dedicated Outliner without changing the active brush'),
    _entry('selection.geometry', 'All Geometry', 'Select', 'object.axismeld_m3_select',
           kwargs={'action': 'GEOMETRY'}, maya=('SelectAllGeometry',), section=('All by Type',)),
    op('deform.cluster_curve', 'Hook Each CV on a Curve Copy', 'Select', 'curve.axismeld_cluster_curve',
       invoke=True, requires='selection', section=('Selection',), maya=('ClusterCurve',),
       difference='One native world-space Hook per CV on a separate static clamped 3D NURBS curve (2 to 32 CVs).',
       source='scripts/modules/axismeld/cluster_curve.py; source/blender/modifiers/intern/MOD_hook.cc'),
    _entry('selection.hook_targets', 'Hook Targets', 'Select', 'object.axismeld_m3_select',
           kwargs={'action': 'HOOK_TARGETS'}, maya=('SelectAllClusters',), section=('All by Type',),
           difference='Select pickable Hook controller objects in this view layer, excluding bone targets.'),
    _entry('selection.sphere_cast_targets', 'Sphere Cast Control Objects', 'Select', 'object.axismeld_m3_select',
           kwargs={'action': 'SPHERE_CAST_TARGETS'}, maya=('SelectAllSculptObjects',), section=('All by Type',),
           difference='Select visible, selectable control objects directly referenced by spherical Cast modifiers in this view layer.'),
    _entry('selection.curve_deform_targets', 'Curve Deform Targets', 'Select', 'object.axismeld_m3_select',
           kwargs={'action': 'CURVE_TARGETS'}, maya=('SelectAllWires',), section=('All by Type',),
           difference='Select pickable control curves referenced by Curve modifiers in this view layer.'),
    _entry('selection.transforms', 'All Objects', 'Select', 'object.select_all',
           kwargs={'action': 'SELECT'}, maya=('SelectAllTransforms',), section=('All by Type',),
           difference='Blender objects carry transforms; this excludes Maya transform-only DAG nodes.'),
    _entry('selection.image_planes', 'Image Empties', 'Select', 'object.axismeld_m3_select',
           kwargs={'action': 'IMAGE'}, maya=('SelectAllImagePlanes',), section=('All by Type',)),
    _entry('selection.assets', 'Asset Objects', 'Select', 'object.axismeld_m3_select',
           kwargs={'action': 'ASSETS'}, maya=('SelectAllAssets',), section=('All by Type',),
           difference='Selects Blender object datablocks marked as assets, not Maya asset containers.'),
    _entry('selection.by_name', 'By Name Pattern...', 'Select', 'object.select_pattern', invoke=True,
           section=('Object Relationships',), difference='Blender wildcard names in the current view layer.'),
    _entry('selection.active_camera', 'Active Camera', 'Select', 'object.select_camera',
           section=('Object Relationships',)),
]

for action, (command, label, rtc, hint) in SELECTION_TYPES.items():
    identities = (rtc, TYPE_ALIASES[command][2]) if command in TYPE_ALIASES else (rtc,)
    _specs.append(op(command, label, 'Select', 'object.axismeld_select_by_type',
                     kwargs={'action': action}, maya=identities, section=('All by Type',),
                     difference=hint, source='scripts/modules/axismeld/selection_by_type_ui.py'))

for kind, label, maya in (
        ('MESH', 'Polygon Meshes', 'SelectAllPolygonGeometry'), ('CURVE', 'Curves', 'SelectAllNURBSCurves'),
        ('SURFACE', 'NURBS Surfaces', 'SelectAllNURBSSurfaces'), ('CAMERA', 'Cameras', 'SelectAllCameras'),
        ('LIGHT', 'Lights', 'SelectAllLights'), ('LATTICE', 'Lattices', 'SelectAllLattices'),
        ('EMPTY', 'Empties', ''), ('FONT', 'Text', '')):
    _specs.append(_entry('selection.type_' + kind.lower(), label, 'Select', 'object.select_by_type',
                        kwargs={'type': kind}, maya=(maya,) if maya else (), section=('All by Type',)))

for direction, extend, suffix, label in (
        ('PARENT', False, 'parent', 'Parent'), ('CHILD', False, 'child', 'Child'),
        ('PARENT', True, 'extend_parent', 'Extend to Parent'), ('CHILD', True, 'extend_child', 'Extend to Child')):
    _specs.append(op('selection.' + suffix, label, 'Select', 'object.axismeld_select_relatives',
                     kwargs={'direction': direction, 'extend': extend}, requires='object', section=('Hierarchy',),
                     difference='Select direct parents or children of the active and selected objects, '
                                'respecting selectable objects in this 3D View.',
                     source='scripts/modules/axismeld/object_walk.py; scripts/startup/bl_operators/object.py'))
for suffix, operator, label in (
        ('object_more', 'object.select_more', 'More'), ('object_less', 'object.select_less', 'Less')):
    _specs.append(_entry('selection.' + suffix, label, 'Select', operator,
                        requires='object', section=('Hierarchy',)))
for kind, label in (('CHILDREN_RECURSIVE', 'Children Recursive'), ('CHILDREN', 'Children'),
                    ('PARENT', 'Parent'), ('SIBLINGS', 'Siblings'), ('TYPE', 'Type'),
                    ('COLLECTION', 'Collection'), ('PASS', 'Object Pass'), ('COLOR', 'Color')):
    _specs.append(_entry('selection.grouped_' + kind.lower(), label, 'Select', 'object.select_grouped',
                        kwargs={'type': kind}, requires='object', section=('Grouped',)))
for kind, label in (('OBDATA', 'Object Data'), ('MATERIAL', 'Material'), ('DUPGROUP', 'Collection Instance')):
    _specs.append(_entry('selection.linked_' + kind.lower(), label, 'Select', 'object.select_linked',
                        kwargs={'type': kind}, requires='object', section=('Linked Objects',)))

for _suffix, _title, _rtc in (
        ('loop_delete', 'To Edge Loop and Delete', 'PolyConvertToLoopAndDelete'),
        ('loop_duplicate', 'To Edge Loop and Duplicate', 'PolyConvertToLoopAndDuplicate'),
        ('ring_split', 'To Edge Ring and Split', 'PolyConvertToRingAndSplit'),
        ('ring_collapse', 'To Edge Ring and Collapse', 'PolyConvertToRingAndCollapse')):
    _specs.append(_entry('selection.' + _suffix, _title, 'Select', 'mesh.axismeld_loop_action',
                        modes=M, requires='mesh', section=('Mesh Components',), replayable=False,
                        kwargs={'action': _suffix.upper()}, maya=(_rtc,),
                        difference='One regular quad strip on a fully visible single-user mesh. '
                                   'Duplicate inserts two adjacent loops. Split inserts one midpoint loop.'))

_specs.append(_entry('selection.contiguous_edges', 'Contiguous Edges', 'Select',
                    'mesh.axismeld_contiguous_edges', modes=M, requires='mesh',
                    maya=('SelectContiguousEdges',), section=('Mesh Components',),
                    difference='Extend both ends of one edge chain. Adjust the two angles and distance in Adjust Last Operation.'))
_specs.append(op('selection.contiguous_edges.options', 'Contiguous Edges Options', 'Select',
                 'mesh.axismeld_contiguous_options', modes=M, requires='mesh', invoke=True, replayable=False,
                 maya=('SelectContiguousEdgesOptions',), section=('Mesh Components',),
                 source='scripts/modules/axismeld/contiguous_options.py',
                 difference='Set tangent and local-space angle limits and edges per end for one visible open edge chain.'))

for suffix, label, identity, shrink in (
        ('grow_along_loop', 'Grow Along Loop', 'GrowLoopPolygonSelectionRegion', False),
        ('shrink_along_loop', 'Shrink Along Loop', 'ShrinkLoopPolygonSelectionRegion', True)):
    _specs.append(_entry('selection.' + suffix, label, 'Select', 'mesh.axismeld_loop_step',
                        modes=M, kwargs={'shrink': shrink}, maya=(identity,), requires='mesh',
                        key='COMMA' if shrink else 'PERIOD', shift=True, ctrl=True,
                        section=('Mesh Components',),
                        difference='One step at each end of one open segment on a fully visible quad strip.'))

for suffix, label, native, maya in (
        ('edge_loop', 'Edge Loop', 'select_edge_loop_multi', 'SelectEdgeLoopSp'),
        ('edge_ring', 'Edge Ring', 'select_edge_ring_multi', 'SelectEdgeRingSp'),
        ('boundary_loop', 'Boundary Loop', 'select_boundary_loop_multi', 'ConvertSelectionToShellBorder'),
        ('loop_region', 'Loop Interior', 'loop_to_region', ''),
        ('region_boundary', 'Selection Boundary', 'region_to_loop', 'ConvertSelectionToEdgePerimeter'),
        ('shortest_path', 'Shortest Edge Path', 'shortest_path_select', 'SelectShortestEdgePathTool'),
        ('linked_mesh', 'Connected Shell', 'select_linked', 'ConvertSelectionToShell'),
        ('linked_flat', 'Linked Flat Faces', 'faces_select_linked_flat', ''),
        ('similar_region', 'Similar Face Regions', 'select_similar_region', ''),
        ('non_manifold', 'Non-Manifold', 'select_non_manifold', ''),
        ('loose', 'Loose Geometry', 'select_loose', ''),
        ('interior', 'Interior Faces', 'select_interior_faces', ''),
        ('sides', 'Faces by Sides', 'select_face_by_sides', ''),
        ('poles', 'Poles by Count', 'select_by_pole_count', ''),
        ('sharp', 'Sharp Edges', 'edges_select_sharp', ''),
        ('side', 'Side of Active', 'select_axis', ''),
        ('attribute', 'By Attribute', 'select_by_attribute', ''),
        ('next', 'Next Active', 'select_next_item', ''),
        ('previous', 'Previous Active', 'select_prev_item', ''),
        ('checker', 'Checker Deselect', 'select_nth', ''),
        ('ungrouped', 'Ungrouped Vertices', 'select_ungrouped', '')):
    _specs.append(_entry('selection.' + suffix, label, 'Select', 'mesh.' + native, modes=M,
                        maya=(maya,) if maya else (), requires='mesh', line=1906,
                        section=('Mesh Components',),
                        difference='Blender topology/threshold selection; use Adjust Last Operation for available parameters.'))
for mode, maya, key in (('VERT', 'ConvertSelectionToVertices', 'F9'),
                         ('EDGE', 'ConvertSelectionToEdges', 'F10'), ('FACE', 'ConvertSelectionToFaces', 'F11')):
    _specs.append(_entry('selection.convert_' + mode.lower(), 'Convert to ' + mode.title(), 'Select',
                        'mesh.select_mode', modes=M, kwargs={'type': mode, 'use_expand': True},
                        maya=(maya,), requires='mesh', key=key, ctrl=True, section=('Convert Selection',),
                        difference="Higher domains select incident components; lower domains retain the source components' vertices or edges."))
_specs.append(_multi('selection.similar.options', 'Select Similar Options', 'Select', (
    NativeCall('object.axismeld_similar_options', M, invoke=True),
    NativeCall('object.axismeld_similar_objects', O, (('show_options', True),), invoke=True)),
    requires='selection', invoke=True, replayable=False, maya=('SelectSimilarOptions',),
    section=('Mesh Components',),
    difference='Choose a mesh criterion or add objects matching the active type, display color, data or material.'))
_specs.append(_multi('selection.similar', 'Select Similar', 'Select', (
    NativeCall('wm.call_menu', M, (('name', 'VIEW3D_MT_edit_mesh_select_similar'),), invoke=True, undo=False),
    NativeCall('object.axismeld_similar_objects', O, invoke=True)),
    line=1924, invoke=True, requires='selection', maya=('SelectSimilar',),
    difference='Add objects of the active type or choose a mesh component criterion.'))
for kind, label, maya in (
        ('VERT_NORMAL', 'Vertex Normal', 'SelectSimilar'), ('VERT_FACES', 'Adjacent Faces', ''),
        ('VERT_GROUPS', 'Vertex Groups', ''), ('VERT_EDGES', 'Connecting Edges', ''),
        ('EDGE_LENGTH', 'Edge Length', ''), ('EDGE_DIR', 'Edge Direction', ''), ('EDGE_FACES', 'Edge Face Count', ''),
        ('EDGE_FACE_ANGLE', 'Edge Face Angle', ''), ('EDGE_CREASE', 'Edge Crease', ''), ('EDGE_SHARP', 'Edge Sharpness', ''),
        ('FACE_AREA', 'Face Area', ''), ('FACE_SIDES', 'Polygon Sides', ''), ('FACE_PERIMETER', 'Face Perimeter', ''),
        ('FACE_NORMAL', 'Face Normal', ''), ('FACE_COPLANAR', 'Coplanar Faces', ''),
        ('FACE_SMOOTH', 'Smooth Faces', ''), ('FACE_MATERIAL', 'Face Material', '')):
    _specs.append(_entry('selection.similar_' + kind.lower(), label, 'Select', 'mesh.select_similar',
                        modes=M, kwargs={'type': kind}, requires='mesh', section=('Select Similar',), maya=(maya,) if maya else ()))
for suffix, label, operator in (('random', 'Random', 'select_random'), ('mirror', 'Mirror', 'select_mirror')):
    _specs.append(_multi('selection.' + suffix, label, 'Select', (
        _call('object.' + operator, O), _call('mesh.' + operator, M)), section=('Pattern',)))
for suffix, label, native, maya in (
        ('all', 'All Control Points', 'select_all', 'SelectCurveCVsAll'),
        ('first', 'First Control Points', 'de_select_first', 'SelectCurveCVsFirst'),
        ('last', 'Last Control Points', 'de_select_last', 'SelectCurveCVsLast'),
        ('next', 'Next Control Points', 'select_next', ''), ('previous', 'Previous Control Points', 'select_previous', ''),
        ('linked', 'Linked Spline', 'select_linked', ''), ('more', 'More Control Points', 'select_more', ''),
        ('less', 'Fewer Control Points', 'select_less', ''), ('random', 'Random Control Points', 'select_random', ''),
        ('checker', 'Checker Control Points', 'select_nth', '')):
    _specs.append(_entry('selection.curve_' + suffix, label, 'Select', 'curve.' + native, modes=C,
                        kwargs={'action': 'SELECT'} if suffix == 'all' else {},
                        maya=(maya,) if maya else (), section=('Curve and Surface Points',), line=2026))

_specs.append(op('display.selection_handles', 'Toggle Selection Handles', 'Display',
                 'view3d.axismeld_selection_handles', modes=O, undo=False, replayable=False,
                 section=('Transform Display',), maya=('ToggleSelectionHandles',),
                 source='source/blender/editors/space_view3d/view3d_axismeld_views.cc',
                 difference='Toggle clickable offset crosses in this view for selected objects. '
                            'Use Select to pick. Clear with no selection. No persistent handle positions.'))

# Settings are a fixed, trusted enum. UI state reads these same values.
# owner, attribute, value (None toggles), UI kind. No arbitrary property path is executable.
SETTINGS = {
    'pivot.median': ('TOOLS', 'transform_pivot_point', 'MEDIAN_POINT', 'radio'),
    'pivot.active': ('TOOLS', 'transform_pivot_point', 'ACTIVE_ELEMENT', 'radio'),
    'pivot.cursor': ('TOOLS', 'transform_pivot_point', 'CURSOR', 'radio'),
    'pivot.individual': ('TOOLS', 'transform_pivot_point', 'INDIVIDUAL_ORIGINS', 'radio'),
    'pivot.bounds': ('TOOLS', 'transform_pivot_point', 'BOUNDING_BOX_CENTER', 'radio'),
    'snap.enabled': ('TOOLS', 'use_snap', None, 'checkbox'),
    'snap.vertex': ('TOOLS', 'snap_elements', ('VERTEX',), 'radio'),
    'snap.edge': ('TOOLS', 'snap_elements', ('EDGE',), 'radio'),
    'snap.face': ('TOOLS', 'snap_elements', ('FACE',), 'radio'),
    'snap.increment': ('TOOLS', 'snap_elements', ('INCREMENT',), 'radio'),
    'snap.closest': ('TOOLS', 'snap_target', 'CLOSEST', 'radio'),
    'snap.center': ('TOOLS', 'snap_target', 'CENTER', 'radio'),
    'snap.median': ('TOOLS', 'snap_target', 'MEDIAN', 'radio'),
    'snap.active': ('TOOLS', 'snap_target', 'ACTIVE', 'radio'),
    'transform.proportional': ('TOOLS', 'use_proportional_edit', None, 'checkbox'),
    'transform.proportional_objects': ('TOOLS', 'use_proportional_edit_objects', None, 'checkbox'),
    'transform.proportional_connected': ('TOOLS', 'use_proportional_connected', None, 'checkbox'),
    'transform.proportional_projected': ('TOOLS', 'use_proportional_projected', None, 'checkbox'),
    'display.grid': ('OVERLAY', 'show_floor', None, 'checkbox'),
    'display.axis_x': ('OVERLAY', 'show_axis_x', None, 'checkbox'),
    'display.axis_y': ('OVERLAY', 'show_axis_y', None, 'checkbox'),
    'display.axis_z': ('OVERLAY', 'show_axis_z', None, 'checkbox'),
    'display.overlays': ('OVERLAY', 'show_overlays', None, 'checkbox'),
    'display.wire_overlay': ('OVERLAY', 'show_wireframes', None, 'checkbox'),
    'display.face_orientation': ('OVERLAY', 'show_face_orientation', None, 'checkbox'),
    'display.origins': ('OVERLAY', 'show_object_origins', None, 'checkbox'),
    'display.transform_center': ('SPACE', 'axismeld_transform_center', None, 'checkbox'),
    'display.handle_visibility': ('SPACE', 'axismeld_show_selection_handles', None, 'checkbox'),
    'display.relationships': ('OVERLAY', 'show_relationship_lines', None, 'checkbox'),
    'display.surface_hulls': ('OVERLAY', 'show_surface_hulls', None, 'checkbox'),
    'display.surface_cvs': ('SPACE', 'axismeld_surface_cvs', None, 'checkbox'),
    'display.lattice_shape': ('SPACE', 'axismeld_lattice_shape', None, 'checkbox'),
    'display.highlight_affected': ('SPACE', 'axismeld_highlight_affected', None, 'checkbox'),
    'display.lattice_points': ('SPACE', 'axismeld_lattice_points', None, 'checkbox'),
    'display.fast_interaction': ('SPACE', 'axismeld_fast_interaction', None, 'checkbox'),
    'display.curve_normals': ('OVERLAY', 'show_curve_normals', None, 'checkbox'),
    'display.statistics': ('OVERLAY', 'show_stats', None, 'checkbox'),
    'display.backface_culling': ('SHADING', 'show_backface_culling', None, 'checkbox'),
    'display.backface_culling_on': ('SHADING', 'show_backface_culling', True, None),
    'display.backface_culling_off': ('SHADING', 'show_backface_culling', False, None),
    'display.color_object': ('SHADING', 'color_type', 'OBJECT', 'radio'),
    'display.color_material': ('SHADING', 'color_type', 'MATERIAL', 'radio'),
    'display.color_random': ('SHADING', 'color_type', 'RANDOM', 'radio'),
}
for kind in ('SMOOTH', 'SPHERE', 'ROOT', 'INVERSE_SQUARE', 'SHARP', 'LINEAR', 'CONSTANT', 'RANDOM'):
    SETTINGS['transform.falloff_' + kind.lower()] = ('TOOLS', 'proportional_edit_falloff', kind, 'radio')
for kind in ('mesh', 'curve', 'surf', 'meta', 'font', 'volume', 'lattice', 'empty', 'light', 'camera'):
    SETTINGS['display.type_' + kind] = ('SPACE', 'show_object_viewport_' + kind, None, 'checkbox')
for kind in ('mesh', 'curve', 'surf', 'lattice', 'light', 'camera'):
    del SETTINGS['display.type_' + kind]
    for verb, value in (('hide', False), ('show', True)):
        SETTINGS['display.' + verb + '_type_' + kind] = ('SPACE', 'show_object_viewport_' + kind, value, 'radio')
_setting_labels = {'display.backface_culling_on': 'Backface Culling on for All Polys',
                   'display.backface_culling_off': 'Backface Culling off for All Polys',
                   'pivot.median': 'Median Point', 'pivot.active': 'Active Element', 'pivot.cursor': '3D Cursor',
                   'pivot.individual': 'Individual Origins', 'pivot.bounds': 'Bounding Box Center',
                   'snap.enabled': 'Enable Snapping', 'transform.proportional': 'Proportional Editing',
                   'transform.proportional_objects': 'Object Proportional Editing',
                   'transform.proportional_connected': 'Connected Only',
                   'transform.proportional_projected': 'Projected from View'}
_setting_maya = {'display.grid': ('ToggleGrid',), 'display.backface_culling': ('ToggleBackfaceGeometry',),
                 'display.curve_normals': ('ToggleNormals',),
                 'display.wire_overlay': ('TogglePolyDisplayEdges',),
                 'transform.proportional': ('ProportionalModificationTool',)}
for kind, maya in (('mesh', 'PolygonSurfaces'), ('curve', 'NURBSCurves'), ('surf', 'NURBSSurfaces'),
                   ('lattice', 'Lattices'), ('light', 'Lights'), ('camera', 'Cameras')):
    for verb in ('hide', 'show'):
        _setting_maya['display.' + verb + '_type_' + kind] = (verb.title() + maya,)
for verb, value in (('hide', False), ('show', True)):
    SETTINGS['display.' + verb + '_type_armature'] = ('SPACE', 'show_object_viewport_armature', value, 'radio')
for identifier in SETTINGS:
    if identifier == 'display.handle_visibility':
        _specs.append(op(identifier, 'Show Selection Handles', 'Display', 'object.axismeld_m3_setting',
                         modes=O, kwargs={'action': identifier}, undo=False, replayable=False,
                         section=('Viewport Settings',), source='Maya createModelPanelMenu.mel',
                         difference='Show marked selection crosses for the Select tool in this view. '
                                    'Use Transform Display to mark objects.'))
        continue
    if identifier == 'display.transform_center':
        _specs.append(op(identifier, 'Transform Center (Rotation and Scale)',
                         'Display', 'object.axismeld_m3_setting', modes=O, kwargs={'action': identifier},
                         undo=False, replayable=False, section=('Transform Display',),
                         maya=('ToggleRotationPivots', 'ToggleScalePivots'),
                         source='source/blender/editors/space_view3d/view3d_draw.cc; Maya buildDisplayMenu.mel',
                         difference='Mark the shared object pivot when transform gizmos are hidden. '
                                    'Individual Origins has no single center.'))
        continue
    if identifier in {'display.hide_type_armature', 'display.show_type_armature'}:
        show = SETTINGS[identifier][2]
        _specs.append(op(identifier, 'Armature Objects (This View)', 'Display', 'object.axismeld_m3_setting',
                         modes=O, kwargs={'action': identifier}, undo=False, replayable=False,
                         section=('Viewport Settings',), maya=('ShowJoints' if show else 'HideJoints',),
                         source='source/blender/makesrna/intern/rna_space.cc; Maya buildDisplayMenu.mel',
                         difference=('Allow armatures in this view. Hidden objects and bone overlays stay unchanged.'
                                     if show else 'Hide whole armature objects and their bone shapes in this view.')))
        continue
    if identifier == 'display.fast_interaction':
        _specs.append(op(identifier, 'Fast Interaction (Reduce Overlays During Navigation)',
                         'Display', 'object.axismeld_m3_setting', modes=ALL, kwargs={'action': identifier},
                         undo=False, replayable=False, section=('Object Display',), maya=('ToggleFastInteraction',),
                         source='source/blender/draw/engines/overlay/overlay_instance.cc; Maya buildDisplayMenu.mel',
                         difference='Reduce overlays while navigating this Solid viewport. Geometry detail stays unchanged.'))
        continue
    if identifier == 'display.highlight_affected':
        _specs.append(op(identifier, 'Highlight Directly Related Meshes (Cyan Bounds)',
                         'Display', 'object.axismeld_m3_setting', modes=O, kwargs={'action': identifier},
                         undo=False, replayable=False, section=('Animation',),
                         source='Maya buildDisplayMenu.mel; source/blender/draw/engines/overlay/overlay_bounds.hh',
                         difference='Cyan boxes mark unselected meshes linked directly to selected parents or '
                                    'supported deformers in the first 32 modifiers. This view only.'))
        continue
    if identifier == 'display.lattice_shape':
        _specs.append(op(identifier, 'Lattice Shape', 'Display', 'object.axismeld_m3_setting',
                         modes=('EDIT_LATTICE',), kwargs={'action': identifier},
                         undo=False, replayable=False, section=('Animation',), maya=('ToggleLatticeShape',),
                         source='source/blender/draw/engines/overlay/overlay_lattice.hh; Maya ToggleLatticeShape',
                         difference='Show or hide lattice cage wires in this Maya viewport in Edit Mode. '
                                    'Lattice points and their selection are independent.'))
        continue
    if identifier in {'display.surface_cvs', 'display.lattice_points'}:
        surface = identifier == 'display.surface_cvs'
        _specs.append(op(identifier, 'Surface Control Points' if surface else 'Lattice Points',
                         'Display', 'object.axismeld_m3_setting',
                         modes=('EDIT_SURFACE',) if surface else ('EDIT_LATTICE',),
                         kwargs={'action': identifier}, undo=False, replayable=False,
                         section=('NURBS',) if surface else ('Animation',),
                         maya=('ToggleCVs',) if surface else ('ToggleLatticePoints',),
                         source='source/blender/editors/space_view3d/view3d_select.cc; Maya buildDisplayMenu.mel',
                         difference='Toggle point display and mouse picking in this Maya viewport. '
                                    'Existing selections and keyboard edits remain active.'))
        continue
    if identifier == 'display.surface_hulls':
        _specs.append(op(identifier, 'Surface Hulls', 'Display', 'object.axismeld_m3_setting',
                         modes=('EDIT_SURFACE',), kwargs={'action': identifier},
                         undo=False, replayable=False, section=('NURBS',), maya=('ToggleHulls',),
                         source='source/blender/draw/engines/overlay/overlay_curve.hh; Maya ToggleHulls',
                         difference='Display the control net in Surface Edit Mode in this viewport'))
        continue
    category = 'Display' if identifier.startswith('display.') else 'Modify'
    section = ('Pivot',) if identifier.startswith('pivot.') else (('Snapping',) if identifier.startswith('snap.') else (
        ('Proportional Editing',) if identifier.startswith('transform.') else ('Viewport Settings',)))
    _specs.append(_entry(identifier, _setting_labels.get(identifier, identifier.split('.', 1)[1].replace('_', ' ').title()),
                        category, 'object.axismeld_m3_setting', modes=ALL,
                        kwargs={'action': identifier}, undo=False, replayable=False, section=section,
                        key='FIVE' if identifier == 'display.wire_overlay' else None,
                        alt=identifier == 'display.wire_overlay',
                        maya=_setting_maya.get(identifier, ()), line=1473,
                        difference='Edits only the named Blender viewport/tool setting; no geometry or temporary hold-key emulation.'))
_specs.append(op('display.cut_slider', 'Camera Cut Navigation (Timeline)', 'Display', 'anim.axismeld_cut_slider',
                 modes=ALL, undo=False, replayable=False, section=('UI Elements',),
                 maya=('ToggleCutView',),
                 difference='Show camera marker navigation on the timeline. Jumping may switch the render camera.',
                 source='scripts/modules/axismeld/camera_cuts.py'))
_specs.append(op('display.time_slider', 'Time Slider', 'Display', 'screen.axismeld_time_slider',
                 modes=ALL, undo=False, replayable=False, section=('UI Elements',),
                 maya=('ToggleTimeSlider',),
                 difference='Toggle the timeline body and keep the playback and range controls.',
                 source='source/blender/editors/screen/screen_dock.cc: SCREEN_OT_axismeld_time_slider'))
_specs.append(op('display.toolbox', 'Tool Box', 'Display', 'workspace.axismeld_toolbox',
                 modes=ALL, undo=False, replayable=False, section=('UI Elements',),
                 maya=('ToggleToolbox',),
                 difference='Toggle the independent tool box at the left edge of the Maya window.',
                 source='source/blender/editors/screen/workspace_axismeld.cc: WORKSPACE_OT_axismeld_toolbox'))

WORKSPACE_BARS = {
    'display.range_slider': ('RANGE', 32, 'Range Slider', 'ToggleRangeSlider',
                             'Toggle the range slider without hiding playback controls or changing the preview range.'),
    'display.status_line': ('STATUS', 1, 'Status Line', 'ToggleStatusLine',
                            'Toggle the status line and dock buttons in this Maya workspace.'),
    'display.shelf': ('SHELF', 2, 'Shelf', 'ToggleShelf',
                      'Toggle the shelf in this Maya workspace and preserve the shelf tabs setting.'),
    'display.command_line': ('COMMAND', 8, 'Command Line', 'ToggleCommandLine',
                             'Show or hide the console, command search and Info shortcuts in the status bar.'),
    'display.help_line': ('HELP', 16, 'Help Line', 'ToggleHelpLine',
                          'Show or hide active tool and button hints while keeping native status messages.'),
}
BAR_BITS = {'TABS': 4, 'MAIN_MENU': 64, 'MODEL': 128,
            **{element: bit for element, bit, *_ in WORKSPACE_BARS.values()}}
UI_GROUPS = {
    'display.hide_ui': ('HIDE', 'Hide All UI Elements', 'HideUIElements',
                        'Hide the available Maya interface elements in this window.'),
    'display.show_ui': ('SHOW', 'Show All UI Elements', 'ShowUIElements',
                        'Show the available Maya interface elements in this window.'),
    'display.restore_ui': ('RESTORE', 'Restore UI Elements', 'RestoreUIElements',
                           'Restore the visibility settings from before Hide All or Show All.'),
}
WINDOW_UI_COMMANDS = frozenset((*WORKSPACE_BARS, 'display.toolbox', 'display.time_slider',
                                'display.cut_slider', *UI_GROUPS))
for _identifier, (_action, _label, _maya, _reason) in UI_GROUPS.items():
    _specs.append(op(_identifier, _label, 'Display', 'screen.axismeld_ui_elements', modes=ALL,
                     kwargs={'action': _action}, undo=False, replayable=False,
                     section=('UI Elements',), maya=(_maya,), difference=_reason,
                     source='scripts/modules/axismeld/window_elements.py'))

for _identifier, (_element, _bit, _label, _maya, _reason) in WORKSPACE_BARS.items():
    _specs.append(op(_identifier, _label, 'Display', 'screen.axismeld_bar', modes=ALL,
                     kwargs={'element': _element}, undo=False, replayable=False,
                     section=('UI Elements',), maya=(_maya,), difference=_reason,
                     source='source/blender/editors/screen/screen_ops.cc: SCREEN_OT_axismeld_bar'))

_specs.append(_entry('display.xray', 'X-Ray', 'Display', 'object.axismeld_m3_setting', modes=ALL,
                    kwargs={'action': 'display.xray'}, undo=False, replayable=False, section=('Viewport Settings',),
                    difference='Uses the separate Blender solid/wireframe X-Ray setting in the current viewport.'))

for suffix, label, native in (('translate', 'Move Components / Objects', 'translate'),
                             ('rotate_interactive', 'Rotate Components / Objects', 'rotate'),
                             ('resize_interactive', 'Scale Components / Objects', 'resize'),
                             ('shear', 'Shear', 'shear'), ('to_sphere', 'To Sphere', 'tosphere'),
                             ('bend', 'Bend Transform', 'bend'), ('push_pull', 'Push / Pull', 'push_pull')):
    _specs.append(_entry('transform.' + suffix, label, 'Modify', 'transform.' + native, modes=ALL,
                        invoke=True, requires='selection', section=('Transform Actions',), line=1317))
_specs.append(_entry('transform.shrink_fatten', 'Move Along Normals', 'Modify', 'transform.shrink_fatten',
                    modes=M, invoke=True, requires='mesh', section=('Transform Actions',), maya=('MoveNormalTool',)))
for suffix, native, label, values in (
        ('location', 'location_clear', 'Reset Location', {'clear_delta': False}),
        ('rotation', 'rotation_clear', 'Reset Rotation', {'clear_delta': False}),
        ('scale', 'scale_clear', 'Reset Scale', {'clear_delta': False})):
    _specs.append(_entry('transform.reset_' + suffix, label, 'Modify', 'object.' + native,
                        kwargs=values, requires='selection', section=('Reset Transformations',), line=3026))
_specs.append(_entry('transform.reset_all', 'Reset Transformations', 'Modify', 'transform.axismeld_m3_match',
                    kwargs={'action': 'RESET'}, requires='selection', section=('Reset Transformations',),
                    maya=('ResetTransformations',), difference='Clears Blender local location/rotation/scale, retaining deltas and parenting.'))
for _verb, _rtc, _section, _description in (
        ('apply', 'Freeze', 'Apply Transformations',
         'Apply selected transform channels to independent static meshes. Local coordinates may change.'),
        ('reset', 'Reset', 'Reset Transformations',
         'Reset selected local transform channels on independent static mesh objects.')):
    _specs.append(op('transform.' + _verb + '_all.options', _rtc + ' Transformations Options',
                     'Modify', 'transform.axismeld_transform_options', kwargs={'freeze': _verb == 'apply'},
                     invoke=True, replayable=False, requires='selection', section=(_section,),
                     maya=(_rtc + 'TransformationsOptions',), difference=_description,
                     source='scripts/modules/axismeld/transform_options.py'))
for suffix, label, flags in (('location', 'Apply Location', (True, False, False)),
                             ('rotation', 'Apply Rotation', (False, True, False)),
                             ('scale', 'Apply Scale', (False, False, True)),
                             ('rotation_scale', 'Apply Rotation and Scale', (False, True, True)),
                             ('all', 'Apply All Transforms', (True, True, True))):
    _specs.append(_entry('transform.apply_' + suffix, label, 'Modify', 'object.transform_apply', invoke=True,
                        kwargs=dict(zip(('location', 'rotation', 'scale'), flags)), requires='selection',
                        maya=('FreezeTransformations',) if suffix == 'all' else (), section=('Apply Transformations',), line=3291,
                        difference='Blender Apply bakes transforms into data; not exact Maya Freeze. Native multi-user confirmation is retained.'))
for kind, label, maya in (('ALL', 'Match All Transforms', 'MatchTransform'), ('LOCATION', 'Match Translation', 'MatchTranslation'),
                         ('ROTATION', 'Match Rotation', 'MatchRotation'), ('SCALE', 'Match Scale', 'MatchScaling')):
    _specs.append(_entry('transform.match_' + ('all' if kind == 'ALL' else kind.lower()), label, 'Modify',
                        'transform.axismeld_m3_match', kwargs={'action': kind}, requires='two_objects',
                        section=('Match Transformations',), maya=(maya,),
                        difference='Matches selected editable objects to the active object in world space; partial matches decompose shear.'))
    _specs.append(op('transform.match_' + kind.lower() + '.options', label + ' Options', 'Modify',
                     'transform.axismeld_match_options', kwargs={'action': kind}, requires='two_objects',
                     invoke=True, replayable=False, section=('Match Transformations',), maya=(maya + 'Options',),
                     difference='Match chosen channels or axes to the active mesh. Size uses local box dimensions.',
                     source='scripts/modules/axismeld/match_options.py'))
_specs.append(op('transform.reset_component_axes', 'Reset Component Pivot Orientation', 'Modify',
                 'view3d.axismeld_reset_component_axes', modes=('EDIT_MESH',),
                 undo=False, replayable=False, requires='selection', section=('Pivot',),
                 source='source/blender/editors/space_view3d/view3d_axismeld_component_axes.cc',
                 difference='Restore the tool axes and keep the current component pivot position'))
_specs.append(op('transform.reset_component_pivot', 'Reset Component Pivot', 'Modify',
                 'view3d.axismeld_reset_component_pivot', modes=('EDIT_MESH',),
                 undo=False, replayable=False, requires='selection', section=('Pivot',),
                 source='source/blender/editors/space_view3d/view3d_axismeld_component_pivot.cc',
                 difference='Restore the native transform center for the current mesh selection without moving any geometry.'))
_specs.append(_entry('transform.reset_d_pivot', 'Reset D Pivot Offset…', 'Modify', 'transform.axismeld_reset_pivot',
                     invoke=True, requires='mesh', section=('Pivot',), maya=('ZeroPivot',), replayable=False,
                     difference='Clear recorded D translations on one unchanged mesh in this session. '
                                'World geometry stays in place. Local coordinates and textures may change.'))
_specs.append(_entry('transform.bake_pivot', 'Bake Custom Pivot Orientation...', 'Modify',
                     'transform.axismeld_m3_bake_pivot', invoke=True, section=('Pivot',), maya=('BakeCustomPivot',),
                     difference='Bake only the current named W/E/R orientation on one independent static mesh at unit scale.'))
_specs.append(_entry('transform.match_pivots', 'Match Pivots', 'Modify', 'transform.axismeld_m3_match_pivots',
                     invoke=True, requires='two_objects', section=('Match Transformations',), maya=('MatchPivots',),
                     difference='Match one static mesh origin to the active origin. Rotation and scale share this position.'))
for kind, label, maya in (('ORIGIN_GEOMETRY', 'Center Origin to Geometry', 'CenterPivot'),
                         ('ORIGIN_CURSOR', 'Origin to 3D Cursor', ''), ('GEOMETRY_ORIGIN', 'Geometry to Origin', ''),
                         ('ORIGIN_CENTER_OF_MASS', 'Origin to Surface Center of Mass', ''),
                         ('ORIGIN_CENTER_OF_VOLUME', 'Origin to Volume Center of Mass', '')):
    _specs.append(_entry('pivot.' + kind.lower(), label, 'Modify', 'object.origin_set', kwargs={'type': kind},
                        requires='selection', section=('Object Origin',), maya=(maya,) if maya else (), line=2908,
                        difference='Uses one Blender origin; independent Maya rotate and scale pivots are not reproduced.'))
_specs.extend((
    op('modify.paint_spheres', 'Sphere Paint Preset on a Copy…', 'Modify',
       'paint.axismeld_paint_spheres', modes=O, invoke=True, replayable=False, requires='mesh',
       kwargs={'show_options': False}, maya=('ScriptPaintTool',),
       source='scripts/modules/axismeld/script_paint.py',
       difference='Paint weights on a separate mesh to control sphere sizes. Fixed preset only. No script execution'),
    op('modify.paint_spheres.options', 'Sphere Radius, Subdivisions and Brush Settings…', 'Modify',
       'paint.axismeld_paint_spheres', modes=O, invoke=True, replayable=False, requires='mesh',
       kwargs={'show_options': True}, maya=('ScriptPaintToolOptions',),
       source='scripts/modules/axismeld/script_paint.py',
       difference='Set radius and subdivisions for a new preview or resume an existing canvas with brush settings'),
    op('modify.paint_color_attribute', 'Paint Color or Vertex Group Weights…', 'Modify',
       'mesh.axismeld_paint_color_attribute', invoke=True, kwargs={'show_settings': False, 'allow_weights': True},
       maya=('ArtPaintAttrTool',), source='scripts/modules/axismeld/context_paint.py',
       difference='Choose an existing mesh color attribute or unlocked vertex group before entering paint mode.'),
    op('modify.paint_color_attribute.options', 'Paint Color or Weights and Show Brush Settings', 'Modify',
       'mesh.axismeld_paint_color_attribute', invoke=True, kwargs={'show_settings': True, 'allow_weights': True},
       maya=('ArtPaintAttrToolOptions',), source='scripts/modules/axismeld/context_paint.py',
       difference='Choose an existing color or weight group, enter paint mode and show Tool Settings.'),
))
_specs.append(_entry('snap.live_target', 'Make Live', 'Modify', 'view3d.axismeld_live',
                     modes=O + M, maya=('MakeLive',), replayable=False, undo=False,
                     difference='Use this mesh for Quad Draw. Static meshes also support move snapping. Click again to clear.'))
_specs.append(op('snap.quad_references', 'Quad Draw References', 'Modify', 'view3d.axismeld_quad_references',
                 modes=O + M, invoke=True, replayable=False, undo=False,
                 source='scripts/modules/axismeld/quad_reference_ui.py',
                 difference='Choose target surfaces for Quad Draw in this view without changing move snapping'))
_specs.append(_entry('snap.together', 'Snap Together Tool', 'Modify', 'view3d.axismeld_snap_together',
                     modes=O, invoke=True, maya=('SetSnapTogetherTool',),
                     difference='Click two independent static meshes in Solid view. Shift-click target to move only. Enter confirms.'))
_specs.append(_entry('snap.point_to_point', 'Point to Point', 'Modify', 'transform.axismeld_m3_point_to_point',
                     modes=M, invoke=True, section=('Snap Align Objects',), maya=('SnapPointToPoint',),
                     difference='Select one vertex on each of two independent static meshes. Confirm which whole object moves.'))
_specs.append(_entry('snap.two_points', '2 Points to 2 Points', 'Modify', 'transform.axismeld_m3_two_points',
                     modes=M, invoke=True, section=('Snap Align Objects',), maya=('Snap2PointsTo2Points',),
                     difference='Pick two vertices in order on each independent static mesh. Align anchor and direction without scaling.'))
_specs.append(_entry('snap.three_points', '3 Points to 3 Points', 'Modify', 'transform.axismeld_m3_three_points',
                     modes=M, invoke=True, section=('Snap Align Objects',), maya=('Snap3PointsTo3Points',),
                     difference='Pick three vertices in order on each independent static mesh. Align the first point, axis and plane without scaling.'))
_specs.append(op('transform.align_tool', 'Align Tool', 'Modify', 'transform.axismeld_align_tool',
                 modes=O, invoke=True, undo=False, requires='two_objects', maya=('SetAlignTool',),
                 difference='Choose a world axis and align the minimum, center or maximum bounds to the active mesh.',
                 source='scripts/modules/axismeld/align_tool.py'))
_specs.append(op('transform.align.options', 'Align Objects Options', 'Modify', 'transform.axismeld_align_objects_options',
                 modes=O, invoke=True, requires='two_objects', classification='blender',
                 difference='Align independent static meshes to the active mesh or average positions on selected world axes.',
                 source='scripts/modules/axismeld/align_objects_options.py'))
_specs.append(op('snap.together.options', 'Snap Together Tool Options', 'Modify', 'transform.axismeld_snap_together_options',
                 modes=O, invoke=True, undo=False, maya=('SetSnapTogetherToolOptions',),
                 difference='Choose translation or normal alignment and optionally snap to polygon face centers.',
                 source='scripts/modules/axismeld/snap_together_options.py'))
for count, suffix, label, rtc in (
        (1, 'point_to_point', 'Point to Point Options', 'SnapPointToPointOptions'),
        (2, 'two_points', '2 Points to 2 Points Options', 'Snap2PointsTo2PointsOptions'),
        (3, 'three_points', '3 Points to 3 Points Options', 'Snap3PointsTo3PointsOptions')):
    _specs.append(op('snap.' + suffix + '.options', label, 'Modify', 'transform.axismeld_point_pair_options',
                     kwargs={'count': count}, modes=M, invoke=True, maya=(rtc,), section=('Snap Align Objects',),
                     difference='Choose which selected mesh or parent moves. Use ordered vertex picks on both meshes.',
                     source='scripts/modules/axismeld/point_to_point.py'))
_specs.append(op('transform.shrink_fatten.options', 'Move Along Normals Options', 'Modify',
                 'mesh.axismeld_normal_move_options', modes=M, invoke=True, requires='mesh',
                 maya=('MoveNormalToolOptions',), section=('Transform Actions',),
                 difference='Set the distance and even thickness for the native Shrink/Fatten operation.',
                 source='scripts/modules/axismeld/normal_move_options.py'))
_specs.append(op('transform.type_layout', 'Text Layout and Offset...', 'Modify',
                 'object.axismeld_type_layout', modes=O, requires='object', invoke=True,
                 maya=('EditPolygonType',), section=('Transform Actions',),
                 difference='Adjust local offsets, size and spacing on one unshared static text object. '
                            'Applies to the entire text block.',
                 source='scripts/modules/axismeld/type_tool.py'))
_specs.append(op('transform.universal_tool.options', 'Universal Manipulator Options', 'Modify',
                 'transform.axismeld_universal_options', modes=ALL, invoke=True, undo=False,
                 maya=('UniversalManipOptions',), section=('Transform Actions',),
                 difference='Activate Blender Transform and show its settings in this viewport.',
                 source='scripts/modules/axismeld/universal_options.py'))
_specs.append(op('object.replace_data.options', 'Replace Objects Options', 'Modify', 'object.axismeld_replace_options',
                 modes=O, requires='two_objects', invoke=True, maya=('ReplaceObjectsOptions',),
                 difference='Keep transforms and hierarchy. Copy or link the active mesh and share source materials.',
                 source='scripts/modules/axismeld/replace_options.py'))
for native, label, kwargs in (
        ('snap_selected_to_grid', 'Selection to Grid', {}),
        ('snap_selected_to_cursor', 'Selection to Cursor', {'use_offset': False}),
        ('snap_selected_to_active', 'Selection to Active', {}),
        ('snap_cursor_to_selected', 'Cursor to Selected', {}), ('snap_cursor_to_center', 'Cursor to Origin', {}),
        ('snap_cursor_to_grid', 'Cursor to Grid', {}), ('snap_cursor_to_active', 'Cursor to Active', {})):
    _specs.append(_entry('snap.' + native.removeprefix('snap_'), label, 'Modify', 'view3d.' + native, modes=ALL,
                        kwargs=kwargs, section=('Snap Actions',), line=1473,
                        requires='object' if native.endswith('_active') else ''))
for axis, vector in (('x', (True, False, False)), ('y', (False, True, False)), ('z', (False, False, True))):
    _specs.append(_entry('transform.mirror_' + axis, 'Mirror ' + axis.upper(), 'Modify', 'transform.mirror',
                        modes=ALL, kwargs={'constraint_axis': vector, 'orient_type': 'GLOBAL'},
                        requires='selection', section=('Mirror',), line=1446))
for suffix, label, operator, kwargs in (
        ('align', 'Align Objects...', 'object.align', {}),
        ('randomize', 'Randomize Transform...', 'object.randomize_transform', {}),
        ('align_orientation', 'Align to Transform Orientation', 'transform.transform', {'mode': 'ALIGN'}),
        ('visual_apply', 'Apply Visual Transform', 'object.visual_transform_apply', {})):
    _specs.append(_entry('transform.' + suffix, label, 'Modify', operator, kwargs=kwargs,
                        requires='selection', section=('Transform Actions',), line=1374,
                        maya=('AlignObjects',) if suffix == 'align' else ()))
for mode, label in (('LOC', 'Location to Deltas'), ('ROT', 'Rotation to Deltas'),
                    ('SCALE', 'Scale to Deltas'), ('ALL', 'All Transforms to Deltas')):
    _specs.append(_entry('transform.delta_' + mode.lower(), label, 'Modify', 'object.transforms_to_deltas',
                        kwargs={'mode': mode}, requires='selection', section=('Transform Deltas',), line=3317))
_specs.extend((
    _entry('object.rename', 'Rename Active Item...', 'Modify', 'wm.call_panel', invoke=True, undo=False,
           kwargs={'name': 'TOPBAR_PT_name', 'keep_open': False}, requires='object', section=('Names',), line=2900,
           difference='Opens the native active-item naming panel (space_topbar.py:559).'),
    _entry('modify.prefix_hierarchy_names', 'Prefix Hierarchy Names...', 'Modify',
           'object.axismeld_m3_prefix_hierarchy_names', invoke=True, requires='selection', section=('Names',),
           maya=('PrefixHierarchyNames',),
           difference='Prefix selected objects and all descendants once, including hidden children.'),
    _entry('modify.search_replace_names', 'Search and Replace Names...', 'Modify', 'wm.batch_rename',
           invoke=True, kwargs={'data_type': 'OBJECT', 'data_source': 'SELECT'},
           requires='selection', section=('Names',), maya=('SearchAndReplaceNames',),
           difference='Start Find/Replace on selected editable objects. Check the scope before confirming.'),
    _entry('object.batch_rename', 'Batch Rename...', 'Modify', 'wm.batch_rename', invoke=True,
           requires='selection', section=('Names',), maya=('PrefixHierarchyNames', 'SearchAndReplaceNames'),
           difference='Blender Batch Rename patterns and current selected-object targets; hierarchy is not implicitly selected.'),
    _entry('object.make_single_user', 'Make Object and Data Single User', 'Modify', 'object.make_single_user',
           requires='selection', section=('Convert',), kwargs={'object': True, 'obdata': True, 'material': False,
           'animation': False, 'obdata_animation': False}, maya=('ConvertInstanceToObject',), line=3510),
    _entry('object.instances_real', 'Make Instances Real', 'Modify', 'object.duplicates_make_real',
           requires='selection', section=('Convert',), line=3350),
))
_specs.append(_entry('object.convert_mesh', 'Convert to Mesh', 'Modify', 'object.convert',
                     kwargs={'target': 'MESH'}, requires='selection', section=('Convert',),
                     maya=('NURBSToPolygons',), line=3546,
                     difference='Converts evaluated Blender data; modifiers and original data may be replaced.'))
_specs.append(_multi('object.convert_curve', 'Convert to Curve', 'Modify', (
    _call('object.convert', O, target='CURVE'),
    NativeCall('mesh.axismeld_edges_to_curve', M, (('show_options', False),)),
), section=('Convert',), maya=('CreateCurveFromPoly',), replayable=False, requires='selection', line=3546,
    difference='Object Mode uses native Convert. In edge mode, copy selected chains into a separate curve.'))
_specs.append(op('object.convert_curve.options', 'Polygon Edges to Curve Options', 'Modify',
                 'mesh.axismeld_edges_to_curve', modes=M, invoke=True, kwargs={'show_options': True},
                 section=('Convert',), maya=('CreateCurveFromPolyOptions',),
                 difference='Choose an exact polyline or a NURBS curve from selected non-branching edge chains.',
                 source='scripts/modules/axismeld/edges_to_curve.py'))
_specs.append(op('object.nparticle_to_polygons', 'Point Cloud to Surface Mesh Copy…', 'Modify',
                 'object.axismeld_point_mesh', modes=O, invoke=True, requires='object', section=('Convert',),
                 maya=('NParticleToPolygons',), replayable=False,
                 difference='Create a static surface from the current point cloud with a uniform world radius',
                 source='scripts/modules/axismeld/point_mesh.py'))
for _suffix, _label, _detail in (
        ('', 'Hair Curves to Mesh Copy…', 'Sweep open Poly or Catmull-Rom hairs into a static mesh at this frame'),
        ('.options', 'Hair Curves to Mesh Options…', 'Choose the local radius, profile sides and end caps')):
    _specs.append(op('object.hair_to_polygons' + _suffix, _label, 'Modify', 'object.axismeld_hair_mesh',
                     modes=O, invoke=True, requires='object', section=('Convert',), replayable=False,
                     kwargs={'show_options': bool(_suffix)}, difference=_detail,
                     source='scripts/modules/axismeld/hair_mesh.py'))
_specs.append(op('object.fluid_to_polygons', 'Liquid Surface to Mesh Copy', 'Modify',
                 'object.axismeld_liquid_mesh', modes=O, invoke=True, requires='object', section=('Convert',),
                 maya=('FluidsToPolygons',), replayable=False,
                 difference='Copy the visible baked liquid surface at the current frame. '
                            'Requires a non-triangulated domain and no other geometry modifiers. '
                            'Keep the source and exclude the static copy from renders.',
                 source='scripts/modules/axismeld/liquid_mesh.py'))
for _key, _label, _action, _rtc, _scope in (
        ('object.type_to_curves', 'Text to Outline Curve', 'TEXT', 'ConvertTypeCapsToCurves',
         'Copy the closed outlines of a single text object to a curve.'),
        ('object.displacement_to_polygons', 'Displace Modifier to Mesh', 'STATIC', 'DisplacementToPolygon',
         'Copy the current result of one Displace modifier to an independent mesh.'),
        ('object.displacement_to_polygons_with_history', 'Live Displaced Mesh', 'LIVE', 'SetupAnimatedDisplacement',
         'Create a geometry nodes link to a mesh with one Displace modifier. Later modifiers also affect this copy.')):
    _specs.append(op(_key, _label, 'Modify', 'object.axismeld_convert_type_displace', modes=O, invoke=True,
                     kwargs={'action': _action}, requires='object', section=('Convert',), maya=(_rtc,),
                     difference=_scope + ' Keep the source. Exclude the copy from renders.', replayable=False,
                     source='scripts/modules/axismeld/convert_type_displace.py'))
for _suffix, _label, _rtc in (
        ('', 'Texture to Geometry', 'TextureToGeometry'),
        ('.options', 'Texture to Geometry Options', 'TextureToGeometryOptions')):
    _specs.append(op('object.texture_to_geometry' + _suffix, _label, 'Modify',
                     'mesh.axismeld_texture_to_geometry', modes=O, invoke=True, section=('Convert',),
                     maya=(_rtc,), kwargs={'show_options': bool(_suffix)}, replayable=False,
                     difference='Create a new mesh from contours or flat colors, at the origin or on the selected UV surface.',
                     source='scripts/modules/axismeld/texture_to_geometry.py'))
for _key, _label, _action, _rtc in (
        ('object.convert_mesh.options', 'NURBS to Polygons Options', 'SURFACE', 'NURBSToPolygonsOptions'),
        ('object.smooth_preview_mesh', 'Smooth Mesh Preview to Polygons', 'PREVIEW', 'CreatePolyFromPreview'),
        ('object.subdiv_to_polygons', 'Subdiv to Polygons', 'SUBDIV', 'TesselateSubdivSurface'),
        ('object.subdiv_to_polygons.options', 'Subdiv to Polygons Options', 'SUBDIV', 'TesselateSubdivSurfaceOptions')):
    _specs.append(op(_key, _label, 'Modify', 'object.axismeld_convert_preview', modes=O, invoke=True,
                     kwargs={'action': _action, 'show_options': _key.endswith('.options')},
                     requires='object', section=('Convert',), maya=(_rtc,),
                     difference=('Create a non-rendering mesh copy from one static NURBS patch.'
                                 if _action == 'SURFACE' else
                                 'Create a non-rendering mesh copy from one visible Subdivision Surface modifier.'),
                     source='scripts/modules/axismeld/convert_preview.py'))
_specs.append(op('object.geometry_to_bounds.options', 'Geometry to Bounding Box Options', 'Modify',
                 'view3d.axismeld_bounds_options', modes=O, invoke=True, requires='selection',
                 section=('Convert',), maya=('GeometryToBoundingBoxOptions',),
                 difference='Keep the originals. Make one world box or separate or combined local wire boxes.',
                 source='scripts/modules/axismeld/bounds_options.py'))
_specs.append(op('transform.match_pivots.options', 'Match Pivots Options', 'Modify', 'transform.axismeld_match_pivots_options',
                 modes=O, invoke=True, requires='two_objects', section=('Match Transformations',),
                 maya=('MatchPivotsOptions',),
                 difference='Choose world axes for the single Blender origin shared by rotation and scale.',
                 source='scripts/modules/axismeld/pivot_options.py'))
_specs.append(op('transform.bake_pivot.options', 'Bake Pivot Options', 'Modify', 'transform.axismeld_bake_pivot_options',
                 modes=O, invoke=True, requires='mesh', section=('Pivot',), maya=('BakeCustomPivotOptions',),
                 difference='Bake the active cursor pivot position or named tool orientation in a separate step.',
                 source='scripts/modules/axismeld/pivot_options.py'))
_specs.append(op('display.grid.options', 'Grid Options', 'Display', 'view3d.axismeld_display_options', modes=ALL,
                 invoke=True, undo=False, kwargs={'poly_count': False}, maya=('GridOptions',),
                 difference='Adjust grid, axes and spacing in the source viewport.',
                 source='scripts/modules/axismeld/display_options.py'))
_specs.append(op('display.hud_poly_count.options', 'Poly Count Options', 'Display', 'view3d.axismeld_display_options',
                 modes=ALL, invoke=True, undo=False, kwargs={'poly_count': True}, classification='blender',
                 section=('Heads Up Display',),
                 difference='Compare the active base and evaluated mesh once. HUD statistics still use Blender counts.',
                 source='scripts/modules/axismeld/display_options.py'))

_specs.extend((
    _entry('edit.undo', 'Undo', 'Edit', 'ed.undo', modes=ALL, undo=False, replayable=False,
           maya=('Undo',), key='Z', section=('History',), line=2895),
    _entry('edit.redo', 'Redo', 'Edit', 'ed.redo', modes=ALL, undo=False, replayable=False,
           maya=('Redo',), key='Z', shift=True, section=('History',), line=2895),
    _entry('edit.adjust_last_operation', 'Adjust Last Operation...', 'Edit', 'screen.redo_last',
           modes=ALL, invoke=True, undo=False, replayable=False, section=('History',),
           difference='Native parameter popup returns CANCELLED even when opened; UI-only, not Recent. F9 remains Vertex.'),
    _entry('edit.repeat_native', 'Repeat Last Blender Operation', 'Edit', 'screen.repeat_last',
           modes=ALL, invoke=True, undo=True, replayable=False, section=('History',),
           difference='Repeats native operator history, separate from AxisMeld Recent. Maya G already uses the identical native Screen repeat_last binding, which remains in place.'),
    _entry('edit.copy_objects', 'Copy Objects', 'Edit', 'view3d.copybuffer', undo=False, replayable=False,
           requires='selection', key='C', ctrl=True, maya=('CopySelected',), section=('Clipboard',), line=2920),
    _entry('edit.paste_objects', 'Paste Objects', 'Edit', 'view3d.pastebuffer', key='V', ctrl=True,
           maya=('PasteSelected',), section=('Clipboard',), line=2920,
           difference='Pastes Blender object-buffer data; not component or animation clipboard.'),
    _entry('edit.cut_objects', 'Cut Objects', 'Edit', 'mesh.axismeld_m3_cut', requires='selection',
           key='X', ctrl=True, maya=('CutSelected',), section=('Clipboard',),
           difference='Copies selected editable objects successfully before native deletion; one geometry undo.'),
    _entry('edit.group', 'Group', 'Edit', 'object.axismeld_m3_group', requires='selection', key='G', ctrl=True,
           maya=('Group',), section=('Hierarchy',),
           difference='Creates a Blender Empty parent and preserves world transforms; Collections are not used as DAG groups.'),
    _entry('edit.ungroup', 'Ungroup', 'Edit', 'object.axismeld_m3_ungroup', requires='selection',
           maya=('Ungroup',), section=('Hierarchy',),
           difference='Removes selected Empty parents, preserving child world transforms and the surviving parent chain.'),
    _entry('edit.parent', 'Parent', 'Edit', 'object.parent_set', requires='two_objects',
           kwargs={'type': 'OBJECT', 'keep_transform': True}, maya=('Parent',), key='P', section=('Hierarchy',), line=3359),
    _entry('edit.unparent', 'Unparent (Keep Transform)', 'Edit', 'object.parent_clear', requires='selection',
           kwargs={'type': 'CLEAR_KEEP_TRANSFORM'}, maya=('Unparent',), key='P', shift=True, section=('Hierarchy',), line=3359),
    op('edit.group.options', 'Group Options', 'Edit', 'object.axismeld_group_options',
       kwargs={'ungroup': False}, requires='selection', invoke=True, replayable=False,
       section=('Hierarchy',), maya=('GroupOptions',),
       difference='Name a new Empty, choose its parent and pivot, and keep world transforms.',
       source='scripts/modules/axismeld/group_options.py'),
    op('edit.ungroup.options', 'Ungroup Options', 'Edit', 'object.axismeld_group_options',
       kwargs={'ungroup': True}, requires='selection', invoke=True, replayable=False,
       section=('Hierarchy',), maya=('UngroupOptions',),
       difference='Move children to the surviving parent or world and preserve their world transforms.',
       source='scripts/modules/axismeld/group_options.py'),
    op('edit.parent.options', 'Parent Options', 'Edit', 'object.axismeld_parent_options',
       kwargs={'unparent': False}, requires='two_objects', invoke=True, replayable=False,
       section=('Hierarchy',), maya=('ParentOptions',),
       difference='Parent static leaf objects to the active root. Keep world or effective local transforms.',
       source='scripts/modules/axismeld/parent_options.py'),
    op('edit.unparent.options', 'Unparent Options', 'Edit', 'object.axismeld_parent_options',
       kwargs={'unparent': True}, requires='selection', invoke=True, replayable=False,
       section=('Hierarchy',), maya=('UnparentOptions',),
       difference='Detach static leaf objects. Keep world or effective local transforms.',
       source='scripts/modules/axismeld/parent_options.py'),
    op('object.transfer_scalar_properties.options', 'Transfer Selected Custom Property Values',
       'Edit', 'mesh.axismeld_transfer_attribute_options', requires='two_objects', invoke=True, replayable=False,
       section=('Attributes',), maya=('TransferAttributeValuesOptions',),
       difference='Choose compatible scalar properties to copy from the active object to other selected objects.',
       source='scripts/modules/axismeld/transfer_attribute_options.py'),
    _multi('edit.duplicate', 'Duplicate', 'Edit', (
        _call('object.duplicate', O, linked=False),
        NativeCall('object.axismeld_duplicate_from_edit', M, finish_edit=True),
        _call('curve.duplicate', C)),
        requires='selection', maya=('Duplicate',), key='D', ctrl=True, section=('Duplicate',), line=2914,
        difference='In Mesh Edit Mode, duplicate whole objects and keep the original components selected.'),
    op('object.group_lods', 'Create Manual LOD Group...', 'Edit', 'object.axismeld_manual_lods',
       kwargs={'action': 'CREATE'}, requires='selection', invoke=True, replayable=False,
       section=('Hierarchy', 'LOD (Level of Detail)'), maya=('LevelOfDetailGroup',),
       difference='Group 2 to 10 selected levels by decreasing triangle count. No automatic switching.',
       source='scripts/modules/axismeld/manual_lods.py'),
    op('object.group_lods.options', 'Select Manual LOD Level...', 'Edit', 'object.axismeld_manual_lods',
       kwargs={'action': 'SELECT'}, invoke=True, replayable=False,
       section=('Hierarchy', 'LOD (Level of Detail)'), maya=('LevelOfDetailGroupOptions',),
       difference='Select a visible level. Enable generated copies in the Outliner first.',
       source='scripts/modules/axismeld/manual_lods.py'),
    op('object.ungroup_lods', 'Dissolve Manual LOD Group...', 'Edit', 'object.axismeld_manual_lods',
       kwargs={'action': 'DELETE'}, invoke=True, replayable=False,
       section=('Hierarchy', 'LOD (Level of Detail)'), maya=('LevelOfDetailUngroup',),
       difference='Remove only the manual group. Preserve all objects, collections and visibility.',
       source='scripts/modules/axismeld/manual_lods.py'),
    op('object.generate_lods', 'Generate Static LOD Copies (50% Kept)', 'Edit', 'object.axismeld_m3_generate_lods',
       kwargs={'show_options': False}, requires='selection', replayable=False,
       section=('Hierarchy', 'LOD (Level of Detail)'), maya=('LODGenerateMeshes',),
       difference='Keep about 50% of the original triangles in a hidden static copy. No automatic switching.',
       source='scripts/modules/axismeld/model_lods.py; source/blender/modifiers/intern/MOD_decimate.cc'),
    op('object.generate_lods.options', 'Generate Static LOD Copies Options', 'Edit', 'object.axismeld_m3_generate_lods',
       kwargs={'show_options': True}, requires='selection', invoke=True, replayable=False,
       section=('Hierarchy', 'LOD (Level of Detail)'), maya=('LODGenerateMeshesOptions',),
       difference='Choose up to three decreasing triangle percentages of the original. Hidden copies, no automatic switching.',
       source='scripts/modules/axismeld/model_lods.py; source/blender/modifiers/intern/MOD_decimate.cc'),
    _entry('edit.duplicate_special', 'Duplicate Special', 'Edit', 'object.axismeld_m3_duplicate_special',
           kwargs={'use_last': True}, requires='selection', replayable=False,
           key='D', ctrl=True, shift=True, maya=('DuplicateSpecial',), section=('Duplicate',),
           difference='Duplicate one local mesh using the last confirmed copy or instance settings.'),
    _entry('edit.duplicate_special.options', 'Duplicate Special Options', 'Edit', 'object.axismeld_m3_duplicate_special',
           kwargs={'show_options': True}, requires='selection', invoke=True, replayable=False,
           maya=('DuplicateSpecialOptions',), section=('Duplicate',),
           difference='Set copy or instance, count and per-step transforms before duplicating one local mesh.'),
    _entry('edit.duplicate_linked', 'Duplicate Linked', 'Edit', 'object.duplicate', kwargs={'linked': True},
           requires='selection', section=('Duplicate',),
           difference='Blender linked object data instance; arbitrary Maya Duplicate Special arrays/history are not implied.'),
    _multi('edit.duplicate_move', 'Duplicate and Move', 'Edit', (
        NativeCall('object.duplicate_move', O, (), True, True),
        NativeCall('mesh.duplicate_move', M, (), True, True), NativeCall('curve.duplicate_move', C, (), True, True)),
        requires='selection', replayable=False, section=('Duplicate',),
        difference='Native modal duplicate/move. Cancel may retain the duplicate while cancelling movement; one undo removes it.'),
    _entry('edit.duplicate_repeat_transform', 'Repeat Duplicate Transform', 'Edit', 'object.axismeld_m3_duplicate_repeat',
           invoke=True, undo=True, replayable=False, requires='selection', key='D', shift=True,
           maya=('DuplicateWithTransform',), section=('Duplicate',),
           difference='Repeats a confirmed native Duplicate and Move as the last redoable operation; unavailable after other operations.'),
    _multi('edit.delete', 'Delete Selected', 'Edit', (
        _call('object.delete', O, use_global=False),
        _call('mesh.axismeld_m3_delete_components', M + C)),
        requires='selection', maya=('Delete',), key='DEL', section=('Delete',), line=2945),
))

for kind, label, hint in (
        ('PIPE', 'Pipe', 'Closed hollow cylinder at the 3D Cursor. Adjust wall thickness and radius in Adjust Last Operation.'),
        ('HELIX', 'Helix', 'Capped polygon coil at the 3D Cursor. Keep the pitch larger than the wire diameter.'),
        ('GEAR', 'Gear', 'Straight polygon teeth with a central bore at the 3D Cursor. For modeling only.'),
        ('SOCCER_BALL', 'Soccer Ball', 'Truncated icosahedron with 12 pentagons and 20 hexagons at the 3D Cursor.'),
        ('SUPER_ELLIPSE', 'Super Ellipse', 'Closed superellipsoid with mirrored or independent profile exponents.'),
        ('ULTRA_SHAPE', 'Ultra Shape',
         'Superformula approximation. Adjust each profile and its powers in Adjust Last Operation.'),
        ('SPHERICAL_HARMONICS', 'Spherical Harmonics',
         'Four-wave approximation on a closed sphere. Adjust frequencies and powers in Adjust Last Operation.'),
        ('SPHERE', 'Sphere', ''),
):
    body = 'mesh.create_' + kind.lower()
    identity = 'CreatePolygon' + label.replace(' ', '')
    if kind == 'ULTRA_SHAPE':
        label = 'Ultra Shape (Superformula)'
    elif kind == 'SPHERICAL_HARMONICS':
        label = 'Spherical Harmonics (Four Waves)'
    values = {'kind': kind, 'height': 1.0 if kind == 'GEAR' else 2.0,
              'segments': 8 if kind == 'HELIX' else 20}
    if kind in {'ULTRA_SHAPE', 'SUPER_ELLIPSE', 'SPHERICAL_HARMONICS'}:
        values = {'kind': kind, 'radius': 1.0}
    if kind != 'SPHERE':  # The native Sphere body is already in creation_hotbox.
        _specs.append(_entry(body, label, 'Create', 'mesh.axismeld_m3_polygon_extra',
                             kwargs=values, maya=(identity,), section=('Additional Primitives',),
                             difference=hint))
    _specs.append(_entry(body + '.options', label + ' Options', 'Create', 'mesh.axismeld_m3_polygon_extra',
                         kwargs={**values, 'show_options': True}, invoke=True, replayable=False,
                         maya=(identity + 'Options',), section=('Additional Primitives',),
                         difference='Set dimensions before creating a polygon primitive at the 3D Cursor.'))
for show_options in (False, True):
    _specs.append(_entry('mesh.create_platonic' + ('.options' if show_options else ''),
                         'Platonic Solid' + (' Options' if show_options else ''), 'Create',
                         'mesh.axismeld_m3_polygon_extra',
                         kwargs={'kind': 'PLATONIC', 'solid': 'DODECA', 'size_by': 'RADIUS',
                                 'radius': 1.0, 'show_options': show_options},
                         invoke=show_options, replayable=not show_options,
                         maya=('CreatePolygonPlatonic' + ('Options' if show_options else ''),),
                         section=('Additional Primitives',),
                         difference='Create a regular dodecahedron at the 3D Cursor. Choose one of four regular solids in Options.'))
for label, settings in (
        ('Cube', {'width': 1.0, 'depth': 1.0, 'height': 1.0}),
        ('Plane', {'width': 1.0, 'height': 1.0, 'columns': 10, 'rows': 10}),
        ('Cylinder', {'radius': 1.0, 'height': 2.0, 'sides': 20}),
        ('Cone', {'radius': 1.0, 'height': 2.0, 'sides': 20}),
        ('Torus', {'radius': 1.0, 'wire': 0.5, 'sides': 20, 'rings': 20}),
        ('Disc', {'radius': 1.0, 'sides': 32}),
        ('Pyramid', {'side_length': 1.0, 'base_sides': 4}),
        ('Prism', {'side_length': 1.0, 'sides': 3, 'height': 2.0}),
):
    _specs.append(_entry('mesh.create_' + label.lower() + '.options', label + ' Options', 'Create',
                         'mesh.axismeld_m3_polygon_extra',
                         kwargs={'kind': label.upper(), 'show_options': True, **settings},
                         invoke=True, replayable=False, maya=('CreatePolygon' + label + 'Options',),
                         section=('Additional Primitives',),
                         difference='Set dimensions before creating a polygon primitive at the 3D Cursor.'))
for _options in (False, True):
    _suffix = 'Options' if _options else ''
    _specs.append(_entry('mesh.create_construction_plane' + ('.options' if _options else ''),
                         'Construction Plane' + (' Options' if _options else ''),
                         'Create', 'mesh.axismeld_m3_polygon_extra',
                         kwargs={'kind': 'CONSTRUCTION_PLANE', 'show_options': _options},
                         maya=('CreateConstructionPlane' + _suffix,), invoke=_options,
                         difference='Editable guide grid at the 3D Cursor, excluded from rendering. Use Make Live to snap.'))
for suffix, label, native, values, maya in (
        ('icosphere', 'Icosphere', 'mesh.primitive_ico_sphere_add', {}, ()),
        ('grid', 'Grid', 'mesh.primitive_grid_add', {}, ()),
        ('circle', 'Circle (Unfilled)', 'mesh.primitive_circle_add', {'fill_type': 'NOTHING'}, ()),
        ('monkey', 'Suzanne', 'mesh.primitive_monkey_add', {}, ()),
        ('pyramid', 'Polygon Pyramid', 'mesh.primitive_cone_add', {'vertices': 4, 'radius2': 0.0}, ('CreatePolygonPyramid',)),
        ('prism', 'Polygon Prism', 'mesh.primitive_cone_add', {'vertices': 3, 'radius1': 1.0, 'radius2': 1.0}, ('CreatePolygonPrism',))):
    _specs.append(_entry('mesh.create_' + suffix, label, 'Create', 'object.axismeld_m3_create',
                        kwargs={'kind': suffix.upper()}, maya=maya, section=('Additional Primitives',), line=2506,
                        difference='Creates a native Blender primitive at the 3D Cursor with native dimensions, Z-up and topology.'))
for suffix, label, native, maya in (
        ('bezier', 'Bezier Curve', 'primitive_bezier_curve_add', ''),
        ('bezier_circle', 'Bezier Circle', 'primitive_bezier_circle_add', ''),
        ('nurbs', 'NURBS Curve', 'primitive_nurbs_curve_add', ''),
        ('nurbs_circle', 'NURBS Circle', 'primitive_nurbs_circle_add', 'CreateNURBSCircle'),
        ('path', 'NURBS Path', 'primitive_nurbs_path_add', '')):
    _specs.append(_entry('curve.create_' + suffix, label, 'Create', 'object.axismeld_m3_create',
                        kwargs={'kind': 'CURVE_' + suffix.upper()}, maya=(maya,) if maya else (),
                        section=('Curve Primitives',), line=2534,
                        difference='Adds a native spline at the 3D Cursor; this is primitive creation, not the complete Maya interactive CV/EP tool.'))
for suffix, label, maya in (('curve', 'NURBS Curve Surface', ''), ('circle', 'NURBS Circle Surface', ''),
                          ('surface', 'NURBS Plane', 'CreateNURBSPlane'), ('cylinder', 'NURBS Cylinder', 'CreateNURBSCylinder'),
                          ('sphere', 'NURBS Sphere', 'CreateNURBSSphere'), ('torus', 'NURBS Torus', 'CreateNURBSTorus')):
    _specs.append(_entry('surface.create_' + suffix, label, 'Create', 'object.axismeld_m3_create',
                        kwargs={'kind': 'SURFACE_' + suffix.upper()}, maya=(maya,) if maya else (), section=('NURBS Primitives',), line=2563,
                        difference='Uses Blender native NURBS control points, dimensions and tessellation at the 3D Cursor.'))
for _key, _label, _rtc, _arc_length, _hint in (
        ('measure.arc_length', 'Arc Length Tool', 'ArcLengthTool', True,
         'Measure approximate world length from the spline start to the pointer. Release to report without a locator.'),
        ('measure.parameter', 'Parameter Tool', 'ParameterTool', False,
         'Read the spline parameter at the pointer. Release to report without a locator.')):
    _specs.append(op(_key, _label, 'Create', 'view3d.axismeld_curve_measure',
                     kwargs={'arc_length': _arc_length}, invoke=True, undo=False, replayable=False,
                     section=('Measure Tools',), maya=(_rtc,), difference=_hint,
                     source='source/blender/editors/space_view3d/view3d_curve_measure.cc'))

_specs.append(op('curve.ep_curve', 'EP Curve Tool', 'Create', 'curve.axismeld_create_ep',
                 invoke=True, replayable=False, section=('Curve Tools',), maya=('EPCurveTool',),
                 difference='Click points for an interpolating NURBS curve. Drag points to adjust, Enter or Q to finish.',
                 source='source/blender/editors/curve/curve_axismeld_arc.cc'))
for _arc, _label, _rtc, _hint in (
        ('three_point', 'Three Point Arc Tool', 'ThreePointArcTool',
         'Place the start, a point on the arc, and the end. Drag a handle, then press Enter or Q.'),
        ('two_point', 'Two Point Arc Tool', 'TwoPointArcTool',
         'Place both ends. Drag the cyan center to set the radius or click the arc to flip. Enter or Q confirms.')):
    _specs.append(op('curve.' + _arc + '_arc', _label, 'Create', 'curve.axismeld_create_arc',
                     kwargs={'three_points': _arc == 'three_point'}, invoke=True,
                     section=('Curve Tools',), maya=(_rtc,), difference=_hint,
                     source='source/blender/editors/curve/curve_axismeld_arc.cc'))

# Keep the existing five primitive bodies and their native defaults.
for _key, _label, _identity, _hint in (
        ('surface.primitive_interactive', 'Interactive Creation', 'ToggleCreateNurbsPrimitivesAsTool',
         'Drag to place NURBS primitives. Options still use the 3D Cursor.'),
        ('surface.primitive_exit', 'Exit On Completion', 'ToggleNurbsPrimitivesAsToolExitOnComplete',
         'Exit after one NURBS primitive. Otherwise keep placing until Esc or a tool switch.')):
    _specs.append(op(_key, _label, 'Create', 'curve.axismeld_nurbs_workflow',
                     section=('NURBS Primitives',), maya=(_identity,), difference=_hint,
                     kwargs={'setting': _key}, undo=False, replayable=False,
                     source='scripts/modules/axismeld/nurbs_primitives.py'))

NURBS_OPTIONS = {}
for _name, _command in (
        ('Cone', 'surface.create_cone'), ('Square', 'curve.create_nurbs_square'),
        ('Cube', 'surface.create_cube'), ('Plane', 'surface.create_surface'),
        ('Cylinder', 'surface.create_cylinder'), ('Circle', 'curve.create_nurbs_circle'),
        ('Sphere', 'surface.create_sphere'), ('Torus', 'surface.create_torus')):
    _rtc = 'CreateNURBS' + _name
    _row = 'maya.common.create.nurbs_primitives.' + _name.lower()
    _key = _command + '.options'
    NURBS_OPTIONS[_key] = (_command, _row, _rtc)
    _hint = {
        'Square': 'Four separate clamped cubic NURBS splines in one curve object.',
        'Cube': 'Six independent cubic NURBS patches in one surface object.',
        'Cone': 'Uncapped NURBS cone with a collapsed top row and a circular base.',
        'Plane': 'Set the dimensions of a flat NURBS patch with clamped boundaries.',
        'Cylinder': 'Set the radius and height of an open NURBS cylinder.',
        'Torus': 'Set the outer radius of a native NURBS torus with fixed proportions.',
    }.get(_name, 'Set the radius of a native NURBS primitive.')
    if _name in {'Cone', 'Square', 'Cube'}:
        _specs.append(_entry(_command, 'NURBS ' + _name, 'Create', 'curve.axismeld_nurbs_primitive',
                             kwargs={'kind': _name.upper()}, maya=(_rtc,),
                             section=('NURBS Primitives',), difference=_hint))
    _specs.append(_entry(_key, 'NURBS ' + _name + ' Options', 'Create', 'curve.axismeld_nurbs_primitive',
                         kwargs={'kind': _name.upper(), 'show_options': True}, maya=(_rtc + 'Options',),
                         section=('NURBS Primitives',), difference=_hint, invoke=True, replayable=False))


def nurbs_option(reference, command):
    key = command + '.options' if command else ''
    if key in NURBS_OPTIONS:
        body, row, rtc = NURBS_OPTIONS[key]
        options = reference.get('options') or {}
        if (command == body and reference.get('id') == row and reference.get('maya_command') == rtc and
                options.get('id') == row + '.options' and options.get('maya_command') == rtc + 'Options'):
            return key
    return None


for suffix, label, maya in (('locator', 'Locator (Empty)', 'CreateLocator'), ('empty_group', 'Empty Group', 'CreateEmptyGroup'),
                          ('text', 'Text', 'CreatePolygonType'), ('lattice', 'Lattice Object', '')):
    _specs.append(_entry('object.create_' + suffix, label, 'Create', 'object.axismeld_m3_create',
                        kwargs={'kind': suffix.upper()}, maya=(maya,) if maya else (), section=('Objects',), line=2768,
                        difference='Creates the named native Blender object at the 3D Cursor; no Maya construction-node network.'))
_specs.extend((
    op('object.assembly_reference', 'Place Collection Asset Instance…', 'Create', 'object.axismeld_scene_assembly',
       kwargs={'action': 'REFERENCE'}, modes=O, section=('Scene Assembly',), invoke=True, replayable=False,
       source='scripts/modules/axismeld/scene_assembly.py',
       difference='Place a loaded collection asset at the 3D Cursor in the active collection.'),
    op('object.assembly_definition', 'Mark Existing Collection as Asset…', 'Create', 'object.axismeld_scene_assembly',
       kwargs={'action': 'DEFINITION'}, modes=O, section=('Scene Assembly',), invoke=True, replayable=False,
       source='scripts/modules/axismeld/scene_assembly.py',
       difference='Register a local collection as an asset without moving its members.'),
    op('object.assembly_definition.options', 'Mark Existing Collection as Asset Options', 'Create',
       'object.axismeld_scene_assembly', kwargs={'action': 'DEFINITION', 'use_metadata': True},
       modes=O, section=('Scene Assembly',), invoke=True, replayable=False,
       source='scripts/modules/axismeld/scene_assembly.py',
       difference='Optionally enter a description and author when marking this collection as an asset.'),
    _entry('object.create_annotation', 'Annotation...', 'Create', 'view3d.axismeld_m3_object_annotation',
           invoke=True, requires='object', maya=('CreateAnnotateNode',), section=('Objects',),
           difference='Create editable non-rendering text attached to one object. Relationship lines act as leaders.'),
    _entry('object.create_collection', 'Collection from Selection...', 'Create', 'collection.create',
           invoke=True, section=('Object Collections',), line=3396, maya=('CreateSet',),
           difference='Blender Collections are organization/linking sets, not Maya transform groups or exclusive partitions.'),
    _entry('object.create_collection_instance', 'Collection Instance...', 'Create', 'object.collection_instance_add',
           invoke=True, section=('Object Collections',), line=2840),
    _entry('object.create_reference_image', 'Reference Image...', 'Create', 'object.empty_image_add',
           kwargs={'background': False}, invoke=True, maya=('CreateImagePlane',), section=('Objects',), line=2853),
    _entry('tool.measure', 'Measure Tool', 'Create', 'wm.tool_set_by_id', modes=ALL,
           kwargs={'name': 'builtin.measure'}, undo=False, replayable=False,
           maya=('DistanceTool',), section=('Measure',), difference='Uses the Blender viewport measurement tool; no persistent Maya measurement node.'),
))

for suffix, label, action, maya, event in (
        ('hide_selected', 'Hide Selected', 'HIDE_SELECTED', 'HideSelectedObjects', {'key': 'H', 'ctrl': True}),
        ('hide_unselected', 'Hide Unselected', 'HIDE_UNSELECTED', 'HideUnselectedObjects', {'key': 'H', 'alt': True}),
        ('show_selected', 'Show Selected', 'SHOW_SELECTED', 'ShowSelectedObjects', {'key': 'H', 'shift': True}),
        ('show_all', 'Show All', 'SHOW_ALL', 'ShowAll', {}),
        ('show_last_hidden', 'Show Last Hidden', 'SHOW_LAST', 'ShowLastHidden', {'key': 'H', 'ctrl': True, 'shift': True}),
        ('toggle_visibility', 'Toggle Visibility (Keep Selection)', 'TOGGLE', 'ToggleVisibilityAndKeepSelection', {'key': 'H'}),
        ('template', 'Template Objects', 'TEMPLATE', 'TemplateObject', {}),
        ('untemplate', 'Untemplate Objects', 'UNTEMPLATE', 'UntemplateObject', {}),
        ('bounds', 'Bounding Boxes', 'BOUNDS', 'ShowBoundingBox', {}),
        ('solid', 'Object Geometry', 'SOLID', 'ShowObjectGeometry', {}),
        ('wire', 'Object Wire Display', 'WIRE', '', {}),
        ('hide_bounds', 'No Bounding Box', 'TEXTURED', 'HideBoundingBox', {}),
        ('local_axes', 'Local Rotation Axes', 'AXES', 'ToggleLocalRotationAxes', {}),
        ('in_front', 'Draw In Front', 'IN_FRONT', '', {})):
    if suffix == 'toggle_visibility':
        _specs.append(_multi('display.toggle_visibility', label, 'Display', (
            _call('view3d.axismeld_m3_object_display', O, action='TOGGLE'),
            _call('mesh.axismeld_toggle_component_visibility', M)),
            maya=(maya,), section=('Object Display',), **event,
            difference='Toggle object visibility in this view layer. With no mesh selection reveal hidden components.'))
        continue
    if suffix == 'solid':
        _specs.append(_multi('display.solid', label, 'Display', (
            _call('view3d.axismeld_m3_object_display', O, action='SOLID'),
            NativeCall('view3d.axismeld_surface_cage_clear', ('EDIT_SURFACE',), undo=False)),
            maya=(maya,), section=('Object Display',),
            difference='Set solid display in Object Mode. In Surface Edit Mode restore this view’s geometry '
                       'only when Surface Cage Only is active.'))
        continue
    _specs.append(_entry('display.' + suffix, label, 'Display', 'view3d.axismeld_m3_object_display',
                        kwargs={'action': action}, modes=O, maya=(maya,) if maya else (),
                        section=('Object Display',), line=3474, **event,
                        difference='Blender per-view-layer display. Show Last Hidden tracks AxisMeld hides; Untemplate restores selected or the last templated batch and its saved flags.'))
_specs.append(op('display.surface_cage_only', 'Surface Cage Only', 'Display',
                 'view3d.axismeld_surface_cage', modes=('EDIT_SURFACE',), undo=False,
                 replayable=False, section=('Object Display',), maya=('HideObjectGeometry',),
                 difference='Hide evaluated geometry only while editing one static NURBS surface in '
                            'this solid or wireframe view. Keep the control points and cage visible.',
                 source='source/blender/editors/space_view3d/view3d_axismeld_views.cc'))

for suffix, label, native, kwargs, maya in (
        ('hide_components', 'Hide Selected Components', 'hide', {'unselected': False}, ''),
        ('hide_other_components', 'Hide Unselected Components', 'hide', {'unselected': True}, ''),
        ('show_components', 'Show All Components', 'reveal', {'select': False}, 'ShowAllPolyComponents')):
    _specs.append(_multi('display.' + suffix, label, 'Display', (
        _call('mesh.' + native, M, **kwargs), _call('curve.' + native, C, **kwargs)),
        maya=(maya,) if maya else (), section=('Component Display',), line=5282,
        key='H' if suffix == 'show_components' else None,
        ctrl=suffix == 'show_components', alt=suffix == 'show_components'))
for _show in (False, True):
    _specs.append(op('display.show_surface_cvs' if _show else 'display.hide_unselected_surface_cvs',
                     'Restore Surface CVs' if _show else 'Hide Unselected Surface CVs',
                     'Display', 'view3d.axismeld_m3_surface_cv_visibility', modes=('EDIT_SURFACE',),
                     kwargs={'show': _show}, invoke=_show, replayable=False,
                     section=('Component Display',), maya=('ShowSurfaceCVs' if _show else 'HideUnselectedCVs',),
                     source='scripts/modules/axismeld/surface_cv_visibility.py; source/blender/editors/curve/editcurve.cc',
                     difference=('Restore selectively hidden CVs or confirm revealing all hidden CVs on this surface.'
                                 if _show else 'Hide unselected CVs on one edited NURBS surface across all views.')))
# The same source panel, property and action are used by Show and the hotbox.
ISOLATE_ACTIONS = {
    'LOAD': ('display.isolate_load', 'Load Selected Objects'),
    'ADD': ('display.isolate_add', 'Add Selected Objects'),
    'REMOVE': ('display.isolate_subtract', 'Remove Selected Objects'),
}
VIEWPORT_FILTERS = {
    'MESH': ('Polygons', 'show_object_viewport_mesh'),
    'CAMERA': ('Cameras', 'show_object_viewport_camera'),
    'LIGHT': ('Lights', 'show_object_viewport_light'),
    'GRID': ('Grid', 'show_floor'),
    'GIZMO': ('Manipulators', 'show_gizmo'),
    'OUTLINE': ('Selection Highlighting', 'show_outline_selected'),
    'ALL': ('All', None),
    'NONE': ('None', None),
    'SURF': ('NURBS Surfaces', 'show_object_viewport_surf'),
    'JOINTS': ('Joints', 'show_bones'),
    'MOTION_TRAILS': ('Motion Trails', 'show_motion_paths'),
    # One legacy Curve object may contain a mix of all three spline types.
    'CURVE': ('Curves (NURBS, Bézier, Poly)', 'show_object_viewport_curve'),
    'HAIR': ('Hair Curves (Curves Objects)', 'show_object_viewport_curves'),
    'EMPTY': ('Empties (Including Images)', 'show_object_viewport_empty'),
    'PLUGINS': ('VR Guides and Annotations', None),
    'PLUGIN_SHAPES': ('VR Scene Inspection Guides', None),
    'ANNOTATION': ('Viewport Annotations', 'show_annotation'),
    'STROKES': ('Grease Pencil Objects', 'show_object_viewport_grease_pencil'),
    'LATTICES': ('Lattice Deformers', 'show_object_viewport_lattice'),
    'GEOMETRY': ('Curves, Surfaces and Meshes', None),
    'FX': ('Hair Curves, Point Clouds and Volumes', None),
    'RIGGING': ('Armatures, Lattices and Empties', None),
    'LIGHTING': ('Cameras, Lights and Light Probes', None),
    'IMAGE_PLANES': ('Image Empties', 'axismeld_show_image_empties'),
    **{key: (role[3], None) for key, role in VIEWPORT_ROLES.items() if key != 'FOLLICLES'},
    'DIMENSIONS': ('Mesh Measurements (Edit Mode)', None),
    'UTILITIES': ('Other Objects (Grease Pencil and Speakers)', None),
    'CLIP_GHOSTS': ('Grease Pencil Onion Skins', 'use_gpencil_onion_skin'),
    'FOLLICLES': (VIEWPORT_ROLES['FOLLICLES'][3], None),
    **{key: (row[3], None) for key, row in view_target_filters.ROWS.items()},
}
# Show > Viewport identities, distinct from the same names under Playblast Display.
# Reuse the original Display settings and their mode checks, including in the compact menu.
VIEWPORT_SETTINGS = {
    'nurbs_cvs': ('NURBS CVs', 'display.surface_cvs', 'Surface Control Points', '曲面控制点'),
    'nurbs_hulls': ('NURBS Hulls', 'display.surface_hulls', 'Surface Hulls', '曲面控制网格'),
    'pivots': ('Pivots', 'display.origins', 'Object Origins', '物体原点'),
    'handles': ('Handles', 'display.handle_visibility', 'Show Selection Handles', '显示选择手柄'),
}
_GROUP_HINT = 'Hide these three object types if all are enabled. Otherwise show all three in this viewport.'
_PARTICLE_HINTS = {
    'FOLLICLES': 'Object Mode with Hair Curves visible. Filter surface-attached hair curves objects without hiding their surface.',
    'NPARTICLES': 'Object Mode. Filter legacy emitter particle markers only. Keep emitters, hair and instances.',
    'PARTICLE_INSTANCERS': 'Object Mode. Filter particle instances only. Keep the original objects and emitters.',
}
ADAPTED_VIEWPORT_FILTERS = {
    **{key: (key.lower(), row[2], row[4], view_target_filters.HINT)
       for key, row in view_target_filters.ROWS.items()},
    'CLIP_GHOSTS': ('clip_ghosts', 'Clip Ghosts', '蜡笔洋葱皮',
                    'Show adjacent Grease Pencil frames in this viewport. Layer and material settings still apply.'),
    'DIMENSIONS': ('dimensions', 'Dimensions', '网格测量值（编辑模式）',
                   'Hide or restore mesh measurements. Start with edge length and face area. '
                   'Requires overlays and text in Edit Mode outside face isolation.'),
    **{key: (key.lower(), original, zh, _PARTICLE_HINTS.get(key,
             ('Object Mode with Polygons visible. ' if mesh_only else 'Object Mode. ') +
             'Filter this viewport only. Other filters still apply. Simulation and rendering stay unchanged.'))
       for key, (_, mesh_only, original, _, zh) in VIEWPORT_ROLES.items()},
    'GEOMETRY': ('curves_surfaces', 'Curves && Surfaces', '曲线、曲面和网格', _GROUP_HINT),
    'FX': ('fx', 'FX', '毛发曲线、点云和体积', _GROUP_HINT),
    'RIGGING': ('rigging_animation', 'Rigging && Animation', '骨架、晶格和空物体', _GROUP_HINT),
    'LIGHTING': ('lighting_shading_rendering', 'Lighting, Shading && Rendering',
                 '摄影机、灯光和光照探头', _GROUP_HINT),
    'UTILITIES': ('viewport_utilities', 'Viewport Utilities', '其他物体（蜡笔、扬声器）',
                  'Hide Grease Pencil objects and speakers if both types are enabled. '
                  'Otherwise show both in this viewport. Annotations stay unchanged.'),
    'STROKES': ('strokes', 'Strokes', '蜡笔物体',
                'Show Grease Pencil objects in this viewport. Annotations stay unchanged.'),
    'LATTICES': ('deformers', 'Deformers', '晶格变形器',
                 'Show lattice objects in this viewport. Their deformation effects stay unchanged.'),
    'HAIR': ('hair_systems', 'Hair Systems', '毛发曲线（Curves 物体）',
             'Show hair curve objects in this viewport. Legacy curves and particle systems stay unchanged.'),
    'EMPTY': ('locators', 'Locators', '空物体（含图像）',
              'Toggle the parent Empty filter. The Image Empties setting is preserved.'),
    'IMAGE_PLANES': ('image_planes', 'Image Planes', '图像空物体',
                     'Show image empties when Empties are visible. Camera backgrounds and meshes stay unchanged.'),
    'PLUGINS': ('plugins', 'Plugins', 'VR 辅助图形及批注',
                'Toggle VR Scene Inspection guides and 3D annotations in this viewport.'),
    'PLUGIN_SHAPES': ('plugin_shapes', 'Plugin Shapes', 'VR 场景检查辅助图形',
                      'Toggle VR viewer, controller, landmark and capture guides in this viewport.'),
    'ANNOTATION': ('blue_pencil', 'Blue Pencil', '视区批注',
                   'Show Blender annotations when overlays are visible. Grease Pencil objects stay unchanged.'),
}
ISOLATE_VIEW_REASON = ('Toggle isolation in this viewport. To save the group with the scene, '
                       'choose Bookmark Current Objects.')
ISOLATE_REASON = 'Changes only the objects in this viewport’s Local View. Keeps selection and empty isolation.'
FILTER_REASON = ('Changes visibility in this viewport only. All also clears subtype filters. '
                 'None hides object types and preserves subtype filters.')
for action, (identifier, label) in ISOLATE_ACTIONS.items():
    _specs.append(op(identifier, label, 'Display', 'view3d.axismeld_isolate_members',
                     kwargs={'action': action}, section=('Viewport', 'Isolate Select'), undo=False, replayable=False,
                     source='scripts/startup/bl_ui/space_axismeld_view.py', difference=ISOLATE_REASON))
for action, (label, _attribute) in VIEWPORT_FILTERS.items():
    panel_key = {'CURVE': 'ONE', 'MESH': 'TWO', 'IMAGE_PLANES': 'FOUR'}.get(action)
    _specs.append(op('display.viewport_' + action.lower(), label, 'Display', 'view3d.axismeld_viewport_filter',
                     modes=(M if action == 'DIMENSIONS' else
                            O if action in VIEWPORT_ROLES or action in view_target_filters.ROWS else ALL),
                     kwargs={'action': action},
                     section=('Viewport',), undo=False, replayable=False,
                     key=panel_key, alt=panel_key is not None,
                     source='scripts/modules/axismeld/modeling_common_ops.py',
                     difference=ADAPTED_VIEWPORT_FILTERS[action][3] if action in ADAPTED_VIEWPORT_FILTERS else FILTER_REASON))

_specs.extend((
    op('display.object_color_preview', 'Preview Object Color on Selected Meshes', 'Display',
       'view3d.axismeld_object_color_preview', modes=O, replayable=False, undo=False,
       section=('Object Display',), maya=('IgnoreHardwareShader',),
       source='source/blender/editors/space_view3d/view3d_axismeld_views.cc',
       difference='Use object RGB in place of material RGB in this Solid view only'),
    op('display.restore_material_color', 'Restore Material Color on Selected Meshes', 'Display',
       'view3d.axismeld_restore_material_color', modes=O, replayable=False, undo=False,
       section=('Object Display',), maya=('UseHardwareShader',),
       source='source/blender/editors/space_view3d/view3d_axismeld_views.cc',
       difference='Restore material colors on selected meshes. With no selection restore this entire viewport'),
    op('modify.fluids', 'Fluid Viewport Modifiers…', 'Modify',
       'object.axismeld_simulation_view', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'modify.fluids'}, section=('Evaluate Nodes',), maya=('EnableFluids',),
       source='scripts/modules/axismeld/simulation_view.py',
       difference='Review selected fluid modifiers. Replay and protected caches are read-only'),
    op('modify.ncloths', 'Cloth Viewport Modifiers…', 'Modify',
       'object.axismeld_simulation_view', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'modify.ncloths'}, section=('Evaluate Nodes',), maya=('EnableNCloths',),
       source='scripts/modules/axismeld/simulation_view.py',
       difference='Review viewport settings of cloth modifiers on selected meshes. Memory caches may recalculate'),
    op('modify.nucleuses', 'Visible Cloth and SPH Evaluation…', 'Modify',
       'object.axismeld_simulation_view', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'modify.nucleuses'}, section=('Evaluate Nodes',), maya=('EnableNucleuses',),
       source='scripts/modules/axismeld/simulation_view.py',
       difference='Review viewport switches on selectable meshes including unselected ones. Render switches stay unchanged'),
    op('modify.nrigids', 'Physics Collider Participation…', 'Modify',
       'object.axismeld_simulation_view', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'modify.nrigids'}, section=('Evaluate Nodes',), maya=('EnableNRigids',),
       source='scripts/modules/axismeld/simulation_view.py',
       difference='Review Blender physics collisions on selected meshes. This affects simulation and rendering'),
    op('modify.nparticles', 'SPH Emitter Viewport Modifiers…', 'Modify',
       'object.axismeld_simulation_view', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'modify.nparticles'}, section=('Evaluate Nodes',), maya=('EnableNParticles',),
       source='scripts/modules/axismeld/simulation_view.py',
       difference='Review SPH fluid emitter modifiers only. Keep hair, ordinary emitters and render switches'),
    op('modify.particles', 'Legacy Particle Viewport Modifiers…', 'Modify',
       'object.axismeld_simulation_view', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'modify.particles'}, section=('Evaluate Nodes',), maya=('EnableParticles',),
       source='scripts/modules/axismeld/simulation_view.py',
       difference='Review legacy particle modifiers on selected meshes without changing render visibility'),
    op('modify.expressions', 'Selected Simple Expression Drivers…', 'Modify',
       'anim.axismeld_expression_view', modes=O, invoke=True, replayable=False,
       section=('Evaluate Nodes',), maya=('EnableExpressions',),
       source='scripts/modules/axismeld/expression_view.py',
       difference='Pause valid simple expression drivers on selected objects or restore this session’s pauses'),
    op('display.hide_stroke_control_curves', 'Grease Pencil Control Curves…', 'Display',
       'grease_pencil.axismeld_stroke_path', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'display.hide_stroke_control_curves'}, section=('Stroke Curves',),
       maya=('HideStrokeControlCurves',), source='scripts/modules/axismeld/stroke_path.py',
       difference='Hide linked Grease Pencil control curves in this view layer after reviewing the list'),
    op('display.hide_stroke_path_curves', 'Grease Pencil Path Curves…', 'Display',
       'grease_pencil.axismeld_stroke_path', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'display.hide_stroke_path_curves'}, section=('Stroke Curves',),
       maya=('HideStrokePathCurves',), source='scripts/modules/axismeld/stroke_path.py',
       difference='Hide linked Grease Pencil path curves in this view layer after reviewing the list'),
    op('display.show_stroke_control_curves', 'Grease Pencil Control Curves…', 'Display',
       'grease_pencil.axismeld_stroke_path', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'display.show_stroke_control_curves'}, section=('Stroke Curves',),
       maya=('ShowStrokeControlCurves',), source='scripts/modules/axismeld/stroke_path.py',
       difference='Show linked Grease Pencil control curves in this view layer after reviewing the list'),
    op('display.show_stroke_path_curves', 'Grease Pencil Path Curves…', 'Display',
       'grease_pencil.axismeld_stroke_path', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'display.show_stroke_path_curves'}, section=('Stroke Curves',),
       maya=('ShowStrokePathCurves',), source='scripts/modules/axismeld/stroke_path.py',
       difference='Show linked Grease Pencil path curves in this view layer after reviewing the list'),
    op('modify.rigid_bodies', 'Scene Rigid Body World…', 'Modify',
       'object.axismeld_rigid_view', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'modify.rigid_bodies'}, section=('Evaluate Nodes',),
       maya=('EnableRigidBodies',), source='scripts/modules/axismeld/rigid_view.py',
       difference='Review the scene-wide evaluation switch including hidden bodies. Motion, rendering and temporary caches can change'),
    op('modify.dynamic_constraints', 'Selected Rigid Body Constraints…', 'Modify',
       'object.axismeld_rigid_view', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'modify.dynamic_constraints'}, section=('Evaluate Nodes',),
       maya=('EnableDynamicConstraints',), source='scripts/modules/axismeld/rigid_view.py',
       difference='Review up to 32 selected rigid body constraint switches. The entire world cache may need recalculation'),
    op('display.stroke_display_quality.0', '0% · Endpoints Only', 'Display',
       'grease_pencil.axismeld_stroke_preview', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'display.stroke_display_quality.0'}, section=('Stroke Display Quality',),
       source='scripts/modules/axismeld/stroke_preview.py',
       difference='Keep only the endpoints of open strokes in viewport previews'),
    op('display.stroke_display_quality.25', '25% · Segments', 'Display',
       'grease_pencil.axismeld_stroke_preview', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'display.stroke_display_quality.25'}, section=('Stroke Display Quality',),
       source='scripts/modules/axismeld/stroke_preview.py',
       difference='Resample open strokes at about 25% of their original segment count in all viewports'),
    op('display.stroke_display_quality.50', '50% · Segments', 'Display',
       'grease_pencil.axismeld_stroke_preview', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'display.stroke_display_quality.50'}, section=('Stroke Display Quality',),
       source='scripts/modules/axismeld/stroke_preview.py',
       difference='Resample open strokes at about 50% of their original segment count in all viewports'),
    op('display.stroke_display_quality.75', '75% · Segments', 'Display',
       'grease_pencil.axismeld_stroke_preview', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'display.stroke_display_quality.75'}, section=('Stroke Display Quality',),
       source='scripts/modules/axismeld/stroke_preview.py',
       difference='Resample open strokes at about 75% of their original segment count in all viewports'),
    op('display.stroke_display_quality.100', '100% · Preview Off', 'Display',
       'grease_pencil.axismeld_stroke_preview', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'display.stroke_display_quality.100'}, section=('Stroke Display Quality',),
       source='scripts/modules/axismeld/stroke_preview.py',
       difference='Disable this stroke preview modifier without deleting it'),
    op('display.stroke_display_quality.custom', 'Custom…', 'Display',
       'grease_pencil.axismeld_stroke_preview', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'display.stroke_display_quality.custom'}, section=('Stroke Display Quality',),
       source='scripts/modules/axismeld/stroke_preview.py',
       difference='Set the viewport segment percentage. 0 keeps endpoints, 100 disables the preview'),
    op('display.paint_effects_mesh_display', 'Solid Stroke Tube Copy', 'Display',
       'grease_pencil.axismeld_ink_tubes', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'display.paint_effects_mesh_display'}, section=('Rendering',),
       maya=('ToggleEffectsMeshDisplay',), source='scripts/modules/axismeld/ink_tubes.py',
       difference='Toggle the selected tube copy between solid and wire display in Solid shading'),
    op('deform.ml_deformer', 'Fit Shape Key Copy from Armature Animation…', 'Deform',
       'object.axismeld_ml_deformer', modes=O, invoke=True, undo=False, replayable=False, requires='mesh',
       kwargs={'show_options': False}, maya=('MLDeformer',), section=('Create',),
       source='scripts/modules/axismeld/ml_deformer.py',
       difference='Fit linear vertex deltas from one rig action. Review the error before creating a driven copy'),
    op('deform.ml_deformer.options', 'Vertex Learning Options…', 'Deform',
       'object.axismeld_ml_deformer', modes=O, invoke=True, undo=False, replayable=False, requires='mesh',
       kwargs={'show_options': True}, maya=('MLDeformerOptions',), section=('Create',),
       source='scripts/modules/axismeld/ml_deformer.py',
       difference='Choose the training range, sample count and regularization for a linear shape key model'),
    op('modify.snapshots', 'Selected Snapshot Evaluation…', 'Modify',
       'anim.axismeld_animation_snapshots', modes=O, invoke=True, replayable=False,
       kwargs={'command': 'modify.snapshots'}, section=('Evaluate Nodes',),
       maya=('EnableSnapshots',), source='scripts/modules/axismeld/animation_snapshots.py',
       difference='Freeze linked mesh snapshots at their current pose or resume following their Action'),
    op('deform.wrinkle', 'Create Wrinkle Copy Along Curve…', 'Deform',
       'object.axismeld_wrinkle', modes=O, invoke=True, replayable=False, requires='selection',
       kwargs={'show_options': False}, maya=('WrinkleTool',),
       source='scripts/modules/axismeld/wrinkle.py',
       difference='Create a live wrinkle on a mesh copy using distance to an open 3D curve. May affect both sides'),
    op('deform.wrinkle.options', 'Wrinkle Copy Options…', 'Deform',
       'object.axismeld_wrinkle', modes=O, invoke=True, replayable=False, requires='selection',
       kwargs={'show_options': True}, maya=('WrinkleToolOptions',),
       source='scripts/modules/axismeld/wrinkle.py',
       difference='Set the width, depth and display offset of the wrinkle copy'),
    op('deform.sculpt', 'Sphere Cast with Empty Controller…', 'Deform',
       'object.axismeld_sculpt_cast', modes=O, invoke=True, replayable=False, requires='mesh',
       kwargs={'show_options': False}, maya=('CreateSculptDeformer',),
       source='scripts/modules/axismeld/sculpt_cast.py',
       difference='Add a live spherical Cast with a new controller and an independent weight group'),
    op('deform.sculpt.options', 'Sphere Cast Options…', 'Deform',
       'object.axismeld_sculpt_cast', modes=O, invoke=True, replayable=False, requires='mesh',
       kwargs={'show_options': True}, maya=('CreateSculptDeformerOptions',),
       source='scripts/modules/axismeld/sculpt_cast.py',
       difference='Set radius, influence, interior limit and optional weight copy from the active group'),
    op('deform.jiggle_cache', 'Open Soft Body Cache Panel…', 'Deform',
       'object.axismeld_jiggle_cache', modes=O, invoke=True, replayable=False, requires='mesh',
       kwargs={'action': 'OPEN'}, section=('Jiggle',),
       maya=('CreateDiskCache',), source='scripts/modules/axismeld/jiggle_cache.py',
       difference='Open the native Soft Body cache panel without starting a bake or changing any cache'),
    op('deform.jiggle_cache.options', 'Soft Body Memory Cache Range…', 'Deform',
       'object.axismeld_jiggle_cache_range', modes=O, invoke=True, replayable=False, undo=True, requires='mesh',
       section=('Jiggle',), maya=('CreateDiskCacheOptions',), source='scripts/modules/axismeld/jiggle_cache.py',
       difference='Set the playback range or a custom range on a single unbaked Soft Body memory cache'),
    op('deform.jiggle_cache_attributes', 'Inspect Soft Body Cache…', 'Deform',
       'object.axismeld_jiggle_cache', modes=O, invoke=True, replayable=False, requires='mesh',
       kwargs={'action': 'STATUS'}, section=('Jiggle',),
       maya=('GlobalDiskCacheControl',), source='scripts/modules/axismeld/jiggle_cache.py',
       difference='Read the active Soft Body cache status and frame range without changing data'),
    op('deform.jiggle', 'Create Soft Body Goal…', 'Deform',
       'object.axismeld_jiggle', modes=O, invoke=True, replayable=False, requires='mesh',
       kwargs={'action': 'CREATE', 'show_options': False}, section=('Jiggle',),
       maya=('CreateJiggleDeformer',), source='scripts/modules/axismeld/jiggle.py',
       difference='Add a Soft Body and a dedicated goal group to one mesh. Higher weights follow the target more closely'),
    op('deform.jiggle.options', 'Create Soft Body Goal Options…', 'Deform',
       'object.axismeld_jiggle', modes=O, invoke=True, replayable=False, requires='mesh',
       kwargs={'action': 'CREATE', 'show_options': True}, section=('Jiggle',),
       maya=('CreateJiggleOptions',), source='scripts/modules/axismeld/jiggle.py',
       difference='Choose the initial goal weight, stiffness and damping before creating the soft body'),
    op('deform.paint_jiggle', 'Paint Soft Body Goal Weights…', 'Deform',
       'object.axismeld_jiggle', modes=O, invoke=True, replayable=False, requires='mesh',
       kwargs={'action': 'PAINT', 'show_options': False}, section=('Paint Weights',),
       maya=('PaintJiggleWeightsTool',), source='scripts/modules/axismeld/jiggle.py',
       difference='Paint an existing Soft Body goal group. Higher weights follow the target more closely'),
    op('deform.paint_jiggle.options', 'Paint Soft Body Goal Weights Options…', 'Deform',
       'object.axismeld_jiggle', modes=O, invoke=True, replayable=False, requires='mesh',
       kwargs={'action': 'PAINT', 'show_options': True}, section=('Paint Weights',),
       maya=('PaintJiggleWeightsToolOptions',), source='scripts/modules/axismeld/jiggle.py',
       difference='Start painting the existing goal group and open Tool Settings'),
    op('deform.pose_interpolator', 'Create Bone Rotation Shape Key Driver…', 'Deform',
       'pose.axismeld_pose_interpolator', modes=O, invoke=True, kwargs={'show_options': False},
       section=('Pose Space Deformation',), maya=('CreatePoseInterpolator',),
       source='scripts/modules/axismeld/pose_interpolator.py',
       difference='Map one bone’s transform-space XYZ Euler rotation channel to an existing relative shape key. '
                  'May change the current pose immediately.'),
    op('deform.pose_interpolator.options', 'Bone Driver Angles and Weights…', 'Deform',
       'pose.axismeld_pose_interpolator', modes=O, invoke=True, kwargs={'show_options': True},
       section=('Pose Space Deformation',), maya=('CreatePoseInterpolatorOptions',),
       source='scripts/modules/axismeld/pose_interpolator.py',
       difference='Choose start and end angles and shape weights. The driver holds endpoint values outside the range'),
    op('deform.pose_correction', 'Armature and Shape Key Weights', 'Deform', 'wm.call_panel',
       modes=O, invoke=True, undo=False, replayable=False,
       kwargs={'name': 'VIEW3D_PT_axismeld_pose_correction', 'keep_open': True}, section=('Pose Space Deformation',),
       source='scripts/modules/axismeld/pose_correction.py',
       difference='Inspect bone inputs and edit existing relative shape weights without changing drivers.'),
    op('display.ik_joint_size', 'IK Chain Endpoint Size…', 'Display', 'wm.call_panel',
       modes=('OBJECT', 'POSE'), invoke=True, undo=False, replayable=False,
       kwargs={'name': 'VIEW3D_PT_axismeld_ik_joint_size', 'keep_open': True}, section=('Animation',),
       maya=('IkfkjdsWin',), source='scripts/modules/axismeld/joint_size.py',
       difference='Multiply bone endpoint size on IK chains in this viewport'),
    op('display.ik_handle_size', 'IK Target Empty Size…', 'Display', 'wm.call_panel',
       modes=('OBJECT', 'POSE'), invoke=True, undo=False, replayable=False,
       kwargs={'name': 'VIEW3D_PT_axismeld_ik_handle_size', 'keep_open': True}, section=('Animation',),
       maya=('IkHdsWin',), source='scripts/modules/axismeld/joint_size.py',
       difference='Scale direct IK target empties of the active armature in this viewport'),
    op('display.joint_size', 'Bone Endpoint Size…', 'Display', 'wm.call_panel',
       modes=('OBJECT', 'EDIT_ARMATURE', 'POSE'), invoke=True, undo=False, replayable=False,
       kwargs={'name': 'VIEW3D_PT_axismeld_joint_size', 'keep_open': True}, section=('Animation',),
       maya=('JdsWin',), source='scripts/modules/axismeld/joint_size.py',
       difference='Scale bone endpoint spheres in this viewport without editing the armature.'),
    _entry('display.isolate', 'Toggle Local View', 'Display', 'view3d.localview', modes=ALL,
           invoke=True, undo=False, section=('Viewport',), key='ONE', ctrl=True,
           kwargs={'frame_selected': False, 'allow_empty': True},
           difference=ISOLATE_VIEW_REASON),
    _entry('display.isolate_remove', 'Remove from Local View', 'Display', 'view3d.localview_remove_from',
           undo=False, requires='selection', section=('Viewport',)),
    _entry('display.frame_selected_all', 'Frame Selected in All Panes', 'Display', 'view3d.axismeld_m3_frame_all',
           modes=ALL, kwargs={'target': 'SELECTED'}, undo=False, key='F', shift=True,
           maya=('FrameSelectedWithoutChildrenInAllViews',), section=('Frame',),
           difference='Frame the selection in free 3D views of the current window.'),
    _entry('display.frame_children_all', 'Frame Selection with Children in All Views', 'Display', 'view3d.axismeld_m3_frame_all',
           modes=ALL, kwargs={'target': 'CHILDREN'},
           undo=False, key='F', ctrl=True, shift=True, maya=('FrameSelectedInAllViews',), section=('Frame',),
           difference='Include visible descendants in free 3D views of this window. Edit Mode uses selected components.'),
    _entry('display.frame_all_panes', 'Frame All in All Panes', 'Display', 'view3d.axismeld_m3_frame_all',
           modes=ALL, kwargs={'target': 'ALL'}, undo=False, key='A', shift=True,
           maya=('FrameAllInAllViews',), section=('Frame',),
           difference='Frame visible objects separately in each free 3D view of the current window.'),
))

for action, label, maya in (
        ('CONTAINED_EDGES', 'Contained Edges', 'ConvertSelectionToContainedEdges'),
        ('CONTAINED_FACES', 'Contained Faces', 'ConvertSelectionToContainedFaces'),
        ('VERTEX_PERIMETER', 'Vertex Perimeter', 'ConvertSelectionToVertexPerimeter'),
        ('FACE_PERIMETER', 'Face Perimeter', 'ConvertSelectionToFacePerimeter')):
    _specs.append(_entry('selection.' + action.lower(), label, 'Select', 'mesh.axismeld_m3_selection_convert',
                        modes=M, kwargs={'action': action}, requires='mesh', maya=(maya,),
                        section=('Convert Selection',),
                        difference='Converts selected Blender mesh elements by containment or selected-region boundary.'))
_specs.append(_entry('selection.component_boundary', 'Selection Boundary (Current Type)', 'Select',
                    'mesh.axismeld_m3_selection_convert', modes=M, kwargs={'action': 'COMPONENT_BOUNDARY'},
                    requires='mesh', maya=('SelectPolygonSelectionBoundary',), section=('Convert Selection',),
                    difference='Keep selected elements next to unselected neighbors of the same type on one fully visible mesh.'))
for _key, _label, _rtc, _domain in (
        ('selection.curve_point', 'Pick Curve Points…', 'SelectCurvePointsMask', 'CURVE'),
        ('selection.edit_point', 'Pick Curve Edit Points…', 'SelectPointsMask', 'KNOT'),
        ('selection.surface_point', 'Pick Surface Points…', 'SelectSurfacePointsMask', 'SURFACE'),
        ('selection.isoparm', 'Pick Surface Isoparms…', 'SelectLinesMask', 'ISO_U')):
    _specs.append(op(_key, _label, 'Select', 'view3d.axismeld_parameter_pick',
                     modes=('OBJECT', 'EDIT_CURVE' if _domain in {'CURVE', 'KNOT'} else 'EDIT_SURFACE'),
                     requires='object', invoke=True, replayable=False,
                     kwargs={'mode': _domain}, maya=(_rtc,), section=('Curve and Surface Points',),
                     source='scripts/modules/axismeld/parameter_pick.py',
                     difference='Transient parameters on one open static NURBS object. '
                                'Preview points and distances while editing. Create independent results in Object Mode.'))
for _key, _label, _rtc, _convert in (
        ('selection.vertex_face_pick', 'Vertex Face', 'SelectVertexFaceMask', False),
        ('selection.vertex_face_convert', 'Convert to Face Corners…', 'ConvertSelectionToVertexFaces', True)):
    _specs.append(op(_key, _label, 'Select', 'mesh.axismeld_face_corners', modes=M if _convert else O + M,
                     requires='selection' if _convert else 'mesh', invoke=True, replayable=False,
                     kwargs={'convert': _convert}, maya=(_rtc,), key=None if _convert else 'F9', alt=not _convert,
                     section=('Convert Selection',) if _convert else ('Mesh Components',),
                     source='scripts/modules/axismeld/face_corners.py',
                     difference='Pick corners per face. Shift toggles, Ctrl removes'))

_specs.append(_entry('selection.multi_component', 'Multi-Component', 'Select', 'mesh.axismeld_m3_selection_convert',
                    modes=O + M, kwargs={'action': 'MULTI'}, requires='mesh', maya=('SelectMultiComponentMask',),
                    key='F7', section=('Convert Selection',), difference='Enables Blender vertex, edge and face domains together; face-corner selection is separate data, not an interactive domain.'))
for _options in (False, True):
    _specs.append(op('selection.surface_border' + ('.options' if _options else ''),
                     'Surface Border Options' if _options else 'Surface Border',
                     'Select', 'view3d.axismeld_m3_surface_border', modes=('EDIT_SURFACE',),
                     kwargs={'show_options': _options}, invoke=_options, replayable=False,
                     section=('NURBS Surfaces',), maya=('SelectSurfaceBorderOptions' if _options else 'SelectSurfaceBorder',),
                     source='source/blender/editors/curve/editcurve_select.cc; scripts/modules/axismeld/surface_border.py',
                     difference=('Choose the first and last U and V borders. Periodic directions have no border.'
                                 if _options else 'Select visible border control points of one open NURBS patch.')))
_specs.extend(muscle_entries.SPECS)
_specs.extend(asset_control_entries.SPECS)
for _identifier, _label, _action, _rtc, _hint in (
        ('asset.add_members', 'Add to Asset', 'ADD', 'AddToContainer',
         'Link the selection to a standalone collection asset after previewing its members'),
        ('asset.remove_members', 'Remove from Asset', 'REMOVE', 'RemoveFromContainer',
         'Remove links from a standalone collection asset without deleting objects'),
        ('asset.select_contents', 'Select Asset Contents', 'SELECT', 'SelectContainerContents',
         'Select visible and selectable members of a local collection asset')):
    for _advanced in ((False,) if _action == 'SELECT' else (False, True)):
        _specs.append(op(_identifier + ('.options' if _advanced else ''),
                         _label + (' Options' if _advanced else ''), 'Modify',
                         'object.axismeld_asset_members', modes=O, section=('Asset',), invoke=True,
                         kwargs={'action': _action, 'advanced': _advanced}, replayable=False,
                         requires='selection' if _action != 'SELECT' else '',
                         maya=(_rtc + ('Options' if _advanced else ''),),
                         difference=_hint, source='scripts/modules/axismeld/asset_members.py'))
for _clear in (False, True):
    _specs.append(op('asset.clear_current' if _clear else 'asset.choose_current',
                     'None' if _clear else 'Choose Collection Asset…', 'Modify', 'object.axismeld_current_asset',
                     modes=O, section=('Asset', 'Advanced Assets', 'Set Current Asset'),
                     kwargs={'clear': _clear}, invoke=not _clear, undo=False, replayable=False,
                     maya=('ClearCurrentContainer',) if _clear else (),
                     difference=('Clear the current collection asset in this view' if _clear else
                                 'Choose the default collection for explicit asset member commands in this view'),
                     source='scripts/modules/axismeld/asset_members.py'))

for _transform, _identifier, _label, _rtc, _hint in (
        (False, 'object.create_asset', 'Create Asset', 'CreateContainer',
         'Link selected objects into a collection asset without changing the scene hierarchy'),
        (True, 'object.create_asset_with_transform', 'Create Asset with Transform', 'CreateDagContainer',
         'Parent complete static hierarchies to an asset Empty and store all members in a collection asset')):
    for _options in (False, True):
        _specs.append(op(_identifier + ('.options' if _options else ''),
                         _label + (' Options' if _options else ''), 'Create',
                         'object.axismeld_create_asset', modes=O, section=('Asset',),
                         kwargs={'transform': _transform, 'advanced': _options},
                         invoke=True, replayable=False, requires='selection',
                         maya=(_rtc + ('Options' if _options else ''),),
                         difference=_hint, source='scripts/modules/axismeld/create_asset.py'))

for _options in (False, True):
    _specs.append(op('selection.object_partition' + ('.options' if _options else ''),
                     'Object Set Partitions' + (' Options' if _options else '…'), 'Create',
                     'object.axismeld_object_partition', modes=O, section=('Sets',), invoke=True, replayable=False,
                     maya=('CreatePartition' + ('Options' if _options else ''),),
                     difference='Keep local object quick sets mutually exclusive without changing scene collections.',
                     source='scripts/startup/bl_ui/space_axismeld_partitions.py'))

_specs.append(op('selection.surface_hull', 'Surface Hull (CV Row/Column)...', 'Select',
                 'view3d.axismeld_m3_surface_hull', modes=('EDIT_SURFACE',), invoke=True, replayable=False,
                 section=('NURBS Surfaces',), maya=('SelectHullsMask',),
                 source='source/blender/editors/curve/editcurve_select.cc; scripts/modules/axismeld/surface_hull.py',
                 difference='Select one visible CV row or column through the active control point. No persistent picking mask.'))
_specs.append(_entry('selection.surface_cv_boundary', 'Selected Surface CV Boundary', 'Select',
                    'mesh.axismeld_m3_selection_convert', modes=('EDIT_SURFACE',),
                    kwargs={'action': 'SURFACE_CV_BOUNDARY'}, maya=('SelectCVSelectionBoundary',),
                    section=('Curve and Surface Points',),
                    difference='Selects the U/V control-grid boundary of selected NURBS points; this is not a surface isoparm domain.'))
_specs.append(_entry('selection.face_path', 'Face Path', 'Select', 'mesh.shortest_path_select',
                    modes=M, requires='two_faces', maya=('SelectFacePath',), section=('Mesh Components',),
                    difference='Uses two preselected Blender faces, not an interactive Maya path-picking context.'))
for preset, (label, _) in PICKING_PRESETS.items():
    _specs.append(_entry('selection.pick_' + preset.lower(), label, 'Select', 'view3d.axismeld_m3_object_picking',
                         kwargs={'preset': preset}, section=('Object Picking',), undo=False, replayable=False,
                         difference='Filter picking in this viewport. Click again to restore. Existing selections stay selected.'))

_specs.append(_entry('selection.control_points', 'Edit Control Points', 'Select', 'object.mode_set',
                    kwargs={'mode': 'EDIT'}, requires='object', maya=('SelectCVsMask',),
                    section=('Curve and Surface Points',), difference='Enters Blender Curve, Surface or Lattice Edit Mode.'))
_specs.append(_entry('transform.reorder_rotation', 'Reorder Rotation', 'Modify', 'object.axismeld_m3_reorder_rotation',
                     maya=('ReorderRotationDialog',), requires='object', invoke=True, replayable=False,
                     section=('Rotation Order',),
                     difference='Compare the six Euler orders for one static local object at its current pose. '
                                'No key conversion or baking. Use Blender Object Properties for other rotation modes.'))
for order in ('XYZ', 'XZY', 'YXZ', 'YZX', 'ZXY', 'ZYX'):
    _specs.append(_entry('transform.rotation_order_' + order.lower(), order, 'Modify', 'object.axismeld_m3_rotation_order',
                        kwargs={'order': order}, requires='selection',
                        section=('Rotation Order',),
                        difference='Set the Euler order on static local objects. For animated or locked objects '
                                   'use Blender Object Properties > Transform.'))
for action, label, maya in (('ADD', 'Add Custom Property...', 'AddAttribute'),
                          ('EDIT', 'Edit Custom Property...', 'RenameAttribute'),
                          ('DELETE', 'Delete Custom Property...', 'DeleteAttribute')):
    _specs.append(_entry('object.property_' + action.lower(), label, 'Modify', 'object.axismeld_m3_custom_property',
                        kwargs={'action': action}, invoke=True, requires='object', maya=(maya,),
                        section=('Custom Properties',), difference='Edits scalar custom properties on the active Blender object, not Maya attribute connections or compound attributes.'))
_specs.append(_entry('object.geometry_to_bounds', 'Geometry to Bounding Box', 'Modify', 'view3d.axismeld_m3_bounds',
                    requires='selection', maya=('GeometryToBoundingBox',), section=('Convert',),
                    difference='Replaces each modifier-free editable mesh with its local bounding box, preserving object transforms. Modifier stacks must be applied first.'))
for kind in ('SPHERE', 'CUBE', 'CYLINDER', 'CONE', 'PLANE', 'TORUS'):
    _specs.append(_entry('mesh.create_subdiv_' + kind.lower(), 'Subdivision ' + kind.title(), 'Create',
                        'object.axismeld_m3_create', kwargs={'kind': 'SUBDIV_' + kind},
                        maya=('CreateSubdiv' + kind.title(),), section=('Subdivision Primitives',),
                        difference='Creates a Blender polygon primitive with a level-2 Catmull-Clark modifier; Maya hierarchical subdivision components are not reproduced.'))
for verb in ('Hide', 'Show'):
    _specs.append(_entry('display.' + verb.lower() + '_position_markers',
                         ('Hide' if verb == 'Hide' else 'Restore') + ' Parameter Point Markers…',
                         'Display', 'view3d.axismeld_position_markers', section=('Object Visibility',),
                         kwargs={'show': verb == 'Show'}, maya=(verb + 'Markers',),
                         invoke=True, replayable=False,
                         difference='Current view layer only. Only registered parameter point empties. '
                                    'After undo or reopening, use the Outliner.'))
    _specs.append(_entry('display.' + verb.lower() + '_construction_planes', verb + ' Construction Planes',
                         'Display', 'view3d.axismeld_m3_construction_visibility', section=('Object Visibility',),
                         kwargs={'show': verb == 'Show'}, maya=(verb + 'Planes',),
                         invoke=verb == 'Show', replayable=False,
                         difference='Only marked construction planes in this view layer. Show requires confirmation and includes manually hidden planes.'))
    _specs.append(_entry('display.' + verb.lower() + '_wrap_influences',
                         ('Hide' if verb == 'Hide' else 'Restore') +
                         ' Bound Mesh Deform Cages and Surface Deform Targets',
                         'Display', 'view3d.axismeld_m3_wrap_visibility', section=('Object Visibility',),
                         kwargs={'show': verb == 'Show'}, maya=(verb + 'WrapInfluences',),
                         invoke=True, replayable=False,
                         difference='Only bound local targets in this view layer. Restore confirms targets hidden by this command in this session.'))
    for group, suffix, label, runtime in (
            ('ALL', 'deformer_controls', 'Hook and Nonlinear Control Empties', 'Deformers'),
            ('HOOK', 'hook_controls', 'Hook Control Empties', 'Clusters'),
            ('NONLINEAR', 'nonlinear_controls', 'Simple Deform and Wave Control Empties', 'Nonlinears')):
        _specs.append(_entry('display.' + verb.lower() + '_' + suffix, verb + ' ' + label,
                             'Display', 'view3d.axismeld_m3_control_visibility', section=('Object Visibility',),
                             kwargs={'show': verb == 'Show', 'group': group}, maya=(verb + runtime,),
                             invoke=verb == 'Show', replayable=False,
                             difference='Only directly referenced control empties in this view layer. Show confirms manually hidden targets.'))
for action, label, maya in (('HIDE_ALL', 'Hide All Objects', 'HideAll'),
                          ('HIDE_GEOMETRY', 'Hide All Geometry', 'HideGeometry'),
                          ('SHOW_GEOMETRY', 'Show All Geometry', 'ShowGeometry'),
                          ('HIDE_DEFORMED', 'Hide Deforming Geometry', 'HideDeformingGeometry'),
                          ('SHOW_DEFORMED', 'Show Deforming Geometry', 'ShowDeformingGeometry')):
    _specs.append(_entry('display.' + action.lower(), label, 'Display', 'view3d.axismeld_m3_object_display',
                        kwargs={'action': action}, maya=(maya,), section=('Object Visibility',),
                        difference='Changes current-view-layer visibility; deforming geometry means mesh/curve/surface with enabled deformation modifiers.'))
for choice in MANIPULATOR_TOOLS:
    _specs.append(_entry('transform.default_manipulator_' + choice.lower(), choice.title(), 'Modify',
                         'view3d.axismeld_m3_default_manipulator', kwargs={'choice': choice},
                         section=('Transformation Tools', 'Default Object Manipulator'),
                         maya=('SetDefaultManip' + choice.title(),), undo=False, replayable=False,
                         difference='Set or clear the default tool for selected objects for this session only'))
_specs.append(_multi('transform.show_manipulator', 'Show Manipulator Tool', 'Modify',
                     tuple(NativeCall('wm.tool_set_by_id', O, (('name', name), ('cycle', False)), undo=False)
                           for name in MANIPULATOR_TOOLS.values() if name) +
                     (NativeCall('ui.axismeld_in_view_editor', O + M, undo=False),),
                     section=('Transformation Tools',), maya=('ShowManipulatorTool',), key='T', replayable=False,
                     difference='Activate the shared session default tool or, if unset, expand the last mesh primitive in this viewport'))
_specs.append(_entry('transform.universal_tool', 'Universal Transform Tool', 'Modify', 'wm.tool_set_by_id',
                    modes=ALL, kwargs={'name': 'builtin.transform'}, undo=False, replayable=False,
                    key='T', ctrl=True, maya=('UniversalManip', 'MoveRotateScaleTool'), section=('Transform Actions',),
                    difference='Activates the native combined move/rotate/scale gizmo; Maya tool-specific manipulator options differ.'))
_specs.append(_entry('display.wire_color', 'Wireframe Color...', 'Display', 'view3d.axismeld_m3_wire_color',
                    invoke=True, requires='selection', maya=('SetWireframeColor',), section=('Object Display',),
                    difference='Sets selected Blender object colors and the current viewport wireframe-color source to Object; the same color is shared by solid Object color mode.'))
for action, label, maya in (
        ('SELECTED', 'Bake Selected Mesh History', 'DeleteHistory'),
        ('ALL', 'Bake All Mesh History', 'DeleteAllHistory'),
        ('SELECTED_NON_DEFORM', 'Bake Selected Mesh Non-Deformer History', 'BakeNonDefHistory'),
        ('ALL_NON_DEFORM', 'Bake All Mesh Non-Deformer History', 'BakeAllNonDefHistory')):
    _specs.append(_entry('edit.bake_' + action.lower(), label, 'Edit', 'object.axismeld_m3_bake_history',
                        kwargs={'action': action}, maya=(maya,), section=('Delete by Type',),
                        requires='selection' if action.startswith('SELECTED') else '',
                        key='D' if action == 'SELECTED' else None,
                        alt=action == 'SELECTED', shift=action == 'SELECTED',
                        difference='Bakes local single-user static mesh modifier stacks with native Apply. Non-deformer baking preserves OnlyDeform modifiers and requires topology modifiers to precede them; shared data, shape keys, animation/drivers/NLA, overrides, Collision application, disabled modifiers and interleaved stacks are unavailable. No Maya DG nodes are deleted.'))
_specs.append(op('edit.bake_selected_non_deform.options', 'Bake Non-Deformer History Options', 'Edit',
                 'object.axismeld_m3_bake_history', section=('Delete by Type',), requires='selection',
                 kwargs={'action': 'SELECTED_NON_DEFORM_OPTIONS'}, invoke=True, replayable=False,
                 maya=('BakeNonDefHistoryOptions',),
                 difference='Review and apply modeling modifiers before the first deformer on selected meshes.',
                 source='scripts/modules/axismeld/modeling_common_ops.py'))
_specs.append(op('display.toggle_visibility.options', 'Toggle Show/Hide Options', 'Display',
                 'view3d.axismeld_visibility_options', section=('Object Display',), invoke=True, replayable=False,
                 maya=('ToggleVisibilityAndKeepSelectionOptions',),
                 difference='Choose how H toggles objects together or individually for this session.',
                 source='scripts/modules/axismeld/visibility_options.py'))
for name, resolution in (('hull', 1), ('rough', 4), ('medium', 12), ('fine', 24)):
    _specs.append(op('display.nurbs_' + name + '.options', 'NURBS Sampling ' + name.title() + ' Options',
                     'Display', 'curve.axismeld_nurbs_display_options', kwargs={'preset': name.upper()},
                     section=('NURBS Sampling',), invoke=True, replayable=False,
                     maya=('NURBSSmoothness' + name.title() + 'Options',),
                     difference='Adjust sampling on a single editable NURBS curve or surface.',
                     source='scripts/modules/axismeld/nurbs_display_options.py'))
    _specs.append(_entry('display.nurbs_' + name, 'NURBS Sampling ' + name.title(), 'Display',
                        'curve.axismeld_m3_curve_geometry', kwargs={'kind': 'RESOLUTION', 'resolution': resolution},
                        requires='object', maya=('NURBSSmoothness' + name.title(),), section=('NURBS Sampling',),
                        difference='Uses native curve/surface U/V sampling ' + str(resolution) +
                        '; Hull is minimum sampling, not Maya control-hull-only display. No rebuild or topology conversion.'))
for suffix, label, preset, rtc in (
        ('', 'Custom NURBS Smoothness', 'REPEAT', 'CustomNURBSSmoothness'),
        ('.options', 'Custom NURBS Smoothness Options', 'CUSTOM', 'CustomNURBSSmoothnessOptions')):
    _specs.append(op('display.nurbs_custom_smoothness' + suffix, label, 'Display',
                     'curve.axismeld_nurbs_display_options', kwargs={'preset': preset}, invoke=True, replayable=False,
                     section=('NURBS Sampling',), maya=(rtc,), source='scripts/modules/axismeld/nurbs_display_options.py',
                     difference=('Set custom sampling and remember it for this type of NURBS object.'
                                 if suffix else 'Apply the last custom sampling for this type of NURBS object.')))
for identifier, label, category, action, maya, difference in (
        ('transform.follow_curve', 'Place Along Active Curve', 'Modify', 'PATH', 'PositionAlongCurve',
         'Distributes selected static unparented unconstrained objects with zero delta location along one non-degenerate static standalone curve. Uses persistent native Follow Path constraints; resets base locations and preserves scales. Parent/constraint/modifier/bevel/taper/animation networks are unavailable. Closed splines use non-overlapping parameter fractions.'),
        ('object.replace_data', 'Replace with Active Object Data', 'Modify', 'REPLACE', 'ReplaceObjects',
         'Native Link Object Data replaces compatible selected targets with the active source datablock. Targets become linked instances; object transforms and existing modifiers remain.'),
        ('object.transfer_scalar_properties', 'Copy Active Scalar Custom Properties', 'Edit', 'TRANSFER', 'TransferAttributeValues',
         'Copies named string/number/boolean custom properties from active source to selected editable objects, creating missing keys. Any target non-scalar name collision or override disables the whole action; arrays, connections and Maya typed attributes are excluded.'),
        ('edit.delete_hook_modifiers', 'Delete All Hook Modifiers', 'Edit', 'DELETE_HOOK', 'DeleteAllClusters',
         'Removes native Hook modifiers scene-wide as the bounded Blender cluster-like influence adaptation. Influence objects and vertex groups remain; arbitrary Maya cluster nodes are not deleted.'),
        ('edit.delete_lattice_modifiers', 'Delete All Lattice Modifiers', 'Edit', 'DELETE_LATTICE', 'DeleteAllLattices',
         'Removes native Lattice modifiers scene-wide. Cage objects remain to preserve other references and shared ownership.'),
        ('edit.delete_nonlinear_modifiers', 'Delete All Nonlinear Modifiers', 'Edit', 'DELETE_NONLINEAR', 'DeleteAllNonLinearDeformers',
         'Removes native Simple Deform and Wave modifiers used by the adapted Maya nonlinear actions. Unrelated modifiers and influence objects remain.'),
        ('edit.delete_curve_modifiers', 'Delete All Curve Deform Modifiers', 'Edit', 'DELETE_CURVE', 'DeleteAllWires',
         'Removes native Curve modifiers scene-wide as the adapted wire family. Curve objects remain, including ordinary geometry and shared deform targets.')):
    _specs.append(_entry(identifier, label, category, 'object.axismeld_m3_relationship', kwargs={'action': action},
                        requires='' if action.startswith('DELETE_') else 'two_objects', maya=(maya,),
                        section=('Delete by Type',) if action.startswith('DELETE_') else ('Object Relationships',),
                        difference=difference + (' Animated/driven/NLA or override objects are unavailable; surviving modifiers retain their original instances during rollback.' if action.startswith('DELETE_') else '')))

for _suffix, _kind, _title, _rtc in (
        ('cluster', 'HOOK', 'Prune Hook Group…', 'PruneCluster'),
        ('lattice', 'LATTICE', 'Prune Lattice Group…', 'PruneLattice'),
        ('sculpt', 'CAST', 'Prune Sphere Cast Group…', 'PruneSculpt'),
        ('wire', 'CURVE', 'Prune Curve Deform Group…', 'PruneWire')):
    _specs.append(op('deform.prune_' + _suffix, _title, 'Deform', 'object.axismeld_prune_bound_weights',
                     modes=O, requires='mesh', section=('Prune Membership',), kwargs={'kind': _kind},
                     maya=(_rtc,), invoke=True, replayable=False,
                     difference='Remove zero or low weights from the bound group. Keep the active group unchanged',
                     source='scripts/modules/axismeld/prune_groups.py'))

for _ik, _key, _title, _rtc, _hint in (
        (False, 'modify.constraints', 'Selected Object Constraints…', 'EnableConstraints',
         'Pause object constraints or restore this session’s pauses. Affects every view and render'),
        (True, 'modify.ik_solvers', 'Selected Armature IK…', 'EnableIKSolvers',
         'Pause or restore IK and Spline IK on the selected armatures, including hidden bones. Affects renders')):
    _specs.append(op(_key, _title, 'Modify', 'object.axismeld_constraint_mute', modes=O, requires='selection',
                     section=('Evaluate Nodes',), kwargs={'ik': _ik}, maya=(_rtc,), invoke=True, replayable=False,
                     difference=_hint, source='scripts/modules/axismeld/constraint_mute.py'))

for _restore, _key, _label, _rtc in (
        (True, 'modify.resume_modifiers', 'Restore Paused Viewport Modifiers...', 'EnableAll'),
        (False, 'modify.pause_modifiers', 'Pause Selected Viewport Modifiers...', 'DisableAll')):
    _specs.append(op(_key, _label, 'Modify', 'node.axismeld_node_evaluation',
                     section=('Evaluate Nodes',), requires='selection', kwargs={'restore': _restore},
                     maya=(_rtc,), invoke=True, replayable=False,
                     difference='Only supported static modifier stacks on selected meshes. Restore only '
                                'modifiers paused here during the current session. All views, render unchanged.',
                     source='scripts/modules/axismeld/node_evaluation.py'))

_specs.extend(create_object_entries.specs())
_specs.extend(curve_create_entries.SPECS)
_specs.extend(stroke_convert_entries.SPECS)
_specs.extend(pixel_move_entries.SPECS)
_specs.extend(select_bones_entries.SPECS)
_specs.extend(gizmo_entries.SPECS)
_specs.extend(visibility_family_entries.SPECS)

# Maya buildDisplayMenu.mel: doPerCameraVisibility(0..5). Native code owns the
# selected view-layer bases, including targets omitted from a filtered view.
CAMERA_VISIBILITY = {
    'display.camera_exclusive': ('EXCLUSIVE', 'SetExclusiveToCamera', 'Show Only in Target Camera Views'),
    'display.camera_hide': ('HIDE', 'SetHiddenFromCamera', 'Hide in Target Camera Views'),
    'display.camera_remove_exclusive': ('REMOVE_EXCLUSIVE', 'CameraRemoveFromExclusive', 'Remove Camera Exclusivity'),
    'display.camera_remove_hide': ('REMOVE_HIDE', 'CameraRemoveFromHidden', 'Remove Camera Hide Rules'),
    'display.camera_clear_camera': ('CLEAR_CAMERA', 'CameraRemoveAll', 'Clear Rules for Target Cameras...'),
    'display.camera_clear_all': ('CLEAR_ALL', 'CameraRemoveAllForAll', 'Clear All Camera Rules in This Scene...'),
}
CAMERA_CLEAR = frozenset(key for key, row in CAMERA_VISIBILITY.items() if row[0] in {'CLEAR_CAMERA', 'CLEAR_ALL'})
_CAMERA_HINT = ('Affect selected non-camera objects. Use selected cameras or, without them, the current camera view. '
                'Shared across this scene’s camera views for this session only. No render or file changes. '
                'Use Remove instead of Undo. Reselect in a free view if needed.')
_CAMERA_CLEAR_HINT = ('Confirm clearing all rules for selected cameras or, if none, the current camera view. '
                      'All windows in this scene, this session only. No render or file changes. Cannot undo.')
_CAMERA_ALL_HINT = ('Confirm clearing every camera rule in this scene across windows, regardless of selection. '
                    'This session only. No render or file changes. Cannot undo.')
for _key, (_action, _rtc, _label) in CAMERA_VISIBILITY.items():
    _specs.append(op(_key, _label, 'Display', 'view3d.axismeld_camera_visibility',
                     modes=O, section=('Per Camera Visibility',), maya=(_rtc,), kwargs={'action': _action},
                     undo=False, replayable=False, invoke=_key in CAMERA_CLEAR,
                     source='Maya2026/scripts/startup/buildDisplayMenu.mel: doPerCameraVisibility',
                     difference=(_CAMERA_ALL_HINT if _action == 'CLEAR_ALL' else
                                 _CAMERA_CLEAR_HINT if _action == 'CLEAR_CAMERA' else _CAMERA_HINT)))

_specs.extend(volume_entries.SPECS)
_specs.append(op('transform.proportional.options', 'Proportional Modification Options', 'Modify',
                 'transform.axismeld_proportional_options', modes=ALL, section=('Proportional Editing',), invoke=True,
                 undo=False, replayable=False,
                 difference='Edit the current mode’s proportional radius and falloff. Changes apply immediately.',
                 source='scripts/startup/bl_ui/space_view3d.py: VIEW3D_PT_proportional_edit'))
_specs.append(op('display.attribute_samples.options', 'Attribute Sample Options', 'Display',
                 'ui.axismeld_attribute_sample_options', modes=O, section=('Polygons', 'Metadata'), invoke=True,
                 undo=False, replayable=False, maya=('VisualizeMetadataOptions',),
                 difference='Set sample count, point size and color range for this viewport without changing visibility.',
                 source='scripts/modules/axismeld/attribute_sample_options.py'))
SPECS = tuple(_specs)
del _specs
