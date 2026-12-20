# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Native relative-key mask for opt-in, static edge correction copies."""

from hashlib import sha256

from .shape_bake import _array
from .transfer_attributes import _topology


_MARKER = '_axismeld_tension_v1'
_TARGET = 'Select a paintable edge correction copy with its original correction key active at 1'


def _signature(keys, topology):
    digest = sha256(topology)
    digest.update(keys.key_blocks[1].vertex_group.encode('utf-8'))
    for key in keys.key_blocks:
        digest.update(_array(key.points, 'co', 3, 'float32'))
    return digest.hexdigest()


def require(obj, topology=None):
    keys = obj.data.shape_keys
    if (not keys or len(keys.key_blocks) != 2 or obj.active_shape_key_index != 1 or
            not isinstance(keys.get(_MARKER), str) or keys.key_blocks[1].lock_shape or
            keys.key_blocks[1].value != 1.0 or not keys.key_blocks[1].vertex_group):
        raise ValueError(_TARGET)
    # Menu polling stays independent of mesh size. Inspect geometry only on invoke/confirm.
    if topology is not None and keys[_MARKER] != _signature(keys, topology):
        raise ValueError(_TARGET)


def bind(obj, coords):
    """Only called on a fresh copy inside tension_copy's creation transaction."""
    mesh = obj.data
    topology = _topology(mesh)
    if topology is None or mesh.shape_keys or mesh.users != 1:
        raise ValueError
    name = 'Edge Correction'
    index = 1
    while obj.vertex_groups.get(name) or mesh.attributes.get(name):
        name = f'Edge Correction.{index:03d}'
        index += 1
    group = obj.vertex_groups.new(name=name)
    group.add(list(range(len(mesh.vertices))), 1.0, 'REPLACE')
    obj.vertex_groups.active_index = group.index
    basis = obj.shape_key_add(name='Basis', from_mix=False)
    key = obj.shape_key_add(name='Edge Correction', from_mix=False)
    key.points.foreach_set('co', coords.ravel())
    key.relative_key = basis
    key.vertex_group = group.name
    key.value = 1.0
    obj.active_shape_key_index = 1
    keys = mesh.shape_keys
    if not keys.use_relative or key.vertex_group != group.name:
        raise ValueError
    keys[_MARKER] = _signature(keys, topology)


def ensure_result(context, obj, coords):
    import numpy as np

    result = obj.evaluated_get(context.evaluated_depsgraph_get()).data
    actual = _array(result.vertices, 'co', 3, 'float32')
    if actual.shape != coords.shape or not np.allclose(actual, coords, rtol=1e-6, atol=1e-6):
        raise ValueError
