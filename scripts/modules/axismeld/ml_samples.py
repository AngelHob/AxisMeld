# SPDX-License-Identifier: GPL-2.0-or-later
"""Read native pose channels and evaluated, point-order-stable local mesh positions."""

from hashlib import blake2b
from math import isfinite
from struct import Struct
from typing import NamedTuple

import bpy

from . import context_view, curve_warp, keyframe_records, mesh_cache_create as pc2, wire_rest


# Held by the outer modal operator only between confirmation and restoration.
FRAME_OWNER = object()
_MESH = 'Select one local static mesh with one enabled Armature modifier and no shape keys'
_RIG = 'Use a local pose armature without constraints, drivers or other animation dependencies'
_ACTION = 'Use a single local action and slot without NLA, drivers or blending'
_CHANNELS = 'Use 1–16 distinct active pose channels for location, Euler or quaternion rotation, or scale'
_BUSY = 'Stop playback, rendering, baking or other frame sampling first'
_UNSAFE = 'Frame callbacks, camera cuts, simulations, caches or time remapping prevent sampling'
_STALE = 'The source viewport, mesh, armature or animation changed. Reopen the command.'
_SAMPLE = 'The evaluated mesh or pose is missing, non-finite or has changed topology'
_ERRORS = (AttributeError, ReferenceError, RuntimeError, KeyError, TypeError, IndexError,
           MemoryError, OverflowError, BufferError)
_WEIGHT = Struct('=IIf')
_NAMES = {'location': 'Location', 'rotation_euler': 'Euler', 'rotation_quaternion': 'Quaternion',
          'scale': 'Scale'}


class _Stamp(NamedTuple):
    identity: tuple
    fields: tuple
    topology: tuple
    content: tuple


def _idle(ctx, owner):
    reason = pc2.layer._reason(ctx, pc2.layer.PATHS)
    if reason:
        raise ValueError(reason)
    if ((pc2._ACTIVE is not None and not (owner and pc2._ACTIVE is FRAME_OWNER)) or
            ctx.screen.is_scrubbing or bpy.app.is_job_running('RENDER') or
            bpy.app.is_job_running('OBJECT_BAKE')):
        raise ValueError(_BUSY)
    scene = ctx.scene
    if scene.is_nla_tweakmode or scene.render.frame_map_old != scene.render.frame_map_new:
        raise ValueError(_UNSAFE)
    pc2._handlers()


def _matrix(matrix):
    values = tuple(x for row in matrix for x in row)
    if not all(map(isfinite, values)) or abs(matrix.to_3x3().determinant()) < 1e-12:
        raise ValueError(_RIG)
    return values


def _objects(ctx):
    obj = ctx.active_object
    if (not obj or obj.type != 'MESH' or obj.mode != 'OBJECT' or obj.data.is_editmode or
            ctx.view_layer.objects.active != obj or tuple(ctx.selected_objects) != (obj,) or
            not ctx.space_data.show_object_viewport_mesh or not ctx.space_data.show_object_select_mesh or
            obj.hide_select or not obj.visible_get(view_layer=ctx.view_layer, viewport=ctx.space_data) or
            context_view.camera_hidden(ctx, obj) or obj.constraints or obj.is_instancer or
            obj.rigid_body or obj.rigid_body_constraint or obj.data.shape_keys or
            obj.animation_data or obj.data.animation_data or obj.data.users != 1 or
            len(obj.data.vertices) * 3 * 4 * 3 > 64 * 1024 * 1024 or
            obj.asset_data or obj.data.asset_data or not obj.data.vertices or len(obj.modifiers) != 1 or
            not wire_rest._local(obj) or not wire_rest._local(obj.data) or
            not curve_warp._mesh_data_allowed(obj)):
        raise ValueError(_MESH)
    mod = obj.modifiers[0]
    if (mod.type != 'ARMATURE' or not mod.show_viewport or not mod.object or mod.use_multi_modifier or
            not (mod.use_vertex_groups or mod.use_bone_envelopes)):
        raise ValueError(_MESH)
    rig = mod.object
    if (rig.type != 'ARMATURE' or rig.mode != 'OBJECT' or rig.data.pose_position != 'POSE' or
            ctx.view_layer.objects.get(rig.name) != rig or not rig.pose or not rig.pose.bones or
            not wire_rest._local(rig) or not wire_rest._local(rig.data) or
            rig.data.users - int(rig.data.use_fake_user) != 1 or rig.data.animation_data or
            rig.is_instancer or rig.rigid_body or rig.rigid_body_constraint or
            rig.parent or rig.constraints or rig.modifiers or
            (obj.parent and (obj.parent != rig or obj.parent_type != 'OBJECT'))):
        raise ValueError(_RIG)
    return obj, rig, mod


