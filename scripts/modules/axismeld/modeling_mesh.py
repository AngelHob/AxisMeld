# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Fixed native mesh capabilities; labels retain Blender distinctions from Maya 2026."""
from math import pi
from .modeling_schema import CommandSpec, NativeCall, op
from .creation_hotbox import EXIT_AFTER, EXIT_HINT, INTERACTIVE, PLACEMENT_HINT
from .polygon_display_keys import (CULLING_ACTIONS, CULLING_HINT,
                                   CUSTOM, CUSTOM_HINT, CUSTOM_OPTION, CUSTOM_OPTION_HINT, LIMIT, LIMIT_HINT,
                                   POLYGON_ACTIONS, RESET, POLYGON_HINT, RESET_HINT,
                                   ATTRIBUTE_HINT, ATTRIBUTE_SAMPLES)
from . import color_preview
from .modifier_options import OPTIONS as MODIFIER_OPTIONS

_M = ('EDIT_MESH',)
_SOURCE = {
    'Display': 'scripts/modules/axismeld/polygon_display.py',
    'Mesh': 'scripts/startup/bl_ui/space_view3d.py:4571-4628,5201-5222; '
            'scripts/startup/bl_ui/properties_data_modifier.py:143-198; '
            'Maya2026/scripts/startup/PolygonsMeshMenu.mel',
    'Edit Mesh': 'scripts/startup/bl_ui/space_view3d.py:4851-5280; '
                 'source/blender/editors/mesh/mesh_ops.cc:263-310; '
                 'Maya2026/scripts/startup/PolygonsBuildMenu.mel',
    'Mesh Tools': 'scripts/startup/bl_ui/space_toolsystem_toolbar.py:879-1243; '
                  'Maya2026/scripts/startup/PolygonsBuildToolsMenu.mel; '
                  'Maya2026/scripts/startup/hotkeySetup.mel:353-354',
    'Mesh Display': 'scripts/startup/bl_ui/space_view3d.py:5002-5190,7530-7555; '
                    'Maya2026/scripts/startup/ModelingMeshDisplayMenu.mel',
}
_specs = []

for _key, _label, _identity, _hint in (
        (INTERACTIVE, 'Interactive Creation', 'ToggleCreatePolyPrimitivesAsTool', PLACEMENT_HINT),
        (EXIT_AFTER, 'Exit On Completion', 'TogglePolyPrimitivesAsToolExitOnComplete', EXIT_HINT)):
    _specs.append(op(_key, _label, 'Create', 'mesh.axismeld_primitive_workflow',
                     section=('Polygon Primitives',), maya=(_identity,), difference=_hint,
                     kwargs={'setting': _key}, undo=False, replayable=False,
                     source='scripts/modules/axismeld/primitive_workflow.py'))


def _add(identifier, label, category, operator, *, section=(), maya=(), difference='', **kw):
    _specs.append(op(identifier, label, category, operator, section=section, maya=maya,
                     source=kw.pop('source', _SOURCE[category]),
                     classification='adapted' if maya else 'blender',
                     difference=difference or
                     f'Blender {label}; native topology and parameters, without Maya construction history.',
                     **kw))


def _edit(identifier, label, operator, *, category='Edit Mesh', requires='vertices', **kw):
    _add(identifier, label, category, operator, modes=_M, requires=requires, **kw)


for _option in (False, True):
    _edit('mesh.remesh_faces' + ('.options' if _option else ''),
          'Remesh Selected Faces as Wire Copy' + (' Options...' if _option else '...'),
          'mesh.axismeld_m3_remesh_faces', category='Mesh', requires='faces', section=('Remesh',),
          invoke=True, replayable=False, kwargs={'show_options': _option},
          maya=('PolyRemesh' + ('Options' if _option else ''),),
          source='source/blender/editors/mesh/mesh_axismeld_uniform_copy.cc',
          difference='Rebuild one selected patch as an independent non-rendering triangle mesh. '
                     'Boundary edges stay fixed. No material or attribute transfer.')
    _edit('mesh.extrude_vertex_faces' + ('.options' if _option else ''),
          'Extrude Vertex' + (' Options' if _option else ''), 'mesh.axismeld_extrude_vertex_faces',
          section=('Extrude',), invoke=_option, replayable=False, maya=('ExtrudeVertex' + ('Options' if _option else ''),),
          source='source/blender/editors/mesh/editmesh_axismeld_vertex_extrude.cc',
          difference='Extrude separate interior vertices along local normals. Width is measured along adjacent edges. '
                     'Supports relative shape keys.')
    _edit('mesh.subdiv_hole_copy' + ('.options' if _option else ''),
          'Subdivision Hole Copy' + (' Options' if _option else ''), 'mesh.axismeld_subdiv_hole_copy',
          requires='faces', invoke=True, replayable=False,
          maya=('PolyAssignSubdivHole' + ('Options' if _option else ''),),
          source='scripts/modules/axismeld/subdiv_hole.py',
          difference='Cut before subdivision on a separate non-rendering geometry copy. '
                     'In its complete edit cage select faces and run again to restore or add holes.')


for _options in (False, True):
    _edit('mesh.mirror_faces' + ('.options' if _options else ''),
          'Mirror Faces' + (' Options' if _options else ''), 'mesh.axismeld_mirror_faces',
          section=('Components',), requires='faces', invoke=_options, replayable=False,
          source='source/blender/editors/mesh/editmesh_axismeld_mirror_faces.cc',
          difference='Mirror selected faces across a local plane outside the mesh or on its boundary. '
                     'Only matching open seam vertices exactly on the plane can be merged.')

_edit('mesh.arrange_vertices', 'Arrange Vertices by Pick Order', 'mesh.axismeld_arrange_vertices',
      invoke=True, requires='two_vertices', source='scripts/modules/axismeld/ordered_vertices.py',
      difference='Preview vertices in pick order along a line, keeping the first and last positions fixed.')
_edit('mesh.match_vertex_pairs', 'Match Vertex Pairs', 'mesh.axismeld_match_vertex_pairs',
      invoke=True, requires='two_vertices', source='scripts/modules/axismeld/ordered_vertices.py',
      difference='Move picked source vertices to their paired targets without welding or changing topology.')
_edit('mesh.reorder_vertices', 'Reorder Vertices on Copy', 'mesh.axismeld_reorder_vertices',
      invoke=True, replayable=False, maya=('ReorderVertex',),
      source='scripts/modules/axismeld/reorder_vertices.py',
      difference='Select three consecutive vertices of one face in order. '
                 'Renumber a static mesh copy by depth-first face traversal. Keep editing the original.')


_edit('mesh.make_hole_copy', 'Make Hole Copy from Two Faces', 'mesh.axismeld_m3_make_hole_copy',
      category='Mesh Tools', requires='two_faces', invoke=True, replayable=False, maya=('MakeHoleTool',),
      source='scripts/modules/axismeld/make_hole_copy.py',
      difference='Select two nested coplanar faces. Creates a separate triangulated surface with rendering disabled.')
_edit('mesh.make_hole_copy.options', 'Make Hole Options', 'mesh.axismeld_m3_make_hole_copy',
      category='Mesh Tools', requires='two_faces', invoke=True, replayable=False, maya=('MakeHoleToolOptions',),
      kwargs={'show_options': True}, source='scripts/modules/axismeld/make_hole_copy.py',
      difference='Project two parallel contours onto their outer, middle or inner plane. Keep the originals.')
_edit('mesh.create_crease_set', 'Create Crease Selection Set...', 'mesh.axismeld_crease_set',
      requires='', section=('Creases',), invoke=True, replayable=False, maya=('CreateCreaseSet',),
      kwargs={'page': 'CREATE'}, source='scripts/modules/axismeld/crease_sets.py',
      difference='Save selected vertices or edges as a component set without changing crease weights')
_edit('mesh.crease_set_weight', 'Set Crease Weight by Selection Set...', 'mesh.axismeld_crease_set',
      requires='', section=('Creases',), invoke=True, replayable=False, maya=('OpenCreaseEditor',),
      kwargs={'page': 'WEIGHT'}, source='scripts/modules/axismeld/crease_sets.py',
      difference='Assign an absolute crease weight to an existing vertex or edge set without a live link')

# The numeric display modes do not toggle a connected Maya proxy pair.
SMOOTH_KEYS = {
    'mesh.preview_base': 'ONE',
    'mesh.preview_both': 'TWO',
    'mesh.preview_smooth': 'THREE',
}
SMOOTH_DISPLAY = {
    'mesh.preview_base': ('BASE', 'Preview Original Mesh',
                          'Disable this session’s preview in the viewport. Keep the modifier for later use.'),
    'mesh.preview_both': ('BOTH', 'Preview Cage and Smooth Mesh',
                          'Show the original cage and smooth mesh together. Requires overlays.'),
    'mesh.preview_smooth': ('SMOOTH', 'Preview Smooth Mesh',
                            'Enable viewport-only subdivision for the selected meshes. Leave render geometry unchanged.'),
}
for _key, (_mode, _label, _hint) in SMOOTH_DISPLAY.items():
    _add(_key, _label, 'Mesh', 'view3d.axismeld_smooth_display', section=('Smooth Proxy',),
         modes=('OBJECT', 'EDIT_MESH'), kwargs={'mode': _mode},
         key=SMOOTH_KEYS[_key], replayable=False, difference=_hint,
         source='scripts/modules/axismeld/smooth_display.py')


SUBDIV_COMPONENTS = {
    'display.subdiv_cage_points': ('POINTS', 'Preview Control Cage Points', 'ToggleMeshPoints'),
    'display.subdiv_cage_edges': ('EDGES', 'Preview Control Cage Edges', 'ToggleMeshEdges'),
    'display.subdiv_cage_centers': ('CENTERS', 'Preview Control Cage Face Centers', 'ToggleMeshFaces'),
}
for _key, (_part, _label, _rtc) in SUBDIV_COMPONENTS.items():
    _add(_key, _label, 'Display', 'mesh.axismeld_subdiv_components',
         modes=('OBJECT', 'EDIT_MESH'), section=('Subdivision Preview',),
         kwargs={'part': _part}, maya=(_rtc,), undo=False, replayable=False,
         source='scripts/modules/axismeld/subdiv_components.py',
         difference='Show base control cage guides over the active session preview in this viewport. '
                    'Use the fitted cage in Edit Mode. Faces are represented by center points.')


PREVIEW_STEPS = {
    'display.preview_level_up': (1, 'Increase Existing Preview Level', 'SmoothingLevelIncrease', 'PAGE_UP'),
    'display.preview_level_down': (-1, 'Decrease Existing Preview Level', 'SmoothingLevelDecrease', 'PAGE_DOWN'),
}
for _key, (_step, _label, _rtc, _shortcut) in PREVIEW_STEPS.items():
    _add(_key, _label, 'Display', 'mesh.axismeld_subdiv_smoothness',
         modes=('OBJECT', 'EDIT_MESH'), section=('Subdivision Preview',),
         kwargs={'step': _step}, maya=(_rtc,), key=_shortcut, replayable=False,
         source='scripts/modules/axismeld/subdiv_smoothness.py',
         difference='Step selected previews between the control hull and level 3 in all views. '
                    'No new modifier or render change.')

