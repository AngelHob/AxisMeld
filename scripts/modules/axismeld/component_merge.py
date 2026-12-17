# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Prove a single interior edge contraction without changing Blender geometry."""
from . import component_evidence as evidence, component_extrusion as extrusion
from . import component_local as local, component_tracking as tracking


def _require(ok):
    if not ok:
        raise tracking.TrackingError('MERGE')


def _fan(center, ids, marker, face_count):
    # Orient every incident polygon as [center, next, ..., previous].
    # On a closed manifold these paths link up into one cycle.
    size = len(center.link_edges)
    _require(4 <= size <= 10 and len(center.link_faces) == size)
    _require(all(e.is_manifold and e.is_contiguous for e in center.link_edges))
    paths = {}
    for face in center.link_faces:
        _require(len(face.verts) <= 32)
        ring = [ids[v.index] for v in face.verts]
        start = ring.index(tracking._LIMIT)
        path = ring[start + 1:] + ring[:start]
        rank = face[marker] - 1
        _require(0 <= rank < face_count and path[0] not in paths)
        paths[path[0]] = (path, rank)
    neighbor = next(iter(paths))
    order = []
    for _ in range(size):
        _require(neighbor in paths)
        path, rank = paths.pop(neighbor)
        order.append((path, rank))
        neighbor = path[-1]
    _require(neighbor == order[0][0][0])
    return order


def _prove(bm, ids, center, missing, marker, record):
    bm.verts.index_update()
    fan = _fan(center, ids, marker, len(bm.faces))
    fixed = [missing]
    for edge in bm.edges:
        a, b = edge.verts
        if a != center and b != center:
            fixed.append(tuple(sorted((ids[a.index], ids[b.index]))))

    # The witness is the rank of the original ring in canonical order.
    rings = [None] * len(bm.faces)
    pending = {rank for _, rank in fan}
    _require(len(pending) == len(fan))
    for face in bm.faces:
        if any(v == center for v in face.verts):
            continue
        rank = face[marker] - 1
        _require(0 <= rank < len(rings) and rank not in pending and rings[rank] is None)
        rings[rank] = extrusion._ring([ids[v.index] for v in face.verts])
    _require(all(a < b for a, b in zip(rings, rings[1:]) if a and b))
    checks = {i for rank in pending for i in (rank - 1, rank) if 0 <= i < len(rings) - 1}

    # Each endpoint originally had at least two incident edges besides the
    # collapsed one. Assign two complementary arcs of spokes to the endpoints.
    size = len(fan)
    a, b = missing
    solution = None
    for start in range(size):
        for length in range(2, size - 1):
            labels = [a if (i - start) % size < length else b for i in range(size)]
            for i, (path, rank) in enumerate(fan):
                first, last = labels[i], labels[(i + 1) % size]
                restored = path + ([last] if first == last else [last, first])
                rings[rank] = extrusion._ring(restored)
            if not all(rings[i] < rings[i + 1] for i in checks):
                continue
            spokes = [tuple(sorted((labels[i], path[0]))) for i, (path, _) in enumerate(fan)]
            if extrusion._digest(record['total'], fixed + spokes, rings) == record['topology']:
                _require(solution is None)
                solution = tuple(rings), {path[0]: labels[i] for i, (path, _) in enumerate(fan)}
    _require(solution is not None)
    return solution


def resolve(bm, token, record, *, inherit=False):
    """Accept unaffected members or explicitly requested, proven survivors of a center merge."""
    evidence.validate(token, record)
    total = record['total']
    _require(record.get('group', 'MIXED') == 'MIXED')
    _require(total == len(bm.verts) + 1 and 'witness' in record)
    lost = record['witness'] - len(bm.faces)
    if lost:
        _require(inherit and lost in (1, 2) and 'mergeTriangle' in record and 'mergeCenter' not in record)
    _require(total <= 8192 and local._bounded(bm) and sum(len(f.verts) for f in bm.faces) <= 32768)
    owner = record.get('owner', token)
    points = bm.verts.layers.float_vector.get(tracking.layer_names(owner, 'POINT')[0])
    marker = bm.faces.layers.int.get(extrusion.layer_name(owner))
    _require(points is not None and marker is not None)
    salt = int(owner[:6], 16)
    counts, ids, center = local._scan(bm, points, salt, total)
    _require(center is not None and 2 not in counts)
    missing = tuple(i for i, n in enumerate(counts) if not n)
    _require(len(missing) == 2)
    a, b = (tracking._encode(i ^ salt) for i in missing)
    _require(tuple(center[points]) == tuple((x + y) / 2 for x, y in zip(a, b)))

    if lost:
        from . import component_triangle, component_collapse
        rings, spokes, shared = component_triangle.prove(bm, ids, center, missing, marker, record)
        winner = component_collapse._winner(token, record, missing, triangle=True)
        spokes.update(dict.fromkeys(shared, winner))
        return component_collapse.survivors(
            bm, token, record, ids, center, missing, marker, rings, spokes, winner=winner, shared=shared)

    try:
        members = local._members(bm, token, record, ids, points)
        parts = {record['domain']: record} if record['version'] == 1 else record['parts']
        _require(all(len(indices) == parts[domain]['count'] for domain, indices in members.items()))
        _require(all(v != center for v in local._affected(bm, members)))
    except tracking.TrackingError:
        if (not inherit or 'shape' not in record or
                (record['domain'] == 'POINT' and 'mergeCenter' not in record)):
            raise
        _require(record['shape'][:2] == [len(bm.edges) + 1, len(bm.faces)])
        from . import component_collapse
        rings, spokes = _prove(bm, ids, center, missing, marker, record)
        return component_collapse.survivors(bm, token, record, ids, center, missing, marker, rings, spokes)
    _prove(bm, ids, center, missing, marker, record)
    return members
