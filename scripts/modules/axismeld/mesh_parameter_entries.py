# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One fixed set of editable parameter cells for the menu bar, Space and Shift-RMB."""
from typing import NamedTuple


class Parameters(NamedTuple):
    title: str
    operator: str
    requires: str
    fields: tuple
    row: str = ''
    maya: str = ''
    option_maya: str | None = None


# Only the listed properties can be submitted. No saved profile supplies an executable path.
_BEVEL = ('width', 'segments', 'profile', 'clamp_overlap', 'harden_normals')
ENTRIES = {
    'mesh.bevel_edges': Parameters('Bevel Edge Options', 'bevel', 'edges', _BEVEL, 'bevel', 'BevelPolygon'),
    'mesh.bevel_vertices': Parameters('Chamfer Vertex Options', 'bevel', 'vertices',
                                      _BEVEL, 'chamfer_vertices', 'ChamferVertex'),
    'mesh.merge_border_edges': Parameters('Merge Border Edges Options', 'axismeld_merge_border_edges',
                                          'two_edges', ('border_limit', 'world_space')),
    'mesh.merge_distance': Parameters('Merge by Distance Options', 'remove_doubles', 'two_vertices',
                                      ('threshold', 'use_centroid'), 'merge', 'PolyMerge'),
    'mesh.average_vertices': Parameters('Average Vertices Options', 'vertices_smooth', 'vertices',
                                        ('average_factor', 'repeat', 'xaxis', 'yaxis', 'zaxis'),
                                        'average_vertices', 'AverageVertex', ''),
    'mesh.poke_faces': Parameters('Poke Face Options', 'poke', 'faces',
                                  ('center_mode', 'offset', 'use_relative_offset'), 'poke', 'PokePolygon'),
    'mesh.edge_flow': Parameters('Relax Edge Loop Options', 'relax_edge_loops', 'two_edges',
                                 ('iterations', 'even_spacing'), 'edit_edge_flow', 'PolyEditEdgeFlow'),
    'mesh.circularize': Parameters('Circularize Options', 'circularize', 'two_vertices',
                                   ('factor', 'fit_method', 'angle', 'use_custom_radius', 'custom_radius'),
                                   'circularize', 'PolyCircularize'),
    'mesh.subdivide': Parameters('Add Divisions Options', 'subdivide', 'edges',
                                 ('number_cuts', 'smoothness'), 'add_divisions', 'SubdividePolygon'),
    'mesh.bridge': Parameters('Bridge Edge Loops Options', 'bridge_edge_loops', 'two_edges',
                             ('bridge_cuts', 'twist_offset', 'bridge_smoothness'),
                             'bridge', 'BridgeOrFill', 'BridgeEdgeOptions'),
    'mesh.quadrangulate': Parameters('Quadrangulate Options', 'tris_convert_to_quads', 'faces',
                                     ('face_threshold', 'shape_threshold', 'materials', 'sharp', 'seam', 'uvs'),
                                     'quadrangulate', 'Quadrangulate'),
    # The corresponding top-level Maya commands use object modifiers. These two are
    # attached to the component versions only, so they must not hijack those options.
    'mesh.smooth_subdivide': Parameters('Smooth Selected Faces Options', 'subdivide', 'edges',
                                        ('number_cuts', 'smoothness')),
    'mesh.unsubdivide': Parameters('Un-Subdivide Options', 'unsubdivide', 'edges', ('iterations',)),
    'mesh.reduce': Parameters('Reduce Selected Faces Options', 'decimate', 'faces', ('ratio',)),
}
ALIASES = {'average_factor': 'factor', 'width': 'offset', 'bridge_cuts': 'number_cuts', 'bridge_smoothness': 'smoothness'}


def option_identity(entry):
    if entry.option_maya is not None:
        return entry.option_maya
    return entry.maya + 'Options' if entry.maya else ''


def resolve(root, reference, command):
    entry = ENTRIES.get(command)
    if not entry or not entry.row:
        return None
    category = 'modeling.mesh' if command == 'mesh.quadrangulate' else 'modeling.edit_mesh'
    row = 'maya.' + category + '.' + entry.row
    option = reference.get('options') or {}
    if (root == category and reference.get('id') == row and reference.get('maya_command') == entry.maya and
            option.get('id') == row + '.options' and option.get('maya_command') == option_identity(entry)):
        return command + '.options'
    return None
