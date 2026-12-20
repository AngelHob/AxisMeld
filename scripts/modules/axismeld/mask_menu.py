# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Radial component and polygon picking menus, independent of the host."""

_COMPONENT = 'tools.component_mask'
_POLYGON = 'tools.polygon_mask'

COMPONENT = 'tool.component_mask'
POLYGON = 'tool.polygon_mask'
TOOLS = {COMPONENT: _COMPONENT, POLYGON: _POLYGON}
DOMAINS = {'selection.mask_vertices': 'VERT', 'selection.mask_edges': 'EDGE', 'selection.mask_faces': 'FACE'}

POINTS = 'selection.mask_points'
LINES = 'selection.mask_lines'
PARAMETERS = 'selection.mask_parameters'
LATTICE = 'selection.mask_lattice'
PARTICLES = 'selection.mask_particle_keys'
CAGE = 'selection.mask_cage_points'
PIVOT = 'selection.mask_shared_pivot'
ROTATE = 'selection.mask_rotate_pivot'
SCALE = 'selection.mask_scale_pivot'
PIVOT_TARGETS = {PIVOT: 'SHARED', ROTATE: 'ROTATE', SCALE: 'SCALE'}
JOINTS = 'selection.mask_joint_points'
AXES = 'selection.mask_bone_axes'
MISC = 'selection.mask_misc'
MISC_PICK = 'Pick Armatures and Image Empties (Object Mode)'
MISC_IGNORE = 'Ignore Armatures and Image Empties (Object Mode)'
TRIM = 'selection.mask_trim'
SPRINGS = 'selection.mask_springs'
IMAGES = 'selection.mask_image_planes'
HANDLES = 'selection.mask_selection_handles'
PICK_FIELDS = {
    SPRINGS: ('axismeld_pick_spring_empties', 'Pick Spring Empties', 'Ignore Spring Empties'),
    IMAGES: ('axismeld_pick_image_empties', 'Pick Image Empties', 'Ignore Image Empties'),
    HANDLES: ('axismeld_pick_selection_handles', 'Pick Selection Handles', 'Ignore Selection Handles'),
}
COMMANDS = frozenset((*DOMAINS, POINTS, LINES, LATTICE, PARAMETERS, PARTICLES, CAGE, *PIVOT_TARGETS,
                      JOINTS, AXES, MISC, TRIM, *PICK_FIELDS))

ROWS = {
    _COMPONENT + '.points.all': POINTS,
    _COMPONENT + '.points.lattice': LATTICE,
    _COMPONENT + '.points.particles': PARTICLES,
    _COMPONENT + '.points.subdiv': CAGE,
    _COMPONENT + '.pivots.all': PIVOT,
    _COMPONENT + '.pivots.rotate': ROTATE,
    _COMPONENT + '.pivots.scale': SCALE,
    _COMPONENT + '.pivots.joint': JOINTS,
    _COMPONENT + '.misc.all': MISC,
    _COMPONENT + '.misc.axes': AXES,
    _COMPONENT + '.lines.all': LINES,
    _COMPONENT + '.lines.springs': SPRINGS,
    _COMPONENT + '.lines.trim': TRIM,
    _POLYGON + '.vertices': 'selection.mask_vertices',
    _POLYGON + '.edges': 'selection.mask_edges',
    _POLYGON + '.faces': 'selection.mask_faces',
    _COMPONENT + '.points.vertices': 'selection.mask_vertices',
    _COMPONENT + '.lines.edges': 'selection.mask_edges',
    _COMPONENT + '.faces': 'selection.mask_faces',
    _COMPONENT + '.points.cvs': 'selection.control_points',
    _COMPONENT + '.parameters.all': PARAMETERS,
    _COMPONENT + '.parameters.edit': 'selection.edit_point',
    _COMPONENT + '.parameters.curve': 'selection.curve_point',
    _COMPONENT + '.parameters.surface': 'selection.surface_point',
    _COMPONENT + '.lines.isoparms': 'selection.isoparm',
    _COMPONENT + '.hulls': 'selection.surface_hull',
    _COMPONENT + '.misc.images': IMAGES,
    _COMPONENT + '.handles': HANDLES,
}

_SUBDIV = 'Subdivision previews have no separate component domain'

