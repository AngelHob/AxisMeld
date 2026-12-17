# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only proofs for Knife paths and single interior junctions between original edges."""
from collections import defaultdict
from hashlib import sha256
from struct import pack

from . import component_evidence as evidence, component_extrusion as extrusion
from . import component_local as local, component_tracking as tracking


def _require(ok):
    if not ok:
        raise tracking.TrackingError('BEND')


def _identities(bm, points, salt, total, cuts):
    ids, ends, interior = {}, set(), set()
    seen = bytearray(total)
    for v in bm.verts:
        vector = tuple(v[points])
        if vector == (0.0, 0.0, 0.0):
            interior.add(v)
        elif (code := tracking._decode(vector)) is None:
            ends.add(v)
            _require(len(ends) <= 2 * cuts)
        else:
            identity = code ^ salt
            _require(identity < total and not seen[identity])
            seen[identity] = 1
            ids[v] = identity
            continue
        ids[v] = tracking._LIMIT
    _require(0 not in seen and len(ends) >= 2 and interior)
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


def _straight(chains, ends, cuts):
    # A point inserted on an original edge has exactly two surviving segments.
    # A boundary forces both. At an internal seam, a proved chain forces its
    # continuation to the opposite side. Never choose by angle or by proximity.
    known = {edge for chain in chains.values() for edge in chain}
    pending = list(ends)
    while pending:
        end = pending.pop()
        _require(len(end.link_edges) in {3, 4})
        links = set(end.link_edges)
        taken = links & known
        if len(taken) == len(links) - 2:
            continue
        _require(len(taken) < len(links) - 2)
        if len(links) == 3:
            # On a closed mesh the two uncut neighbors can also prove the
            # direction. A run between two interpolants need not be a cut.
            candidates = {e for e in links if e.is_manifold and e.other_vert(end) in ends}
            if len(candidates) > 1:
                continue
        elif taken:
            side, = taken
            children = frozenset(side.link_faces)
            candidates = {e for e in links if children.isdisjoint(e.link_faces)}
        else:
            continue
        _require(len(candidates) == 1 and len(chains) < cuts)
        edge, = candidates
        other = edge.other_vert(end)
        pair = frozenset(edge.link_faces)
        _require(other in ends and edge.is_manifold and edge.is_contiguous and len(pair) == 2)
        _require(pair not in chains)
        chains[pair].add(edge)
        known.add(edge)
        pending.append(other)
    # Unresolved loops and branches have no unique proof.
    _require(len(chains) == cuts)


def _junction(ends, hub, cuts):
    # A later stroke can end exactly on the earlier bend. The radial edges
    # form a cycle in the dual graph, unlike the tree of disjoint cuts.
    spokes = set(hub.link_edges)
    children = set(hub.link_faces)
    _require(len(spokes) == len(children) == len(ends) == cuts + 1)
    _require({e.other_vert(hub) for e in spokes} == ends)
    incident = {}
    pairs = set()
    for edge in spokes:
        pair = frozenset(edge.link_faces)
        _require(edge.is_manifold and edge.is_contiguous and len(pair) == 2)
        _require(pair <= children and pair not in pairs)
        pairs.add(pair)
        incident[edge.other_vert(hub)] = pair
    _require(all(sum(edge in spokes for edge in face.edges) == 2 for face in children))
    # _split_edges still proves every outer interval. _restore checks the
    # entire disk, including connectivity, ordered boundary and original IDs.
    return spokes, incident, [list(children)], dict.fromkeys(children, 0)


def _paths(ends, interior, cuts):
    # All edges along one interior chain separate exactly the same two children.
    # Group by actual incident faces, never by positions, labels or BMesh indices.
    chains = defaultdict(set)
    for vertex in interior:
        _require(len(vertex.link_edges) == len(vertex.link_faces) == 2)
        children = frozenset(vertex.link_faces)
        _require(len(children) == 2)
        chains[children].update(vertex.link_edges)
    _require(0 < len(chains) <= cuts)
    if len(chains) < cuts:
        _straight(chains, ends, cuts)
    incident = defaultdict(set)
    neighbors = defaultdict(set)
    edges = set()
    for children, chain in chains.items():
        path = tracking._walk(chain, closed=False)
        _require(path[0] in ends and path[-1] in ends and all(v in interior for v in path[1:-1]))
        _require(len(path) >= 2 and edges.isdisjoint(chain))
        for edge in chain:
            _require(edge.is_manifold and edge.is_contiguous and set(edge.link_faces) == children)
        edges.update(chain)
        a, b = children
        neighbors[a].add(b)
        neighbors[b].add(a)
        for end in (path[0], path[-1]):
            _require(incident[end].isdisjoint(children))
            incident[end].update(children)
    _require(incident.keys() == ends)
    return edges, incident, neighbors


