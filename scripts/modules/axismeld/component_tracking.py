# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Persist a single BMesh component domain without retaining Blender references."""

from hashlib import sha256
from math import isfinite
import re
from struct import pack


class TrackingError(ValueError):
    pass


_LIMIT = 1 << 24
# Spread neighboring IDs over the grid to separate their interpolants even at float32 precision.
_STRIDE = 0x9E3779
_INVERSE = pow(_STRIDE, -1, _LIMIT)
_DOMAINS = ('POINT', 'EDGE', 'FACE')


def layer_names(token, domain):
    if not isinstance(token, str) or not re.fullmatch('[0-9a-f]{32}', token) or domain not in _DOMAINS:
        raise TrackingError('DATA')
    prefix = '.axm_' + token
    return (prefix + '_p',) if domain == 'POINT' else (prefix + '_p', prefix + '_' + domain[0].lower())


def _store(bm, domain):
    if domain == 'POINT':
        return bm.verts, bm.verts.layers.float_vector
    elements = bm.edges if domain == 'EDGE' else bm.faces
    return elements, elements.layers.int


def remove(bm, token):
    """Release only the reserved names, on the expected domains and data types."""
    for domain in _DOMAINS:
        name = layer_names(token, domain)[-1]
        _, layers = _store(bm, domain)
        layer = layers.get(name)
        if layer is not None:
            layers.remove(layer)


def _encode(index):
    index = index * _STRIDE % _LIMIT
    x = (index & 4095) - 2048
    y = (index >> 12) - 2048
    return x, y, x * x + y * y + 1


def _decode(vector):
    x, y, z = vector
    if not (-2048 <= x <= 2047 and -2048 <= y <= 2047 and isfinite(z) and z > 0):
        raise TrackingError('IDENTITY')
    if not (x.is_integer() and y.is_integer() and z == x * x + y * y + 1):
        return None
    code = int(x) + 2048 + ((int(y) + 2048) << 12)
    return code * _INVERSE % _LIMIT


def _signature(token, domain, total, count):
    return sha256(f'1/{token}/{domain}/{total}/{count}/'.encode('ascii'))


def _boundary(digest, ids):
    # Canonicalize the ring independently of winding, loop start or edge direction.
    if len(ids) < 2 or None in ids or len(set(ids)) != len(ids):
        raise TrackingError('BOUNDARY')
    start = ids.index(min(ids))
    ring = ids[start:] + ids[:start]
    if ring[1] > ring[-1]:
        ring[1:] = reversed(ring[1:])
    digest.update(pack(f'<{1 + len(ring)}I', len(ring), *ring))


def _new(layers, name, created):
    create = getattr(layers, '_axm_new_v1', None)
    layer = create(name) if create is not None else None
    if layer is None:
        layer = layers.new(name)
    created.append((layers, layer))
    if layer.name != name:
        raise TrackingError('CONFLICT')
    return layer


def capture(bm, token, domain, indices):
    """Write a new generation. Never reuse a token to overwrite prior identities."""
    names = layer_names(token, domain)
    elements, layers = _store(bm, domain)
    total = len(bm.verts)
    if total > _LIMIT:
        raise TrackingError('LIMIT')
    selected = bytearray(len(elements))
    for i in indices:
        if type(i) is not int or not 0 <= i < len(selected) or selected[i]:
            raise TrackingError('INDICES')
        selected[i] = 1
    count = selected.count(1)
    if not count:
        raise TrackingError('EMPTY')

    reserved = {layer_names(token, kind)[-1] for kind in _DOMAINS}
    for seq in (bm.verts, bm.edges, bm.faces, bm.loops):
        for attr in dir(seq.layers):
            if not attr.startswith('_') and reserved.intersection(getattr(seq.layers, attr).keys()):
                raise TrackingError('CONFLICT')

    created = []
    digest = _signature(token, domain, total, count)
    if domain == 'POINT' and 100_000 <= total <= 1_000_000 and getattr(bm, 'is_wrapped', False):
        write = getattr(bm, '_axm_new_points_v1', None)
        if write is not None:
            # Allocate the return value before creating the layer. The caller
            # owns cleanup from the moment we successfully return the record.
            record = dict(version=1, domain=domain, total=total, count=count, digest=digest.hexdigest())
            if write(names[0], bytes(selected)) is not True:
                raise TrackingError('CONFLICT')
            return record
    salt = int(token[:6], 16)
    try:
        points = _new(bm.verts.layers.float_vector, names[0], created)
        # Keep point membership in the ID range [0, count), with no index list on disk.
        member, other = 0, count
        for i, vert in enumerate(bm.verts):
            if domain != 'POINT':
                identity = i
            elif selected[i]:
                identity = member
                member += 1
            else:
                identity = other
                other += 1
            vert[points] = _encode(identity ^ salt)
        if domain != 'POINT':
            parents = _new(layers, names[1], created)
            parent = 0
            for i, elem in enumerate(elements):
                if selected[i]:
                    parent += 1
                    elem[parents] = parent
                    _boundary(digest, [_decode(v[points]) for v in elem.verts])
        return dict(version=1, domain=domain, total=total, count=count, digest=digest.hexdigest())
    except Exception:
        for store, layer in reversed(created):
            store.remove(layer)
        raise


