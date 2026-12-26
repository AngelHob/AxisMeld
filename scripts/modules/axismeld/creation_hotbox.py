# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Maya empty-context primitive directions and bounded native creation adapters."""
from .polygon_display_keys import POLYGON_ROWS, POLYGON_HINT, RESET_HINT, RESET

CREATE_ROOT = 'context.create'
CREATE_HOTBOX = 'context.create_hotbox'
CREATE_MENU = 'context.create_menu'
INTERACTIVE = 'mesh.primitive_interactive'
EXIT_AFTER = 'mesh.primitive_exit'
PLANE = 'mesh.create_plane'
TORUS = 'mesh.create_torus'
# Native gesture base, never an alternative primitive to construct on older hosts.
POLYGON_GESTURES = {
    'DISC': 'CUBE',
    'PYRAMID': 'CONE',
    'PRISM': 'CYLINDER',
    'SOCCER_BALL': 'SPHERE_UV',
    'PLATONIC': 'SPHERE_UV',
    'PIPE': 'CYLINDER',
    'HELIX': 'CYLINDER',
}
PLACEMENT = {
    **{'mesh.create_' + shape.lower(): (shape, None) for shape in POLYGON_GESTURES},
    TORUS: ('TORUS', None),
    PLANE: ('PLANE', None),  # Modal placement only, never activate the cube tool.
    'mesh.create_cube': ('CUBE', 'builtin.primitive_cube_add'),
    'mesh.create_cylinder': ('CYLINDER', 'builtin.primitive_cylinder_add'),
    'mesh.create_cone': ('CONE', 'builtin.primitive_cone_add'),
    'mesh.create_sphere': ('SPHERE_UV', 'builtin.primitive_uv_sphere_add'),
}
PLACEMENT_HINT = 'Drag to place supported polygon primitives. Options and unsupported shapes still use the 3D Cursor.'
EXIT_HINT = 'End placement after one primitive. Otherwise continue placing primitives until you exit or switch tools.'
CREATE_WORKFLOW_ROWS = {
    CREATE_MENU + '.interactive_creation': INTERACTIVE,
    CREATE_MENU + '.exit_on_completion': EXIT_AFTER,
}
CREATE_MENU_COMMANDS = {
    CREATE_MENU + '.polygon_display_all.texture_border_edges': 'mapping.all.texture_border',
    **CREATE_WORKFLOW_ROWS,
    CREATE_MENU + '.platonic': 'mesh.create_platonic',
    CREATE_MENU + '.pyramid': 'mesh.create_pyramid',
    CREATE_MENU + '.prism': 'mesh.create_prism',
    **{CREATE_MENU + '.' + kind: 'mesh.create_' + kind for kind in (
        'pipe', 'helix', 'gear', 'soccer_ball', 'super_ellipse', 'spherical_harmonics', 'ultra_shape')},
    CREATE_MENU + '.svg': 'file.import_svg',
    CREATE_MENU + '.type': 'object.create_text',
    CREATE_MENU + '.quad_draw': 'tool.empty_poly_build',
    **{CREATE_MENU + '.polygon_display_all.' + name: key for name, key in POLYGON_ROWS.items()},
    CREATE_MENU + '.polygon_display_all.backface_culling_on': 'display.backface_culling_on',
    CREATE_MENU + '.polygon_display_all.backface_culling_off': 'display.backface_culling_off',
}
CREATE_WORKFLOW_INDICATORS = frozenset(CREATE_WORKFLOW_ROWS)

# Keep native dimensions and tessellation; only Disc needs an explicit filled topology.
# Torus has no enter_editmode RNA property and retains Blender's preference behavior.
PRIMITIVES = (
    ('disc', 'Disc', 'NE', 'primitive_circle_add', {'fill_type': 'NGON', 'enter_editmode': False}),
    ('sphere', 'Sphere', 'E', 'primitive_uv_sphere_add', {'enter_editmode': False}),
    ('torus', 'Torus', 'SE', 'primitive_torus_add', {}),
    ('cube', 'Cube', 'S', 'primitive_cube_add', {'enter_editmode': False}),
    ('cone', 'Cone', 'SW', 'primitive_cone_add', {'enter_editmode': False}),
    ('cylinder', 'Cylinder', 'W', 'primitive_cylinder_add', {'enter_editmode': False}),
    ('plane', 'Plane', 'NW', 'primitive_plane_add', {'enter_editmode': False}),
)
CREATE_OPERATORS = {'mesh.create_' + name: (operator, properties)
                    for name, _label, _direction, operator, properties in PRIMITIVES}