def _families(neighbors):
    # A bend divides a disk into two. Repeated cuts on that face yield a tree
    # of child faces. The two paths meeting at a seam belong to separate trees.
    unseen = set(neighbors)
    families = []
    parent = {}
    while unseen:
        pending, children = [unseen.pop()], []
        links = 0
        while pending:
            face = pending.pop()
            children.append(face)
            parent[face] = len(families)
            links += len(neighbors[face])
            for other in neighbors[face]:
                if other in unseen:
                    unseen.remove(other)
                    pending.append(other)
        _require(links == 2 * (len(children) - 1))
        families.append(children)
    return families, parent


def _split_edges(incident, chain, parent, ids, points):
    # Removing the interior chains must leave every interpolated endpoint on
    # one simple ordered run between original vertices, even after two cuts.
    sides = {}
    for end, children in incident.items():
        pair = [e for e in end.link_edges if e not in chain]
        _require(len(pair) == 2 and len(children) in {2, 4})
        left, right = (set(e.link_faces) for e in pair)
        _require(left ^ right == children and len(left & right) <= 1)
        _require(all(e.is_boundary or (e.is_manifold and e.is_contiguous) for e in pair))
        sides[end] = pair

    splits, shared = {}, set()
    while sides:
        _, pair = sides.popitem()
        pending, run = list(pair), set()
        while pending:
            edge = pending.pop()
            if edge in run:
                continue
            run.add(edge)
            for end in edge.verts:
                pending.extend(sides.pop(end, ()))
        path = tracking._walk(run, closed=False)
        a, b = ids[path[0]], ids[path[-1]]
        _require(a < tracking._LIMIT and b < tracking._LIMIT and a != b)
        tracking._corners(path, points, closed=False)
        pair = (min(a, b), max(a, b))
        _require(pair not in splits)
        splits[pair] = run
        owners = None
        for edge in run:
            faces = frozenset(parent.get(f, f) for f in edge.link_faces)
            _require(len(faces) == len(edge.link_faces) and (owners is None or owners == faces))
            owners = faces
        if len(owners) == 2:
            # If two original faces shared both sides of a corner, the original
            # vertex and a new bend can trade identities undetectably. Checking
            # child adjacency alone misses that swap after cutting both faces.
            _require(owners not in shared)
            shared.add(owners)
    return splits


def _restore(bm, record, ids, interior, chain, families, parent, splits, owner, points):
    edges = list(splits)
    for edge in bm.edges:
        a, b = (ids[v] for v in edge.verts)
        if a < tracking._LIMIT and b < tracking._LIMIT:
            edges.append((a, b) if a < b else (b, a))
    _require(len(edges) == len(set(edges)) == record['shape'][0])

    restored = {}
    salt = int(owner[:6], 16)
    for children in families:
        # Check every boundary, including faces that are not in the requested set.
        # No detours into another family and no hidden internal boundary runs.
        boundary = set()
        for face in children:
            for edge in face.edges:
                if edge not in chain:
                    _require(edge not in boundary)
                    boundary.add(edge)
        values = [code ^ salt for code in tracking._patch(children, points, interior=interior)]
        _require(len(set(values)) == len(values))
        key = extrusion._ring(values)
        _require(key not in restored)
        restored[key] = children
    for face in bm.faces:
        if face not in parent:
            values = [ids[v] for v in face.verts if ids[v] < tracking._LIMIT]
            _require(len(values) >= 3 and len(set(values)) == len(values))
            key = extrusion._ring(values)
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


def _parents(bm, token, record, chain, families, splits):
    for domain in record.get('parts', (record['domain'],)):
        if domain == 'POINT':
            continue
        layer = tracking._store(bm, domain)[1].get(tracking.layer_names(token, domain)[1])
        _require(layer is not None)
        if domain == 'EDGE':
            _require(all(edge[layer] == 0 for edge in chain))
            _require(all(len({edge[layer] for edge in run}) == 1 for run in splits.values()))
        else:
            _require(all(len({face[layer] for face in family}) == 1 for family in families))


def resolve(bm, token, record):
    """Only proved chains may bypass the zero-vector check inside their parent patch."""
    evidence.validate(token, record)
    _require(all(key in record for key in ('shape', 'topology', 'islands')))
    total = record['total']
    delta = len(bm.verts) - total
    edges, faces, closed = record['shape']
    cuts = len(bm.faces) - faces
    _require(1 <= cuts <= delta - 2 and len(bm.edges) == edges + delta + cuts)
    _require(extrusion._bounded(bm) and all(e.is_manifold for e in bm.edges) == closed)
    owner = record.get('owner', token)
    points = bm.verts.layers.float_vector.get(tracking.layer_names(owner, 'POINT')[0])
    _require(points is not None)
    ids, ends, interior = _identities(bm, points, int(owner[:6], 16), total, cuts)
    if len(interior) == 1 and len((hub := next(iter(interior))).link_edges) in {3, 4}:
        chain, incident, families, parent = _junction(ends, hub, cuts)
    else:
        chain, incident, neighbors = _paths(ends, interior, cuts)
        families, parent = _families(neighbors)
    splits = _split_edges(incident, chain, parent, ids, points)
    _restore(bm, record, ids, interior, chain, families, parent, splits, owner, points)
    _parents(bm, token, record, chain, families, splits)
    return local._members(bm, token, record, list(ids.values()), points, interior=interior)