SUBDIV_SMOOTHNESS = {
    'display.subdiv_hull': (0, 'Preview Control Hull', 'SubdivSmoothnessHull'),
    'display.subdiv_rough': (1, 'Rough Preview (Level 1)', 'SubdivSmoothnessRough'),
    'display.subdiv_medium': (2, 'Medium Preview (Level 2)', 'SubdivSmoothnessMedium'),
    'display.subdiv_fine': (3, 'Fine Preview (Level 3)', 'SubdivSmoothnessFine'),
}
for _key, (_level, _label, _rtc) in SUBDIV_SMOOTHNESS.items():
    _add(_key, _label, 'Display', 'mesh.axismeld_subdiv_smoothness',
         modes=('OBJECT', 'EDIT_MESH'), section=('Subdivision Preview',),
         kwargs={'level': _level}, maya=(_rtc,), replayable=False,
         source='scripts/modules/axismeld/subdiv_smoothness.py',
         difference='Adjust existing previews on the selected meshes across all views. '
                    'No new modifier, render change or legacy subdivision surface.')


for _verb in ('Hide', 'Show'):
    _add('display.' + _verb.lower() + '_subdiv_previews',
         _verb + ' Subdivision Preview Objects in Current View Layer…',
         'Display', 'view3d.axismeld_subdiv_visibility', section=('Object Visibility',),
         kwargs={'show': _verb == 'Show'}, maya=(_verb + 'SubdivSurfaces',),
         invoke=True, replayable=False, source='scripts/modules/axismeld/subdiv_visibility.py',
         difference=('Hide whole preview objects in a single-view layer, including previewed originals.'
                     if _verb == 'Hide' else
                     'Restore only listed objects hidden by this command in this session, across this layer.'))


PROXY_DISPLAY = {
    'mesh.mirror_smooth_proxy': ('MIRROR', '', 'Mirror Smooth Wire Preview…',
                                 'Mirror the visible wire preview across a local origin plane without merging.'),
    'mesh.unmirror_smooth_proxy': ('UNMIRROR', 'UnmirrorSmoothProxy', 'Turn Off Proxy Mirror Preview…',
                                   'Disable this session’s preview mirror in all viewports. Keep the modifier and original mesh.'),
    'mesh.smooth_proxy': ('CREATE', 'SmoothProxy', 'Create Independent Smooth Wire Preview',
                          'Use one static mesh without modifiers or children. The linked wire preview does not render.'),
    'mesh.toggle_smooth_proxy': ('TOGGLE', 'SmoothingDisplayToggle', 'Switch Original / Smooth Wire Preview',
                                 'Switch between this session’s paired objects in the current view layer.'),
    'mesh.show_smooth_proxy': ('BOTH', 'SmoothingDisplayShowBoth', 'Show Original and Smooth Wire Preview',
                               'Show both paired objects in this view layer. Delete the preview in the Outliner to remove it.'),
}
for _key, (_mode, _identity, _label, _hint) in PROXY_DISPLAY.items():
    _add(_key, _label, 'Mesh', 'object.axismeld_smooth_proxy', section=('Smooth Proxy',),
         kwargs={'mode': _mode}, maya=(_identity,) if _identity else (), replayable=False, difference=_hint,
         invoke=_mode in {'MIRROR', 'UNMIRROR'},
         key='ACCENT_GRAVE' if _mode in {'TOGGLE', 'BOTH'} else None,
         ctrl=_mode == 'TOGGLE', shift=_mode == 'BOTH',
         source='scripts/modules/axismeld/smooth_proxy.py')


_add('mesh.smooth_proxy.options', 'Smooth Proxy Options', 'Mesh', 'object.axismeld_smooth_proxy',
     section=('Smooth Proxy',), kwargs={'mode': 'CREATE_OPTIONS'}, maya=('SmoothProxyOptions',),
     key='ACCENT_GRAVE', ctrl=True, shift=True,
     invoke=True, replayable=False, source='scripts/modules/axismeld/smooth_proxy.py',
     difference='Choose a subdivision level and optional local mirror for the non-rendering wire preview.')


_add('mesh.unmirror_smooth_proxy.options', 'Turn Off Proxy Mirror Preview Options', 'Mesh',
     'object.axismeld_smooth_proxy', section=('Smooth Proxy',), kwargs={'mode': 'UNMIRROR_OPTIONS'},
     maya=('UnmirrorSmoothProxyOptions',), invoke=True, replayable=False,
     source='scripts/modules/axismeld/smooth_proxy.py',
     difference='After turning off the preview mirror, keep the current display, show only the original, '
                'or show both the original and wire preview. Keep the mesh and modifier.')


FACE_MATERIAL_COMMANDS = {
    'mesh.copy_face_material': ('PolygonCopy', 'Copy Face Material',
                                'Copy the material of one visible selected face outside Local View.'),
    'mesh.paste_face_material': ('PolygonPaste', 'Paste Face Material',
                                 'Assign the copied face material to selected faces. Requires one matching slot outside Local View.'),
    'mesh.clear_face_material': ('PolygonClearClipboard', 'Clear Face Material Clipboard',
                                 'Clear only the face material copied in this file.'),
}
for _key, (_identity, _label, _hint) in FACE_MATERIAL_COMMANDS.items():
    _add(_key, _label, 'Mesh', 'mesh.axismeld_' + _key.removeprefix('mesh.'),
         section=('Clipboard Actions',), maya=(_identity,), replayable=False,
         modes=('OBJECT', 'EDIT_MESH') if _identity == 'PolygonClearClipboard' else _M,
         undo=_identity == 'PolygonPaste', difference=_hint,
         source='scripts/modules/axismeld/face_material_clipboard.py')
    _add(_key + '.options', {'PolygonCopy': 'Copy Face Attributes', 'PolygonPaste': 'Paste Face Attributes',
                             'PolygonClearClipboard': 'Clear Face Clipboard'}[_identity],
         'Mesh', 'mesh.axismeld_' + _key.removeprefix('mesh.') + '_options',
         section=('Clipboard Actions',), maya=(_identity + 'Options',), invoke=True, replayable=False,
         modes=('OBJECT', 'EDIT_MESH') if _identity == 'PolygonClearClipboard' else _M,
         undo=_identity == 'PolygonPaste', source='scripts/modules/axismeld/face_material_clipboard.py',
         difference='Choose material or matching corner colors on visible faces. No UV or system clipboard changes.')


_add('mesh.combine_objects.options', 'Combine Options', 'Mesh', 'mesh.axismeld_combine_options',
     requires='two_mesh', section=('Combine',), maya=('CombinePolygonsOptions',), invoke=True,
     source='scripts/modules/axismeld/combine_options.py',
     difference='Choose which selected mesh and origin survive the native Join operation.')
for _key, _label, _materials in (
        ('mesh.transfer_attributes.options', 'Transfer Attributes Options', False),
        ('mesh.transfer_materials.options', 'Transfer Shading Sets Options', True)):
    _add(_key, _label, 'Mesh', 'object.axismeld_mesh_transfer_options', kwargs={'materials': _materials},
         invoke=True, requires='two_mesh', section=('Transfer',),
         source='scripts/modules/axismeld/mesh_transfer_options.py',
         difference=('Transfer face materials by polygon index. Optionally append missing materials.'
                     if _materials else 'Transfer matching color sets by vertex or face corner index. No UV changes.'))


# Whole meshes, targeted modifiers and non-UV data transfer.
_add('mesh.separate_shells', 'Separate Polygon Shells', 'Mesh', 'mesh.axismeld_m3_separate_shells',
     section=('Combine',), requires='mesh', maya=('SeparatePolygon',),
     difference='Separate a single local mesh by loose parts in Object Mode. Use a complete mesh without loose edges or vertices.')
for _name, _label, _maya, _hint in (
        ('flip_triangle_edge', 'Flip Triangle Edge', 'FlipTriangleEdge',
         'Flip a single interior edge joining two triangles in Edge mode.'),
        ('detach_components', 'Detach', 'DetachComponent',
         'Split one shared vertex, an interior edge chain or a connected face patch in place.'),
        ('delete_edge_vertex', 'Delete Edge/Vertex', 'DeletePolyElements',
         'Dissolve interior edges or separate interior vertices. Each face may participate only once.')):
    _edit('mesh.' + _name, _label, 'mesh.axismeld_m3_' + _name, section=('Topology',),
          requires='', maya=(_maya,), difference=_hint)

_add('mesh.combine_objects', 'Combine Mesh Objects', 'Mesh', 'object.join', requires='two_mesh',
     section=('Combine',), maya=('CombinePolygons',),
     difference='Join selected editable meshes into the active object; uses its transform and material slots.')
for name, value, label in (('selection', 'SELECTED', 'Separate Selection'),
                           ('material', 'MATERIAL', 'Separate by Material'),
                           ('loose', 'LOOSE', 'Separate Loose Parts')):
    _edit('mesh.separate_' + name, label, 'mesh.separate', category='Mesh',
          section=('Combine',), kwargs={'type': value}, maya=('SeparatePolygon',),
          difference='Blender Edit Mesh separation; loose parts are connected shells, not Maya DAG history.')
for suffix, label, hint in (
        ('slice', 'Slice',
         'Separate the active surface along its intersection with another closed shell on a new wire copy.'),
        ('hole_punch', 'Hole Punch',
         'Keep only the active surface outside a convex cutter on a new wire copy, without caps.'),
        ('cut_out', 'Cut Out',
         'Keep only the active surface inside a convex cutter on a new wire copy, without caps.'),
):
    _add('mesh.boolean_' + suffix, label + ' on a Wire Copy', 'Mesh', 'mesh.axismeld_split_edges_copy',
         requires='two_mesh', section=('Booleans',), maya=('PolygonBoolean' + label.replace(' ', ''),),
         kwargs={'operation': suffix.upper()}, source='source/blender/editors/mesh/mesh_axismeld_split_edges.cc',
         difference=hint)
_add('mesh.boolean_split_edges', 'Split Edges on a Wire Copy', 'Mesh', 'mesh.axismeld_split_edges_copy',
     requires='two_mesh', section=('Booleans',), maya=('PolygonBooleanSplitEdges',),
     source='source/blender/editors/mesh/mesh_axismeld_split_edges.cc',
     difference='Use two closed meshes. Add intersection edges on a separate wire copy of the active mesh.')
for suffix, label, operation in (
        ('slice', 'Slice', 'SLICE'), ('hole_punch', 'Hole Punch', 'HOLE_PUNCH'),
        ('cut_out', 'Cut Out', 'CUT_OUT'), ('split_edges', 'Split Edges', 'SPLIT')):
    _add('mesh.boolean_' + suffix + '.options', label + ' Options', 'Mesh', 'object.axismeld_boolean_copy_options',
         requires='two_mesh', section=('Booleans',), invoke=True, replayable=False,
         maya=('PolygonBoolean' + label.replace(' ', '') + 'Options',), kwargs={'operation': operation},
         source='scripts/modules/axismeld/boolean_copy_options.py',
         difference='Swap the surface and cutter or choose solid display for the non-rendering copy.')
