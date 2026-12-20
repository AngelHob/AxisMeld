# SPDX-License-Identifier: GPL-2.0-or-later

"""Publish a trained vertex model as a native relative shape key copy."""

from math import isfinite

import bpy
import numpy as np


class Incomplete(RuntimeError):
    """The enclosing operator must keep an undo step for the partial output."""


def _sources(context, obj, rig):
    if (context.mode != 'OBJECT' or obj.type != 'MESH' or rig.type != 'ARMATURE' or
            context.scene.objects.get(obj.name) != obj or context.scene.objects.get(rig.name) != rig or
            any(item.library or item.override_library or item.is_evaluated or not item.is_editable
                for item in (context.scene, obj, obj.data, rig, rig.data)) or
            obj.data.shape_keys or obj.data.is_editmode or obj.constraints or
            (obj.parent and (obj.parent != rig or obj.parent_type != 'OBJECT')) or
            len(obj.modifiers) != 1 or obj.modifiers[0].type != 'ARMATURE' or
            obj.modifiers[0].object != rig or not obj.modifiers[0].show_viewport or not rig.pose):
        raise ValueError("The original mesh or armature is no longer available for vertex learning")


def _channels(rig, channels, bounds):
    if not 1 <= len(channels) <= 16 or len(bounds) != len(channels):
        raise ValueError("Expected one to sixteen sampled bone channels")
    pending = {path for path, index, label in channels}
    valid = {}
    for bone in rig.pose.bones:
        for prop in ('location', 'rotation_euler', 'rotation_quaternion', 'scale'):
            path = bone.path_from_id(prop)
            if path in pending:
                valid[path] = len(getattr(bone, prop))
                pending.remove(path)
        if not pending:
            break
    seen = set()
    for (path, index, label), (low, high) in zip(channels, bounds):
        if (type(index) is not int or not 0 <= index < valid.get(path, 0) or
                (path, index) in seen or not isinstance(label, str) or '\0' in label):
            raise ValueError("Expected distinct pose bone transform components")
        seen.add((path, index))
        low, high = float(np.float32(low)), float(np.float32(high))
        if not (isfinite(low) and isfinite(high) and high - low > 0.0001):
            raise ValueError("The sampled range is too small for a native driver")
        name = f"{len(seen):02d} {label}".encode('utf-8')[:63].decode('utf-8', 'ignore')
        yield name, f"{path}[{index}]", low, high


def _drive(key, rig, source, low, high):
    curve = key.id_data.animation_data_create().drivers.new(key.path_from_id('value'), index=0)
    driver = curve.driver
    if len(curve.keyframe_points) != 2 or curve.modifiers or driver.variables:
        raise ValueError("Expected a native two-point driver")
    driver.type = 'AVERAGE'
    variable = driver.variables.new()
    variable.type = 'SINGLE_PROP'
    target = variable.targets[0]
    target.id_type = 'OBJECT'
    target.id = rig
    target.data_path = source
    if target.id != rig or target.data_path != source:
        raise ValueError("Could not bind the bone component")
    curve.extrapolation = 'CONSTANT'
    for point, coords in zip(curve.keyframe_points, ((low, -1.0), (high, 1.0))):
        point.co = coords
        point.interpolation = 'LINEAR'
    curve.update()


def _place(copy, obj):
    # Preserve the local transform without decomposing a potentially sheared world matrix.
    if obj.parent:
        copy.parent = obj.parent
        copy.matrix_parent_inverse = obj.matrix_parent_inverse.copy()
    copy.rotation_mode = obj.rotation_mode
    copy.location = obj.location
    copy.scale = obj.scale
    copy.delta_location = obj.delta_location
    copy.delta_scale = obj.delta_scale
    if obj.rotation_mode == 'QUATERNION':
        copy.rotation_quaternion = obj.rotation_quaternion
        copy.delta_rotation_quaternion = obj.delta_rotation_quaternion
    elif obj.rotation_mode == 'AXIS_ANGLE':
        copy.rotation_axis_angle = obj.rotation_axis_angle
    else:
        copy.rotation_euler = obj.rotation_euler
        copy.delta_rotation_euler = obj.delta_rotation_euler
    # Delta axis-angle is not exposed by RNA. Never silently lose a native offset.
    if copy.matrix_basis != obj.matrix_basis or copy.parent != obj.parent:
        raise ValueError("Could not preserve the mesh transform")
    for src, dst in zip(obj.material_slots, copy.material_slots, strict=True):
        dst.link = src.link
        if src.link == 'OBJECT':
            dst.material = src.material
    if obj.material_slots:
        copy.active_material_index = obj.active_material_index


def publish(context, obj, rig, channels, bounds, basis, deltas):
    """Link only the completed object. The caller owns frame restoration and undo."""
    mesh = result = None
    try:
        _sources(context, obj, rig)
        mappings = tuple(_channels(rig, channels, bounds))
        size = 3 * len(obj.data.vertices)
        if (not size or any(not isinstance(data, np.ndarray) or data.dtype != np.float32 or
                            not data.flags.c_contiguous for data in (basis, deltas)) or
                basis.shape != (size,) or deltas.shape != (len(mappings), size) or
                not np.isfinite(basis).all()):
            raise ValueError("Invalid vertex learning coordinates")

        mesh = obj.data.copy()
        mesh.use_fake_user = False
        if mesh.animation_data:
            mesh.animation_data_clear()
        mesh.vertices.foreach_set('co', basis)
        mesh.update()
        result = bpy.data.objects.new(obj.name + " Vertex Model", mesh)
        result.hide_render = True
        _place(result, obj)
        base = result.shape_key_add(name='Basis', from_mix=False)
        keys = mesh.shape_keys
        keys.use_relative = True
        coords = np.empty_like(basis)
        with np.errstate(over='raise', invalid='raise'):
            for (name, source, low, high), delta in zip(mappings, deltas):
                np.add(basis, delta, out=coords)
                if not np.isfinite(coords).all():
                    raise ValueError("Invalid fitted shape key coordinates")
                key = result.shape_key_add(name=name, from_mix=False)
                key.relative_key = base
                key.points.foreach_set('co', coords)
                key.slider_min = -1.0
                key.slider_max = 1.0
                _drive(key, rig, source, low, high)
        keys.update_tag()
        context.scene.collection.objects.link(result)
        return result
    except Exception as exc:
        try:
            if result is not None:
                bpy.data.objects.remove(result, do_unlink=True)
            if mesh is not None:
                if mesh.users:
                    raise RuntimeError("The output mesh is still in use")
                bpy.data.meshes.remove(mesh, do_unlink=False)
        except Exception as cleanup:
            raise Incomplete("Could not remove the incomplete vertex model. Undo this operation.") from cleanup
        if isinstance(exc, ValueError):
            raise
        raise ValueError("Could not create the driven shape key copy") from exc
