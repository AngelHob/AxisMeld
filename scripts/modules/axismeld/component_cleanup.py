# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Protect obvious foreign replacements before releasing unreferenced component layers."""

from . import component_evidence as evidence
from . import component_tracking as tracking


def _foreign_points(bm, layer, owner, total):
    # A valid surviving identity is expected after most edits. Do not require a
    # unique full permutation here: copies, cuts and partial damage are ordinary.
    salt = int(owner[:6], 16)
    impossible = nonzero = 0
    first = None
    constant = True
    for vert in bm.verts:
        vector = tuple(vert[layer])
        if vector == (0.0, 0.0, 0.0):
            continue
        nonzero += 1
        if first is None:
            first = vector
        elif first != vector:
            constant = False
        try:
            code = tracking._decode(vector)
        except tracking.TrackingError:
            impossible += 1
            continue
        if code is not None:
            if code ^ salt < total:
                return False
            impossible += 1
        else:
            # Convex interpolation of valid identities stays above the paraboloid.
            x, y, z = vector
            if z < x * x + y * y - 1 or z > 8388611:
                impossible += 1
    return bool(nonzero and (constant or impossible * 2 > nonzero))


def _original(bm, owner, record):
    if len(bm.verts) != record['total'] or 'topology' not in record:
        return False
    try:
        ids, _ = evidence._identities(bm, owner, record['total'], original=True)
    except tracking.TrackingError:
        return False
    return evidence._topology(bm, ids) == record['topology']


def _foreign_labels(bm, seq, layer, limit, owner, record):
    invalid = plausible = 0
    first = None
    constant = True
    for elem in seq:
        value = elem[layer]
        if first is None:
            first = value
        elif value != first:
            constant = False
        if not 0 <= value <= limit:
            invalid += 1
        elif value:
            plausible += 1
    if invalid and (not plausible or invalid * 2 > len(seq)):
        return True
    # A single parent may legitimately cover an entire patch after subdivision.
    # On an intact base each positive label was assigned to exactly one element.
    return bool(constant and first and len(seq) > 1 and _original(bm, owner, record))


def protected(bm, names, records, *, verified=False):
    """Return names to leave untouched. Only inspect old, already unreferenced layers."""
    keep = set(names)
    checked = set()
    for token, record in records:
        # A relocated layer may have been replaced since the last capture.
        # Without live member verification, no heuristic may release it.
        if 'storage' in record and not verified:
            return set(names)
        owner = evidence.storage(token, record) if record['version'] == 1 else record['owner']
        parts = {record['domain']: record} if record['version'] == 1 else record['parts']
        for name in evidence.layers(token, record):
            if name not in keep or name in checked:
                continue
            checked.add(name)
            suffix = name[-1]
            if suffix == 'p':
                layer = bm.verts.layers.float_vector.get(name)
                if layer is not None and not _foreign_points(bm, layer, owner, record['total']):
                    keep.remove(name)
            elif suffix in 'efw':
                domain = 'EDGE' if suffix == 'e' else 'FACE'
                limit = record['witness'] if suffix == 'w' else parts[domain]['count']
                seq, store = tracking._store(bm, domain)
                layer = store.get(name)
                if layer is not None and not _foreign_labels(bm, seq, layer, limit, owner, record):
                    keep.remove(name)
    return keep