for name, operation, label, identity, reverse in (
        ('union', 'UNION', 'Union (Active + Other)', 'PolygonBooleanUnion', False),
        ('difference', 'DIFFERENCE', 'Difference (Active - Other)', 'PolygonBooleanDifference', False),
        ('intersection', 'INTERSECT', 'Intersection', 'PolygonBooleanIntersection', False),
        ('difference_reverse', 'DIFFERENCE', 'Difference (Other - Active)', 'PolygonBooleanDifferenceBA', True)):
    _add('mesh.boolean_' + name, label, 'Mesh', 'object.axismeld_m3_mesh_boolean',
         requires='two_mesh', section=('Booleans',), maya=(identity,),
         kwargs={'operation': operation, 'reverse': reverse},
         difference='Exactly two selected meshes; add an Exact Boolean with an explicit operand. '
                    'Original objects and visibility remain; reverse modifies the other mesh. '
                    'Modifier evaluation is checked before committing one undo step.')
    _add('mesh.boolean_' + name + '.options', label + ' Options', 'Mesh', 'object.axismeld_boolean_options',
         invoke=True, requires='two_mesh', section=('Booleans',), maya=(identity + 'Options',),
         kwargs={'operation': operation, 'reverse': reverse},
         difference='Choose Exact or Float and solver settings. The operand remains visible.',
         source='scripts/modules/axismeld/boolean_options.py')
for _key, (_label, _identity, _command, _hint) in MODIFIER_OPTIONS.items():
    _add(_key, _label, 'Mesh', 'object.axismeld_object_modeling_action', invoke=True, requires='mesh',
         section=('Modifiers',), kwargs={'command': _command, 'target_uid': ''}, difference=_hint,
         maya=(_identity, 'CreateSubdivSurfacePolyOptions') if _key == 'mesh.subdivision_modifier.options'
         else (_identity,), source='scripts/modules/axismeld/object_modeling_ops.py')
for name, operator, props, identity, requires in (
        ('fill_holes', 'mesh.fill_holes', {'sides': 0}, 'FillHole', 'edges'),
        ('reduce', 'mesh.decimate', {'ratio': .5}, 'ReducePolygon', 'faces'),
        ('smooth_subdivide', 'mesh.subdivide', {'number_cuts': 1, 'smoothness': 1.0}, 'SmoothPolygon', 'edges'),
        ('unsubdivide', 'mesh.unsubdivide', {'iterations': 2}, 'UnsmoothPolygon', 'edges'),
        ('triangulate', 'mesh.quads_convert_to_tris', {'quad_method': 'BEAUTY', 'ngon_method': 'BEAUTY'}, 'Triangulate', 'faces'),
        ('quadrangulate', 'mesh.tris_convert_to_quads', {}, 'Quadrangulate', 'faces'),
        ('symmetrize', 'mesh.symmetrize', {'direction': 'NEGATIVE_X'}, 'Symmetrize', 'vertices')):
    _edit('mesh.' + name, name.replace('_', ' ').title(), operator, category='Mesh',
          section=('Remesh',), kwargs=props, maya=(identity,), requires=requires)
_add('mesh.remesh_surface', 'Remesh Surface as Wire Copy...', 'Mesh', 'mesh.axismeld_m3_remesh_surface',
     requires='mesh', section=('Remesh',), maya=('PolyRemesh',), invoke=True,
     kwargs={'show_options': False}, replayable=False,
     source='source/blender/editors/mesh/mesh_axismeld_uniform_copy.cc',
     difference='Create a separate non-rendering wire mesh from one manifold surface. '
                'UVs, materials and attributes stay on the original.')
_add('mesh.remesh_surface.options', 'Remesh Wire Copy Options', 'Mesh', 'mesh.axismeld_m3_remesh_surface',
     requires='mesh', section=('Remesh',), maya=('PolyRemeshOptions',), invoke=True, replayable=False,
     kwargs={'show_options': True}, source='source/blender/editors/mesh/mesh_axismeld_uniform_copy.cc',
     difference='Adjust target edge length and iterations before creating a separate wire mesh.')
_add('mesh.remesh_voxel', 'Voxel Remesh', 'Mesh', 'object.voxel_remesh', requires='mesh',
     section=('Remesh',), maya=('PolyRemesh',),
     difference='Destructive Blender voxel remeshing using the mesh voxel-size setting; attributes may be lost.')
for _options in (False, True):
    _add('mesh.retopologize_copy' + ('.options' if _options else ''),
         'Retopologize as Wire Copy' + (' Options' if _options else ''), 'Mesh', 'object.axismeld_object_retopology',
         section=('Remesh',), requires='mesh', invoke=True, replayable=False,
         maya=('PolyRetopoOptions' if _options else 'PolyRetopo',), kwargs={'show_options': _options},
         source='scripts/modules/axismeld/object_retopology.py',
         difference='Run QuadriFlow on an independent geometry copy and keep the original object.')
_add('mesh.quad_remesh', 'QuadriFlow Remesh', 'Mesh', 'object.quadriflow_remesh', requires='mesh',
     section=('Remesh',), invoke=True,
     kwargs={'mode': 'FACES', 'target_faces': 2000, 'use_preserve_sharp': True,
             'use_preserve_boundary': True},
     difference='Blender QuadriFlow, not Maya Retopologize. Opens native parameters and requires valid manifold input.')
for name, label, kind, identity in (
        ('reduce_modifier', 'Decimate Modifier (50%)', 'decimate', 'ReducePolygon'),
        ('remesh_modifier', 'Voxel Remesh Modifier', 'remesh', 'PolyRemesh'),
        ('subdivision_modifier', 'Subdivision Surface Modifier', 'subsurf', 'SmoothPolygon'),
        ('mirror_geometry', 'Mirror Geometry on X', 'mirror', 'MirrorPolygonGeometry'),
        ('modifier_array_legacy', 'Array Modifier (2 Copies)', 'array', ''),
        ('modifier_solidify', 'Solidify Modifier', 'solidify', ''),
        ('modifier_wireframe', 'Wireframe Modifier', 'wireframe', ''),
        ('modifier_weld', 'Weld Modifier', 'weld', ''),
        ('modifier_skin', 'Skin Modifier', 'skin', ''),
        ('modifier_build', 'Build Modifier', 'build', '')):
    _add('mesh.' + name, label, 'Mesh', 'object.axismeld_m3_mesh_modifier_' + kind,
         requires='mesh', section=('Modifiers',),
         maya=((identity, 'CreateSubdivSurfacePoly') if name == 'subdivision_modifier' else
               (identity,) if identity else ()),
         difference='Add one configured Blender modifier to the active editable mesh; '
                    'geometry evaluation and input compatibility are checked. Parameters remain editable in Modifiers.')
for name, operator, props, requires in (
        ('cleanup_loose', 'mesh.delete_loose', {}, 'vertices'),
        ('cleanup_degenerate', 'mesh.dissolve_degenerate', {'threshold': .0001}, 'edges'),
        ('cleanup_limited_dissolve', 'mesh.dissolve_limited', {'angle_limit': pi / 36}, 'edges'),
        ('cleanup_planar', 'mesh.face_make_planar', {'factor': 1.0}, 'faces'),
        ('split_nonplanar', 'mesh.vert_connect_nonplanar', {}, 'faces'),
        ('split_concave', 'mesh.vert_connect_concave', {}, 'faces')):
    _edit('mesh.' + name, name.replace('_', ' ').title(), operator, category='Mesh',
          section=('Clean Up',), requires=requires, kwargs=props, maya=('CleanupPolygon',),
          difference='One explicit Blender cleanup operation; does not implement all Maya Cleanup checks.')
_specs.append(op('select.polygon_filter', 'Filter Polygon Components Once...', 'Select',
                 'view3d.axismeld_polygon_filter', modes=_M, requires='mesh', section=('Mesh Components',),
                 invoke=True, replayable=False, maya=('PolygonSelectionConstraints',),
                 difference='Filter visible faces or edges of one edit mesh once. No persistent selection constraint.',
                 source='scripts/modules/axismeld/polygon_filter.py'))
for _options in (False, True):
    _add('mesh.object_unsmooth' + ('.options' if _options else ''),
         'Unsmooth' + (' Options...' if _options else '...'), 'Mesh', 'object.axismeld_object_unsmooth',
         modes=('OBJECT',), requires='mesh', section=('Remesh',), invoke=True, replayable=False,
         kwargs={'show_options': _options}, maya=('UnsmoothPolygon' + ('Options' if _options else ''),),
         source='scripts/modules/axismeld/object_unsmooth.py',
         difference='Lower a single viewport subdivision modifier or approximate inverse subdivision '
                    'on a separate non-rendering wire copy of a regular quad mesh.')


_add('mesh.cleanup_selection.options', 'Cleanup — Select Problem Components...', 'Mesh', 'object.axismeld_object_cleanup',
     modes=('OBJECT', 'EDIT_MESH'), requires='', section=('Clean Up',), invoke=True, replayable=False,
     kwargs={'show_options': True},
     maya=('CleanupPolygonOptions',), source='scripts/modules/axismeld/object_cleanup.py',
     difference='Select matching elements in one domain of one complete local mesh. '
                'Enter Edit Mode only on a match. No automatic geometry repair.')
_edit('mesh.cleanup_selection', 'Select Problem Components', 'mesh.axismeld_cleanup_selection', category='Mesh',
      requires='', section=('Clean Up',), invoke=True, replayable=False, maya=('CleanupPolygon',),
      difference='Select problem components only. No geometry is removed. Use one mesh without hidden components or Local View.')
_add('mesh.transfer_vertex_order', 'Transfer Vertex Order to Copy', 'Mesh', 'mesh.axismeld_transfer_vertex_order',
     requires='two_mesh', section=('Transfer',), maya=('TransferVertexOrder',), invoke=True, replayable=False,
     source='scripts/modules/axismeld/transfer_vertex_order.py',
     difference='Use the active mesh as the numbering reference. Enter matching triples of consecutive '
                'vertices on both meshes. Only a new non-rendering target copy is renumbered.')

_add('mesh.transfer_attributes', 'Transfer Attributes', 'Mesh', 'mesh.axismeld_transfer_attributes',
     requires='two_mesh', section=('Transfer',), maya=('TransferAttributes',), invoke=True, replayable=False,
     difference='Replace the matching color layer on the other mesh from the active mesh. Requires identical indexed topology.')
for suffix, label, data_type in (
        ('normals', 'Transfer Custom Normals', 'CUSTOM_NORMAL'),
        ('point_colors', 'Transfer Point Colors', 'COLOR_VERTEX'),
        ('corner_colors', 'Transfer Corner Colors', 'COLOR_CORNER'),
        ('sharp_edges', 'Transfer Sharp Edges', 'SHARP_EDGE'),
        ('crease', 'Transfer Edge Creases', 'CREASE')):
    _add('mesh.transfer_' + suffix, label, 'Mesh', 'object.data_transfer', requires='two_mesh',
         section=('Transfer',), maya=('TransferAttributes',),
         kwargs={'data_type': data_type, 'use_create': True, 'use_reverse_transfer': False},
         difference='Transfer from active source to selected mesh destinations using Blender nearest-element mappings; no UV transfer.')
_add('mesh.transfer_materials', 'Link Material Slots', 'Mesh', 'object.make_links_data',
     requires='two_mesh', section=('Transfer',), kwargs={'type': 'MATERIAL'},
     maya=('TransferShadingSets',),
     difference='Link active mesh material slots to other selected meshes; no spatial matching of Maya per-face shading sets.')
for name, value in (('selected', 'SELECTED'), ('reverse', 'REVERSE'), ('random', 'RANDOMIZE'),
                     ('cursor', 'CURSOR_DISTANCE'), ('material', 'MATERIAL')):
    _edit('mesh.sort_' + name, 'Sort Elements: ' + name.title(), 'mesh.sort_elements', category='Mesh',
          section=('Element Order',), kwargs={'type': value, 'elements': {'VERT', 'EDGE', 'FACE'}},
          difference='Blender index sorting; does not transfer vertex correspondence from another mesh.')

