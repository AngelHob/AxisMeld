# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Conservative recovery after an edit outside a captured set."""
from array import array
from hashlib import sha256
from struct import pack

from . import component_evidence as evidence, component_tracking as tracking
from .component_tracking import TrackingError


def _require(ok):
    if not ok:
        raise TrackingError('IDENTITY')


def _scan(bm, points, salt, total, *, cuts=None):
    counts = bytearray(total)
    ids = array('I')
    interpolated = None
    for vert in bm.verts:
        code = tracking._decode(vert[points])
        if code is None:
            if cuts is None:
                _require(interpolated is None)
            else:
                cuts.add(vert)
            interpolated = vert
            ids.append(tracking._LIMIT)
            continue
        identity = code ^ salt
        _require(identity < total and counts[identity] < 2)
        counts[identity] += 1
        ids.append(identity)
    return counts, ids, interpolated


def _interior(start, end, value):
    # Intersect the same float32 uncertainty intervals as tracking._corners.
    low, high = 0.0, 1.0
    for a, b, x, error in zip(start, end, value, (0.001, 0.001, 2.0)):
        if a == b:
            if abs(x - a) > error:
                return False
            continue
        fraction = (x - a) / (b - a)
        radius = error / abs(b - a)
        low, high = max(low, fraction - radius), min(high, fraction + radius)
        if low > high:
            return False
    return 0.0 < low <= high < 1.0


def _trim(bm, result, cuts, points, counts, salt):
    """Only a separate open cut with a unique surviving-to-lost edge per new vertex."""
    _require(2 not in counts)
    missing = [tracking._encode(i ^ salt) for i, n in enumerate(counts) if not n]
    used = set()
    budget = 65536
    for v in cuts:
        boundary = [edge for edge in v.link_edges if edge.is_boundary]
        _require(len(boundary) == 2 and any(edge.other_vert(v) in cuts for edge in boundary))
        value = tuple(v[points])
        match = None
        for edge in v.link_edges:
            other = edge.other_vert(v)
            if other in cuts or edge.is_wire:
                continue
            budget -= len(missing)
            _require(budget >= 0)
            start = tuple(other[points])
            for end in missing:
                if _interior(start, end, value):
                    _require(match is None and end not in used)
                    match = end
        _require(match is not None)
        used.add(match)
    _separate(bm, result, cuts)


def _members(bm, token, record, ids, points, *, interior=()):
    total = record['total']
    result = {}
    parts = {record['domain']: record} if record['version'] == 1 else record['parts']
    for domain, part in parts.items():
        if domain != 'POINT':
            result[domain] = evidence._children(bm, token, domain, part, total, points, interior=interior)
            continue
        count = part['count']
        if record['version'] == 1:
            _require(tracking._signature(token, domain, total, count).hexdigest() == part['digest'])
            indices = tuple(i for i, x in enumerate(ids) if x < count)
        else:
            mask = evidence._decode(total, part)
            indices = tuple(i for i, x in enumerate(ids) if x < total and mask[x >> 3] & (1 << (x & 7)))
        _require(len(indices) == count)
        result[domain] = indices
    return result


def _affected(bm, result):
    for domain, indices in result.items():
        seq = tracking._store(bm, domain)[0]
        seq.ensure_lookup_table()
        for index in indices:
            if domain == 'POINT':
                yield seq[index]
            else:
                yield from seq[index].verts


def _bounded(bm):
    return 0 < len(bm.edges) <= 16384 and len(bm.verts) <= 8192 and len(bm.faces) <= 8192


def _stamp(bm, token, record, selection, points, *, capturing=False):
    pending = set(_affected(bm, selection))
    seen = set()
    while pending:
        v = pending.pop()
        seen.add(v)
        for edge in v.link_edges:
            other = edge.other_vert(v)
            if other not in seen:
                pending.add(other)
    if capturing and len(seen) == len(bm.verts):
        return None
    codes = {v: tracking._decode(v[points]) for v in seen}
    _require(None not in codes.values())
    edges = sorted(tuple(sorted(codes[v] for v in e.verts)) for e in bm.edges if e.verts[0] in seen)
    faces = []
    corners = 0
    for face in bm.faces:
        if face.verts[0] not in seen:
            continue
        corners += len(face.verts)
        if corners > 32768:
            return None
        ring = [codes[v] for v in face.verts]
        first = ring.index(min(ring))
        ring = ring[first:] + ring[:first]
        if ring[1] > ring[-1]:
            ring[1:] = reversed(ring[1:])
        faces.append(ring)
    digest = sha256(f"{token}/{record['digest']}/{record.get('topology', '')}".encode('ascii'))
    digest.update(pack('<III', len(seen), len(edges), len(faces)))
    digest.update(pack(f'<{len(codes)}I', *sorted(codes.values())))
    for a, b in edges:
        digest.update(pack('<II', a, b))
    for face in sorted(faces):
        digest.update(pack(f'<{1 + len(face)}I', len(face), *face))
    return digest.hexdigest()


