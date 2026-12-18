# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Operation-local point membership by BMesh iteration index, never by persistent ID."""

from array import array
import base64
from itertools import chain, compress

from . import component_evidence as evidence


# Expanding a byte at a time keeps iteration bounded even without NumPy.
_FLAGS = tuple(bytes((value >> bit) & 1 for bit in range(8)) for value in range(256))


def _require(ok):
    if not ok:
        raise ValueError('Invalid duplicate point snapshot')


def eligible(total, count):
    # Above the existing sparse transaction budget. Keep small snapshots unchanged.
    return 100_000 <= total <= 1_000_000 and 16_384 < count <= total


def _bits(indices, total):
    try:
        import numpy as np
    except ImportError:
        mask = evidence._mask(range(total), indices)
        data = bytearray((total + 7) // 8)
        for i, flag in enumerate(mask):
            if flag:
                data[i >> 3] |= 1 << (i & 7)
        return bytes(data)
    if type(indices) is array and indices.typecode == 'I' and indices.itemsize == 4:
        items = np.frombuffer(indices, dtype=np.uint32)
        _require(len(items) and items.max() < total)
        mask = np.zeros(total, dtype=np.uint8)
        mask[items] = 1
        _require(np.count_nonzero(mask) == len(items))
    else:
        mask = evidence._mask(range(total), indices)
    return np.packbits(np.frombuffer(mask, dtype=np.uint8), bitorder='little').tobytes()


def pack(indices, total):
    count = len(indices)
    _require(type(total) is int and eligible(total, count))
    data = base64.b64encode(_bits(indices, total)).decode('ascii')
    return dict(total=total, indexBitsV1=dict(codec='bits', count=count, data=data))


class Points:
    """Reusable by both capture and validation. No element wrappers or index lists."""

    __slots__ = ('total', 'data', '_count')

    def __init__(self, total, data, count):
        self.total = total
        self.data = bytes(data)
        self._count = count

    def __len__(self):
        return self._count

    def __iter__(self):
        flags = chain.from_iterable(map(_FLAGS.__getitem__, self.data))
        return compress(range(self.total), flags)

    def matches(self, total, indices):
        return total == self.total and len(indices) == len(self) and _bits(indices, total) == self.data


def remap(value, before, after, mapping):
    """Consume only a map proven bijective by component_duplicate._mapping."""
    _require(isinstance(value, dict) and value.keys() == {'total', 'indexBitsV1'})
    _require(type(before) is int and type(after) is int and before <= after <= 2 * before)
    _require(type(value['total']) is int and value['total'] == before)
    part = value['indexBitsV1']
    _require(isinstance(part, dict) and part.keys() == {'codec', 'count', 'data'})
    count = part['count']
    _require(part['codec'] == 'bits' and type(count) is int and eligible(before, count))
    original = evidence._decode(before, part)
    if mapping is None:
        _require(after == before)
        return Points(before, original, count)

    data = bytearray((after + 7) // 8)
    if isinstance(mapping, dict):
        # _decode proved unused padding zero, including a partially occupied byte.
        data[:len(original)] = original
        for source, target in mapping.items():
            if original[source >> 3] & (1 << (source & 7)):
                data[target >> 3] |= 1 << (target & 7)
                count += 1
    else:
        moved, copies = mapping
        for source in Points(before, original, count):
            target = moved[source]
            data[target >> 3] |= 1 << (target & 7)
            child = copies[source]
            if child != -1:
                data[child >> 3] |= 1 << (child & 7)
                count += 1
    _require(sum(map(int.bit_count, data)) == count)
    return Points(after, data, count)