# Topology actions; native macros own modal completion and their own undo.
_modal_difference = ('Native Blender macro: Esc may cancel only movement while retaining new geometry; '
                     'one Undo removes the operation. Modal launch is not recorded in Recent.')
for name, label, operator, transform, requires, identity in (
        ('extrude_region', 'Extrude Region', 'mesh.extrude_region_move', 'TRANSFORM_OT_translate', 'vertices', 'PolyExtrude'),
        ('extrude_faces_individual', 'Extrude Individual Faces', 'mesh.extrude_faces_move', 'TRANSFORM_OT_shrink_fatten', 'faces', 'PolyExtrude'),
        ('extrude_along_normals', 'Extrude Along Normals', 'mesh.extrude_region_shrink_fatten', 'TRANSFORM_OT_shrink_fatten', 'faces', 'PolyExtrude'),
        ('extrude_edges', 'Extrude Edges', 'mesh.extrude_edges_move', 'TRANSFORM_OT_translate', 'edges', 'PolyExtrude'),
        ('extrude_vertices', 'Extrude Vertices', 'mesh.extrude_vertices_move', 'TRANSFORM_OT_translate', 'vertices', 'PolyExtrude'),
        ('extrude_manifold', 'Extrude Manifold', 'mesh.extrude_manifold', 'TRANSFORM_OT_translate', 'faces', '')):
    _edit('mesh.' + name, label, operator, section=('Extrude',), requires=requires,
          kwargs={transform: {'release_confirm': False}}, invoke=True, maya=(identity,) if identity else (),
          difference=_modal_difference, **({'key': 'E', 'ctrl': True} if name == 'extrude_region' else {}))

# Construction history is explicit. Existing macros, shelf keys and Repeat remain unchanged.
for _action, _label, _selection in (
        ('enable', 'Enable Construction History', ''),
        ('extrude', 'Extrude with History', 'faces'),
        ('bevel', 'Bevel with History', 'edges'),
        ('edit', 'Edit Construction History', ''),
        ('store', 'Save History in File', ''),
        ('session', 'Keep in Session Only', ''),
        ('clear', 'Clear Construction History', '')):
    _storage = _action in {'store', 'session'}
    _edit('mesh.history_' + _action, _label, 'mesh.axismeld_history_' + ('store' if _storage else _action),
          section=('Construction History',), requires=_selection, invoke=True, replayable=False,
          kwargs={'save_in_file': _action == 'store'} if _storage else {},
          source='scripts/modules/axismeld/construction_history.py',
          difference='Edit a face extrusion and the following bevel on one static, unshared mesh')

_edit('mesh.check_point_data', 'Check Point Data', 'mesh.axismeld_check_point_data',
      section=('Topology',), requires='', undo=False, replayable=False,
      source='source/blender/editors/mesh/editmesh_axismeld_topology.cc',
      difference='Check shape keys, vertex weights and animation before supported topology edits')

_add('mesh.delete_keep_motion', 'Delete Vertices and Keep Motion...', 'Edit Mesh',
     'mesh.axismeld_delete_keep_motion', modes=('OBJECT',), requires='mesh', section=('Topology',),
     invoke=True, replayable=False, source='scripts/modules/axismeld/point_motion.py',
     difference='In Object Mode, delete the last Edit Mode vertex selection and retarget surviving position curves')

# Keep native macros independently addressable, including in pre-0.1.13 shelf layouts.
_edit('mesh.smart_extrude', 'Smart Extrude', 'mesh.axismeld_smart_extrude', section=('Extrude',),
      requires='faces', invoke=True, maya=('SmartExtrude',),
      source='scripts/modules/axismeld/smart_extrude.py',
      difference='Push or pull coplanar faces on a closed solid with Exact Boolean. Drag the handles to adjust the cap, then press Enter or click empty space to apply')
for suffix, label, candidate in (
        ('', 'Smart Bevel', 'SELECTED'),
        ('_sharp', 'Smart Bevel by Sharp Edges', 'SHARP'),
        ('_angle', 'Smart Bevel by Angle', 'ANGLE')):
    _edit('mesh.smart_bevel' + suffix, label, 'mesh.axismeld_smart_bevel',
          section=('Components',), requires='' if suffix else 'edges',
          kwargs={'source': candidate}, invoke=True,
          source='scripts/modules/axismeld/smart_bevel.py',
          difference='Bevel visible two-sided edges with a world-space offset limited by nearby geometry')

for _option in (False, True):
    _edit('mesh.bevel_region_boundary' + ('.options' if _option else ''),
          'Bevel Face Boundary' + (' Options' if _option else ''), 'mesh.axismeld_bevel_region_boundary',
          section=('Components',), requires='faces', invoke=_option, replayable=False,
          source='source/blender/editors/mesh/editmesh_axismeld_face_bevel.cc',
          difference='Bevel only the manifold border of selected faces. Local offset and overlap clamp. '
                     'Supports relative shape keys.')

for name, affect, requires, identity in (('edges', 'EDGES', 'edges', 'BevelPolygon'),
                                         ('vertices', 'VERTICES', 'vertices', 'ChamferVertex')):
    _edit('mesh.bevel_' + name, 'Bevel ' + name.title(), 'mesh.bevel', requires=requires,
          section=('Components',), kwargs={'affect': affect}, invoke=True, maya=(identity,),
          difference='Blender bevel profile, overlap and miter behavior; interactive native operator.',
          **({'key': 'B', 'ctrl': True} if name == 'edges' else {}))
for name, label, operator, requires, props, identity in (
        ('bridge', 'Bridge Edge Loops', 'mesh.bridge_edge_loops', 'two_edges', {}, 'BridgeOrFill'),
        ('circularize', 'Circularize', 'mesh.circularize', 'two_vertices', {}, 'PolyCircularize'),
        ('subdivide', 'Subdivide', 'mesh.subdivide', 'edges', {'number_cuts': 1}, 'SubdividePolygon'),
        ('collapse', 'Collapse Edges', 'mesh.edge_collapse', 'edges', {}, 'PolygonCollapse'),
        ('connect_path', 'Connect Vertex Path', 'mesh.vert_connect_path', 'two_vertices', {}, 'ConnectComponents'),
        ('connect_pairs', 'Connect Vertex Pairs', 'mesh.vert_connect', 'two_vertices', {}, 'ConnectComponents'),
        ('detach_selection', 'Split Selection', 'mesh.split', 'vertices', {}, 'DetachComponent'),
        ('edge_split', 'Split Selected Edges', 'mesh.edge_split', 'edges', {'type': 'EDGE'}, 'DetachComponent'),
        ('merge_distance', 'Merge by Distance', 'mesh.remove_doubles', 'two_vertices', {'threshold': .0001}, 'PolyMerge')):
    _edit('mesh.' + name, label, operator, section=('Components',), requires=requires,
          kwargs=props, maya=(identity,))
_edit('mesh.duplicate_whole', 'Duplicate Whole Objects', 'object.axismeld_duplicate_from_edit',
      section=('Components',), finish_edit=True, source='source/blender/editors/object/object_add.cc',
      difference='Duplicate the entire object for each edited mesh with selected components. '
                 'Keep editing the original selection.')
_edit('mesh.duplicate_components', 'Duplicate Components in Place', 'mesh.duplicate',
      section=('Components',), requires='selection', finish_edit=True,
      difference='Duplicate the selected mesh components in place and select their copies.')
for name, value in (('center', 'CENTER'), ('cursor', 'CURSOR'), ('first', 'FIRST'),
                     ('last', 'LAST'), ('collapse', 'COLLAPSE')):
    _edit('mesh.merge_' + name, 'Merge at ' + name.title(), 'mesh.merge', section=('Merge',),
          requires='merge_history' if name in ('first', 'last') else 'two_vertices',
          kwargs={'type': value}, maya=('MergeToCenter',) if name == 'center' else ('PolyMerge',),
          difference='Blender merge target; First/Last require visible selected vertex history.')
for name, label, operator, requires, props, identity in (
        ('average_vertices', 'Smooth Vertices', 'mesh.vertices_smooth', 'vertices', {'factor': .5}, 'AverageVertex'),
        ('average_laplacian', 'Laplacian Smooth Vertices', 'mesh.vertices_smooth_laplacian', 'vertices', {}, ''),
        ('space_loops', 'Space Edge Loops Evenly', 'mesh.space_edge_loops_evenly', 'two_edges', {}, ''),
        ('flatten', 'Flatten', 'mesh.flatten', 'two_vertices', {}, ''),
        ('poke_faces', 'Poke Faces', 'mesh.poke', 'faces', {}, 'PokePolygon'),
        ('make_edge_face', 'Make Edge / Face', 'mesh.edge_face_add', 'two_vertices', {}, ''),
        ('fill', 'Fill', 'mesh.fill', 'edges', {}, 'FillHole'),
        ('grid_fill', 'Grid Fill', 'mesh.fill_grid', 'two_edges', {}, ''),
        ('beautify_fill', 'Beautify Faces', 'mesh.beautify_fill', 'faces', {}, ''),
        ('intersect_faces', 'Intersect Faces', 'mesh.intersect', 'faces', {}, ''),
        ('split_by_edges', 'Split Faces by Edges', 'mesh.face_split_by_edges', 'edges', {}, ''),
        ('dissolve_vertices', 'Dissolve Vertices', 'mesh.dissolve_verts', 'vertices', {}, ''),
        ('dissolve_edges', 'Dissolve Edges', 'mesh.dissolve_edges', 'edges', {}, 'DeletePolyElements'),
        ('dissolve_faces', 'Dissolve Faces', 'mesh.dissolve_faces', 'faces', {}, ''),
        ('delete_edge_loop', 'Delete Edge Loop', 'mesh.delete_edgeloop', 'edges', {}, 'DeletePolyElements')):
    _edit('mesh.' + name, label, operator, section=('Topology',), requires=requires,
          kwargs=props, maya=(identity,) if identity else ())
_edit('mesh.edge_flow', 'Edit Edge Flow', 'mesh.axismeld_edge_flow', section=('Topology',),
      requires='two_edges', maya=('PolyEditEdgeFlow',), source='scripts/modules/axismeld/edge_flow.py',
      difference='Fit one selected edge chain to adjacent curvature on a regular quad strip. '
                 'Use the options for native relaxation along the loop.')
for name, ccw, identity, key in (('cw', False, 'PolySpinEdgeForward', 'RIGHT_ARROW'),
                                ('ccw', True, 'PolySpinEdgeBackward', 'LEFT_ARROW')):
    _edit('mesh.edge_rotate_' + name, 'Rotate Edge ' + name.upper(), 'mesh.edge_rotate',
          section=('Edges',), requires='edges', kwargs={'use_ccw': ccw}, maya=(identity, 'FlipTriangleEdge'),
          key=key, ctrl=True, alt=True,
          difference='Rotate selected manifold edges shared by exactly two faces; Blender edge-spin direction.')
