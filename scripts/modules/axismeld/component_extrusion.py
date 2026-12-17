# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Verify closed extrusions of one cap without moving or collapsing Blender geometry."""
from hashlib import sha256
from math import isfinite
from struct import pack

from . import component_tracking as tracking


def _require(value):
    if not value:
        raise tracking.TrackingError('SHELL')


def _ring(ids):
    start = ids.index(min(ids))
    ring = ids[start:] + ids[:start]
    if ring[1] > ring[-1]:
        ring[1:] = reversed(ring[1:])
    return tuple(ring)


def _digest(total, edges, faces):
    # Do not rely on BMesh array order, winding, or a particular loop start.
    h = sha256(b'AxisMeld/mesh/1')
    h.update(pack('<III', total, len(edges), len(faces)))
    for a, b in sorted(edges):
        h.update(pack('<II', a, b))
    for ring in sorted(faces):
        h.update(pack(f'<{1 + len(ring)}I', len(ring), *ring))
    return h.hexdigest()


def _bounded(bm):
    return (len(bm.verts) <= 65536 and len(bm.edges) <= 131072 and len(bm.faces) <= 65536 and
            sum(len(f.verts) for f in bm.faces) <= 262144)


def signature(bm, ids, *, skip_edges=(), skip_faces=()):
    """Return a normalized graph signature, or None for the streaming path."""
    if not bm.faces or not _bounded(bm):
        return None
    bm.verts.index_update()
    edges = []
    for edge in bm.edges:
        if edge not in skip_edges:
            a, b = edge.verts
            x, y = ids[a.index], ids[b.index]
            edges.append((x, y) if x < y else (y, x))
    faces = [_ring([ids[v.index] for v in f.verts]) for f in bm.faces if f not in skip_faces]
    return _digest(len(ids) - len(skip_faces), edges, faces)


def layer_name(owner):
    tracking.layer_names(owner, 'POINT')
    return '.axm_' + owner + '_w'


def _ranked(bm, ids, skip=()):
    bm.verts.index_update()
    pairs = [(_ring([ids[v.index] for v in face.verts]), face) for face in bm.faces if face not in skip]
    pairs.sort(key=lambda pair: pair[0])
    if any(pairs[i][0] == pairs[i - 1][0] for i in range(1, len(pairs))):
        return ()
    return pairs


def capture(bm, ids, owner, created):
    """Retain the origin of new sides even in a point-only set."""
    if (len(bm.faces) > 65536 or sum(len(f.verts) for f in bm.faces) > 262144 or
            not any(all(e.is_manifold and e.is_contiguous for e in f.edges) for f in bm.faces)):
        return None
    ordered = _ranked(bm, ids)
    if not ordered:
        return None
    # Adding the first face layer can reallocate every BMFace.
    bm.faces.index_update()
    order = [f.index for _, f in ordered]
    marker = tracking._new(bm.faces.layers.int, layer_name(owner), created)
    bm.faces.ensure_lookup_table()
    for i, index in enumerate(order, 1):
        bm.faces[index][marker] = i
    return len(ordered)


def _verify_sources(bm, ids, owner, count, cap, walls):
    # The complementary region has the very same collapsed graph. In that
    # case each wall carries the stationary cap's value, not the neighbor's.
    _require(count == len(bm.faces) - len(walls))
    marker = bm.faces.layers.int.get(layer_name(owner))
    _require(marker is not None)
    ordered = _ranked(bm, ids, walls)
    _require(len(ordered) == count and all(face[marker] == i for i, (_, face) in enumerate(ordered, 1)))
    _require(all(side[marker] == other[marker] != cap[marker] for side, other in walls.items()))


def _columns(bm, layer, total, salt):
    ids, counts = [], [0] * total
    bm.verts.index_update()
    for v in bm.verts:
        code = tracking._decode(v[layer])
        _require(code is not None)
        identity = code ^ salt
        _require(identity < total)
        ids.append(identity)
        counts[identity] += 1
    levels = max(counts) - 1
    _require(1 <= levels <= 8 and all(n in (1, levels + 1) for n in counts))
    size = counts.count(levels + 1)
    _require(size >= 3)
    caps = []
    for f in bm.faces:
        if len(f.verts) != size:
            continue
        ring = {ids[v.index] for v in f.verts}
        if (len(ring) == size and all(counts[i] > 1 for i in ring) and
                all(len(v.link_edges) == len(v.link_faces) == 3 for v in f.verts)):
            caps.append(f)
    _require(len(caps) == 1)
    return ids, caps[0], levels


def _other(edge, face):
    _require(edge.is_manifold and edge.is_contiguous)
    a, b = edge.link_faces
    _require(face == a or face == b)
    return b if face == a else a