CREATE_COMMANDS = frozenset(CREATE_OPERATORS)


POLYGON_OPTIONS = {key: key + '.options' for key in (
    'mesh.create_pipe', 'mesh.create_helix', 'mesh.create_gear', 'mesh.create_soccer_ball', 'mesh.create_sphere',
    'mesh.create_cube', 'mesh.create_plane', 'mesh.create_cylinder', 'mesh.create_cone', 'mesh.create_torus',
    'mesh.create_spherical_harmonics', 'mesh.create_ultra_shape',
    'mesh.create_super_ellipse', 'mesh.create_disc', 'mesh.create_pyramid', 'mesh.create_prism', 'mesh.create_platonic')}
POLYGON_HINT = 'Set dimensions before creating a polygon primitive at the 3D Cursor.'


def polygon_option(reference, command):
    key = POLYGON_OPTIONS.get(command)
    if not key:
        return None
    suffix = command.removeprefix('mesh.create_')
    item = {'disc': 'polygon_disc', 'platonic': 'platonic_solid'}.get(suffix, suffix)
    row = 'maya.common.create.polygon_primitives.' + item
    rtc = 'CreatePolygon' + suffix.title().replace('_', '')
    options = reference.get('options') or {}
    if (reference.get('id') == row and reference.get('maya_command') == rtc and
            options.get('id') == row + '.options' and options.get('maya_command') == rtc + 'Options'):
        return key
    return None


def creation_menu(node):
    def options(suffix):
        if suffix == 'polygon':
            return (node(CREATE_ROOT + '.polygon.options', 'command', 'Options',
                         command='mesh.create_polygon.options',
                         reason='Select the drawing plane, corner projection and face direction'),)
        key = POLYGON_OPTIONS.get('mesh.create_' + suffix)
        if key:
            return (node(CREATE_ROOT + '.' + suffix + '.options', 'command', 'Options',
                         command=key, reason=POLYGON_HINT),)
        return (node(CREATE_ROOT + '.' + suffix + '.options', 'disabled', 'Options', enabled=False,
                     reason='M2c-P02.' + suffix + ': Read-only creation parameters not implemented'),)
    children = [node(CREATE_ROOT + '.polygon', 'command', 'Create Polygon Tool', command='mesh.create_polygon',
                     reason='Click to place corners. Alt-drag to navigate. Right-click or Enter to create, Esc to cancel.',
                     direction='N', children=options('polygon'))]
    children.extend(node(CREATE_ROOT + '.' + name, 'command', label,
                         command='mesh.create_' + name, direction=direction, children=options(name))
                    for name, label, direction, _operator, _properties in PRIMITIVES)
    return node(CREATE_ROOT, 'menu', 'Polygon Primitives', children=children, presentation='radial')