for name, label, operator, requires, props in (
        ('inset', 'Inset Faces', 'mesh.inset', 'faces', {}),
        ('solidify_faces', 'Solidify Faces', 'mesh.solidify', 'faces', {'thickness': .1}),
        ('wireframe_faces', 'Wireframe Faces', 'mesh.wireframe', 'faces', {'thickness': .02}),
        ('spin', 'Spin', 'mesh.spin', 'edges', {'angle': pi / 2, 'steps': 9}),
        ('screw', 'Screw', 'mesh.screw', 'edges', {'steps': 9, 'turns': 1}),
        ('rip', 'Rip Vertices', 'mesh.rip_move', 'vertices', {'MESH_OT_rip': {'use_fill': False}}),
        ('rip_fill', 'Rip Vertices and Fill', 'mesh.rip_move', 'vertices', {'MESH_OT_rip': {'use_fill': True}}),
        ('rip_extend', 'Rip Vertices and Extend', 'mesh.rip_edge_move', 'vertices', {})):
    _edit('mesh.' + name, label, operator, section=('Interactive Topology',), requires=requires,
          kwargs=props, invoke=True,
          difference=_modal_difference if name.startswith('rip') else
          'Native Blender interaction/parameters; Spin uses the current Cursor and axis, not a Maya selected-edge pivot.')
for name, operation in (('union', 'UNION'), ('difference', 'DIFFERENCE'), ('intersection', 'INTERSECT')):
    _edit('mesh.boolean_faces_' + name, 'Face Boolean: ' + name.title(), 'mesh.intersect_boolean',
          section=('Face Boolean',), requires='faces', kwargs={'operation': operation, 'solver': 'EXACT'},
          difference='Edit Mesh Boolean between selected and unselected face regions; not object operands.')
_edit('mesh.project_cut', 'Knife Project', 'mesh.knife_project', requires='face_projection',
      section=('Projected Cutting',), kwargs={'cut_through': False}, maya=('SplitMeshWithProjectedCurve',),
      difference='Project wire/boundary edges of selected non-Edit objects through the active view; '
                 'does not create Maya curve-on-mesh dependency data.')

# Preserve the native calls until this specific face command has saved settings.
for _key, _label, _operator, _kwargs, _rtc in (
        ('mesh.duplicate_faces', 'Duplicate Face', 'mesh.duplicate', {}, 'DuplicateFace'),
        ('mesh.extract_faces', 'Extract Faces', 'mesh.separate', {'type': 'SELECTED'}, 'ExtractFace')):
    _edit(_key, _label, _operator, requires='faces', kwargs=_kwargs, maya=(_rtc,), section=('Topology',),
          source='scripts/modules/axismeld/face_output_options.py',
          difference='Separate into a new object or keep an independent shell in this mesh.')
for _key, _action, _label, _rtc in (
        ('mesh.duplicate_faces.options', 'DUPLICATE', 'Duplicate Face Options', 'DuplicateFaceOptions'),
        ('mesh.extract_faces.options', 'EXTRACT', 'Extract Faces Options', 'ExtractFaceOptions')):
    _edit(_key, _label, 'mesh.axismeld_face_output_options', requires='faces', kwargs={'action': _action},
          maya=(_rtc,), section=('Components',), invoke=True, replayable=False,
          source='scripts/modules/axismeld/face_output_options.py',
          difference='Separate into a new object or keep an independent shell in this mesh.')
_edit('mesh.extrude_region.options', 'Extrude Options', 'mesh.axismeld_extrude_options',
      requires='edges', section=('Extrude',), invoke=True, replayable=False,
      source='scripts/modules/axismeld/extrude_options.py',
      difference='Extrude faces along normals or a world axis. Boundary and loose edges use a world axis. '
                 'For relative shape keys or a supported armature, use Face Extrusion (Offset and Divisions).')
_edit('mesh.connect_path.options', 'Connect Components Options', 'mesh.axismeld_connect_options',
      requires='two_vertices', section=('Components',), maya=('ConnectComponentsOptions',),
      invoke=True, replayable=False, source='scripts/modules/axismeld/connect_options.py',
      difference='Choose a vertex path or adjust slide, segments and pinch on a quad strip.')
_edit('mesh.connect_components', 'Connect Edge or Face Strip', 'mesh.axismeld_connect_components',
      kwargs={'cuts': 1},
      requires='two_edges', section=('Components',), maya=('ConnectComponents',), replayable=False,
      source='source/blender/editors/mesh/editmesh_axismeld_connect.cc',
      difference='One midpoint cut across selected opposite edges or adjacent quads. End faces use opposite edges.')

_add('tool.mesh_connect', 'Connect Tool', 'Mesh Tools', 'wm.tool_set_by_id', modes=_M,
     section=('Tools',), requires='mesh', kwargs={'name': 'builtin.axismeld_connect'}, undo=False,
     replayable=False, maya=('EnterConnectTool',), source='scripts/modules/axismeld/connect_tool.py',
     difference='Select vertices, an edge or a quad strip. Middle-drag to adjust, Enter to connect.')
_add('mesh.connect_edges', 'Connect Selected Edges', 'Mesh Tools', 'mesh.axismeld_connect_edges',
     modes=_M, section=('Tools',), requires='edges', invoke=True, replayable=False,
     maya=('EnterConnectTool',), source='scripts/modules/axismeld/connect_edges.py',
     difference='Choose equal cuts across preselected opposite edges on a single visible quad strip. '
                'Splits the end edges too. No slide or pinch handles.')

_add('mesh.create_polygon', 'Create Polygon', 'Mesh Tools', 'mesh.axismeld_create_polygon',
     modes=('OBJECT',), section=('Tools',), invoke=True, replayable=False,
     maya=('CreatePolygonTool',), source='source/blender/editors/mesh/editmesh_add.cc',
     difference='Click corners on a plane through the 3D cursor facing the view. '
                'Enter creates one polygon, Esc cancels. Options apply to one outline.')
_add('mesh.create_polygon.options', 'Create Polygon Options', 'Mesh Tools', 'mesh.axismeld_create_polygon_options',
     modes=('OBJECT',), section=('Tools',), invoke=True, replayable=False, undo=False,
     maya=('CreatePolygonToolOptions',), source='scripts/modules/axismeld/create_polygon_options.py',
     difference='Choose a drawing plane or project corners onto a mesh on confirmation. '
                'Optionally reverse the face or close it at a chosen corner count.')

from . import modeling_tool_entries as _tool_options
for _body, _settings in _tool_options.ENTRIES.items():
    _add(_body + '.options', _settings.name + ' Tool Settings', 'Mesh Tools', 'mesh.axismeld_mesh_tool_settings',
         modes=('OBJECT', 'EDIT_MESH') if _settings.object_command else _M, section=('Tools',),
         kwargs={'command': _body + '.options'}, replayable=False, invoke=True,
         maya=tuple(row[2] for row in _settings.rows if row[2]),
         source='scripts/modules/axismeld/modeling_tool_settings.py',
         difference='Activate the modeling tool and show its settings in the right sidebar.')

# Registered persistent tools are distinct from immediately executing mesh operators.
for name, label, tool, identity in (
        ('poly_build', 'Quad Draw', 'axismeld_quad_draw', 'QuadDrawTool'),
        ('append', 'Append to Polygon', 'axismeld_append', 'AppendToPolygonTool'),
        ('knife', 'Knife (Multi-Cut Adaptation)', 'knife', 'MultiCutTool'),
        ('loopcut', 'Loop Cut', 'loop_cut', 'SplitEdgeRingTool'),
        ('offset_loop', 'Offset Edge Loop', 'offset_edge_loop_cut', 'DuplicateEdges'),
        ('edge_slide', 'Edge Slide', 'edge_slide', 'SlideEdgeTool'),
        ('vertex_slide', 'Vertex Slide', 'vertex_slide', ''),
        ('spin', 'Spin Tool', 'spin', ''),
        ('inset', 'Inset Faces Tool', 'inset_faces', ''),
        ('bevel', 'Bevel Tool', 'bevel', ''),
        ('extrude', 'Extrude Region Tool', 'extrude_region', ''),
        ('extrude_manifold', 'Extrude Manifold Tool', 'extrude_manifold', ''),
        ('extrude_normals', 'Extrude Along Normals Tool', 'extrude_along_normals', ''),
        ('extrude_individual', 'Extrude Individual Faces Tool', 'extrude_individual', ''),
        ('bisect', 'Bisect Tool', 'bisect', '')):
    _add('tool.mesh_' + name, label, 'Mesh Tools', 'wm.tool_set_by_id', modes=_M,
         requires='mesh', section=('Tools',), kwargs={'name': 'builtin.' + tool}, undo=False,
         replayable=False, maya=(identity,) if identity else (),
         difference=(_tool_options.QUAD_HINT if name == 'poly_build' else
                     _tool_options.APPEND_HINT if name == 'append' else
                     'Activate the registered Blender tool; subsequent viewport strokes perform edits.'),
         **({'key': 'Q' if name == 'poly_build' else 'X', 'ctrl': True, 'shift': True}
            if name in ('poly_build', 'knife') else {}))
_edit('mesh.merge_border_edges', 'Merge Border Edges', 'mesh.axismeld_merge_border_edges',
      requires='two_edges', section=('Merge',), replayable=False, maya=('MergeBorderEdges',),
      difference='Merge two disjoint boundary edges at their midpoint',
      source='source/blender/editors/mesh/editmesh_axismeld_weld.cc')
_add('tool.mesh_crease', 'Crease Tool', 'Mesh Tools', 'wm.tool_set_by_id', modes=_M,
     requires='mesh', section=('Tools',), kwargs={'name': 'builtin.axismeld_crease'},
     undo=False, replayable=False, maya=('PolyCreaseTool',),
     source='scripts/modules/axismeld/crease_tool.py',
     difference='Activate without changing weights. Select vertices or edges and drag with MMB.')
for _domain, _kind, _label in (('POINT', 'vertices', 'Vertex'), ('EDGE', 'edges', 'Edge')):
    _edit('mesh.interactive_crease_' + _kind + '.options', _label + ' Crease Options',
          'mesh.axismeld_crease_components', category='Mesh Tools', section=('Immediate Tools',),
          requires=_kind, invoke=True, replayable=False, kwargs={'domain': _domain},
          source='scripts/modules/axismeld/crease_tool.py',
          difference='Set or offset each selected component crease within the Blender range of 0 to 1.')

_add('tool.mesh_target_weld', 'Target Weld', 'Mesh Tools', 'wm.tool_set_by_id', modes=_M,
     requires='mesh', section=('Tools',), kwargs={'name': 'builtin.axismeld_target_weld'}, undo=False,
     replayable=False, maya=('MergeVertexTool',),
     difference='Drag within one mesh to weld vertices or boundary edges at the target or midpoint')
for name, label, operator, requires, props in (
        ('knife', 'Knife Cut', 'mesh.knife_tool', 'mesh', {'use_occlude_geometry': True, 'only_selected': False}),
        ('loopcut', 'Insert Loop Cut and Slide', 'mesh.loopcut_slide', 'mesh', {'TRANSFORM_OT_edge_slide': {'release_confirm': False}}),
        ('offset_loop', 'Offset Edge Loops and Slide', 'mesh.offset_edge_loops_slide', 'edges', {}),
        ('edge_slide', 'Slide Edges', 'transform.edge_slide', 'edges', {'release_confirm': False}),
        ('vertex_slide', 'Slide Vertices', 'transform.vert_slide', 'vertices', {'release_confirm': False}),
        ('crease_edges', 'Edge Crease', 'transform.edge_crease', 'edges', {}),
        ('crease_vertices', 'Vertex Crease', 'transform.vert_crease', 'vertices', {}),
        ('bisect', 'Bisect', 'mesh.bisect', 'mesh', {})):
    _edit('mesh.interactive_' + name, label, operator, category='Mesh Tools',
          section=('Immediate Tools',), requires=requires, kwargs=props, invoke=True,
          maya=('PolyCreaseTool',) if name == 'crease_edges' else (),
          difference='Native Blender modal operation; input and cancellation belong to the child operator, not the opening menu.')
