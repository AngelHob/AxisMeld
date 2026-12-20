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
ACTIONS = {key: dict(label=title, category='MASH', section=() if key in CREATE_KEYS or key == EDIT else ('Utilities',),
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