def stamp(bm, token, record, selection):
    """Add bounded proof for island loss to a freshly captured record."""
    if _bounded(bm):
        owner = record.get('owner', token)
        points = bm.verts.layers.float_vector.get(tracking.layer_names(owner, 'POINT')[0])
        if points is None:
            raise TrackingError('LAYER')
        proof = _stamp(bm, token, record, selection, points, capturing=True)
        if proof:
            record['local'] = proof
    return record


def _separate(bm, result, changed):
    # Never accept duplicated or interpolated identities on a member's island.
    pending = list(changed)
    while pending:
        vertex = pending.pop()
        for edge in vertex.link_edges:
            other = edge.other_vert(vertex)
            if other not in changed:
                _require(len(changed) < 8192)
                changed.add(other)
                pending.append(other)
    _require(all(v not in changed for v in _affected(bm, result)))


def _connected(bm):
    # A detached copy may retain each wanted ID exactly once even though the
    # original vertices were removed. A boundary on that copy proves nothing.
    bm.verts.index_update()
    first = next(iter(bm.verts), None)
    if first is None:
        return False
    visited = bytearray(len(bm.verts))
    visited[first.index] = 1
    pending = [first]
    while pending:
        vertex = pending.pop()
        for edge in vertex.link_edges:
            other = edge.other_vert(vertex)
            if not visited[other.index]:
                visited[other.index] = 1
                pending.append(other)
    return 0 not in visited


def resolve(bm, token, record):
    """Run only after strict resolution failed. Never synthesize or replace IDs."""
    evidence.validate(token, record)
    _require(record.get('group', 'MIXED') == 'MIXED')
    total = record['total']
    delta = len(bm.verts) - total
    _require(delta == -1 or 'local' in record)
    owner = token if record['version'] == 1 else record['owner']
    points = bm.verts.layers.float_vector.get(tracking.layer_names(owner, 'POINT')[0])
    if points is None:
        raise TrackingError('LAYER')
    salt = int(owner[:6], 16)
    # Never relax the one-center rule used by component_merge or unwitnessed meshes.
    cuts = set() if 'local' in record and delta < -1 and total <= 8192 and _bounded(bm) else None
    counts, ids, derived = _scan(bm, points, salt, total, cuts=cuts)
    result = _members(bm, token, record, ids, points)
    if 'local' in record:
        _require(_bounded(bm))
        proof = _stamp(bm, token, record, result, points)
        _require(proof is not None and record['local'] == proof)
    else:
        # Without a saved island proof we cannot infer that the changed
        # component was separate when the set was captured.
        _require(derived is None and 2 not in counts and any(e.is_boundary for e in bm.edges))
        if record.get('shape', (0, 0, False))[2]:
            _require(not any(e.is_wire for e in bm.edges))
        if 'witness' in record:
            from .component_extrusion import layer_name
            marker = bm.faces.layers.int.get(layer_name(owner))
            _require(marker is not None)
            seen = set()
            for face in bm.faces:
                rank = face[marker]
                _require(0 < rank <= record['witness'] and rank not in seen)
                seen.add(rank)
        _require(_connected(bm))
        return result
    if delta == 0:
        _require(derived is None and 0 not in counts and 2 not in counts)
    elif delta > 0:
        _require(derived is None and 0 not in counts)
        changed = set()
        for vert, identity in zip(bm.verts, ids):
            if counts[identity] == 2:
                _require(any(tuple(vert[points]) == tuple(edge.other_vert(vert)[points]) for edge in vert.link_edges))
                _require(len(changed) < 8192)
                changed.add(vert)
        _separate(bm, result, changed)
    elif cuts and len(cuts) >= 2:
        _trim(bm, result, cuts, points, counts, salt)
    elif derived is not None:
        _require(delta == -1 and 2 not in counts)
        a, b = (tracking._encode(i ^ salt) for i, n in enumerate(counts) if not n)
        _require(tuple(derived[points]) == tuple((x + y) / 2 for x, y in zip(a, b)))
        _separate(bm, result, {derived})
    else:
        _require(delta < 0 and 2 not in counts)
    return result