def _walk(edges, *, closed):
    neighbors = {}
    for edge in edges:
        a, b = edge.verts
        neighbors.setdefault(a, []).append(b)
        neighbors.setdefault(b, []).append(a)
    ends = [v for v, adj in neighbors.items() if len(adj) == 1]
    if not neighbors or len(ends) != (0 if closed else 2) or any(len(adj) > 2 for adj in neighbors.values()):
        raise TrackingError('BOUNDARY')
    current = next(iter(neighbors)) if closed else ends[0]
    path = []
    while current in neighbors:
        path.append(current)
        adjacent = neighbors.pop(current)
        current = next((v for v in adjacent if v in neighbors), None)
    if neighbors:
        raise TrackingError('BOUNDARY')
    return path


def _corners(path, points, *, closed):
    # A mislabeled adjacent face can keep all old corners but detour through
    # its own face center. Check the inherited vectors on every boundary run.
    vectors = [tuple(v[points]) for v in path]
    corners = [(i, code) for i, vector in enumerate(vectors) if (code := _decode(vector)) is not None]
    if closed:
        if len(corners) < 3:
            raise TrackingError('BOUNDARY')
        steps = corners[1:] + [(corners[0][0] + len(path), corners[0][1])]
    else:
        if len(corners) != 2 or corners[0][0] != 0 or corners[1][0] != len(path) - 1:
            raise TrackingError('BOUNDARY')
        steps = corners[1:]
    for (start, _), (end, _) in zip(corners, steps):
        a, b = vectors[start], vectors[end % len(path)]
        previous = 0.0
        for i in range(start + 1, end):
            # Invert each float32 component separately. Only accept positions
            # consistent with all three and provably ordered along the edge.
            low, high = 0.0, 1.0
            for x, y, value, error in zip(a, b, vectors[i % len(path)], (0.001, 0.001, 2.0)):
                if x == y:
                    if abs(value - x) > error:
                        raise TrackingError('BOUNDARY')
                    continue
                position = (value - x) / (y - x)
                radius = error / abs(y - x)
                low = max(low, position - radius)
                high = min(high, position + radius)
            if not previous < low <= high < 1.0:
                raise TrackingError('BOUNDARY')
            previous = high
    return [code for _, code in corners]


def _patch(faces, points, *, interior=()):
    # A subdivided face must be a disk with one outer cycle and no old interior vertices.
    incident = {}
    vertices = set()
    for face in faces:
        vertices.update(face.verts)
        for edge in face.edges:
            incident.setdefault(edge, []).append(face)
    if len(vertices) - len(incident) + len(faces) != 1 or any(len(fs) > 2 for fs in incident.values()):
        raise TrackingError('PATCH')
    pending = [faces[0]]
    seen = set(pending)
    while pending:
        for edge in pending.pop().edges:
            for face in incident[edge]:
                if face not in seen:
                    seen.add(face)
                    pending.append(face)
    if len(seen) != len(faces):
        raise TrackingError('PATCH')
    ring = _walk((e for e, fs in incident.items() if len(fs) == 1), closed=True)
    # Only the caller that reconstructed and verified the complete original
    # graph may identify untouched zero vectors on the internal Knife chain.
    for v in vertices.difference(ring):
        if v in interior and tuple(v[points]) == (0, 0, 0):
            continue
        if _decode(v[points]) is not None:
            raise TrackingError('PATCH')
    return _corners(ring, points, closed=True)