def _curves(rig):
    ad = rig.animation_data
    if (not ad or ad.drivers or ad.nla_tracks or ad.use_tweak_mode or not ad.action or
            ad.action_blend_type != 'REPLACE' or ad.action_influence != 1.0 or
            ad.action_extrapolation != 'HOLD' or not ad.action_slot):
        raise ValueError(_ACTION)
    action = ad.action
    if (not wire_rest._local(action) or action.users - int(action.use_fake_user) != 1 or
            action.asset_data or len(action.slots) != 1 or action.slots[0] != ad.action_slot or
            ad.action_slot.target_id_type != 'OBJECT' or len(action.layers) != 1):
        raise ValueError(_ACTION)
    layer = action.layers[0]
    strips = layer.strips
    if len(strips) != 1 or strips[0].type != 'KEYFRAME' or len(strips[0].channelbags) != 1:
        raise ValueError(_ACTION)
    bag = strips[0].channelbags[0]
    if bag.slot_handle != ad.action_slot.handle or not 1 <= len(bag.fcurves) <= 16:
        raise ValueError(_CHANNELS)
    token = (pc2.layer._id(action), ad.action_slot.as_pointer(), ad.action_slot.identifier,
             bag.slot_handle, layer.as_pointer(), strips[0].as_pointer(), bag.as_pointer())
    return token, tuple(bag.fcurves)


def _paths(rig):
    paths = {}
    for bone in rig.pose.bones:
        if bone.constraints:
            raise ValueError(_RIG)
        names = ['location', 'scale']
        if bone.rotation_mode != 'AXIS_ANGLE':
            names.append('rotation_quaternion' if bone.rotation_mode == 'QUATERNION' else 'rotation_euler')
        prefix = bone.path_from_id()
        for name in names:
            paths[prefix + '.' + name] = (bone.name, name)
    return paths


def _inspect(ctx, expected=None, *, owner=False):
    _idle(ctx, owner or expected is not None)
    obj, rig, mod = _objects(ctx)
    action, curves = _curves(rig)
    if expected is None:
        paths = _paths(rig)
    else:
        # Only use fields previously generated from native RNA, never an arbitrary data path.
        if not isinstance(expected, _Stamp):
            raise ValueError(_STALE)
        paths = {path: (bone, prop) for path, _, bone, prop in expected.fields}
    fields, channels, records = [], [], []
    seen = set()
    for fc in curves:
        path, index = fc.data_path, fc.array_index
        if (path not in paths or (path, index) in seen or not fc.is_valid or fc.driver or
                fc.mute or fc.modifiers or fc.sampled_points or not fc.keyframe_points or
                (fc.group and fc.group.mute)):
            raise ValueError(_CHANNELS)
        bone_name, prop = paths[path]
        bone = rig.pose.bones.get(bone_name)
        axes = 'WXYZ' if prop == 'rotation_quaternion' else 'XYZ'
        if (not bone or prop not in _NAMES or not 0 <= index < len(axes) or
                bone.path_from_id(prop) != path or bone.constraints):
            raise ValueError(_CHANNELS)
        seen.add((path, index))
        fields.append((path, index, bone_name, prop))
        channels.append((path, index, f'{bone_name} · {_NAMES[prop]} {axes[index]}'))
        records.append((fc.as_pointer(), len(fc.keyframe_points), fc.extrapolation,
                        bone.as_pointer(), bone.rotation_mode))
    source = pc2._source(ctx, 'ml.samples', obj, None)
    if not source[1]:
        raise ValueError(_STALE)
    identity = (source, ctx.view_layer.as_pointer(), ctx.region.as_pointer(), ctx.screen.session_uid,
                pc2.layer._id(rig), pc2.layer._id(rig.data), _matrix(rig.matrix_world),
                bool(obj.parent), _matrix(obj.matrix_parent_inverse) if obj.parent else (),
                _matrix(obj.matrix_world), mod.vertex_group, mod.invert_vertex_group,
                mod.use_vertex_groups, mod.use_bone_envelopes, mod.use_deform_preserve_volume,
                action, tuple(records))
    fields = tuple(fields)
    if expected is not None and (identity != expected.identity or fields != expected.fields):
        raise ValueError(_STALE)
    return obj, rig, identity, fields, tuple(channels), curves


def _dependencies(ctx, obj, rig):
    scene = ctx.scene
    if (scene.rigidbody_world or any(marker.camera for marker in scene.timeline_markers) or
            any(o.particle_systems or any(m.type in pc2._CACHES for m in o.modifiers) or
                any(c.type == 'TRANSFORM_CACHE' for c in o.constraints) for o in scene.objects)):
        raise ValueError(_UNSAFE)
    if (obj not in context_view.selectable(ctx) or pc2.layer._shared(ctx, {obj, rig}) or
            tuple(rig.animation_data.action_slot.users()) != (rig,)):
        raise ValueError(_RIG)