for name, label, identity, toggle, detail in (
        ('modeling_toolkit', 'Toggle Modeling Toolkit', 'ToggleModelingToolkit', True,
         'Show or hide the Modeling Toolkit in the viewport sidebar.'),
        ('show_modeling_toolkit', 'Show Modeling Toolkit', 'OpenModelingToolkit', False,
         'Open the Modeling Toolkit in the viewport sidebar without hiding it.')):
    _add('display.' + name, label, 'Mesh Tools', 'view3d.axismeld_m3_modeling_toolkit',
         modes=('OBJECT', 'EDIT_MESH'), section=('Tools',), kwargs={'toggle': toggle},
         undo=False, replayable=False, maya=(identity,), difference=detail,
         source='scripts/startup/bl_ui/space_axismeld_dock.py')
_add('display.modeling_toolbar', 'Show Modeling Toolbar', 'Mesh Tools', 'view3d.axismeld_m3_modeling_toolbar',
     modes=('OBJECT', 'EDIT_MESH'), section=('Tools',), undo=False, replayable=False,
     difference='Toggle the window tool box in Maya layouts or the local toolbar in Blender views.')

_specs.append(op(
    'normals.reverse_propagate', 'Reverse and Propagate', 'Mesh Display', 'mesh.axismeld_reverse_propagate',
    modes=_M, section=('Normals',), requires='faces',
    source='source/blender/editors/mesh/editmesh_tools.cc; Maya2026/scripts/others/contextPolyToolsFaceMM.mel:117',
    difference='Reverse the selected faces and propagate winding through their visible orientable shells. '
               'Uses native corner normal handling without a construction history node.'))

# Normals and colors use their own mesh data domains, not a generic Shade Smooth alias.
for name, label, operator, props, requires, identity in (
        ('conform_outside', 'Recalculate Outside', 'mesh.normals_make_consistent', {'inside': False}, 'faces', 'ConformPolygonNormals'),
        ('conform_inside', 'Recalculate Inside', 'mesh.normals_make_consistent', {'inside': True}, 'faces', ''),
        ('reverse', 'Reverse Normals', 'mesh.flip_normals', {}, 'faces', 'ReversePolygonNormals'),
        ('set_from_faces', 'Set Normals from Faces', 'mesh.set_normals_from_faces', {}, 'faces', 'SetToFaceNormals'),
        ('harden_edges', 'Harden Edge', 'mesh.axismeld_edge_shading', {'soften': False}, 'edges', 'PolygonHardenEdge'),
        ('soften_edges', 'Soften Edge', 'mesh.axismeld_edge_shading', {'soften': True}, 'edges', 'PolygonSoftenEdge'),
        ('harden_by_angle', 'Set Sharpness by Angle', 'mesh.set_sharpness_by_angle', {'angle': pi / 6}, 'edges', 'PolygonSoftenHarden'),
        ('merge', 'Merge Custom Normals', 'mesh.merge_normals', {}, 'vertices', ''),
        ('split', 'Split Custom Normals', 'mesh.split_normals', {}, 'vertices', ''),
        ('smooth_vectors', 'Smooth Normal Vectors', 'mesh.smooth_normals', {}, 'vertices', ''),
        ('copy_vector', 'Copy Normal Vector', 'mesh.normals_tools', {'mode': 'COPY'}, 'vertices', ''),
        ('paste_vector', 'Paste Normal Vector', 'mesh.normals_tools', {'mode': 'PASTE'}, 'vertices', ''),
        ('reset_vectors', 'Reset Normal Vectors', 'mesh.normals_tools', {'mode': 'RESET'}, 'vertices', '')):
    _edit('normals.' + name, label, operator, category='Mesh Display', section=('Normals',),
          kwargs=props, requires=requires, maya=(identity,) if identity else (),
          replayable=name != 'copy_vector', undo=name != 'copy_vector',
          source=('scripts/modules/axismeld/normal_options.py' if operator == 'mesh.axismeld_edge_shading'
                  else _SOURCE['Mesh Display']),
          difference='Blender split/custom normals and sharp-edge attributes; sharp flags do not override '
                     'all custom normals, and split/merge are not Maya persistent normal locks.')
for name, value in (('custom', 'CUSTOM_NORMAL'), ('area', 'FACE_AREA'), ('corner', 'CORNER_ANGLE')):
    _edit('normals.average_' + name, 'Average Normals: ' + name.title(), 'mesh.average_normals',
          category='Mesh Display', section=('Average Normals',), kwargs={'average_type': value},
          maya=('AveragePolygonNormals',), difference='Blender custom-normal, face-area or corner-angle weighting.')
from . import mesh_parameter_entries as _parameters
for _params_body, _params_entry in _parameters.ENTRIES.items():
    _identity = _parameters.option_identity(_params_entry)
    if _params_body == 'mesh.merge_distance':
        # Remember and Reset must not inherit the generic mesh dialog's UNDO flag.
        _edit(_params_body + '.options', _params_entry.title, 'mesh.axismeld_merge_options',
              requires=_params_entry.requires, section=('Components',), invoke=True, replayable=False,
              maya=(_identity,), source='scripts/modules/axismeld/merge_options.py',
              difference='Use the merge distance and centroid setting for this session.')
        continue
    _edit(_params_body + '.options', _params_entry.title, 'mesh.axismeld_mesh_parameters',
          category='Mesh' if _params_body in {'mesh.quadrangulate', 'mesh.reduce', 'mesh.smooth_subdivide', 'mesh.unsubdivide'} else 'Edit Mesh',
          requires=_params_entry.requires, section=('Components',), kwargs={'body': _params_body},
          invoke=True, replayable=False, maya=(_identity,) if _identity else (),
          source='scripts/modules/axismeld/mesh_parameters.py',
          difference='Adjust native mesh parameters before applying to the current selection.')

_add('color.set_value.options', 'Apply Color Options', 'Mesh Display', 'material.axismeld_apply_color_options',
     modes=('OBJECT', 'EDIT_MESH'), invoke=True, requires='mesh', section=('Color Attributes',),
     maya=('PolygonApplyColorOptions',), source='scripts/modules/axismeld/color_set_options.py',
     difference='Set chosen RGBA channels on the active color layer. Edit mode uses visible selected components.')
_add('color.attribute_add.options', 'Create Color Attribute Options', 'Mesh Display',
     'mesh.axismeld_create_color_set_options', invoke=True, requires='mesh', section=('Color Attributes',),
     maya=('CreateEmptySetOptions',), source='scripts/modules/axismeld/color_set_options.py',
     difference='Start a uniform layer or duplicate the active color attribute with its original storage type.')
_add('color.paint_mode.options', 'Paint Vertex Color Tool Options', 'Mesh Display',
     'paint.axismeld_vertex_paint_settings', invoke=True, requires='mesh', section=('Color Attributes',),
     maya=('PaintVertexColorToolOptions',), source='scripts/modules/axismeld/mesh_display_tools.py',
     difference='Enter Vertex Paint on an independent mesh and show its brush settings.')
_edit('normals.rotate.options', 'Vertex Normal Edit Tool Options', 'mesh.axismeld_rotate_normal_options',
      category='Mesh Display', invoke=True, requires='vertices', section=('Edit Normals',),
      source='scripts/modules/axismeld/mesh_display_tools.py',
      difference='Rotate selected vertex normals by an angle around a local axis.')


NORMAL_OPTIONS = {
    'normals.average_custom': ('average', 'AveragePolygonNormals', 'Average Normals Options', 'vertices'),
    'normals.reverse': ('reverse', 'ReversePolygonNormals', 'Reverse Normals Options', 'faces'),
    'normals.set_from_faces': ('set_to_face', 'SetToFaceNormals', 'Set to Face Options', 'faces'),
    'normals.harden_by_angle': ('soften_harden_edges', 'PolygonSoftenHarden', 'Sharpness by Angle Options', 'edges'),
}
for _body, (_slug, _maya, _title, _requires) in NORMAL_OPTIONS.items():
    _edit(_body + '.options', _title, 'mesh.axismeld_normal_options', category='Mesh Display',
          requires=_requires, section=('Normals',), kwargs={'action': _slug}, invoke=True,
          replayable=False, maya=(_maya + 'Options',), source='scripts/modules/axismeld/normal_options.py',
          difference='Adjust Blender normal settings before applying to the edit selection.')


def normal_option(reference, command):
    if command in NORMAL_OPTIONS:
        slug, identity, _, _ = NORMAL_OPTIONS[command]
        row = 'maya.modeling.mesh_display.' + slug
        option = reference.get('options') or {}
        if (reference.get('id') == row and reference.get('maya_command') == identity and
                option.get('id') == row + '.options' and option.get('maya_command') == identity + 'Options'):
            return command + '.options'
    return None


for name, label, clear, maya in (
        ('store_free', 'Store Free Corner Normals on Entire Mesh...', False, 'LockNormals'),
        ('clear_free', 'Clear Free Corner Normals on Entire Mesh...', True, 'UnlockNormals')):
    _add('normals.' + name, label, 'Mesh Display', 'mesh.axismeld_explicit_normals',
         section=('Edit Normals',), maya=(maya,), kwargs={'clear': clear}, requires='selection',
         modes=('OBJECT',), invoke=True, replayable=False, source='scripts/modules/axismeld/explicit_normals.py',
         difference='Confirm one whole static mesh. Free corner vectors have no per-corner lock state.')

_edit('normals.set_vector.options', 'Set Vertex Normal Options', 'mesh.axismeld_set_vertex_normal_options',
      category='Mesh Display', section=('Edit Normals',), invoke=True, replayable=False,
      maya=('SetVertexNormalOptions',), source='scripts/modules/axismeld/vertex_normal.py',
      difference='Set a normal direction in local or world space on selected vertices.')
_edit('normals.set_vector', 'Set Vertex Normal', 'mesh.axismeld_set_vertex_normal', category='Mesh Display',
      section=('Edit Normals',), invoke=True, replayable=False, maya=('SetVertexNormal',),
      difference='Set all normals of the selected vertices to one local direction. Keep adjacent faces visible.')
for name, operator in (('rotate', 'transform.rotate_normal'), ('point_to_target', 'mesh.point_normals')):
    _edit('normals.' + name, name.replace('_', ' ').title(), operator, category='Mesh Display',
          section=('Edit Normals',), invoke=True, maya=('PolygonNormalEditTool', 'SetVertexNormal'),
          difference='Native Blender custom-normal interaction; not Maya per-vertex normal locking.')
for name, value in (('weak', 'WEAK'), ('medium', 'MEDIUM'), ('strong', 'STRONG')):
    _edit('normals.face_strength_' + name, 'Face Strength: ' + name.title(), 'mesh.mod_weighted_strength',
          category='Mesh Display', section=('Face Strength',), requires='faces',
          kwargs={'set': True, 'face_strength': value})
for name, object_op, mesh_op in (('smooth', 'object.shade_smooth', 'mesh.faces_shade_smooth'),
                                 ('flat', 'object.shade_flat', 'mesh.faces_shade_flat')):
    _specs.append(CommandSpec('normals.shade_' + name, 'Shade ' + name.title(), 'Mesh Display',
        (NativeCall(object_op), NativeCall(mesh_op, _M)), section=('Shading',), requires='mesh',
        classification='blender', source=_SOURCE['Mesh Display'],
        difference='Set object faces or selected Edit Mesh faces shading; does not subdivide geometry.'))
