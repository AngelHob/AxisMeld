# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Reconstruct a single two-segment bevel on a flat quad patch."""
from math import isfinite

from . import component_evidence as evidence, component_extrusion as extrusion, component_tracking as tracking


def _require(ok):
    if not ok:
        raise tracking.TrackingError('BEVEL')


def _edges(bm, ids, points):
    def pair(a, b):
        return tuple(sorted((ids[a.index], ids[b.index])))

    bm.verts.index_update()
    new = {v for v in bm.verts if ids[v.index] == tracking._LIMIT}
    _require(len(new) == 6)
    edges = {pair(*e.verts): (e,) for e in bm.edges if not any(v in new for v in e.verts)}
    reached, cuts = set(), set()
    for v in new:
        _require(len(v.link_edges) == len(v.link_faces) == 4)
        _require(all(e.is_manifold and e.is_contiguous for e in v.link_edges))
        spokes = tuple(e for e in v.link_edges if e.other_vert(v) not in new)
        _require(len(spokes) == 2)
        cuts.update(e for e in v.link_edges if e not in spokes)
        a, b = (e.other_vert(v) for e in spokes)
        reached.update((a, b))
        tracking._corners((a, v, b), points, closed=False)
        segment = b.co - a.co
        length_sq = segment.length_squared
        _require(isfinite(length_sq) and length_sq > 0)
        t = (v.co - a.co).dot(segment) / length_sq
        _require(0 < t < 1 and (v.co - a.co - t * segment).length_squared <= 1e-10 * length_sq)
        key = pair(a, b)
        _require(key not in edges)
        edges[key] = spokes
    _require(len(reached) == 8 and len(cuts) == 6)
    tracking._walk(cuts, closed=True)
    return edges, cuts


def _faces(bm, cuts, points, salt, marker):
    # Joining across the six new cuts must yield six distinct original quads.
    groups = {}
    normal = next(iter(cuts)).link_faces[0].normal
    for edge in cuts:
        a, b = sorted(edge.link_faces, key=lambda f: len(f.verts))
        _require(a not in groups and b not in groups and (len(a.verts), len(b.verts)) in ((3, 5), (4, 4)))
        for face in (a, b):
            area = face.calc_area()
            _require(isfinite(area) and area > 0 and face.normal.dot(normal) > .99999)
        groups[a] = groups[b] = (a, b)
    faces = {}
    for face in bm.faces:
        patch = groups.get(face, (face,))
        if face != patch[0]:
            continue
        if len(patch) == 2:
            codes = tracking._patch(patch, points)
            _require(len(codes) == 4)
        else:
            codes = [tracking._decode(v[points]) for v in face.verts]
            _require(None not in codes)
        ring = extrusion._ring([code ^ salt for code in codes])
        _require(ring not in faces)
        faces[ring] = patch

    # The small triangles can inherit one of the two center faces' origins.
    center = set()
    for rank, ring in enumerate(sorted(faces), 1):
        patch = faces[ring]
        _require(patch[-1][marker] == rank)
        if len(patch) == 2 and len(patch[0].verts) == 4:
            _require(patch[0][marker] == rank)
            center.add(rank)
    _require(len(center) == 2 and all(f[marker] in center for f in groups if len(f.verts) == 3))
    return faces


def _edge_match(patch, tagged, cuts):
    if len(tagged) != 2 or not tagged.difference(patch) <= cuts:
        return False
    if len(patch) == 1:
        # The retained center edge has tags on the two opposite cuts instead.
        edge = patch[0]
        return edge not in tagged and all(any(edge in f.edges for f in cut.link_faces) for cut in tagged)
    if len(tagged.intersection(patch)) != 1:
        return False
    # A neighboring edge can lose its inner segment's tag to a triangle.
    cut, = tagged.difference(patch)
    inner, = set(patch) - tagged
    return any(len(f.verts) == 3 and inner in f.edges for f in cut.link_faces)


def _face_match(patch, tagged, marker):
    if len(patch) != 2 or patch[-1] not in tagged:
        return False
    return (all(f[marker] == patch[-1][marker] for f in tagged) and
            all(len(f.verts) == 3 for f in tagged.difference(patch)))


def resolve(bm, token, record):
    """Run only when the ordinary boundary test failed, never on missing identities."""
    evidence.validate(token, record)
    domain = record['domain']
    _require(domain in ('EDGE', 'FACE') and 'group' not in record)
    _require(all(key in record for key in ('shape', 'witness', 'islands')))
    part = record if record['version'] == 1 else record['parts'][domain]
    total = record['total']
    _require(part['count'] == 1 and len(bm.verts) == total + 6 <= 8192)
    _require(len(bm.edges) == record['shape'][0] + 12 <= 16384)
    _require(len(bm.faces) == record['witness'] + 6 == record['shape'][1] + 6 <= 8192)
    _require(sum(len(f.verts) for f in bm.faces) <= 32768)
    owner = record.get('owner', token)
    salt = int(owner[:6], 16)
    ids, points = evidence._identities(bm, owner, total, original=False)
    evidence._check_shape(bm, token, record)
    evidence._check_islands(bm, ids, record)
    marker = bm.faces.layers.int.get(extrusion.layer_name(owner))
    seq, store = tracking._store(bm, domain)
    layer = store.get(tracking.layer_names(token, domain)[1])
    _require(marker is not None and layer is not None)
    tagged = {item for item in seq if item[layer]}
    _require(1 <= len(tagged) <= 4 and all(item[layer] == 1 for item in tagged))

    if domain == 'FACE':
        rank = next(iter(tagged))[marker]
        _require(tagged == {f for f in bm.faces if f[marker] == rank})

    edges, cuts = _edges(bm, ids, points)
    faces = _faces(bm, cuts, points, salt, marker)
    _require(extrusion._digest(total, edges, faces) == record['topology'])
    matches = []
    for ring, patch in (edges if domain == 'EDGE' else faces).items():
        if domain == 'EDGE':
            if not _edge_match(patch, tagged, cuts):
                continue
        elif not _face_match(patch, tagged, marker):
            continue
        digest = tracking._signature(token, domain, total, 1)
        tracking._boundary(digest, [x ^ salt for x in ring])
        if digest.hexdigest() == part['digest']:
            matches.append(patch)
    _require(len(matches) == 1)
    return {domain: tuple(i for i, v in enumerate(seq) if v in matches[0])}
