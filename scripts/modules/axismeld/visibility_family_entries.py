# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Display > Hide / Show object families in the current view layer."""
from .modeling_schema import op


FAMILIES = {
    'FLUID_DOMAIN': ('fluid_domains', 'Fluid Domains', 'Fluids',
                     'Only meshes with a fluid domain. Flow and effector settings do not qualify.'),
    'CLOTH': ('cloth_objects', 'Cloth Objects', 'NCloths',
              'Only meshes with a Cloth modifier.'),
    'HAIR': ('hair_curves', 'Hair Curves Objects', 'HairSystems',
             'Only Curves objects. Keep surface meshes, particle emitters and legacy curves unchanged.'),
    'STROKES': ('grease_pencil_objects', 'Grease Pencil Objects', 'Strokes',
                'Whole Grease Pencil objects only. Keep annotations and individual layers unchanged.'),
    'KINEMATICS': ('kinematics', 'Armatures and IK Targets', 'Kinematics',
                   'Whole armature objects and direct IK target objects.'),
    'SPHERE_CAST': ('sphere_cast_controls', 'Sphere Cast Controls', 'SculptObjects',
                    'Direct control objects of spherical Cast modifiers.'),
    'SKIN_RIG': ('skin_rigs', 'Skin Armature Objects', 'SmoothSkinInfluences',
                 'Whole armature objects referenced by Armature modifiers.'),
    'TEXTURE_CONTROL': ('texture_controls', 'Texture Coordinate Empties', 'TexturePlacements',
                        'Whole non-instance empties feeding texture vectors through Object coordinates '
                        'in connected top-level material nodes, including multi-purpose empties.'),
    'BONE_CONTROL': ('bone_controls', 'Bone Control Empties', 'Controllers',
                     'Empty targets of bone transform constraints and IK pole targets.'),
    'IK_TARGET': ('ik_targets', 'IK Target Objects', 'IKHandles',
                  'Direct object targets of active bone IK constraints. Exclude pole targets and bone subtargets.'),
    'COLLISION': ('collision_meshes', 'Collision Meshes', 'NRigids',
                  'Only meshes with Collision enabled in the viewport for cloth or soft bodies.'),
    'RIGID_CONSTRAINT': ('rigid_constraints', 'Rigid Body Constraint Objects', 'DynamicConstraints',
                         'Whole constraint objects only. Connected bodies, simulation and render settings stay unchanged.'),
    'PARTICLE_EMITTER': ('particle_emitters', 'Particle Emitter Objects', 'NParticles',
                         'Whole objects with emitter particle systems, excluding hair-only objects. '
                         'Simulation and render settings stay unchanged.'),
    'ATTACHED_HAIR': ('attached_hair', 'Surface-Attached Hair Curves', 'Follicles',
                      'Whole hair curves objects with a mesh surface. Keep the surface and unattached curves unchanged.'),
}

SPECS = tuple(
    op('display.' + verb.lower() + '_' + suffix, verb + ' ' + label, 'Display',
       'view3d.axismeld_visibility_family', section=('Object Visibility',),
       kwargs={'family': family, 'show': verb == 'Show'}, maya=(verb + rtc,),
       invoke=verb == 'Show', replayable=False,
       difference='Current view layer only. ' + scope + (
           ' Confirm the list, including manually hidden objects.' if verb == 'Show' else ''),
       source='scripts/modules/axismeld/visibility_families.py')
    for verb in ('Hide', 'Show')
    for family, (suffix, label, rtc, scope) in FAMILIES.items()
)
