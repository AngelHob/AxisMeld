# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Scene-linear RGBA on an existing edit-mesh corner layer. The caller owns undo and updates."""

from math import isfinite
from struct import Struct, error as StructError

import bmesh
from mathutils import Color


_FLOAT4 = Struct('=4f')


def _layer(bm, mesh):
    try:
        if (not bm.is_valid or not bm.is_wrapped or not mesh.is_editmode or
                not mesh.is_editable or mesh.library or mesh.override_library or
                bmesh.from_edit_mesh(mesh) is not bm):
            return None
        active = mesh.color_attributes.active_color
        if (active is None or active.is_internal or active.domain != 'CORNER' or
                active.data_type not in {'FLOAT_COLOR', 'BYTE_COLOR'}):
            return None
        name, byte = active.name, active.data_type == 'BYTE_COLOR'
        layers = bm.loops.layers
        layer = (layers.color if byte else layers.float_color).get(name)
        if layer is not None:
            return layer, byte
    except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
        pass
    return None


def available(bm, mesh):
    return _layer(bm, mesh) is not None


def _visible(loop):
    return not (loop.vert.hide or loop.edge.hide or loop.link_loop_prev.edge.hide)


def _index(value):
    return type(value) is int and value >= 0


def _face(bm, index):
    if not _index(index) or index >= len(bm.faces):
        return None
    try:
        face = bm.faces[index]
    except IndexError:
        bm.faces.ensure_lookup_table()
        face = bm.faces[index]
    return face if face.index == index and not face.hide else None


def _linear(raw, byte):
    if byte:
        return (*Color(raw[:3]).from_srgb_to_scene_linear(), raw[3])
    return raw


def _rgba(value):
    try:
        rgba = _FLOAT4.unpack(_FLOAT4.pack(*value))
    except (TypeError, ValueError, OverflowError, StructError) as exc:
        raise ValueError('Expected four finite color channels') from exc
    if not all(map(isfinite, rgba)):
        raise ValueError('Expected four finite color channels')
    return rgba


def sample(bm, mesh, face_index, vertex_index):
    info = _layer(bm, mesh)
    if info is None or not _index(vertex_index):
        return None
    layer, byte = info
    face = _face(bm, face_index)
    if face is not None:
        for loop in face.loops:
            if loop.vert.index == vertex_index and _visible(loop):
                color = _linear(tuple(loop[layer]), byte)
                return color if all(map(isfinite, color)) else None
    return None


def matching(bm, mesh, rgba, tolerance):
    info = _layer(bm, mesh)
    if info is None:
        return set()
    if not isfinite(tolerance) or tolerance < 0:
        raise ValueError('A finite nonnegative tolerance is required')
    layer, byte = info
    r, g, b, a = _rgba(rgba)
    result = set()
    for face in bm.faces:
        if face.hide:
            continue
        for loop in face.loops:
            if not _visible(loop):
                continue
            color = _linear(tuple(loop[layer]), byte)
            if (abs(color[0] - r) <= tolerance and abs(color[1] - g) <= tolerance and
                    abs(color[2] - b) <= tolerance and abs(color[3] - a) <= tolerance):
                result.add((face.index, loop.vert.index))
    return result


def assign(bm, mesh, keys, rgba):
    """Reject stale or hidden targets as a group. Count changes after native quantization."""
    grouped = {}
    for fi, vi in keys:
        if not _index(fi) or not _index(vi):
            raise ValueError('Invalid corner index')
        grouped.setdefault(fi, set()).add(vi)
    if not grouped:
        return 0
    color = _rgba(rgba)
    info = _layer(bm, mesh)
    if info is None:
        raise ValueError('Active edit corner color layer unavailable')
    layer, byte = info
    if byte:
        color = _rgba((*Color(color[:3]).from_scene_linear_to_srgb(), color[3]))

    originals = []
    for fi, vertices in grouped.items():
        face = _face(bm, fi)
        if face is None:
            raise ValueError('Face unavailable')
        for loop in face.loops:
            vi = loop.vert.index
            if vi in vertices and _visible(loop):
                raw = tuple(loop[layer])
                if not all(map(isfinite, raw)):
                    raise ValueError('Invalid existing corner color')
                originals.append((loop, raw))
                vertices.remove(vi)
        if vertices:
            raise ValueError('Corner unavailable')

    changed = touched = 0
    try:
        for loop, raw in originals:
            touched += 1
            loop[layer] = color
            changed += tuple(loop[layer]) != raw
    except Exception:
        failure = None
        for index in range(touched - 1, -1, -1):
            loop, raw = originals[index]
            try:
                loop[layer] = raw
            except Exception as exc:
                failure = exc
        if failure is not None:
            raise RuntimeError('Could not restore every original corner color') from failure
        raise
    return changed
