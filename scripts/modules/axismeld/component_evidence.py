# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""One generation of point identities may serve multiple sets on the same BMesh."""
from array import array
import base64
import binascii
import json
from hashlib import sha256
import re
from struct import pack
import sys
import zlib

from . import component_extrusion as extrusion
from . import component_tracking as tracking
from .component_tracking import TrackingError


_DOMAINS = ('POINT', 'EDGE', 'FACE')
_HASH = re.compile('[0-9a-f]{64}').fullmatch
_LAYER = re.compile(r'\.axm_[0-9a-f]{32}_([pefw])').fullmatch


def _check(value):
    if not value:
        raise TrackingError('DATA')


def _digest(value):
    _check(isinstance(value, str) and _HASH(value))


def _capacity(total, count):
    return (total + 7) // 8, min(count, total - count) * 3


def _seal(token, record):
    digest = sha256(f"2/{token}/{record['owner']}/{record['total']}/{record['topology']}".encode('ascii'))
    if 'shape' in record:
        edges, faces, closed = record['shape']
        digest.update(f"/s/{edges}/{faces}/{int(closed)}".encode('ascii'))
    if 'islands' in record:
        digest.update(record['islands'].encode('ascii'))
    if 'witness' in record:
        digest.update(f"/w/{record['witness']}".encode('ascii'))
    for domain in _DOMAINS:
        part = record['parts'].get(domain)
        if part is not None:
            digest.update(f"/{domain}/{part['count']}/".encode('ascii'))
            if domain == 'POINT':
                digest.update(part['codec'].encode('ascii'))
                digest.update(part['data'].encode('ascii'))
            else:
                digest.update(part['digest'].encode('ascii'))
    return digest.hexdigest()


