# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Select > All by Type metadata, independent of the host."""

# Operator action -> (command, label, Maya RTC, scope).
TYPES = {
    'FLUID_DOMAIN': (
        'selection.fluid_domains', 'Fluid Domains', 'SelectAllFluids',
        'Select visible, selectable fluid domain objects. Flow and effector objects alone do not qualify.'),
    'PARTICLE_EMITTER': (
        'selection.particle_emitters', 'Particle Emitters', 'SelectAllParticles',
        'Select visible, selectable objects with emitter particle systems, excluding hair-only systems.'),
    'RIGID_BODY': (
        'selection.rigid_bodies', 'Rigid Bodies', 'SelectAllRigidBodies',
        'Select visible, selectable active and passive rigid body objects.'),
    'RIGID_CONSTRAINT': (
        'selection.rigid_constraints', 'Rigid Body Constraints', 'SelectAllRigidConstraints',
        'Select visible, selectable rigid body constraint objects, not their connected bodies.'),
    'CLOTH': (
        'selection.cloth_objects', 'Cloth Objects', 'SelectAllNCloths',
        'Select visible, selectable objects with a Cloth modifier, excluding collision-only objects.'),
    'STROKES': (
        'selection.grease_pencil_objects', 'Grease Pencil Objects', 'SelectAllStrokes',
        'Select visible, selectable Grease Pencil objects, not individual strokes or annotations.'),
    'COLLISION': (
        'selection.collision_meshes', 'Collision Meshes', 'SelectAllNRigids',
        'Select visible, selectable meshes with Collision enabled in the viewport for cloth or soft bodies.'),
}