def _content(obj, rig, curves, fields):
    import numpy as np

    digest = blake2b(digest_size=24)
    coords = np.empty(3 * len(obj.data.vertices), dtype=np.float32)
    obj.data.vertices.foreach_get('co', coords)
    if not np.isfinite(coords).all():
        raise ValueError(_SAMPLE)
    digest.update(coords)
    groups = tuple(g.name for g in obj.vertex_groups)
    for vertex in obj.data.vertices:
        for entry in vertex.groups:
            if not isfinite(entry.weight):
                raise ValueError(_SAMPLE)
            digest.update(_WEIGHT.pack(vertex.index, entry.group, entry.weight))
    controlled = {(bone, name, index) for _, index, bone, name in fields}
    for bone in rig.pose.bones:
        rest = bone.bone
        rotation = {'QUATERNION': 'rotation_quaternion', 'AXIS_ANGLE': 'rotation_axis_angle'}.get(
            bone.rotation_mode, 'rotation_euler')
        constants = tuple(value for prop in ('location', rotation, 'scale')
                          for index, value in enumerate(getattr(bone, prop))
                          if (bone.name, prop, index) not in controlled)
        state = (bone.name, rest.parent.name if rest.parent else '', tuple(map(tuple, rest.matrix_local)),
                 rest.length, rest.use_deform, rest.inherit_scale, rest.use_inherit_rotation,
                 rest.use_local_location, rest.head_radius, rest.tail_radius, rest.envelope_distance,
                 rest.envelope_weight, rest.use_envelope_multiply, bone.rotation_mode, constants)
        digest.update(repr(state).encode())
    for fc in curves:
        styles = {}
        for point in fc.keyframe_points:
            packed, style = keyframe_records.point(point, styles)
            digest.update(packed)
            digest.update(repr(style).encode())
    return groups, digest.digest()


def _snapshot(ctx, owner):
    obj, rig, identity, fields, channels, curves = _inspect(ctx, owner=owner)
    _dependencies(ctx, obj, rig)
    return (_Stamp(identity, fields, pc2._topology(obj.data), _content(obj, rig, curves, fields)),
            channels, obj, rig)


def available(ctx):
    try:
        _inspect(ctx)
        return True, ''
    except ValueError as error:
        return False, str(error) or _MESH
    except _ERRORS:
        return False, _MESH


def capture(ctx):
    try:
        stamp, channels, obj, _ = _snapshot(ctx, False)
        return stamp, channels, len(obj.data.vertices)
    except _ERRORS as exc:
        raise ValueError(_STALE) from exc


def source(ctx, stamp):
    try:
        current, _, obj, rig = _snapshot(ctx, True)
        if current != stamp:
            raise ValueError(_STALE)
        return obj, rig
    except _ERRORS as exc:
        raise ValueError(_STALE) from exc


def sample(ctx, stamp, frame):
    import numpy as np

    if type(frame) is not int or not -1048574 <= frame <= 1048574 or not isinstance(stamp, _Stamp):
        raise ValueError('Use an integer frame within the Blender timeline')
    try:
        _inspect(ctx, stamp)
        scene = ctx.scene
        if pc2._time(scene) != (frame, 0.0):
            scene.frame_set(frame, subframe=0.0)
        graph = ctx.evaluated_depsgraph_get()
        obj, rig = _inspect(ctx, stamp)[:2]
        if (pc2._time(scene) != (frame, 0.0) or scene.frame_current_final != frame or
                graph.scene != scene or graph.view_layer != ctx.view_layer):
            raise ValueError(_STALE)
        posed = rig.evaluated_get(graph)
        result = obj.evaluated_get(graph)
        if (not posed.is_evaluated or posed.original != rig or not result.is_evaluated or
                result.original != obj or pc2._topology(result.data) != stamp.topology):
            raise ValueError(_SAMPLE)
        values = np.empty(len(stamp.fields), dtype=np.float64)
        for i, (path, index, name, prop) in enumerate(stamp.fields):
            bone = posed.pose.bones.get(name)
            if not bone or bone.path_from_id(prop) != path:
                raise ValueError(_SAMPLE)
            values[i] = getattr(bone, prop)[index]
        coords = np.empty(stamp.topology[0] * 3, dtype=np.float32)
        result.data.vertices.foreach_get('co', coords)
        if not np.isfinite(values).all() or not np.isfinite(coords).all():
            raise ValueError(_SAMPLE)
        return values, coords
    except _ERRORS as exc:
        raise ValueError(_SAMPLE) from exc