def _validate_part(domain, total, part):
    _check(isinstance(part, dict))
    count = part.get('count')
    _check(type(count) is int and 0 < count <= (total if domain == 'POINT' else 0x7fffffff))
    if domain != 'POINT':
        _digest(part.get('digest'))
        return
    codec, data = part.get('codec'), part.get('data')
    size, sparse = _capacity(total, count)
    _check(codec in ('ids', 'bits', 'zip') and isinstance(data, str))
    if codec == 'ids':
        _check(sparse <= size)
        size = sparse
    bound = 4 * ((size + 2) // 3)
    _check((0 < len(data) <= bound if codec == 'zip' else len(data) == bound) and data.isascii())


def binding(token, record):
    """Tie a relocated generation to its logical key, independent of mutable copy/merge notes."""
    # The v2 digest already seals the potentially large parts. V1 has no
    # comparable directory checksum, so also cover its domain, count and base.
    fields = ('storage', 'version', 'domain', 'total', 'count', 'owner', 'digest', 'witness',
              'topology', 'shape', 'islands', 'local')
    payload = ['AMCS1/storage', token, [(key, record[key]) for key in fields if key in record]]
    return sha256(json.dumps(payload, separators=(',', ':'), allow_nan=False).encode('ascii')).hexdigest()


def storage(token, record):
    """The catalog key survives edits, even when the original layer ids must change."""
    if 'storage' not in record:
        _check('binding' not in record)
        return token
    physical = record['storage']
    tracking.layer_names(physical, 'POINT')
    _digest(record.get('binding'))
    _check(physical != token and record['binding'] == binding(token, record))
    return physical


def validate(token, record):
    """Check the directory without accessing BMesh or inflating a payload."""
    tracking.layer_names(token, 'POINT')
    _check(isinstance(record, dict) and type(record.get('version')) is int)
    token = storage(token, record)
    total, domain = record.get('total'), record.get('domain')
    _check(type(total) is int and 0 < total <= tracking._LIMIT)
    if 'topology' in record:
        _digest(record['topology'])
    if 'shape' in record:
        shape = record['shape']
        _check(isinstance(shape, list) and len(shape) == 3 and
               all(type(n) is int and 0 <= n <= 0x7fffffff for n in shape[:2]) and type(shape[2]) is bool)
    if 'islands' in record:
        _digest(record['islands'])
    if 'witness' in record:
        _check('topology' in record and type(record['witness']) is int and 0 < record['witness'] <= 65536)
    if record['version'] == 1:
        _check(domain in _DOMAINS and 'owner' not in record and 'parts' not in record)
        count = record.get('count')
        _check(type(count) is int and 0 < count <= (total if domain == 'POINT' else 0x7fffffff))
        _digest(record.get('digest'))
        if 'storage' in record and domain == 'POINT':
            _check(record['digest'] == tracking._signature(token, domain, total, count).hexdigest())
        return
    _check(record['version'] == 2 and 'topology' in record)
    tracking.layer_names(record.get('owner'), 'POINT')
    parts = record.get('parts')
    _check(isinstance(parts, dict) and parts and parts.keys() <= set(_DOMAINS))
    _check(domain == (next(iter(parts)) if len(parts) == 1 else 'MIXED'))
    for kind, part in parts.items():
        _validate_part(kind, total, part)
    _check(record.get('digest') == _seal(token, record))


def layers(token, record):
    validate(token, record)
    token = storage(token, record)
    owner = record.get('owner', token)
    names = {tracking.layer_names(owner, 'POINT')[0]}
    if 'witness' in record:
        names.add(extrusion.layer_name(owner))
    for kind in record.get('parts', (record['domain'],)):
        if kind != 'POINT':
            names.add(tracking.layer_names(token, kind)[1])
    return frozenset(names)


def user_layers(bm, names):
    """Current edit-session replacements. Missing marks leave legacy evidence checks in force."""
    replaced = getattr(bm, '_axm_layer_user_v1', None)
    return {name for name in names if replaced(name) is True} if replaced is not None else set()


def _user_base(bm, owner, record):
    names = [tracking.layer_names(owner, 'POINT')[0]]
    if 'witness' in record:
        names.append(extrusion.layer_name(owner))
    return user_layers(bm, names)


def remove(bm, names):
    """Recheck after any RNA callbacks, including on failed publication."""
    skipped = user_layers(bm, names)
    targets = []
    for name in names:
        match = isinstance(name, str) and _LAYER(name)
        _check(match)
        domain = 'FACE' if match[1] == 'w' else _DOMAINS['pef'.index(match[1])]
        if name not in skipped:
            targets.append((tracking._store(bm, domain)[1], name))
    for store, name in targets:
        layer = store.get(name)
        if layer is not None:
            store.remove(layer)
    return not skipped


def _encode(ids, selected):
    total, count = len(ids), selected.count(1)
    size, sparse = _capacity(total, count)
    if sparse <= size:
        want = int(count <= total // 2)
        data = bytearray()
        for i, flag in enumerate(selected):
            if flag == want:
                data.extend(ids[i].to_bytes(3, 'little'))
        codec = 'ids'
    else:
        data = bytearray(size)
        for i, flag in enumerate(selected):
            if flag:
                identity = ids[i]
                data[identity >> 3] |= 1 << (identity & 7)
        return _encode_bits(data, count)
    return dict(count=count, codec=codec, data=base64.b64encode(data).decode('ascii'))


def _encode_bits(data, count):
    compressed = zlib.compress(data, level=1)
    if len(compressed) < len(data):
        codec, data = 'zip', compressed
    else:
        codec = 'bits'
    return dict(count=count, codec=codec, data=base64.b64encode(data).decode('ascii'))


def _decode(total, part):
    _validate_part('POINT', total, part)
    count, codec = part['count'], part['codec']
    size, sparse = _capacity(total, count)
    try:
        data = base64.b64decode(part['data'], validate=True)
        if codec == 'zip':
            stream = zlib.decompressobj()
            data = stream.decompress(data, size + 1)
            _check(stream.eof and not stream.unused_data and not stream.unconsumed_tail)
    except (binascii.Error, zlib.error) as exc:
        raise TrackingError('DATA') from exc
    if codec == 'ids':
        _check(len(data) == sparse)
        inverse = count > total // 2
        bitmap = bytearray([255 if inverse else 0]) * size
        for i in range(0, sparse, 3):
            identity = int.from_bytes(data[i:i + 3], 'little')
            _check(identity < total)
            mask = 1 << (identity & 7)
            _check(bool(bitmap[identity >> 3] & mask) == inverse)
            bitmap[identity >> 3] ^= mask
        return bitmap
    _check(len(data) == size and (not total % 8 or not data[-1] >> (total % 8)))
    _check(sum(map(int.bit_count, data)) == count)
    return data


def _native_read(bm, name):
    """Optional read-only BMesh binding. None requests the complete topology stream."""
    if sys.byteorder == 'little' and 100_000 <= len(bm.verts) <= 1_000_000:
        read = getattr(bm, '_axm_read_v1', None)
        if read is not None:
            return read(name)
    return None


def _bulk_identities(bm, layer, salt, total):
    """Scan all originals in BMesh order. An interpolant here implies a missing ID."""
    from itertools import chain
    try:
        import numpy as np
    except ImportError:
        return None

    raw = _native_read(bm, layer.name)
    if isinstance(raw, bytes) and len(raw) == 12 * total:
        vectors = np.frombuffer(raw, dtype=np.float32)
    else:
        vectors = np.fromiter(chain.from_iterable(v[layer] for v in bm.verts), dtype=np.float32, count=3 * total)
    return _vector_ids(vectors, salt, total)


def _vector_ids(vectors, salt, total):
    import numpy as np
    _check(len(vectors) == 3 * total)
    x, y, z = vectors[::3], vectors[1::3], vectors[2::3]
    if not np.isfinite(vectors).all() or not ((x >= -2048) & (x <= 2047) & (y >= -2048) & (y <= 2047)).all():
        raise TrackingError('IDENTITY')
    # After the integer check every intermediate is exact in float32 (max 8388609).
    if not ((x == np.trunc(x)) & (y == np.trunc(y))).all() or not (z == x * x + y * y + 1).all():
        raise TrackingError('IDENTITY')
    codes = (x + 2048).astype(np.uint32) | ((y + 2048).astype(np.uint32) << 12)
    values = ((codes * np.uint32(tracking._INVERSE)) & (tracking._LIMIT - 1)) ^ salt
    if values.max() >= total:
        raise TrackingError('IDENTITY')
    seen = np.zeros(total, dtype=np.bool_)
    seen[values] = True
    if not seen.all():  # Exactly N values covering N IDs also proves uniqueness.
        raise TrackingError('IDENTITY')
    ids = array('I')
    ids.frombytes(memoryview(values).cast('B'))
    return ids


def _descendant_ids(raw, salt, total, current):
    """Decode a complete traversal including a bounded number of interpolants."""
    if (sys.byteorder != 'little' or array('I').itemsize != 4 or
            type(total) is not int or type(current) is not int or
            not 100_000 <= total <= 1_000_000 or not 1 <= current - total <= 4096 or
            type(raw) is not bytes or len(raw) != 12 * current):
        return None
    try:
        import numpy as np
    except ImportError:
        return None

    points = np.frombuffer(raw, dtype=np.float32).reshape(current, 3)
    x, y, z = points.T
    # As in tracking._decode, bad coordinates are never interpolants.
    if (not np.isfinite(points).all() or not (z > 0).all() or
            not ((x >= -2048) & (x <= 2047) & (y >= -2048) & (y <= 2047)).all()):
        raise TrackingError('IDENTITY')
    # A subnormal coordinate is an interpolant. Only square integer candidates,
    # even when an add-on asks NumPy to raise on floating-point underflow.
    xi, yi = np.trunc(x), np.trunc(y)
    original = (x == xi) & (y == yi) & (z == xi * xi + yi * yi + 1)
    if np.count_nonzero(original) != total:
        raise TrackingError('IDENTITY')
    # Exactly total candidates: _vector_ids proves uniqueness and coverage.
    verified = _vector_ids(points[original].ravel(), salt, total)
    values = np.full(current, tracking._LIMIT, dtype=np.uint32)
    values[original] = np.frombuffer(verified, dtype=np.uint32)
    ids = array('I')
    ids.frombytes(memoryview(values).cast('B'))
    return ids


def _identities(bm, owner, total, *, original):
    """Use an impossible ID for descendants; a shared base cannot contain any."""
    layer = bm.verts.layers.float_vector.get(tracking.layer_names(owner, 'POINT')[0])
    if layer is None or total > len(bm.verts):
        raise TrackingError('LAYER')
    salt = int(owner[:6], 16)
    if 100_000 <= total == len(bm.verts) <= 1_000_000 and array('I').itemsize == 4:
        batch = _bulk_identities(bm, layer, salt, total)
        if batch is not None:
            return batch, layer
    elif (not original and 100_000 <= total <= 1_000_000 and
          1 <= len(bm.verts) - total <= 4096 and sys.byteorder == 'little' and array('I').itemsize == 4):
        read = getattr(bm, '_axm_descendants_v1', None)
        if read is not None:
            ids = _descendant_ids(read(layer.name, total), salt, total, len(bm.verts))
            if ids is not None:
                return ids, layer
    seen = bytearray(total)
    ids = array('I')
    for vert in bm.verts:
        code = tracking._decode(vert[layer])
        if code is None:
            if original:
                raise TrackingError('IDENTITY')
            ids.append(tracking._LIMIT)
            continue
        identity = code ^ salt
        if identity >= total or seen[identity]:
            raise TrackingError('IDENTITY')
        seen[identity] = 1
        ids.append(identity)
    if 0 in seen:
        raise TrackingError('IDENTITY')
    return ids, layer


def _shape(bm):
    return [len(bm.edges), len(bm.faces), bool(bm.faces) and all(e.is_manifold for e in bm.edges)]


def _check_shape(bm, token, record):
    """Every original point survived. Losing entire faces can still indicate a replacement."""
    if 'shape' in record:
        edges, faces, _ = record['shape']
        if len(bm.edges) < edges or len(bm.faces) < faces:
            raise TrackingError('ORIGINS')
    if 'witness' not in record:
        return
    name = extrusion.layer_name(record.get('owner', token))
    marker = bm.faces.layers.int.get(name)
    if marker is None:
        raise TrackingError('ORIGINS')
    labels = tracking._labels(bm, name, len(bm.faces))
    if labels is not None:
        import numpy as np
        if labels.min() < 0 or labels.max() > record['witness']:
            raise TrackingError('ORIGINS')
        found = np.zeros(record['witness'] + 1, dtype=np.bool_)
        found[labels] = True
        if not found[1:].all():
            raise TrackingError('ORIGINS')
        return
    seen = bytearray(record['witness'] + 1)
    seen[0] = 1  # New faces are allowed to have no source.
    for face in bm.faces:
        rank = face[marker]
        if not 0 <= rank < len(seen):
            raise TrackingError('ORIGINS')
        seen[rank] = 1
    if 0 in seen:
        raise TrackingError('ORIGINS')


def _islands(bm, ids):
    """Hash the original ID partition. Indices, winding and edge order may change."""
    bm.verts.index_update()
    visited = bytearray(len(ids))
    digest = sha256()
    groups = []
    for first in bm.verts:
        if visited[first.index]:
            continue
        pending = [first]
        visited[first.index] = 1
        group = []
        while pending:
            v = pending.pop()
            if ids[v.index] < tracking._LIMIT:
                group.append(ids[v.index])
            for edge in v.link_edges:
                other = edge.other_vert(v)
                if not visited[other.index]:
                    pending.append(other)
                    visited[other.index] = 1
        if group:
            groups.append(sorted(group))
    for group in sorted(groups):
        digest.update(pack(f'<{len(group) + 1}I', len(group), *group))
    return digest.hexdigest()


def _check_islands(bm, ids, record):
    # Duplicate a patch, then delete the original: every old ID can be present
    # exactly once but the remaining patch is no longer part of the same mesh island.
    if 'islands' in record and _islands(bm, ids) != record['islands']:
        raise TrackingError('ISLANDS')


def _topology(bm, ids):
    return _topology_shape(bm, ids)[0]


def _topology_digest(ids, edges, faces):
    digest = sha256(pack('<III', len(ids), edges, faces))
    if sys.byteorder == 'little':
        digest.update(ids)
    else:
        values = array('I', ids)
        values.byteswap()
        digest.update(values)
    return digest


def _topology_shape(bm, ids):
    canonical = extrusion.signature(bm, ids)
    if canonical:
        return canonical, None
    # Stream larger meshes with bounded memory. Be conservative on reordering.
    digest = _topology_digest(ids, len(bm.edges), len(bm.faces))
    # The native stream is available only after checking every vertex index.
    # Reuse the manifold check from that same traversal for this capture only.
    raw = _native_read(bm, None)
    if (isinstance(raw, bytes) and len(raw) >= 1 + 8 * len(bm.edges) + 16 * len(bm.faces)
            and len(raw) % 4 == 1 and raw[0] in (0, 1)):
        digest.update(memoryview(raw)[1:])
        return digest.hexdigest(), [len(bm.edges), len(bm.faces), bool(raw[0])]
    bm.verts.index_update()
    for edge in bm.edges:
        a, b = edge.verts
        digest.update(pack('<II', a.index, b.index))
    for face in bm.faces:
        digest.update(pack(f'<{1 + len(face.verts)}I', len(face.verts), *(v.index for v in face.verts)))
    return digest.hexdigest(), None


def _share(bm, candidates):
    checked = set()
    for token, record in candidates:
        validate(token, record)
        token = storage(token, record)
        owner = record.get('owner', token)
        if owner in checked or 'topology' not in record or record['total'] != len(bm.verts):
            continue
        checked.add(owner)
        if _user_base(bm, owner, record):
            continue
        try:
            _check_shape(bm, token, record)
            ids, points = _identities(bm, owner, record['total'], original=True)
        except TrackingError:
            continue
        topology, shape = _topology_shape(bm, ids)
        if topology == record['topology']:
            return owner, ids, points, topology, record.get('witness'), shape
    return None


def _mask(elements, indices):
    mask = bytearray(len(elements))
    for i in indices:
        if type(i) is not int or not 0 <= i < len(mask) or mask[i]:
            raise TrackingError('INDICES')
        mask[i] = 1
    if 1 not in mask:
        raise TrackingError('EMPTY')
    return mask


def _parents(bm, token, domain, selected, points, created):
    elements, store = tracking._store(bm, domain)
    layer = tracking._new(store, tracking.layer_names(token, domain)[1], created)
    count = selected.count(1)
    digest = tracking._signature(token, domain, len(bm.verts), count)
    parent = 0
    for i, element in enumerate(elements):
        if selected[i]:
            parent += 1
            element[layer] = parent
            tracking._boundary(digest, [tracking._decode(v[points]) for v in element.verts])
    return dict(count=count, digest=digest.hexdigest())


class FreshBase:
    """One mesh, new layers only. Discard before validating the completed records."""

    def __init__(self, bm):
        self.bm = bm
        self.base = None

    def remember(self, owner, record, ids):
        if self.base is None:
            _check(len(ids) == record['total'] and owner == record.get('owner', owner))
            self.base = (owner, record, ids)

    def share(self, bm, token):
        _check(self.bm is bm)
        if self.base is None:
            return None
        owner, record, ids = self.base
        _check(owner != token and len(ids) == len(bm.verts))
        # Adding layers can invalidate handles. Only the scalar record and ID
        # array can be reused. The geometry has not changed during staging.
        layer = bm.verts.layers.float_vector.get(tracking.layer_names(owner, 'POINT')[0])
        if layer is None or _user_base(bm, owner, record):
            raise TrackingError('LAYER')
        return owner, ids, layer, record['topology'], record.get('witness'), record['shape']


def capture(bm, token, selection, candidates=(), *, fresh=None):
    """Candidates must exclude records being replaced on this mesh."""
    _check(isinstance(selection, dict) and selection and selection.keys() <= set(_DOMAINS))
    total = len(bm.verts)
    if total > tracking._LIMIT:
        raise TrackingError('LIMIT')
    reserved = {tracking.layer_names(token, kind)[-1] for kind in _DOMAINS}
    reserved.add(extrusion.layer_name(token))
    for seq in (bm.verts, bm.edges, bm.faces, bm.loops):
        for attr in dir(seq.layers):
            if not attr.startswith('_') and reserved.intersection(getattr(seq.layers, attr).keys()):
                raise TrackingError('CONFLICT')
    candidates = tuple(candidates)
    if any(token in (key, record.get('owner'), record.get('storage')) for key, record in candidates):
        raise TrackingError('CONFLICT')
    _check(fresh is None or not candidates)
    shared = fresh.share(bm, token) if fresh is not None else _share(bm, candidates)
    created = []
    if shared is None and len(selection) == 1:
        domain, indices = next(iter(selection.items()))
        record = tracking.capture(bm, token, domain, indices)
        try:
            ids, _ = _identities(bm, token, total, original=True)
            record['topology'], shape = _topology_shape(bm, ids)
            record['shape'] = shape or _shape(bm)
            if extrusion._bounded(bm):
                record['islands'] = _islands(bm, ids)
            witness = extrusion.capture(bm, ids, token, created)
            if witness:
                record['witness'] = witness
            if fresh is not None:
                fresh.remember(token, record, ids)
            return record
        except Exception:
            for store, layer in reversed(created):
                store.remove(layer)
            tracking.remove(bm, token)
            raise

    masks = {d: _mask(tracking._store(bm, d)[0], indices) for d, indices in selection.items()}
    try:
        if shared is None:
            owner = token
            points = tracking._new(bm.verts.layers.float_vector, tracking.layer_names(token, 'POINT')[0], created)
            ids = array('I', range(total))
            salt = int(token[:6], 16)
            for i, vert in enumerate(bm.verts):
                vert[points] = tracking._encode(i ^ salt)
            topology, shape = _topology_shape(bm, ids)
            witness = extrusion.capture(bm, ids, owner, created)
        else:
            owner, ids, points, topology, witness, shape = shared
        parts = {}
        for domain in _DOMAINS:
            if domain in masks:
                parts[domain] = (_encode(ids, masks[domain]) if domain == 'POINT' else
                                 _parents(bm, token, domain, masks[domain], points, created))
        record = dict(version=2, domain=next(iter(parts)) if len(parts) == 1 else 'MIXED',
                      total=total, topology=topology, owner=owner, parts=parts, shape=shape or _shape(bm))
        if witness:
            record['witness'] = witness
        if fresh is not None and shared is not None:
            base_record = fresh.base[1]
            if 'islands' in base_record:
                record['islands'] = base_record['islands']
        elif extrusion._bounded(bm):
            record['islands'] = _islands(bm, ids)
        record['digest'] = _seal(token, record)
        if fresh is not None:
            fresh.remember(token, record, ids)
        return record
    except Exception:
        for store, layer in reversed(created):
            store.remove(layer)
        raise


_children = tracking._children


class _Stream:
    """Read integer corner indices from one immutable native topology stream."""

    def __init__(self, bm):
        self.edges, self.faces = len(bm.edges), len(bm.faces)
        self.raw = _native_read(bm, None)
        _check(isinstance(self.raw, bytes) and len(self.raw) % 4 == 1 and
               len(self.raw) >= 1 + 8 * self.edges + 16 * self.faces and self.raw[0] in (0, 1))
        self.words = memoryview(self.raw)[1:].cast('I')
        self.offsets = None

    def _face_offsets(self):
        start = 2 * self.edges
        # Uniform triangle or quad meshes are common. Validate every length
        # before deriving offsets by stride. Mixed polygons retain their rings.
        if self.faces:
            stride, rem = divmod(len(self.words) - start, self.faces)
            if not rem and stride >= 4:
                try:
                    import numpy as np
                except ImportError:
                    pass
                else:
                    lengths = np.frombuffer(self.words, dtype=np.uint32)[start::stride]
                    if (lengths == stride - 1).all():
                        return range(start, len(self.words) + 1, stride)
        offsets = array('I', [start])
        for _ in range(self.faces):
            _check(start < len(self.words) and self.words[start] >= 3)
            start += 1 + self.words[start]
            _check(start <= len(self.words))
            offsets.append(start)
        _check(start == len(self.words))
        return offsets

    def face_start(self, index):
        if self.offsets is None:
            self.offsets = self._face_offsets()
        return self.offsets[index]

    def codes(self, kind, index, ids, salt):
        if kind == 'EDGE':
            start = 2 * index
            ring = self.words[start:start + 2]
        else:
            ring = self.words[self.face_start(index) + 1:self.face_start(index + 1)]
        return [ids[v] ^ salt for v in ring]


class ReadBatch:
    """Check the shared base once per uninterrupted read of the same edit mesh."""

    def __init__(self, bm):
        self.bm = bm
        self.key = None

    def _base(self, bm, token, record):
        _check(self.bm is bm)
        owner = record.get('owner', token)
        key = (owner, record['total'], record.get('shape'), record.get('witness'), record.get('islands'))
        if self.key != key:
            ids, layer = _identities(bm, owner, record['total'], original=False)
        else:
            ids = self.ids
            layer = bm.verts.layers.float_vector.get(tracking.layer_names(owner, 'POINT')[0])
            if layer is None:
                raise TrackingError('LAYER')
        return key, ids, layer

    def _approve(self, bm, token, record, key, ids):
        if self.key != key:
            _check_shape(bm, token, record)
            _check_islands(bm, ids, record)
            self.ids, self.key = ids, key

    def read(self, bm, token, record):
        key, ids, layer = self._base(bm, token, record)
        self._approve(bm, token, record, key, ids)
        return ids, layer

    def children(self, bm, token, kind, part, total, points, ids, owner):
        if (100_000 <= total == len(bm.verts) <= 1_000_000 and part['count'] <= 65536 and
                array('I').itemsize == 4 and getattr(bm, '_axm_labels_v1', None) is not None):
            if not hasattr(self, '_stream'):
                try:
                    self._stream = _Stream(bm)
                except TrackingError:
                    self._stream = None
            if self._stream is not None:
                direct = self._intact(bm, token, kind, part, total, ids, owner)
                if direct is not None:
                    return direct
        return _children(bm, token, kind, part, total, points)

    def _intact(self, bm, token, kind, part, total, ids, owner):
        # An exact permutation contains no interpolated points. For one
        # element per label the old boundary test reduces to a ring of IDs.
        elements, store = tracking._store(bm, kind)
        name = tracking.layer_names(token, kind)[1]
        count = part['count']
        if store.get(name) is None or count > len(elements):
            raise TrackingError('LAYER')
        labels = tracking._labels(bm, name, len(elements))
        if labels is None:
            return None
        import numpy as np
        if labels.min() < 0 or labels.max() > count:
            raise TrackingError('PARENT')
        if np.count_nonzero(labels) != count:
            return None
        indices = np.flatnonzero(labels)
        ordered = indices[np.argsort(labels[indices])]
        if not (labels[ordered] == np.arange(1, count + 1)).all():
            raise TrackingError('PARENT')
        digest = tracking._signature(token, kind, total, count)
        salt = int(owner[:6], 16)
        for i in ordered.tolist():
            tracking._boundary(digest, self._stream.codes(kind, i, ids, salt))
        if digest.hexdigest() != part['digest']:
            raise TrackingError('DIGEST')
        return tuple(indices.tolist())

    def _single(self, bm, token, record):
        # Match V1 error precedence. In particular, a broken parent or boundary
        # must not be masked by an ORIGINS error eligible for a topology fallback.
        domain, total, count, _ = tracking._inputs(bm, token, record)
        key, ids, points = self._base(bm, token, record)
        if domain == 'POINT':
            digest = tracking._signature(token, domain, total, count)
            if digest.hexdigest() != record['digest']:
                raise TrackingError('DIGEST')
            try:
                import numpy as np
            except ImportError:
                result = tuple(i for i, value in enumerate(ids) if value < count)
            else:
                result = tuple(np.flatnonzero(np.frombuffer(ids, dtype=np.uint32) < count).tolist())
            if len(result) != count:
                raise TrackingError('DIGEST')
        else:
            result = self.children(bm, token, domain, record, total, points, ids, token)
        self._approve(bm, token, record, key, ids)
        return {domain: result}


def _point_members(ids, total, part):
    data = _decode(total, part)
    # Only a fully verified permutation can be used for direct array lookup.
    # Interpolated vertices can have an out-of-range sentinel on other paths.
    if (100_000 <= total == len(ids) <= 1_000_000 and array('I').itemsize == 4 and
            isinstance(ids, array) and ids.typecode == 'I'):
        try:
            import numpy as np
        except ImportError:
            pass
        else:
            keys = np.frombuffer(ids, dtype=np.uint32)
            if keys.max() < total:
                mask = np.unpackbits(np.frombuffer(data, dtype=np.uint8), bitorder='little', count=total)
                return tuple(np.flatnonzero(mask[keys]).tolist())
    return tuple(i for i, x in enumerate(ids) if x < total and data[x >> 3] & (1 << (x & 7)))


def resolve(bm, token, record, *, batch=None):
    validate(token, record)
    token = storage(token, record)
    if record['version'] == 1:
        total = record['total']
        if (100_000 <= total <= 1_000_000 and array('I').itemsize == 4 and
                getattr(bm, 'is_wrapped', False)):
            added = len(bm.verts) - total
            intact = added == 0 and getattr(bm, '_axm_read_v1', None) is not None
            descendants = (record['domain'] == 'POINT' and 1 <= added <= 4096 and
                           getattr(bm, '_axm_descendants_v1', None) is not None)
            if intact or descendants:
                return (batch if batch is not None else ReadBatch(bm))._single(bm, token, record)
        result = tracking.resolve(bm, token, record)
        if 'islands' in record:
            (batch if batch is not None else ReadBatch(bm)).read(bm, token, record)
        else:
            _check_shape(bm, token, record)
        return {record['domain']: result}
    total = record['total']
    batch = batch if batch is not None else ReadBatch(bm)
    ids, points = batch.read(bm, token, record)
    result = {}
    for domain, part in record['parts'].items():
        if domain == 'POINT':
            result[domain] = _point_members(ids, total, part)
        else:
            result[domain] = batch.children(bm, token, domain, part, total, points, ids, record['owner'])
    return result
