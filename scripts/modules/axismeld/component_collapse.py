# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check surviving members against a uniquely reconstructed pre-merge graph."""
import hashlib
from itertools import permutations

from . import component_evidence as evidence, component_tracking as tracking


def _require(ok):
    if not ok:
        raise tracking.TrackingError('COLLAPSE')


def _winner(token, record, missing, *, triangle=False):
    """Use the operator's order only after the original graph has been proved."""
    field = record.get('mergeTriangle' if triangle else 'mergeCenter')
    _require(type(field) is list and len(field) == 4)
    tag, a, b, check = field
    _require(tag == ('AMMT1' if triangle else 'AMMC1') and type(a) is int and type(b) is int and a != b)
    _require(0 <= a < tracking._LIMIT and 0 <= b < tracking._LIMIT)
    _require(type(check) is str and len(check) == 32)
    owner = record.get('owner', token)
    salt = int(owner[:6], 16)
    expected = {}
    for identity in missing:
        x, y, _ = tracking._encode(identity ^ salt)
        expected[(x + 2048) | ((y + 2048) << 12)] = identity
    _require(a in expected and b in expected)
    message = (f"{tag}/{token}/{owner}/{record['total']}/{record['topology']}/"
               f"{record['digest']}/{a}/{b}")
    try:
        # Checksum only. Respect environments that disable this algorithm.
        checksum = hashlib.md5(message.encode('ascii')).hexdigest()
    except (AttributeError, ValueError, RuntimeError):
        raise tracking.TrackingError('COLLAPSE') from None
    _require(checksum == check)
    return expected[a]


def _points(token, record, part, ids, missing, winner):
    total, count = record['total'], part['count']
    if record['version'] == 1:
        _require(tracking._signature(token, 'POINT', total, count).hexdigest() == part['digest'])
        selected = range(count)
    else:
        data = evidence._decode(total, part)
        selected = {x for x in range(total) if data[x >> 3] & (1 << (x & 7))}
    lost = [x for x in missing if x in selected]
    if lost:
        _require((winner if winner is not None else _winner(token, record, missing)) in lost)
    result = tuple(i for i, x in enumerate(ids) if x in selected or (lost and x == tracking._LIMIT))
    _require(len(result) == count - len(lost) + int(bool(lost)))
    return result, bool(lost)


def _endpoints(edge, ids, spokes):
    a, b = (ids[v.index] for v in edge.verts)
    if a == tracking._LIMIT:
        _require(b in spokes)
        return spokes[b], b
    if b == tracking._LIMIT:
        _require(a in spokes)
        return a, spokes[a]
    return a, b


def _check_edges(token, total, part, boundaries, candidates):
    """Only a selected shared spoke can account for its own missing opposite parent."""
    absent = [i for i, value in enumerate(boundaries) if value is None]
    _require(1 <= len(absent) <= len(candidates) <= 2)
    matches = 0
    for assignment in permutations(candidates, len(absent)):
        for i, boundary in zip(absent, assignment):
            boundaries[i] = boundary
        digest = tracking._signature(token, 'EDGE', total, part['count'])
        for boundary in boundaries:
            tracking._boundary(digest, boundary)
        matches += digest.hexdigest() == part['digest']
    _require(matches == 1)


def survivors(bm, token, record, ids, center, missing, marker, rings, spokes, *, winner=None, shared=()):
    """Caller has proved one inverse contraction. Check all original parents."""
    salt = int(record.get('owner', token)[:6], 16)
    parts = {record['domain']: record} if record['version'] == 1 else record['parts']
    result = {}
    affected = False
    for domain, part in parts.items():
        if domain == 'POINT':
            result[domain], merged = _points(token, record, part, ids, missing, winner)
            affected |= merged
            continue
        elements, layers = tracking._store(bm, domain)
        parents = layers.get(tracking.layer_names(token, domain)[1])
        count = part['count']
        extra = len(shared) if domain == 'EDGE' else 0
        _require(parents is not None and count <= len(elements) + extra)
        candidates = []
        boundaries = [None] * count
        indices = []
        for i, elem in enumerate(elements):
            parent = elem[parents]
            _require(0 <= parent <= count)
            if not parent:
                continue
            _require(boundaries[parent - 1] is None)
            # The witness is an original ring rank, independent of the per-set parent number.
            original = rings[elem[marker] - 1] if domain == 'FACE' else _endpoints(elem, ids, spokes)
            boundaries[parent - 1] = [x ^ salt for x in original]
            if extra and center in elem.verts:
                neighbor = ids[elem.other_vert(center).index]
                if neighbor in shared:
                    loser = missing[1] if winner == missing[0] else missing[0]
                    candidates.append([loser ^ salt, neighbor ^ salt])
            affected |= any(v == center for v in elem.verts)
            indices.append(i)
        if extra and len(indices) < count:
            _check_edges(token, record['total'], part, boundaries, candidates)
            result[domain] = tuple(indices)
            continue
        _require(len(indices) == count)
        digest = tracking._signature(token, domain, record['total'], count)
        for boundary in boundaries:
            tracking._boundary(digest, boundary)
        _require(digest.hexdigest() == part['digest'])
        result[domain] = tuple(indices)
    _require(affected or winner is not None)
    return result
