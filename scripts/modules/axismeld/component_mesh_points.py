# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Read and rebuild intact point-only records without creating temporary BMeshes."""
from array import array
import sys

from . import component_evidence as evidence, component_sets as groups, component_snapshot as compact
from . import component_tracking as tracking, set_management as sets


def _require(ok):
    if not ok:
        raise ValueError('Invalid point set data')


def _numpy(mesh):
    if (mesh.is_editmode or sys.byteorder != 'little' or array('I').itemsize != 4
            or not 100_000 <= len(mesh.vertices) <= 1_000_000):
        return None
    try:
        import numpy
    except ImportError:
        return None
    return numpy


def _read_ids(mesh, owner, np):
    attr = mesh.attributes.get(tracking.layer_names(owner, 'POINT')[0])
    total = len(mesh.vertices)
    _require(attr is not None and attr.domain == 'POINT' and attr.data_type == 'FLOAT_VECTOR'
             and len(attr.data) == total)
    values = np.empty(3 * total, dtype=np.float32)
    attr.data.foreach_get('vector', values)
    return evidence._vector_ids(values, int(owner[:6], 16), total)


def _indices(record, key, ids, np, offset=0):
    total = len(ids)
    values = np.frombuffer(ids, dtype=np.uint32)
    if record['version'] == 1:
        count = record['count']
        _require(tracking._signature(key, 'POINT', total, count).hexdigest() == record['digest'])
        selected = values < count
    else:
        part = record['parts']['POINT']
        count = part['count']
        raw = np.frombuffer(evidence._decode(total, part), dtype=np.uint8)
        selected = np.unpackbits(raw, bitorder='little', count=total)[values]
    result = array('I')
    indices = np.flatnonzero(selected).astype(np.uint32)
    _require(type(offset) is int and 0 <= offset <= 2**31 - 1 - total)
    if offset:
        indices += offset
    result.frombytes(memoryview(indices).cast('B'))
    _require(len(result) == count)
    return result


def read(mesh, records, offset=0):
    """Return only complete, proven point memberships. Otherwise use the ordinary resolver."""
    np = _numpy(mesh)
    if np is None or not records:
        return None
    sizes = [len(mesh.edges), len(mesh.polygons)]
    result = {}
    current = None
    try:
        for token, record in records:
            groups._known(record)
            evidence.validate(token, record)
            if (record['domain'] != 'POINT' or record['total'] != len(mesh.vertices)
                    or record.get('shape', [])[:2] != sizes
                    or record.keys() & {'witness', 'islands', 'local', 'mergeCenter', 'mergeTriangle'}):
                return None
            key = evidence.storage(token, record)
            owner = record.get('owner', key)
            if owner != current:
                ids = _read_ids(mesh, owner, np)
                current = owner
            result[token] = _indices(record, key, ids, np, offset)
        _require(len(result) == len(records))
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, RuntimeError):
        return None
    return result


def _column(items, key, size, limit, np):
    values = np.empty(size, dtype=np.int32)
    if size:
        items.foreach_get(key, values)
        _require(values.min() >= 0 and values.max() < limit)
    return values


def _topology(mesh, ids, np):
    """Match the large-mesh BMesh stream, including edge direction and the first loop."""
    edges, faces, corners = len(mesh.edges), len(mesh.polygons), len(mesh.loops)
    _require(len(ids) == len(mesh.vertices))
    digest = evidence._topology_digest(ids, edges, faces)
    digest.update(_column(mesh.edges, 'vertices', 2 * edges, len(ids), np))
    closed = False
    if faces:
        starts = _column(mesh.polygons, 'loop_start', faces, corners, np)
        widths = np.diff(starts, append=np.int32(corners))
        _require(starts[0] == 0 and widths.min() >= 3)
        words = np.empty(faces + corners, dtype=np.int32)
        headers = starts + np.arange(faces, dtype=np.int32)
        words[headers] = widths
        ring = np.ones(len(words), dtype=np.bool_)
        ring[headers] = False
        words[ring] = _column(mesh.loops, 'vertex_index', corners, len(ids), np)
        digest.update(words)
        del starts, headers, widths, words, ring
        radial = _column(mesh.loops, 'edge_index', corners, edges, np)
        closed = bool(np.all(np.bincount(radial, minlength=edges) == 2))
    else:
        _require(not corners)
    return digest.hexdigest(), [edges, faces, closed]


