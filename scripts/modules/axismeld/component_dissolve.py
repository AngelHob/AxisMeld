# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify one missing face or dissolved edge on a previously closed small mesh."""
from . import component_evidence as evidence, component_extrusion as extrusion
from . import component_local as local, component_tracking as tracking


def _require(ok):
    if not ok:
        raise tracking.TrackingError('DISSOLVE')


def _ordered(rings, slots):
    return all(rings[i] < rings[i + 1] for i in slots)


def _split(record, edges, rings, missing):
    # Only the two recovered slots may affect rank order. Never hash the
    # whole mesh for every possible chord of every polygon.
    n = len(rings)
    invalid = {i for i in range(n - 1) if rings[i] and rings[i + 1] and rings[i] >= rings[i + 1]}
    _require(len(invalid) <= 2)
    present = set(edges)
    attempts = matches = 0
    for rank, ring in enumerate(rings):
        if rank == missing or len(ring) < 4 or invalid - {rank - 1, rank}:
            continue
        checks = {i for i in (rank - 1, rank, missing - 1, missing) if 0 <= i < n - 1}
        for start in range(len(ring) - 2):
            for end in range(start + 2, len(ring) - (start == 0)):
                chord = tuple(sorted((ring[start], ring[end])))
                if chord in present:
                    continue
                first = extrusion._ring(list(ring[start:end + 1]))
                second = extrusion._ring(list(ring[end:] + ring[:start + 1]))
                if (first < second) != (rank < missing):
                    first, second = second, first
                rings[rank], rings[missing] = first, second
                if _ordered(rings, checks):
                    attempts += 1
                    _require(attempts <= 32)
                    if extrusion._digest(record['total'], edges + [chord], rings) == record['topology']:
                        matches += 1
                rings[rank], rings[missing] = ring, None
    _require(matches == 1)


def resolve(bm, token, record):
    """Reconstruct the captured graph in memory, never the deleted member."""
    evidence.validate(token, record)
    total = record['total']
    _require(total == len(bm.verts) <= 2048 and 'witness' in record and 'shape' in record)
    edge_count, face_count, closed = record['shape']
    _require(closed and edge_count <= 4096 and edge_count - len(bm.edges) in (0, 1))
    _require(record['witness'] == face_count == len(bm.faces) + 1 <= 2048)
    _require(all(len(f.verts) <= 32 for f in bm.faces))
    _require(sum(len(f.verts) * (len(f.verts) - 3) // 2 for f in bm.faces) <= 16384)

    owner = record.get('owner', token)
    ids, points = evidence._identities(bm, owner, total, original=True)
    marker = bm.faces.layers.int.get(extrusion.layer_name(owner))
    _require(marker is not None)
    bm.verts.index_update()
    rings = [None] * face_count
    for face in bm.faces:
        rank = face[marker] - 1
        _require(0 <= rank < face_count and rings[rank] is None)
        rings[rank] = extrusion._ring([ids[v.index] for v in face.verts])
    missing = rings.index(None)
    edges, boundary = [], []
    for edge in bm.edges:
        if edge.is_boundary:
            boundary.append(edge)
        else:
            _require(edge.is_manifold and edge.is_contiguous)
        edges.append(tuple(sorted(ids[v.index] for v in edge.verts)))

    if edge_count == len(edges):
        _require(3 <= len(boundary) <= 32)
        path = tracking._walk(boundary, closed=True)
        rings[missing] = extrusion._ring([ids[v.index] for v in path])
        _require(_ordered(rings, range(face_count - 1)))
        _require(extrusion._digest(total, edges, rings) == record['topology'])
    else:
        _require(not boundary)
        _split(record, edges, rings, missing)

    members = local._members(bm, token, record, ids, points)
    parts = {record['domain']: record} if record['version'] == 1 else record['parts']
    _require(all(len(indices) == parts[domain]['count'] for domain, indices in members.items()))
    return members
