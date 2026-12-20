# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Bindings for the Animation and FX distribution menu, shared by both menu sets."""

CREATE = 'mash.create_network'
EDIT = 'mash.editor'
OUTPUT = 'mash.switch_output'
PIVOT = 'mash.create_pivot'
CREATE_KEYS = frozenset({CREATE, CREATE + '.options'})
EDIT_KEYS = frozenset({EDIT, OUTPUT, PIVOT})
_ROOT = 'maya.menubar.mash.'
_UTIL = _ROOT + 'utilities.'
ROWS = {
    (_UTIL + 'connect_mash_to_type_svg', 'ConnectMashToVector'): 'mash.connect_type_svg',
    (_UTIL + 'add_trails_to_particles', 'AddTrailsToParticles'): 'mash.distribution_trails',
    (_ROOT + 'dynamics.add_shell_dynamics', 'AddShellDynamics'): 'mash.shell_dynamics',
    (_ROOT + 'dynamics.assign_solver', 'AssignMashBulletSolver'): 'mash.assign_solver',
    (_ROOT + 'dynamics.add_solver', 'AddMashBulletSolver'): 'mash.add_solver',
    (_UTIL + 'create_mash_deformer', 'AddMashDeformer'): 'mash.deform_points',
    (_UTIL + 'create_mash_blend_deformer', 'AddMashBlendDeformer'): 'mash.blend_mesh',
    (_UTIL + 'cache_mash_network', 'CacheMashNetwork'): 'mash.cache_network',
    (_ROOT + 'create_mash_network', 'CreateMashNetwork'): CREATE,
    (_ROOT + 'mash_editor', 'OpenMashEditor'): EDIT,
    (_UTIL + 'switch_mash_geometry_type', 'SwitchMashGeometryType'): OUTPUT,
    (_UTIL + 'create_instancer_pivot', 'CreateInstancerPivot'): PIVOT,
    (_UTIL + 'bake_instancer_to_objects', 'BakeInstancerToGeometry'): 'mash.bake_instancer',
    (_UTIL + 'create_mesh_from_mash_points', 'CreateMeshFromMashPoints'): 'mash.mesh_from_points',
    (_UTIL + 'set_up_nparticles_with_an_initial_state_from_mash', 'BakeMashToParticles'): 'mash.point_cloud_from_points',
    (_UTIL + 'use_nparticles_to_distribute_mash_points', 'ConnectMashToParticles'): 'mash.distribute_on_points',
}
OPTION_ROWS = {CREATE + '.options': _ROOT + 'create_mash_network.options'}
_DETAILS = {
    'mash.connect_type_svg': ('Drive Text / Curve Mesh Islands from Distribution…', 'FONT_DATA',
                      'Create a linked mesh copy. Match connected islands to distribution positions one to one, not to letters'),
    'mash.distribution_trails': ('Distribution Point Trails to Curve Copy…', 'CURVE_DATA',
                      'Sample stable distribution points back from the current frame into a static world-space curve. Skip stationary points'),
    'mash.assign_solver': ('Distribution Bodies with Copied Solver Settings…', 'RIGID_BODY',
                      'Copy four current Bullet settings from another local scene to a new single-shell distribution scene'),
    'mash.shell_dynamics': ('Single-Shell Distribution Bodies in New Scene…', 'RIGID_BODY',
                      'Copy up to 128 single-shell instances as active convex hull rigid bodies in a new scene without materials or ground'),
    'mash.add_solver': ('Add Empty Rigid Body World…', 'WORLD',
                      'Add an empty rigid body world in the current scene. Keep existing objects unchanged'),
    'mash.deform_points': ('Distribution Points to Shape Key Copy…', 'SHAPEKEY_DATA',
                      'Map current distribution point positions by index to a static mesh copy with matching vertex count'),
    'mash.blend_mesh': ('Mesh Blend Shape Key Copy…', 'MOD_MESHDEFORM',
                      'Blend the local vertex positions of two matching meshes on a copy of the active base'),
    'mash.cache_network': ('Cache Distribution to PC2…', 'MOD_MESHDEFORM',
                      'Write local distribution point positions or realized mesh vertices to a new PC2. No rotation or scale channels. Cannot reconstruct the network'),
    CREATE: ('Create Instance Distribution…', 'MOD_INSTANCE',
             'Start a row of five live mesh instances. Keep the prototype and its selection'),
    CREATE + '.options': ('Instance Distribution Options', 'PREFERENCES',
                          'Choose rows, columns, spacing and an output type for the new node group'),
    EDIT: ('Instance Distribution Editor', 'GEOMETRY_NODES',
           'Edit the layout directly on the selected distribution modifier'),
    OUTPUT: ('Switch Distribution Output…', 'RESTRICT_INSTANCED_OFF',
             'Switch between instances, realized mesh and loose mesh vertices'),
    PIVOT: ('Create Distribution Pivot…', 'PIVOT_MEDIAN',
            'Parent a free distribution root to a new Empty at the grid center or 3D cursor'),
    'mash.bake_instancer': ('Bake Distribution to Mesh Objects…', 'OUTLINER_OB_GROUP_INSTANCE',
                            'Copy the current instances to separate mesh objects without changing the distribution'),
    'mash.mesh_from_points': ('Distribution Points to Mesh Vertices…', 'MESH_GRID',
                              'Copy the current layout to loose vertices in a new mesh'),
    'mash.point_cloud_from_points': ('Distribution Points to Static Point Cloud…', 'POINTCLOUD_DATA',
                                     'Copy the current layout into a point cloud without a simulation'),
    'mash.distribute_on_points': ('Instance Mesh on Point Cloud…', 'MOD_PARTICLE_INSTANCE',
                                  'Create live mesh instances at the positions of the selected point cloud'),
}
def _section(key):
    if key in CREATE_KEYS or key == EDIT:
        return ()
    return ('Dynamics',) if key in {'mash.shell_dynamics', 'mash.add_solver', 'mash.assign_solver'} else ('Utilities',)


ACTIONS = {key: dict(label=title, category='MASH', section=_section(key),
                     icon=icon, reason=description)
           for key, (title, icon, description) in _DETAILS.items()}


def option(reference, key):
    child = reference.get('options') or {}
    if (key == CREATE and reference.get('kind') == 'item' and not reference.get('children') and
            child.get('kind') == 'item' and not child.get('children') and
            child.get('id') == OPTION_ROWS[CREATE + '.options'] and
            child.get('maya_command') == 'CreateMashNetworkOptions'):
        return CREATE + '.options'
    return None