_add('normals.shade_by_angle', 'Shade Smooth by Angle', 'Mesh Display', 'object.shade_smooth_by_angle',
     section=('Shading',), requires='mesh', kwargs={'angle': pi / 6, 'keep_sharp_edges': True},
     difference='Native mesh smooth flags and angle-derived sharp edges; independent of Essentials assets.')
_add('normals.shade_auto_smooth', 'Auto Smooth Modifier', 'Mesh Display', 'object.shade_auto_smooth',
     section=('Shading',), requires='mesh', kwargs={'use_auto_smooth': True, 'angle': pi / 6},
     difference='Native Smooth by Angle geometry-node modifier; requires the bundled Essentials asset.')
for name, kind in (('weighted_modifier', 'weighted_normal'), ('edit_modifier', 'normal_edit')):
    _add('normals.' + name, name.replace('_', ' ').title(), 'Mesh Display',
         'object.axismeld_m3_mesh_modifier_' + kind, requires='mesh', section=('Normal Modifiers',),
         difference='One configured Blender normal modifier; does not provide Maya normal lock state.')
for name, label, attribute in (
        ('vertex_normals', 'Show Vertex Normals', 'show_vertex_normals'),
        ('split_normals', 'Show Split Normals', 'show_split_normals'),
        ('face_normals', 'Show Face Normals', 'show_face_normals'),
        ('edge_length', 'Show Edge Length', 'show_extra_edge_length'),
        ('edge_angle', 'Show Edge Angle', 'show_extra_edge_angle'),
        ('face_area', 'Show Face Area', 'show_extra_face_area'),
        ('face_angle', 'Show Face Corner Angles', 'show_extra_face_angle')):
    _add('display.' + name, label, 'Mesh Display', 'view3d.axismeld_m3_mesh_overlay',
         modes=('OBJECT', 'EDIT_MESH'), section=('Viewport Analysis',),
         kwargs={'attribute': attribute}, undo=False, replayable=False,
         maya={'vertex_normals': ('ToggleVertexNormalDisplay',),
               'face_normals': ('ToggleFaceNormalDisplay',)}.get(name, ()),
         difference='Toggle one current 3D View overlay; mesh measurements/normals are visible in Edit Mesh.')
for _command, _label, _action, _maya, _hint in (
        (LIMIT, 'Limit to Selected', 'LIMIT', 'TogglePolyDisplayLimitToSelected', LIMIT_HINT),
        (CUSTOM, 'Custom Polygon Display', 'APPLY', 'CustomPolygonDisplay', CUSTOM_HINT),
        (CUSTOM_OPTION, 'Custom Polygon Display Options', 'OPTIONS', 'CustomPolygonDisplayOptions', CUSTOM_OPTION_HINT)):
    _add(_command, _label, 'Display', 'view3d.axismeld_polygon_display_preferences', section=('Polygons',),
         kwargs={'action': _action}, maya=(_maya,), invoke=_action != 'LIMIT', undo=False, replayable=False,
         difference=_hint, source='scripts/modules/axismeld/polygon_preferences.py')
for _command, (_label, _maya) in POLYGON_ACTIONS.items():
    if _command == ATTRIBUTE_SAMPLES:
        _add(_command, _label, 'Display', 'view3d.axismeld_polygon_guides', section=('Polygons', 'Metadata'),
             modes=('OBJECT',), kwargs={'command': _command}, maya=(_maya,),
             undo=False, replayable=False, difference=ATTRIBUTE_HINT,
             source='scripts/modules/axismeld/polygon_attributes.py')
        continue
    if _command in CULLING_ACTIONS:
        _add(_command, _label, 'Display', 'view3d.axismeld_polygon_guides', section=('Culling Options',),
             modes=('OBJECT',), kwargs={'command': _command}, maya=(_maya,),
             undo=False, replayable=False, difference=CULLING_HINT,
             source='scripts/modules/axismeld/polygon_culling.py')
        continue
    _add(_command, _label, 'Display', 'view3d.axismeld_polygon_guides', section=('Polygons',),
         modes=_M if _command in {'display.tangents', 'display.hole_faces'} else ('OBJECT', 'EDIT_MESH'),
         kwargs={'command': _command}, maya=(_maya,),
         undo=False, replayable=False, difference=('Highlight marked hole faces on one subdivision hole copy in Edit Mode.'
                                             if _command == 'display.hole_faces' else
                                             RESET_HINT if _command == RESET else POLYGON_HINT),
         source='scripts/modules/axismeld/polygon_display.py')
for _id, _title, _rtc, _centers in (
        ('surface_edit_points', 'Surface Edit Points', 'ToggleEditPoints', False),
        ('surface_patch_centers', 'Surface Patch Centers', 'ToggleSurfaceFaceCenters', True)):
    _add('display.' + _id, _title, 'Display', 'curve.axismeld_surface_points',
         modes=('OBJECT', 'EDIT_SURFACE'), section=('NURBS',), maya=(_rtc,),
         kwargs={'patch_centers': _centers}, undo=False, replayable=False,
         difference='Display the knot intersections or parameter-span centers of one open NURBS surface in this view.',
         source='scripts/modules/axismeld/surface_display.py')

_add('display.custom_nurbs', 'Custom NURBS Surface Display...', 'Display', 'curve.axismeld_nurbs_control',
     modes=('OBJECT', 'EDIT_SURFACE'), section=('NURBS',), invoke=True, undo=False, replayable=False,
     maya=('ToggleCustomNURBSComponents',),
     source='scripts/modules/axismeld/nurbs_control.py',
     difference='Configure available surface guides in this viewport. Editing CVs also affects picking. '
                'No global or new-object defaults.')

_add('display.custom_nurbs.options', 'Custom NURBS Display Options', 'Display', 'curve.axismeld_nurbs_control',
     modes=('OBJECT', 'EDIT_SURFACE'), section=('NURBS',), invoke=True, undo=False, replayable=False,
     maya=('CustomNURBSComponentsOptions',), kwargs={'as_options': True},
     source='scripts/modules/axismeld/nurbs_control.py',
     difference='Choose surface guides and optionally reuse them in this mode until a file is opened.')

_add('display.surface_origin', 'Surface Origin Curves', 'Display', 'curve.axismeld_surface_origin',
     modes=('OBJECT', 'EDIT_SURFACE'), section=('NURBS',), maya=('ToggleSurfaceOrigin',),
     undo=False, replayable=False, difference='Draw U and V origins of the selected single NURBS patch in this view.',
     source='scripts/modules/axismeld/surface_display.py')
_add('display.edge_width', 'Edge Width...', 'Display', 'view3d.axismeld_m3_edge_width',
     modes=('OBJECT', 'EDIT_MESH'), section=('Polygons',), invoke=True, undo=False,
     maya=('ChangeEdgeWidth',), replayable=False,
     source='rna_userdef.cc: ThemeView3D.edge_width',
     difference='Change the global theme edge width for all 3D views after confirmation.')
_add('display.vertex_size', 'Vertex Size...', 'Mesh Display', 'view3d.axismeld_m3_vertex_size',
     modes=('OBJECT', 'EDIT_MESH'), section=('Viewport Analysis',), invoke=True, undo=False,
     maya=('ChangeVertexSize',), replayable=False,
     source='rna_userdef.cc: ThemeView3D.vertex_size; Maya 2026 initHUDScripts.mel: setVertexSize',
     difference='Change the global theme vertex size for all 3D views after confirmation.')
_add('display.normal_length', 'Normal Display Length...', 'Mesh Display', 'view3d.axismeld_m3_normal_length',
     modes=('OBJECT', 'EDIT_MESH'), section=('Viewport Analysis',), invoke=True, undo=False,
     maya=('ChangeNormalSize',),
     difference='Change current 3D View normal overlay length only.')
for name, label, attribute, identities, difference in (
        ('vertex_dots', 'Show Vertex Dots', 'show_vertex_dots',
         ('ToggleVertices',),
         'Show vertices on edit meshes in this viewport in edge or face mode. Vertex mode always shows them.'),
        ('crease_marks', 'Show Edge and Vertex Creases', 'show_edge_crease',
         ('ToggleCreaseEdges', 'ToggleCreaseVertices'),
         'Blender Edit Mesh crease overlay controls edge and vertex creases together; Maya has separate switches.'),
        ('sharp_edges', 'Show Sharp Edge Colors', 'show_edge_sharp',
         ('TogglePolyDisplayHardEdgesColor',),
         'Color Blender explicitly marked sharp edges in Edit Mesh; does not isolate hard/soft edges or alter normals.'),
        ('face_centers', 'Show Face Centers', 'show_face_center',
         ('TogglePolygonFaceCenters',),
         'Blender face dots are visible with face selection in non-X-Ray solid shading; no Maya Object-mode dots.'),
        ('component_indices', 'Show Selected Component Indices', 'show_extra_indices',
         ('ToggleVertIDs', 'ToggleEdgeIDs', 'ToggleFaceIDs'),
         'One Blender Edit Mesh switch shows selected vertex/edge/face indices together; indices are not persistent Maya component identities.')):
    _add('display.' + name, label, 'Mesh Display', 'view3d.axismeld_m3_mesh_overlay',
         modes=('EDIT_MESH',), requires='mesh', section=('Viewport Analysis',),
         kwargs={'attribute': attribute}, undo=False, replayable=False, maya=identities,
         source=_SOURCE['Mesh Display'] + '; native rna_space.cc:5495-5583; Maya buildDisplayMenu.mel:1786-1872',
         difference=difference)
_add('display.distortion_analysis', 'Show Face Distortion Analysis', 'Mesh Display',
     'view3d.axismeld_m3_mesh_distortion', modes=('EDIT_MESH',), requires='mesh',
     section=('Viewport Analysis',), undo=False, replayable=False,
     maya=('TogglePolyNonPlanarFaceDisplay',),
     source=_SOURCE['Mesh Display'] + '; native space_view3d.py:7453-7481; Maya buildDisplayMenu.mel:1878',
     difference='Blender face-distortion analysis colors non-planarity by its native angular thresholds; '
                'not Maya binary non-planar highlighting. Uses the current scene analysis thresholds and requires non-translucent X-Ray.')
for name, operator in (('rotate', 'mesh.colors_rotate'), ('reverse', 'mesh.colors_reverse')):
    _edit('mesh.colors_' + name, name.title() + ' Face Colors', operator, category='Mesh Display',
          section=('Vertex Colors',), requires='faces',
          difference='Rotate/reverse selected face-corner color data, not UV coordinates.')
for name, label, identity, invoke in (
        ('add', 'Create Color Attribute...', 'CreateEmptySet', True),
        ('remove', 'Delete Active Color Attribute', 'DeleteCurrentSet', False),
        ('rename', 'Rename Active Color Attribute...', 'RenameCurrentSet', True),
        ('active', 'Choose Active Color Attribute...', '', True),
        ('set', 'Set Color Value...', 'PolygonApplyColor', True)):
    _add('color.attribute_' + name if name != 'set' else 'color.set_value', label, 'Mesh Display',
         'mesh.axismeld_m3_color_' + name, requires='mesh', section=('Color Attributes',),
         modes=('OBJECT', 'EDIT_MESH') if name == 'set' else ('OBJECT',),
         invoke=invoke, maya=(identity,) if identity else (),
         difference='Blender POINT/CORNER color attributes, not Maya per-instance color sets. '
                    'Management uses Object mode; Set Color affects the active object or selected Edit-domain elements.')