# The optional fourth field explains why a reference slot cannot dispatch.
_RINGS = {
    _COMPONENT: (
        ('points', 'N', 'Points'),
        ('parameters', 'NE', 'Parameter Points'),
        ('lines', 'E', 'Lines'),
        ('faces', 'SE', 'Polygon Faces'),
        ('hulls', 'S', 'Hulls'),
        ('pivots', 'SW', 'Pivots'),
        ('handles', 'W', 'Pick Selection Handles'),
        ('misc', 'NW', 'Miscellaneous'),
    ),
    _COMPONENT + '.points': (
        ('all', 'N', 'Points (Current Type)'),
        ('cvs', 'E', 'Edit CVs / Lattice Points'),
        ('vertices', 'SE', 'Polygon Vertices'),
        ('lattice', 'S', 'Edit and Show Lattice Points'),
        ('particles', 'W', 'Edit Legacy Hair Points'),
        ('subdiv', 'SW', 'Subdivision Cage Points'),
    ),
    _COMPONENT + '.parameters': (
        ('all', 'NE', 'All Parameter Points (Current NURBS)…'),
        ('edit', 'E', 'Pick Curve Edit Points…'),
        ('curve', 'S', 'Pick Curve Points…'),
        ('surface', 'W', 'Pick Surface Points…'),
        ('subdiv', 'SW', 'Subdivision Mesh UVs', _SUBDIV),
    ),
    _COMPONENT + '.lines': (
        ('all', 'E', 'Mesh Edges (Keep Selection)'),
        ('edges', 'S', 'Polygon Edges'),
        ('isoparms', 'W', 'Pick Surface Isoparms…'),
        ('trim', 'N', 'Select Trim Copy Boundary'),
        ('springs', 'SE', 'Pick Spring Empties'),
    ),
    _COMPONENT + '.pivots': (
        ('all', 'SW', 'Edit Shared Pivot'),
        ('rotate', 'NW', 'Edit Rotation Pivot'),
        ('scale', 'NE', 'Edit Scale Pivot'),
        ('joint', 'SE', 'Select Bone Endpoints'),
    ),
    _COMPONENT + '.misc': (
        ('all', 'NW', MISC_PICK),
        ('axes', 'E', 'Show Local Bone Axes'),
        ('images', 'S', 'Pick Image Empties'),
    ),
    _POLYGON: (
        ('vertices', 'N', 'Vertices'),
        ('edges', 'E', 'Edges'),
        ('faces', 'S', 'Faces'),
        ('uvs', 'W', 'UVs', 'UV selection is unavailable in this 3D marking menu'),
    ),
}


_ROOT = 'internal.marking'
_PLACEMENT = {
    parent + '.' + suffix: (parent, direction)
    for parent, items in _RINGS.items() for suffix, direction, *_rest in items
}
_PLACEMENT.update({root: (_ROOT, None) for root in TOOLS.values()})


def slots():
    """Canonical radial rows shared with the native menu parser."""
    for key, (parent, direction) in _PLACEMENT.items():
        kind = 'menu' if key in _RINGS else 'command' if key in ROWS else 'disabled'
        yield key, parent, direction or '', kind, ROWS.get(key, ''), len(_RINGS.get(key, ()))


def valid_slot(item, parent):
    identifier = item['id']
    if identifier not in _PLACEMENT:
        return (parent not in _RINGS and item['command'] not in COMMANDS and
                not identifier.startswith((_COMPONENT + '.', _POLYGON + '.')))
    if ((parent, item.get('direction')) != _PLACEMENT[identifier] or
            item.get('indicator') or item.get('value')):
        return False
    if identifier in _RINGS:
        return (item['kind'] == 'menu' and item.get('presentation') == 'radial' and
                len(item['children']) == len(_RINGS[identifier]))
    if item['children']:
        return False
    if identifier in ROWS:
        return item['kind'] == 'command' and item['command'] == ROWS[identifier]
    return item['kind'] == 'disabled' and not item['enabled']


def menus(node):
    def ring(identifier, label, direction=None):
        children = []
        for suffix, slot, title, *reason in _RINGS[identifier]:
            key = identifier + '.' + suffix
            if key in _RINGS:
                item = ring(key, title, slot)
            elif reason:
                item = node(key, 'disabled', title, direction=slot, enabled=False, reason=reason[0])
            else:
                item = node(key, 'command', title, direction=slot, command=ROWS[key])
            children.append(item)
        return node(identifier, 'menu', label, direction=direction, children=children, presentation='radial')

    return [ring(_COMPONENT, 'Component Mask'), ring(_POLYGON, 'Polygon Mask')]
