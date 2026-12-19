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


_VECTOR_TEXTURES = frozenset({
    'TEX_IMAGE', 'TEX_NOISE', 'TEX_VORONOI', 'TEX_WAVE', 'TEX_CHECKER', 'TEX_BRICK',
    'TEX_GRADIENT', 'TEX_MAGIC', 'TEX_GABOR', 'TEX_WHITE_NOISE',
})


def _texture_coordinate(source, incoming):
    """Follow only coordinate-preserving wiring, never unrelated Mapping inputs."""
    seen = set()
    while source and source not in seen:
        seen.add(source)
        node = source.node
        if node.type == 'TEX_COORD' and source.identifier == 'Object':
            obj = node.object
            if (obj and obj.type == 'EMPTY' and not obj.data and obj.empty_display_type != 'IMAGE'
                    and obj.instance_type == 'NONE' and not obj.instance_collection):
                return obj
            break
        if node.type == 'REROUTE':
            source = incoming.get(node.inputs[0])
        elif node.type == 'MAPPING' and source.identifier == 'Vector':
            source = incoming.get(node.inputs.get('Vector'))
        else:
            break
    return None


def _texture_controls(layer):
    controls = set()
    materials = {slot.material for owner in layer.objects for slot in owner.material_slots
                 if slot.material}
    for material in materials:
        tree = material.node_tree
        if not tree:
            continue
        # Read the active flags without normalizing the user's node tree.
        pending = [node for node in tree.nodes if node.type == 'OUTPUT_MATERIAL' and node.is_active_output]
        if not pending:
            continue
        incoming = {link.to_socket: link.from_socket for link in tree.links
                    if link.is_valid and not link.is_muted and not link.from_node.mute
                    and not link.to_node.mute and link.from_socket.enabled and link.to_socket.enabled
                    and not link.from_socket.is_unavailable and not link.to_socket.is_unavailable}
        seen = set()
        while pending:
            node = pending.pop()
            if node in seen or node.type == 'GROUP':
                continue
            seen.add(node)
            if node.type in _VECTOR_TEXTURES:
                control = _texture_coordinate(incoming.get(node.inputs.get('Vector')), incoming)
                if control:
                    controls.add(control)
            pending.extend(incoming[socket].node for socket in node.inputs if socket in incoming)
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
    if family == 'TEXTURE_CONTROL':
        return _texture_controls(layer)
    if family == 'BONE_CONTROL':
        return _bone_controls(layer)
    return set()