_add('color.attribute_editor', 'Color Set Editor', 'Mesh Display', 'wm.call_panel',
     requires='mesh', section=('Color Attributes',), undo=False, replayable=False,
     kwargs={'name': 'VIEW3D_PT_slots_color_attributes', 'keep_open': True},
     maya=('OpenColorSetEditor',), source='scripts/startup/bl_ui/space_view3d_toolbar.py',
     difference='Manage active and render colors on the selected unshared mesh. For shared data use Mesh Data Properties.')
_add('color.link_preview', 'Create One-Way Color Preview Copy...', 'Mesh Display',
     'object.axismeld_color_link_preview', requires='mesh', section=('Per Instance Sharing',),
     invoke=True, replayable=False, maya=('ShareColorInstances',),
     source='scripts/modules/axismeld/color_link.py; Maya polyColorShareInstances.mel',
     difference='Live named color on an independent geometry snapshot with matching indices. '
                'One-way viewport preview only. No shared mesh or per-instance color edits.')
_add('color.select_shared_instances', 'Select Mesh Instances Sharing the Active Color', 'Mesh Display',
     'object.select_linked', requires='mesh', section=('Per Instance Sharing',), replayable=False,
     kwargs={'type': 'OBDATA', 'extend': True}, maya=('SelectSharedColorInstances',),
     source='source/blender/editors/object/object_select.cc; Maya polyColorSelectSharedInstances.mel',
     difference='Select visible selectable objects sharing the entire mesh and its active color attribute. '
                'Separate per-instance color sets are unavailable.')
_edit('color.key_selected', 'Set Keyframe for Selected Vertex Colors...', 'anim.axismeld_vertex_keys',
      category='Mesh Display', requires='selection', section=('Color Attributes',),
      invoke=True, replayable=False, maya=('SetKeyframeForVertexColor',),
      source='scripts/modules/axismeld/vertex_keys.py',
      difference='Animate selected vertex or face-corner colors with a native node modifier and RGBA curves. '
                 'Edit base colors in Edit Mode and preview in Object Mode.')
VERTEX_PRELIGHT = frozenset({'color.prelight', 'color.prelight_options'})
VERTEX_BAKE = VERTEX_PRELIGHT | {'color.bake_set_new', 'color.bake_set_assign', 'color.bake_set_edit'}
for _options in (False, True):
    _add('color.prelight_options' if _options else 'color.prelight',
         'Vertex Prelight Options (Cycles)...' if _options else 'Vertex Prelight (Cycles)...',
         'Mesh Display', 'mesh.axismeld_vertex_prelight', requires='mesh', section=('Vertex Bake Sets',),
         invoke=True, replayable=False, kwargs={'options': _options},
         maya=('PreflightPolygonOptions' if _options else 'PreflightPolygon',),
         source='scripts/modules/axismeld/vertex_prelight.py',
         difference=('Choose options and confirm a Cycles bake to a new float color attribute. Existing colors stay.'
                     if _options else
                     'Confirm a Cycles bake to a new float color attribute without changing the render engine.'))

for _key, _action, _rtc, _label, _hint in (
        ('color.bake_set_new', 'CREATE', 'AssignNewSet', 'Create and Assign Vertex Bake Set...',
         'Create a scene bake preset and assign it to the selected mesh objects without baking.'),
        ('color.bake_set_assign', 'ASSIGN', '', 'Choose Existing Bake Set...',
         'Assign an existing scene bake preset to selected mesh objects without baking.'),
        ('color.bake_set_edit', 'EDIT', 'EditAssignedSet', 'Edit Assigned Vertex Bake Set...',
         'Edit the assigned scene bake preset without baking or replacing vertex colors.')):
    _add(_key, _label, 'Mesh Display', 'mesh.axismeld_vertex_bake_set', requires='mesh',
         section=('Vertex Bake Sets',), invoke=True, replayable=False, kwargs={'action': _action},
         maya=(_rtc,) if _rtc else (), source='scripts/modules/axismeld/vertex_bake_ui.py', difference=_hint)

_add('color.display_active', 'Display Active Vertex Colors', 'Mesh Display', 'mesh.axismeld_m3_color_display',
     modes=('OBJECT', 'EDIT_MESH'), requires='mesh', section=('Vertex Colors',), undo=False,
     replayable=False, maya=('ToggleDisplayColorsAttr',),
     difference='Toggle vertex and material colors. Turning vertex colors off restores viewport lighting.')
for _preview_key, (_value, _rtc, _label) in color_preview.CHOICES.items():
    _lighting = _preview_key in color_preview.LIGHTING
    _add(_preview_key, _label, 'Mesh Display', 'mesh.axismeld_m3_color_display',
         modes=('OBJECT', 'EDIT_MESH'), requires='mesh', undo=False, replayable=False,
         section=('Color Material Channel' if _lighting else 'Material Blend Setting',),
         maya=(_rtc,) if _rtc else (), kwargs={'command': _preview_key},
         source='scripts/modules/axismeld/color_preview.py; Maya defaultRunTimeCommands.mel',
         difference=(color_preview.EMISSION_HINT if _preview_key == 'color.lighting_emission' else
                     color_preview.STUDIO_HINT if _lighting and _value > 2 else
                     color_preview.LIGHT_HINT if _lighting else
                     color_preview.BLEND_HINT if _value else color_preview.OVERWRITE_HINT))
_add('color.attribute_convert', 'Convert Active Color Attribute...', 'Mesh Display',
     'mesh.axismeld_m3_color_convert', requires='mesh', section=('Color Attributes',),
     invoke=True, maya=('ModifyCurrentSet',),
     difference='Convert the active Blender color attribute between POINT/CORNER and FLOAT_COLOR/BYTE_COLOR; '
                'not Maya color-set representation/per-instance options.')
_add('color.paint_mode', 'Enter Vertex Paint (Blender)', 'Mesh Display', 'object.mode_set',
     requires='mesh', section=('Vertex Colors',), kwargs={'mode': 'VERTEX_PAINT'},
     undo=False, replayable=False, maya=('PaintVertexColorTool',),
     difference='Object-mode entry to Blender Vertex Paint. Leaves the supported modeling-hotbox context; '
                'paint tools/keymaps and the complete Maya painting workflow are not adapted.')
for domain in ('edge', 'face'):
    for clear in (False, True):
        _edit('display.freestyle_' + domain + ('_clear' if clear else '_mark'),
              ('Clear' if clear else 'Mark') + ' Freestyle ' + domain.title(),
              'mesh.mark_freestyle_' + domain, category='Mesh Display', section=('Data Marks',),
              requires='edges' if domain == 'edge' else 'faces', kwargs={'clear': clear})

for _options in (False, True):
    _suffix = '.options' if _options else ''
    _add('mesh.conform' + _suffix, 'Conform to Live Surface' + (' Options' if _options else ''),
         'Mesh', 'object.axismeld_mesh_conform', requires='mesh', section=('Remesh',),
         invoke=_options, replayable=False, kwargs={'show_options': _options},
         maya=('ConformPolygonOptions' if _options else 'ConformPolygon',),
         source='scripts/modules/axismeld/mesh_conform.py',
         difference='Project onto the Live surface with a dynamic Shrinkwrap modifier. The effect also applies to rendering.')
    _add('mesh.paint_reduce_weights' + _suffix, 'Paint Reduce Weights' + (' Options' if _options else ''),
         'Mesh Tools', 'object.axismeld_paint_reduce_weights', requires='mesh',
         invoke=True, replayable=False, kwargs={'show_options': _options},
         maya=('PaintReduceWeightsToolOptions' if _options else 'PaintReduceWeightsTool',),
         source='scripts/modules/axismeld/paint_reduce_weights.py',
         difference='Paint the existing Collapse vertex group on the base mesh. View reduction in Object Mode.')
    _add('mesh.paint_transfer_attributes' + _suffix,
         'Paint Data Transfer Weights (Color Attributes)' + (' Options' if _options else ''),
         'Mesh Tools', 'object.axismeld_paint_transfer_attributes', requires='mesh', invoke=True, replayable=False,
         kwargs={'show_options': _options}, maya=() if _options else ('PaintTransferAttributes',),
         source='scripts/modules/axismeld/transfer_weight_paint.py',
         difference=('Paint the existing Data Transfer color mask and open Tool Settings.' if _options else
                     'Paint the existing Data Transfer color mask. Return to Object Mode to view colors.'))

_edit('mesh.flip', 'Flip Components Across Symmetry Seam', 'mesh.axismeld_flip_mesh',
      section=('Components',), requires='vertices', replayable=False, maya=('FlipMesh',),
      source='scripts/modules/axismeld/mesh_flip.py',
      difference='Swap selected vertices and their opposite partners using one local mirror axis and topology')

for _options in (False, True):
    _edit('mesh.wedge_face' + ('.options' if _options else ''),
          'Wedge Face Options' if _options else 'Wedge Face', 'mesh.axismeld_wedge_face_options',
          category='Edit Mesh', requires='faces', invoke=True, replayable=False,
          maya=('WedgePolygonOptions' if _options else 'WedgePolygon',),
          kwargs={'show_options': _options}, source='scripts/modules/axismeld/wedge_face.py',
          difference='Pick a local pivot edge of one convex supporting quad. Outward sweep only.')

for _options in (False, True):
    _edit('mesh.bridge_faces' + ('.options' if _options else ''),
          'Bridge Faces Options' if _options else 'Bridge Faces', 'mesh.axismeld_bridge_faces_options',
          category='Edit Mesh', requires='faces', section=('Components',), invoke=_options, replayable=False,
          kwargs={'show_options': _options},
          source='scripts/modules/axismeld/bridge_faces.py',
          difference='Replace two parallel, facing convex caps with a linear bridge on one mesh.')

for _options in (False, True):
    _edit('mesh.transform_components' + ('.options' if _options else ''),
          'Transform Component Options' if _options else 'Transform Component',
          'transform.axismeld_transform_components', section=('Components',), invoke=True, replayable=False,
          maya=('MovePolygonComponent' + ('Options' if _options else ''),),
          kwargs={'show_options': _options}, source='scripts/modules/axismeld/transform_components.py',
          difference='Local offsets per vertex, edge or face. Separate edges and faces also rotate '
                     'and scale about their own pivots. No randomization or construction history.')

for _options in (False, True):
    _add('mesh.split_projected_copy' + ('.options' if _options else ''),
         'Split Mesh with Projected Curve on Copy' + (' Options...' if _options else '...'),
         'Edit Mesh', 'curve.axismeld_split_projected_copy', section=('Projected Cutting',),
         requires='two_objects', invoke=True, replayable=False, kwargs={'show_options': _options},
         maya=('SplitMeshWithProjectedCurve' + ('Options' if _options else ''),),
         source='scripts/modules/axismeld/split_projected_copy.py; '
                'source/blender/editors/mesh/editmesh_knife_project.cc',
         difference='Knife Project from the captured view onto an independent wire copy. '
                    'Geometry only, no detachment, tolerance or Maya history.')

SPECS = tuple(_specs)
del _specs

# Tool options share the "tool.mesh_" prefix but open a dialog. They do not
# have a tool name or a checked state. Index only actual workspace switches.
MESH_TOOL_IDS = {
    spec.id: dict(spec.calls[0].kwargs)['name']
    for spec in SPECS
    if spec.id.startswith('tool.mesh_') and len(spec.calls) == 1 and
    spec.calls[0].operator == 'wm.tool_set_by_id'
}
