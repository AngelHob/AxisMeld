# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Select > All by Type metadata, independent of the host."""

# Canonical command -> original row, alternate row, alternate RTC, search labels.
# Only for physically identical Blender selections in the same All by Type menu.
TYPE_ALIASES = {
    'selection.particle_emitters': ('particles', 'nparticles', 'SelectAllNParticles', 'nParticles', 'n粒子'),
    'selection.rigid_constraints': ('rigid_constraints', 'dynamic_constraints', 'SelectAllDynamicConstraints',
                                    'Dynamic Constraints', '动力学约束'),
}


def unique_type_rows(children, specs):
    prefix = 'maya.common.select.all_by_type.'
    plain = {row['id']: row.get('maya_command') for row in children
             if row.get('kind') == 'item' and not row.get('options') and not row.get('children')}
    merged = set()
    for command, (main, alias, rtc, _en, _zh) in TYPE_ALIASES.items():
        identities = specs[command].maya
        if (plain.get(prefix + main) == identities[0] and plain.get(prefix + alias) == rtc and
                [s.id for s in specs.values() if rtc in s.maya] == [command]):
            merged.add(prefix + alias)
    return tuple(row for row in children if row['id'] not in merged)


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
    'ATTACHED_HAIR': (
        'selection.attached_hair', 'Surface-Attached Hair Curves', 'SelectAllFollicles',
        'Select visible, selectable hair curves objects attached to a mesh surface.'),
}
