# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Presentation and persisted bit order for the View3D and Playblast object filters."""

# Hidden bit, mesh-only parent, original Viewport label, actual English and Chinese labels.
# Preserve the original "Subdivison" spelling in the reference identity only.
VIEWPORT_ROLES = {
    'CONSTRUCTION_PLANES': (1 << 0, True, 'Construction Planes', 'AxisMeld Construction Planes', 'AxisMeld 构建平面'),
    'SUBDIVISON_SURFACES': (1 << 1, True, 'Subdivison Surfaces', 'Subdivision Modifier Meshes', '细分曲面网格'),
    'DYNAMICS': (1 << 2, False, 'Dynamics', 'Rigid Body Objects', '刚体物体'),
    'DYNAMIC_CONSTRAINTS': (1 << 3, False, 'Dynamic Constraints', 'Rigid Body Constraints', '刚体约束物体'),
    'FLUIDS': (1 << 4, True, 'Fluids', 'Fluid Domain Meshes', '流体域网格'),
    'NCLOTHS': (1 << 5, True, 'nCloths', 'Cloth Modifier Meshes', '布料网格'),
    'NRIGIDS': (1 << 6, True, 'nRigids', 'Collision Meshes', '碰撞网格'),
    'HOLD_OUTS': (1 << 7, False, 'Hold-Outs', 'Objects with Holdout Enabled', '启用遮罩的物体'),
    'NPARTICLES': (1 << 8, False, 'nParticles', 'Emitter Particle Markers', '发射粒子标记'),
    'PARTICLE_INSTANCERS': (1 << 9, False, 'Particle Instancers', 'Particle Instances', '粒子实例'),
    'FOLLICLES': (1 << 10, False, 'Follicles', 'Surface-Attached Hair Curves', '附着曲面的毛发曲线'),
}

# Show and Playblast have different reference IDs for subdivision surfaces.
PLAYBLAST_ROLES = {
    ('subdiv_surfaces' if name == 'SUBDIVISON_SURFACES' else name.lower()): row
    for name, row in VIEWPORT_ROLES.items()
}

LEGACY_MASK = (1 << 8) - 1
PARTICLE_MASK = (1 << 10) - 1
MASKS = (LEGACY_MASK, PARTICLE_MASK, sum(row[0] for row in VIEWPORT_ROLES.values()))


def supported_bits(limit):
    return next((mask for mask in reversed(MASKS) if limit >= mask), 0)


def supported_mask(view):
    """Only expose complete generations of the native hidden-role bit field."""
    prop = view.bl_rna.properties.get('axismeld_hidden_roles')
    if not prop or prop.is_runtime or prop.type != 'INT' or prop.hard_min > 0:
        return 0
    return supported_bits(prop.hard_max)
