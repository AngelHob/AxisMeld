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


def live(bm, names):
    """A positive mark is scoped to one attribute in this edit BMesh only."""
    owned = getattr(bm, '_axm_layer_owned_v1', None)
    return {name for name in names if owned(name) is True} if owned is not None else set()


def surviving(bm, names, record):
    """A rebound group can become unreadable when its original geometry disappears.

    Only the exact same live layers can be released. Require several distinct original
    identities, no invalid codes and actual loss of originals. This is never a recall path.
    """
    owner = record.get('owner', record['storage'])
    point_name = tracking.layer_names(owner, 'POINT')[0]
    owned = live(bm, names | {point_name})
    if point_name not in owned:
        return set()
    layer = bm.verts.layers.float_vector.get(point_name)
    total = record['total']
    if layer is None or total < 3:
        return set()
    present = bytearray(total)
    salt = int(owner[:6], 16)
    for vert in bm.verts:
        try:
            code = tracking._decode(vert[layer])
        except tracking.TrackingError:
            return set()
        if code is None:
            continue
        identity = code ^ salt
        if identity >= total:
            return set()
        present[identity] = 1
    count = present.count(1)
    if count < 3 or count * 2 < total or count == total:
        return set()
    return names & owned


def same_layout(bm, record):
    shape = record.get('shape')
    return ('topology' in record and shape is not None and len(bm.verts) == record['total'] and
            (len(bm.edges), len(bm.faces)) == (shape[0], shape[1]))


def _single_damaged_point(bm, layer, owner, record):
    """Prove a lone damaged value without ever changing the user's data."""
    total = record['total']
    if total < 3 or total != len(bm.verts):
        return False
    from array import array

    ids = array('I')
    seen = bytearray(total)
    salt = int(owner[:6], 16)
    damaged = None
    for i, vert in enumerate(bm.verts):
        try:
            code = tracking._decode(vert[layer])
        except tracking.TrackingError:
            code = None
        value = total if code is None else code ^ salt
        if value >= total:
            if damaged is not None:
                return False
            damaged = i
            ids.append(0)
        else:
            if seen[value]:
                return False
            seen[value] = 1
            ids.append(value)
    if damaged is None or seen.count(0) != 1:
        return False
    ids[damaged] = seen.index(0)
    return evidence._topology(bm, ids) == record['topology']


def unconfirmed(bm, names, token, record):
    """A failed ordinary set on the same-sized mesh may contain one replaced layer."""
    owner = record.get('owner', token)
    point_name = tracking.layer_names(owner, 'POINT')[0]
    try:
        ids, points = evidence._identities(bm, owner, record['total'], original=True)
    except tracking.TrackingError:
        layer = bm.verts.layers.float_vector.get(point_name)
        if (point_name in names and layer is not None and
                not _single_damaged_point(bm, layer, owner, record)):
            return {point_name}
        # Other labels can still be original. Leave their checks to protected().
        return set()

    if evidence._topology(bm, ids) != record['topology']:
        return set()
    keep = set()
    for name in names:
        suffix = name[-1]
        try:
            if suffix == 'w':
                evidence._check_shape(bm, token, record)
            elif suffix in ('e', 'f'):
                domain = 'EDGE' if suffix == 'e' else 'FACE'
                part = record if record['version'] == 1 else record['parts'][domain]
                tracking._children(bm, token, domain, part, record['total'], points)
        except tracking.TrackingError:
            keep.add(name)
    return keep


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
    checked = evidence.user_layers(bm, names)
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
