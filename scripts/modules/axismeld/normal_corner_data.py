# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Corner-normal snapshots and atomic edits shared by Normal Toolkit and transfer."""
from math import isfinite

import bmesh
import bpy
from mathutils import Vector

from .vertex_normal import _unit

NORMAL = 'custom_normal'
LOCK = 'axismeld_normal_locked'


def _validate(obj, write=False):
    if not obj or obj.type != 'MESH' or obj.mode not in {'OBJECT', 'EDIT'}:
        raise ValueError('Use a mesh in Object or Edit Mode')
    mesh = obj.data
    if write and (mesh.users != 1 or any(
            not item.is_editable or item.library or item.override_library for item in (obj, mesh))):
        raise ValueError('Use a local, single-user editable mesh')
    normal = mesh.attributes.get(NORMAL)
    flag = mesh.attributes.get(LOCK)
    if normal and (normal.domain != 'CORNER' or normal.data_type not in {'FLOAT_VECTOR', 'INT16_2D'}):
        raise ValueError('Expected corner normals')
    if flag and (flag.domain != 'CORNER' or flag.data_type != 'INT'):
        raise ValueError('Conflicting corner-normal lock attribute')
    return mesh


def _snapshot(mesh, automatic=False):
    # The live Mesh arrays can lag behind BMesh in Edit Mode. Build a disposable
    # mesh for the native split-normal solver, including existing compressed fans.
    temporary = mesh.is_editmode or automatic
    if mesh.is_editmode:
        target = bpy.data.meshes.new('Normal Toolkit Snapshot')
    else:
        target = mesh.copy() if temporary else mesh
    try:
        if mesh.is_editmode:
            copy = bmesh.from_edit_mesh(mesh).copy()
            try:
                copy.to_mesh(target)
            finally:
                copy.free()
        custom = target.attributes.get(NORMAL)
        flag = target.attributes.get(LOCK)
        if flag and any(v.value not in {0, 1} for v in flag.data):
            raise ValueError('Invalid corner-normal lock attribute')
        if automatic and custom:
            target.attributes.remove(custom)
            target.update()
            custom = None
        data = target.corner_normals
        if len(data) != len(target.loops):
            raise ValueError('Corner normals are unavailable')
        normals = {}
        locked = set()
        for face in target.polygons:
            for j, i in enumerate(face.loop_indices):
                key = (face.index, j)
                normals[key] = data[i].vector.copy()
                if custom and (not flag or flag.data[i].value):
                    locked.add(key)
        return normals, frozenset(locked)
    finally:
        if temporary:
            bpy.data.meshes.remove(target)


def read_normals(obj):
    """Return local normals and explicit locks keyed by (face index, corner offset)."""
    return _snapshot(_validate(obj))


def _store(mesh, normals, locked):
    # Allocate the complete replacement before touching the original attributes.
    # Never retain RNA or BMesh layer handles across a custom-data allocation.
    attributes = mesh.attributes
    previous = attributes.active
    active = previous.name if previous else None
    pending = []
    try:
        if locked:
            for name, kind in ((NORMAL, 'FLOAT_VECTOR'), (LOCK, 'INT')):
                pending.append(attributes.new('axismeld_pending_' + name, kind, 'CORNER').name)
            a, b = pending
            if mesh.is_editmode:
                bm = bmesh.from_edit_mesh(mesh)
                layer = bm.loops.layers.float_vector[a]
                flag = bm.loops.layers.int[b]
                for i, face in enumerate(bm.faces):
                    for j, loop in enumerate(face.loops):
                        key = (i, j)
                        loop[layer] = normals[key]
                        loop[flag] = int(key in locked)
            else:
                attributes[a].data.foreach_set('vector', [x for v in normals.values() for x in v])
                attributes[b].data.foreach_set('value', [int(k in locked) for k in normals])
        for name in (NORMAL, LOCK):
            if name in attributes:
                attributes.remove(attributes[name])
        for staged, name in zip(pending, (NORMAL, LOCK)):
            attributes[staged].name = name
        pending.clear()
    finally:
        for name in pending:
            if name in attributes:
                attributes.remove(attributes[name])
        if active and active in attributes:
            attributes.active_index = attributes.find(active)
        if mesh.is_editmode:
            bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)
        else:
            mesh.update()


def write_normals(obj, mapping, *, unlock=()):
    """Lock local directions in mapping. Unlock restores automatic corner normals."""
    mesh = _validate(obj, write=True)
    release = frozenset(unlock)
    if not mapping and not release:
        raise ValueError('Select face corners first')
    current, locked = _snapshot(mesh)
    if not (set(mapping) | release) <= current.keys() or release.intersection(mapping):
        raise ValueError('Invalid or stale face corners')
    directions = {}
    for key, v in mapping.items():
        unit = _unit(v, 1e-12) if len(v) == 3 else None
        if unit is None:
            raise ValueError('Normals must have finite non-zero directions')
        directions[key] = Vector(unit)
    remaining = (locked - release) | directions.keys()
    if remaining and (release or (locked and len(locked) != len(current))):
        auto, _ = _snapshot(mesh, automatic=True)
        for key in current.keys() - remaining:
            current[key] = auto[key]
    current.update(directions)
    if any(not all(isfinite(x) for x in v) for v in current.values()):
        raise ValueError('Invalid existing corner normals')
    _store(mesh, current, remaining)
    if mesh.is_editmode:
        # Reallocating BMesh custom-data layers can move the active color layer
        # even when all of its values and all Vertex Face picks are unchanged.
        from . import face_corners
        face_corners.refresh_normal_layers(obj)
    return True
