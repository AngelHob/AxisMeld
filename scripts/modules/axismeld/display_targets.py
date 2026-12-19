# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Resolve direct control references. Callers restrict targets to eligible layer members."""


_BONE_CONTROLS = frozenset({
    'COPY_LOCATION', 'COPY_ROTATION', 'COPY_SCALE', 'COPY_TRANSFORMS', 'CHILD_OF', 'TRANSFORM',
})


def _bone_controls(layer):
    controls = set()
    for owner in layer.objects:
        if owner.type != 'ARMATURE' or not owner.pose:
            continue
        for bone in owner.pose.bones:
            for con in bone.constraints:
                if not (con.is_valid and not con.mute and con.influence > 0):
                    continue
                if con.type == 'IK':
                    # The IK chain target and pole target have independent subtargets.
                    target, subtarget = con.pole_target, con.pole_subtarget
                elif con.type in _BONE_CONTROLS:
                    target, subtarget = con.target, con.subtarget
                else:
                    continue
                if target is not None and target.type == 'EMPTY' and not subtarget:
                    controls.add(target)
    return controls


def target_objects(layer, family):
    """Collect role targets without changing selection, visibility or rig data."""
    if family in {'IK_TARGET', 'KINEMATICS'}:
        from .select_bones import ik_target_objects

        targets = ik_target_objects(layer)
        if family == 'KINEMATICS':
            targets.update(obj for obj in layer.objects if obj.type == 'ARMATURE')
        return targets
    if family == 'SPHERE_CAST':
        return {mod.object for owner in layer.objects for mod in owner.modifiers
                if mod.type == 'CAST' and mod.cast_type == 'SPHERE' and
                mod.object is not None and mod.object != owner}
    if family == 'SKIN_RIG':
        return {mod.object for owner in layer.objects for mod in owner.modifiers
                if mod.type == 'ARMATURE' and mod.object is not None and
                mod.object.type == 'ARMATURE' and mod.object != owner}
    if family == 'BONE_CONTROL':
        return _bone_controls(layer)
    return set()