def creation_companion(node):
    """The screenshot's 16 rows; absent Maya algorithms stay visible and disabled."""
    def row(suffix, label, *, options=False, reason=''):
        identifier = CREATE_MENU + '.' + suffix
        command = CREATE_MENU_COMMANDS.get(identifier, '')
        if command in POLYGON_ROWS.values():
            reason = RESET_HINT if command == RESET else POLYGON_HINT
        children = ()
        if options and command == 'tool.empty_poly_build':
            children = (node(identifier + '.options', 'command', 'Options', command=command + '.options',
                             reason='Start Quad Draw on a new empty mesh and show Tool Settings'),)
        elif options and command in POLYGON_OPTIONS:
            children = (node(identifier + '.options', 'command', 'Options',
                             command=POLYGON_OPTIONS[command], reason=POLYGON_HINT),)
        elif options:
            children = (node(identifier + '.options', 'disabled', 'Options', enabled=False,
                             reason='M2c-P02.' + suffix + ': Read-only parameters not implemented'),)
        return node(identifier, 'command' if command else 'disabled', label,
                    command=command, enabled=bool(command), children=children,
                    reason=reason or 'M2c-P03.' + suffix + ': Maya creation workflow not implemented')

    def sep(suffix):
        return node(CREATE_MENU + '.separator_' + suffix, 'separator', '', enabled=False)

    def workflow(suffix, label, checked):
        result = row(suffix, label, reason=EXIT_HINT if checked else PLACEMENT_HINT)
        result.update(indicator='checkbox', checked=checked)
        return result

    display = node(CREATE_MENU + '.polygon_display_all', 'menu', 'Polygon Display All',
                   presentation='list', children=(
        row('polygon_display_all.backface_culling_on', 'Backface Culling on for All Polys',
            reason='Set current viewport backface culling on; not Maya global polygon display'),
        row('polygon_display_all.backface_culling_off', 'Backface Culling off for All Polys',
            reason='Set current viewport backface culling off; not Maya global polygon display'),
        sep('display_culling'),
        row('polygon_display_all.border_edges', 'Toggle All Geometry Border Edges'),
        row('polygon_display_all.texture_border_edges', 'Toggle All Texture Border Edges',
            reason='Toggle UV borders of all visible meshes'),
        sep('display_borders'),
        row('polygon_display_all.face_normals', 'Toggle All Face Normals'),
        row('polygon_display_all.vertex_normals', 'Toggle All Vertex Normals'),
        sep('display_normals'),
        row('polygon_display_all.face_centers', 'Toggle All Face Centers'),
        row('polygon_display_all.hidden_triangles', 'Toggle All Hidden Triangles'),
        row('polygon_display_all.vertices', 'Toggle All Vertices'),
        sep('display_vertices'),
        row('polygon_display_all.reset', 'Reset Display for All Polys'),
    ))
    return node(CREATE_MENU, 'menu', 'Polygon Primitives', presentation='list', children=(
        row('platonic', 'Platonic Solid', options=True,
            reason='Create a regular dodecahedron at the 3D Cursor. Choose one of four regular solids in Options.'),
        row('pyramid', 'Pyramid', options=True,
            reason='Native four-sided cone at the 3D Cursor; Blender dimensions and topology'),
        row('prism', 'Prism', options=True,
            reason='Native triangular prism at the 3D Cursor; Blender dimensions and topology'),
        row('pipe', 'Pipe', options=True,
            reason='Closed hollow cylinder at the 3D Cursor. Adjust wall thickness and radius in Adjust Last Operation.'),
        row('helix', 'Helix', options=True,
            reason='Capped polygon coil at the 3D Cursor. Keep the pitch larger than the wire diameter.'),
        row('gear', 'Gear', options=True,
            reason='Straight polygon teeth with a central bore at the 3D Cursor. For modeling only.'),
        row('soccer_ball', 'Soccer Ball', options=True,
            reason='Truncated icosahedron with 12 pentagons and 20 hexagons at the 3D Cursor.'), sep('solids'),
        row('super_ellipse', 'Super Ellipse', options=True,
            reason='Closed superellipsoid with mirrored or independent profile exponents.'),
        row('spherical_harmonics', 'Spherical Harmonics (Four Waves)', options=True,
            reason='Four-wave approximation on a closed sphere.'),
        row('ultra_shape', 'Ultra Shape (Superformula)', options=True,
            reason='Superformula approximation with two profile controls.'),
        row('type', 'Type', reason='Native Blender Text at the 3D Cursor; no Maya Type construction network'),
        row('svg', 'Import SVG…', reason='Use the registered SVG curve importer or Grease Pencil file selector'),
        row('quad_draw', 'Quad Draw Tool', options=True,
            reason='Start Quad Draw on a new empty mesh'),
        sep('tools'), workflow('interactive_creation', 'Interactive Creation', False),
        workflow('exit_on_completion', 'Exit On Completion', True), sep('workflow'), display,
    ))
