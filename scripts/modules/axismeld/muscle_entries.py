# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native proxies and rig helpers for the captured dynamic Muscle menu. No host imports."""

from .modeling_schema import op

ROOT = 'maya.modeling.deform.muscle'
_DETAILS = (
    ('skin_setup.safe_delete_history', 'deform.freeze_muscle_copy',
     'muscle_history', 'FILE_BACKUP', 'Make Static Skin Copy…',
     'Copy the current deformed viewport shape into a static mesh and keep the original binding'),
    ('skin_setup.auto_fix_deleted_missing_muscles', 'deform.clear_missing_muscles',
     'muscle_history', 'LIBRARY_DATA_BROKEN', 'Clear Missing Surface Drivers…',
     'Remove dedicated Surface Deform modifiers with missing targets only on the selected skin copies'),
    ('skin_setup.disconnect_all_muscle_objects', 'deform.disconnect_muscle_batch',
     'muscle_history', 'UNLINKED', 'Unbind Selected Skin Copies…',
     'Review all selected skin copies and remove their dedicated bindings in one step'),
    ('simple_muscles.apply_muscle_stretch_deformer', 'deform.apply_muscle_stretch',
     'muscle_stretch', 'CON_STRETCHTO', 'Create Two-End Stretch Lattice Copy…',
     'Use two Empty controls and Stretch To to deform an independent lattice copy'),
    ('simple_muscles.set_muscle_parameters', 'deform.set_muscle_parameters',
     'muscle_stretch', 'PROPERTIES', 'Stretch Copy Parameters…',
     'Adjust the native rest length, cross-section volume compensation and bulge of the selected stretch copy'),
    ('selection.select_connected_muscleobjects_from_selected_musclesystems', 'deform.select_muscle_drivers',
     'muscle_selection', 'SELECT_INTERSECT', 'Select Connected Surface Drivers',
     'From selected bound skin copies select their visible Surface Deform targets'),
    ('selection.select_connected_musclesystems_from_selected_muscleobjects', 'deform.select_muscle_skins',
     'muscle_selection', 'SELECT_EXTEND', 'Select Connected Skin Copies',
     'Select all visible managed skin copies bound to the selected drivers in this view'),
    ('muscles_bones.convert_surface_to_muscle_bone', 'deform.surface_muscle_proxy',
     'muscle_bind', 'SURFACE_DATA', 'Make Wire Surface Driver Copy…',
     'Copy a static mesh into an editable wireframe surface driver without modifying the source'),
    ('skin_setup.apply_muscle_system_skin_deformer', 'deform.muscle_skin_copy',
     'muscle_bind', 'MOD_SKIN', 'Make Skin Copy for Surface Binding…',
     'Prepare a separate static mesh copy to bind later to a surface driver'),
    ('muscle_objects.connect_selected_muscle_objects', 'deform.connect_muscle_proxy',
     'muscle_bind', 'MOD_MESHDEFORM', 'Bind Skin Copy to Surface Driver…',
     'Select one driver and make the skin copy active to bind with Surface Deform'),
    ('muscle_objects.disconnect_selected_muscle_objects', 'deform.disconnect_muscle_proxy',
     'muscle_bind', 'MOD_EDGESPLIT', 'Unbind Managed Skin Copy…',
     'Remove only the dedicated Surface Deform modifier on the selected skin copy'),
    ('self_multi_collision.rig_selection_for_keepout', 'deform.rig_keepout',
     'muscle_keepout', 'CON_LOCLIKE', 'Create Keep-Out Follower Point…',
     'Create an Empty that follows the object origin while leaving the object and its hierarchy untouched'),
    ('self_multi_collision.connect_muscles_to_keepout', 'deform.connect_keepout',
     'muscle_keepout', 'CON_SHRINKWRAP', 'Keep Follower Outside One Capsule…',
     'Push the follower point out of one closed capsule without moving the original object'),
    ('self_multi_collision.disconnect_muscles_from_keepout', 'deform.disconnect_keepout',
     'muscle_keepout', 'CON_CLAMPTO', 'Disconnect Capsule and Keep Following…',
     'Remove only the capsule constraint on the follower and preserve its Copy Location constraint'),
    ('muscles_bones.make_capsule', 'deform.make_capsule',
     'muscle_capsule', 'MESH_CAPSULE', 'Create Capsule Proxy…',
     'Create a non-rendering capsule with adjustable radius and length at the cursor'),
    ('muscles_bones.make_capsule_with_end_locator', 'deform.make_capsule_with_end',
     'muscle_capsule', 'EMPTY_SINGLE_ARROW', 'Create Capsule Proxy with End Empty…',
     'Control the capsule length and direction with an independent Empty'),
    ('muscles_bones.add_end_locator_to_capsule', 'deform.add_capsule_end',
     'muscle_capsule', 'OUTLINER_OB_EMPTY', 'Add End Empty to Capsule Proxy…',
     'Add an Empty to control the end of the selected capsule proxy'),
    ('muscles_bones.generate_polygon_cylinders_from_capsules', 'deform.capsule_cylinders',
     'muscle_capsule', 'MESH_CYLINDER', 'Create Static Cylinders from Capsule Proxies…',
     'Create non-rendering cylinder copies spanning the full height of the selected capsules'),
    ('bonus_rigging.create_muscle_spline', 'deform.create_muscle_spline',
     'muscle_spline', 'CURVE_NCURVE', 'Create Spline with Empty Controls…',
     'Create a NURBS curve with an independent Empty controlling each point'),
    ('simple_muscles.apply_muscle_spline_deformer', 'deform.apply_muscle_spline',
     'muscle_spline', 'MOD_LATTICE', 'Create Spline-Controlled Lattice Copy…',
     'Create a mesh copy with a lattice and a spline sharing the same controls'),
    ('simple_muscles.reset_base_pose_for_muscle_spline_deformer', 'deform.reset_muscle_spline',
     'muscle_spline', 'OUTLINER_DATA_LATTICE', 'Rebind Lattice Copy at Current Controls…',
     'Rebind only the lattice hooks of the generated copy to the current controls'),
    ('bonus_rigging.surface_attach', 'deform.surface_attach',
     'muscle_attach', 'VERTEXSEL', 'Surface Attach (Three-Vertex Empties)…',
     'Follow three corners of each selected triangle or quad, or one quad defined by opposite edges'),
    ('paint_muscle_weights', 'deform.muscle.paint_muscle_weights',
     'muscle_weight', 'WPAINT_HLT', 'Paint Active Deform Bone Weights…',
     'Enter Weight Paint on the unlocked active deform bone group only'),
    ('weighting.load_save_weights', 'deform.muscle.weighting.load_save_weights',
     'muscle_weight', 'FILE_REFRESH', 'Load or Save Active Deform Bone Weights…',
     'Read matching local .axweights.json or save a new file without overwriting'),
    ('weighting.mirror_weights', 'deform.muscle.weighting.mirror_weights',
     'muscle_weight', 'MOD_MIRROR', 'Mirror Active Deform Bone Weights…',
     'Swap paired weights within this group by local X or topology'),
    ('weighting.transfer_weights', 'deform.muscle.weighting.transfer_weights',
     'muscle_weight', 'MOD_DATA_TRANSFER', 'Transfer Matching Deform Bone Weights…',
     'Replace the active group from another mesh with the same armature, group and indexed topology'),
    ('weighting.prune_weights', 'deform.muscle.weighting.prune_weights',
     'muscle_weight', 'GROUP_VERTEX', 'Prune Active Deform Bone Weights…',
     'Remove small weights in the active group, preserving the last positive bone influence'),
)
ROWS = {ROOT + '.' + row: key for row, key, *_ in _DETAILS}
BACKENDS = {key: module for _, key, module, *_ in _DETAILS}
ICONS = {key: icon for _, key, _, icon, *_ in _DETAILS}
SPECS = tuple(
    op(key, label, 'Deform', 'axismeld.' + module,
       modes=('EDIT_MESH',) if module == 'muscle_attach' else ('OBJECT',),
       kwargs={} if module == 'muscle_attach' else {'command': key}, section=('Muscle',),
       invoke=True, replayable=False, source='scripts/modules/axismeld/' + module + '.py', difference=tip)
    for row, key, module, icon, label, tip in _DETAILS
)


def binding(row):
    if (row.get('kind') == 'item' and row.get('maya_command') == '' and
            not row.get('indicator') and not row.get('children') and not row.get('options')):
        return ROWS.get(row.get('id'))
    return None


def hotbox_branch(row):
    """Keep only mapped leaf paths on builds where the dynamic branch was absent."""
    if row['kind'] != 'menu':
        return row if binding(row) else None
    children = tuple(branch for child in row['children'] if (branch := hotbox_branch(child)))
    return dict(row, children=children) if children else None