def _shell(ids, cap, levels):
    area = cap.calc_area()
    _require(isfinite(area) and area > 0)
    walls, rims, bridges, copies = {}, {}, set(), set()
    row = {e: cap for e in cap.edges}
    direction = None
    for depth in range(levels):
        # Each column advances by exactly one edge between matching identities.
        below = {}
        for edge in row:
            for v in edge.verts:
                if v in below:
                    continue
                _require(v not in copies and len(v.link_edges) == len(v.link_faces) == (4 if depth else 3))
                links = [e for e in v.link_edges if e not in bridges and ids[e.other_vert(v).index] == ids[v.index]]
                _require(len(links) == 1)
                bridge = links[0]
                u = bridge.other_vert(v)
                delta = v.co - u.co
                _require(isfinite(delta.length_squared) and delta.length_squared > 0)
                if levels > 1:
                    height = delta.dot(cap.normal)
                    _require(isfinite(height) and height != 0)
                    if direction is None:
                        direction = height > 0
                    _require((height > 0) == direction)
                below[v] = u
                copies.add(v)
                bridges.add(bridge)

        next_row = {}
        for edge, above in row.items():
            side = _other(edge, above)
            area = side.calc_area()
            _require(side not in walls and len(side.verts) == 4 and isfinite(area) and area > 0)
            a, b = edge.verts
            u, v = below[a], below[b]
            lower = None
            for e in side.edges:
                if e == edge:
                    continue
                if set(e.verts) == {u, v}:
                    lower = e
                else:
                    _require(e in bridges and e.is_manifold and e.is_contiguous)
            _require(lower is not None and lower not in next_row)
            for rim in (edge, lower):
                length = rim.calc_length()
                _require(isfinite(length) and length > 0)
            if levels > 1:
                # bmo_extrude.cc places the original rim first and its copy
                # third. Extruding the base away from a previous wall can
                # otherwise reproduce the very same labels and collapsed graph.
                loops = tuple(side.loops)
                _require(loops[0].edge == lower and loops[2].edge == edge)
            rims[edge] = lower
            walls[side] = _other(lower, side)
            next_row[lower] = side
        row = next_row
    _require(len(walls) == len(rims) == len(bridges) == len(copies) == levels * len(cap.verts))
    _require(all(v not in copies for v in below.values()))
    _require(all(walls[f] not in walls and walls[f] != cap for f in row.values()))
    return walls, rims, bridges, {v.index for v in copies}


def _originals(seq, layer, skip, domain, token, total, part, points):
    count = part['count']
    _require(count <= len(seq))
    parents = [None] * count
    selected = []
    for index, element in enumerate(seq):
        if element in skip:
            continue
        parent = element[layer]
        if parent:
            _require(0 < parent <= count and parents[parent - 1] is None)
            parents[parent - 1] = element
            selected.append(index)
    digest = tracking._signature(token, domain, total, count)
    for parent in parents:
        _require(parent is not None)
        tracking._boundary(digest, [tracking._decode(v[points]) for v in parent.verts])
    _require(digest.hexdigest() == part['digest'])
    return selected


def resolve(bm, token, record):
    # A signature is available for new, bounded generations only. Legacy files
    # continue through their existing validation, never through a guessed match.
    from . import component_evidence as evidence
    evidence.validate(token, record)
    total = record['total']
    _require('topology' in record and 3 <= len(bm.verts) - total <= 4096 and _bounded(bm))
    owner = record.get('owner', token)
    points = bm.verts.layers.float_vector.get(tracking.layer_names(owner, 'POINT')[0])
    _require(points is not None)
    ids, cap, levels = _columns(bm, points, total, int(owner[:6], 16))
    walls, rims, bridges, copies = _shell(ids, cap, levels)
    _verify_sources(bm, ids, owner, record.get('witness'), cap, walls)
    extra = set(rims) | bridges
    _require(signature(bm, ids, skip_edges=extra, skip_faces=walls) == record['topology'])

    parts = {record['domain']: record} if record['version'] == 1 else record['parts']
    result = {}
    for domain, part in parts.items():
        count = part['count']
        if domain == 'POINT':
            if record['version'] == 1:
                digest = tracking._signature(token, domain, total, count)
                _require(digest.hexdigest() == record['digest'])
                chosen = (i for i, value in enumerate(ids) if value < count)
            else:
                mask = evidence._decode(total, part)
                chosen = (i for i, value in enumerate(ids) if mask[value >> 3] & (1 << (value & 7)))
            indices = [i for i in chosen if i not in copies]
            _require(len(indices) == count)
        else:
            seq, store = tracking._store(bm, domain)
            layer = store.get(tracking.layer_names(token, domain)[1])
            _require(layer is not None)
            if domain == 'EDGE':
                _require(all(upper[layer] == lower[layer] for upper, lower in rims.items()))
                _require(not any(e[layer] for e in bridges))
                indices = _originals(seq, layer, extra, domain, token, total, part, points)
            else:
                # Side quads can inherit data from the *adjacent* face. Only
                # expand membership from the one cap whose boundary was proven.
                _require(all(side[layer] == other[layer] for side, other in walls.items()))
                indices = _originals(seq, layer, walls, domain, token, total, part, points)
                if cap[layer]:
                    indices.extend(i for i, f in enumerate(seq) if f in walls)
                    indices.sort()
        result[domain] = tuple(indices)
    return result