def _vectors(owner, ids, np):
    """Vectorized counterpart of tracking._encode, exact through float32 conversion."""
    codes = ((ids ^ np.uint32(int(owner[:6], 16))) * np.uint32(tracking._STRIDE)) & (tracking._LIMIT - 1)
    raw = np.empty(3 * len(ids), dtype=np.float32)
    x, y = raw[::3], raw[1::3]
    x[:] = (codes & 4095).astype(np.int32) - 2048
    y[:] = (codes >> 12).astype(np.int32) - 2048
    raw[2::3] = x * x + y * y + 1
    return raw


def rebuild(mesh, rows, primary, members, installed):
    """Return staged writes, or None before touching the mesh if a BMesh is needed."""
    np = _numpy(mesh)
    if np is None:
        return None
    faces, corners = len(mesh.polygons), len(mesh.loops)
    if (not primary or len(rows) != 1 or primary.keys() != members.keys()
            or any(part.keys() != {'POINT'} for part in members.values())
            or (0 < faces <= 65536 and corners <= 262144)
            or 1 + 8 * len(mesh.edges) + 4 * (faces + corners) > 64 << 20):
        # Even a very large Mesh can require extrusion witnesses on a small set of faces.
        return None
    (obj, directory), = rows.keys()
    if obj.data != mesh or directory != groups.DIRECTORY:
        return None
    total = len(mesh.vertices)
    ids = np.arange(total, dtype=np.uint32)
    topology, shape = _topology(mesh, ids, np)
    reserved = set(groups._identifiers(primary.values()))
    names = {attr.name for attr in mesh.attributes.values()} | {g.name for g in obj.vertex_groups}
    keys = {}
    for token in primary:
        key = sets.new_token()
        _require(sets.valid_token(key) and key not in reserved)
        _require(all('.axm_' + key + '_' + suffix not in names for suffix in 'pefw'))
        reserved.add(key)
        keys[token] = key
    owner = next(iter(keys.values()))
    name = tracking.layer_names(owner, 'POINT')[0]
    layer = mesh.attributes.new(name=name, type='FLOAT_VECTOR', domain='POINT')
    if layer.name != name:
        mesh.attributes.remove(layer)
        raise ValueError('Attribute collision')
    installed.add(name)
    layer.data.foreach_set('vector', _vectors(owner, ids, np))
    actual = _read_ids(mesh, owner, np)
    _require(np.array_equal(ids, np.frombuffer(actual, dtype=np.uint32)))

    updated = []
    for token, label, slot, size, fields in rows[obj, directory]:
        key = keys[token]
        wanted = members[token]['POINT']
        if isinstance(wanted, compact.Points):
            # IDs are exactly mesh indices. The handoff bit order is already correct.
            _require(wanted.total == total)
            if min(len(wanted), total-len(wanted)) * 3 <= len(wanted.data):
                mask = np.unpackbits(np.frombuffer(wanted.data, dtype=np.uint8), count=total, bitorder='little')
                part = evidence._encode(actual, bytearray(mask))
            else:
                part = evidence._encode_bits(wanted.data, len(wanted))
        else:
            mask = evidence._mask(range(total), wanted)
            part = evidence._encode(actual, mask)
        record = dict(version=2, domain='POINT', total=total, topology=topology, shape=shape,
                      owner=owner, parts=dict(POINT=part), storage=key)
        record['digest'] = evidence._seal(key, record)
        record['binding'] = evidence.binding(token, record)
        evidence.validate(token, record)
        checked = _indices(record, key, actual, np)
        if isinstance(wanted, compact.Points):
            _require(wanted.matches(total, checked))
        else:
            _require(len(checked) == len(wanted) and all(mask[i] for i in checked))
        record.update({k: fields[k] for k in groups._KEEP if k in fields})
        updated.append([token, label, slot, size, record])
    raw = groups._encode(updated)
    _require(len(updated) == len(keys) and groups._decode(raw) == updated)
    return [(obj, directory, raw)]
