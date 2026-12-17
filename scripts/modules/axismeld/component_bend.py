# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only proof for a single bent Knife path between two original edges."""
from hashlib import sha256
from struct import pack

from . import component_evidence as evidence, component_extrusion as extrusion
from . import component_local as local, component_tracking as tracking


def _require(ok):
    if not ok:
        raise tracking.TrackingError('BEND')


def _identities(bm, points, salt, total):
    ids, ends, interior = {}, set(), set()
    seen = bytearray(total)
    for v in bm.verts:
        vector = tuple(v[points])
        if vector == (0.0, 0.0, 0.0):
            interior.add(v)
        elif (code := tracking._decode(vector)) is None:
            ends.add(v)
            _require(len(ends) <= 2)
        else:
            identity = code ^ salt
            _require(identity < total and not seen[identity])
            seen[identity] = 1
            ids[v] = identity
            continue
        ids[v] = tracking._LIMIT
    _require(0 not in seen and len(ends) == 2 and interior)
    return ids, ends, frozenset(interior)


def _islands(ids):
    # Same partition as evidence._islands, without writing temporary BMesh indices.
    unseen, groups = set(ids), []
    while unseen:
        pending, group = [unseen.pop()], []
        while pending:
            v = pending.pop()
            if ids[v] < tracking._LIMIT:
                group.append(ids[v])
            for edge in v.link_edges:
                other = edge.other_vert(v)
                if other in unseen:
                    unseen.remove(other)
                    pending.append(other)
        _require(group)
        groups.append(sorted(group))
    digest = sha256()
    for group in sorted(groups):
        digest.update(pack(f'<{len(group) + 1}I', len(group), *group))
    return digest.hexdigest()


def _path(ends, interior):
    chain = set()
    for v in interior:
        _require(len(v.link_edges) == 2 and len(v.link_faces) == 2)
        chain.update(v.link_edges)
    path = tracking._walk(chain, closed=False)
    _require({path[0], path[-1]} == ends and set(path[1:-1]) == interior)
    faces = set(path[1].link_faces)
    _require(len(faces) == 2)
    for edge in chain:
        _require(edge.is_manifold and edge.is_contiguous and set(edge.link_faces) == faces)
    # Exactly two simple disks sharing only the single path. All remaining
    # edges must form one cycle, including both cut points.
    a, b = faces
    _require(set(a.verts) & set(b.verts) == set(path))
    _require(set(a.edges) & set(b.edges) == chain)
    boundary = [e for face in faces for e in face.edges if e not in chain]
    ring = tracking._walk(boundary, closed=True)
    _require(ends <= set(ring) and not interior.intersection(ring))
    return chain, faces, ring


def _split_edges(ends, chain, faces, ids, points):
    splits, neighbors = {}, set()
    for end in ends:
        sides = [e for e in end.link_edges if e not in chain]
        _require(len(end.link_edges) == 3 and len(sides) == 2)
        a, b = (e.other_vert(end) for e in sides)
        _require(ids[a] < tracking._LIMIT and ids[b] < tracking._LIMIT and a != b)
        tracking._corners([a, end, b], points, closed=False)
        pair = tuple(sorted((ids[a], ids[b])))
        _require(pair not in splits)
        splits[pair] = sides
        # An optional neighbor on the other side must retain both sub-edges.
        left, right = (set(e.link_faces) for e in sides)
        neighbor = left & right
        _require(left ^ right == faces and len(neighbor) <= 1)
        # Two faces sharing L-V-R admit a second reconstruction: cut LV and VR
        # at A and B with bend I, then swap the point evidence of V and I.
        # A-V-B can now replace A-I-B while preserving the original graph.
        _require(neighbors.isdisjoint(neighbor))
        neighbors.update(neighbor)
        _require(all(e.is_boundary or (e.is_manifold and e.is_contiguous) for e in sides))
    return splits


def _restore(bm, record, ids, ends, faces, ring, splits, owner):
    edges = list(splits)
    for edge in bm.edges:
        a, b = (ids[v] for v in edge.verts)
        if a < tracking._LIMIT and b < tracking._LIMIT:
            edges.append((a, b) if a < b else (b, a))
    _require(len(edges) == len(set(edges)) == record['shape'][0])

    def original(vertices):
        values = [ids[v] for v in vertices if v not in ends]
        _require(len(values) >= 3 and len(set(values)) == len(values) and
                 tracking._LIMIT not in values)
        return extrusion._ring(values)

    merged = original(ring)
    restored = {merged: faces}
    for face in bm.faces:
        if face not in faces:
            key = original(face.verts)
            _require(key not in restored)
            restored[key] = (face,)
    _require(len(restored) == record['shape'][1])
    _require(extrusion._digest(record['total'], edges, restored) == record['topology'])
    _require(_islands(ids) == record['islands'])
    if 'witness' in record:
        marker = bm.faces.layers.int.get(extrusion.layer_name(owner))
        _require(marker is not None and len(restored) == record['witness'])
        for rank, key in enumerate(sorted(restored), 1):
            _require(all(face[marker] == rank for face in restored[key]))


def _parents(bm, token, record, chain, faces, splits):
    for domain in record.get('parts', (record['domain'],)):
        if domain == 'POINT':
            continue
        layer = tracking._store(bm, domain)[1].get(tracking.layer_names(token, domain)[1])
        _require(layer is not None)
        if domain == 'EDGE':
            _require(all(edge[layer] == 0 for edge in chain))
            _require(all(a[layer] == b[layer] for a, b in splits.values()))
        else:
            a, b = faces
            _require(a[layer] == b[layer])


def resolve(bm, token, record):
    """Only a proved chain may bypass the zero-vector check inside its parent patch."""
    evidence.validate(token, record)
    _require(all(key in record for key in ('shape', 'topology', 'islands')))
    total = record['total']
    delta = len(bm.verts) - total
    edges, faces, closed = record['shape']
    _require(delta >= 3 and len(bm.edges) == edges + delta + 1 and len(bm.faces) == faces + 1)
    _require(extrusion._bounded(bm) and all(e.is_manifold for e in bm.edges) == closed)
    owner = record.get('owner', token)
    points = bm.verts.layers.float_vector.get(tracking.layer_names(owner, 'POINT')[0])
    _require(points is not None)
    ids, ends, interior = _identities(bm, points, int(owner[:6], 16), total)
    chain, children, ring = _path(ends, interior)
    splits = _split_edges(ends, chain, children, ids, points)
    _restore(bm, record, ids, ends, children, ring, splits, owner)
    _parents(bm, token, record, chain, children, splits)
    return local._members(bm, token, record, list(ids.values()), points, interior=interior)