def _labels(bm, name, size):
    """Optional signed, little-endian labels in BMesh iteration order."""
    if not 100_000 <= len(bm.verts) <= 1_000_000 or not 0 < size <= (1 << 24):
        return None
    read = getattr(bm, '_axm_labels_v1', None)
    if read is None:
        return None
    try:
        import numpy as np
    except ImportError:
        return None
    raw = read(name)
    if isinstance(raw, bytes) and len(raw) == 4 * size:
        return np.frombuffer(raw, dtype='<i4')
    return None


def _marked(bm, elements, layer, name, count):
    labels = _labels(bm, name, len(elements))
    if labels is not None:
        import numpy as np
        if labels.min() < 0 or labels.max() > count:
            raise TrackingError('PARENT')
        # Bound the extra index array. Equal labels must remain separate children.
        marked = np.count_nonzero(labels)
        if marked <= 1_000_000:
            elements.ensure_lookup_table()
            for index in np.flatnonzero(labels):
                i = int(index)
                yield i, int(labels[i]), elements[i]
            return
        del labels
    for i, elem in enumerate(elements):
        parent = elem[layer]
        if not 0 <= parent <= count:
            raise TrackingError('PARENT')
        if parent:
            yield i, parent, elem


def _children(bm, token, domain, part, total, points, *, interior=()):
    elements, store = _store(bm, domain)
    name = layer_names(token, domain)[1]
    parent_layer = store.get(name)
    count = part['count']
    if parent_layer is None or count > len(elements):
        raise TrackingError('LAYER')
    result = []
    groups = [None] * count
    for i, parent, elem in _marked(bm, elements, parent_layer, name, count):
        result.append(i)
        slot = parent - 1
        group = groups[slot]
        if group is None:
            groups[slot] = elem
        elif isinstance(group, list):
            group.append(elem)
        else:
            groups[slot] = [group, elem]
    digest = _signature(token, domain, total, count)
    for group in groups:
        if group is None:
            raise TrackingError('PARENT')
        if not isinstance(group, list):
            ids = _corners(group.verts, points, closed=domain == 'FACE')
        elif domain == 'EDGE':
            ids = _corners(_walk(group, closed=False), points, closed=False)
        else:
            ids = _patch(group, points, interior=interior)
        _boundary(digest, ids)
    if digest.hexdigest() != part.get('digest') or len(result) < count:
        raise TrackingError('DIGEST')
    return tuple(result)


def _inputs(bm, token, record):
    if not isinstance(record, dict) or type(record.get('version')) is not int or record['version'] != 1:
        raise TrackingError('DATA')
    domain, total, count = (record.get(key) for key in ('domain', 'total', 'count'))
    names = layer_names(token, domain)
    elements, layers = _store(bm, domain)
    if (type(total) is not int or type(count) is not int or
            not 0 < total <= min(_LIMIT, len(bm.verts)) or not 0 < count <= len(elements)):
        raise TrackingError('DATA')
    points = bm.verts.layers.float_vector.get(names[0])
    parents = layers.get(names[-1])
    if points is None or parents is None:
        raise TrackingError('LAYER')
    return domain, total, count, points


def resolve(bm, token, record):
    """Validate all originals before returning current indices. Never select here."""
    domain, total, count, points = _inputs(bm, token, record)
    salt = int(token[:6], 16)
    seen = bytearray(total)
    result = []
    for i, vert in enumerate(bm.verts):
        code = _decode(vert[points])
        if code is None:
            continue
        identity = code ^ salt
        if identity >= total or seen[identity]:
            raise TrackingError('IDENTITY')
        seen[identity] = 1
        if domain == 'POINT' and identity < count:
            result.append(i)
    if 0 in seen:
        raise TrackingError('IDENTITY')

    if domain != 'POINT':
        return _children(bm, token, domain, record, total, points)
    digest = _signature(token, domain, total, count)
    if digest.hexdigest() != record.get('digest') or len(result) < count:
        raise TrackingError('DIGEST')
    return tuple(result)
