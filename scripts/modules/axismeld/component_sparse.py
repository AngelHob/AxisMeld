# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Extend an intact shared generation using only the native duplicate's append-only map."""

import base64
import json

from . import component_evidence as evidence, component_tracking as tracking


_MAX_EDITS = 16384


def _require(ok):
    if not ok:
        raise ValueError('Cannot extend this generation')


def _base(primary, members, before, pairs):
    # No inference from positions, selection or neighboring vertices. Only a
    # shared stream whose complete original prefix survives can be extended.
    common = None
    budget = sum(map(len, pairs.values()))
    for token, item in primary.items():
        record = item[4]
        _require(not record.keys() & {'witness', 'islands', 'local', 'mergeCenter', 'mergeTriangle'})
        _require(record['total'] == before['POINT'] and 'shape' in record and 'topology' in record)
        _require(record['shape'][:2] == [before['EDGE'], before['FACE']])
        key = evidence.storage(token, record)
        base = record.get('owner', key), record['topology'], record['shape']
        if common is None:
            common = base
        _require(common == base)
        parts = record['parts'] if record['version'] == 2 else {record['domain']: record}
        _require(parts.keys() == members[token].keys())
        for kind, indices in members[token].items():
            budget += len(indices) + len(pairs[kind])
            _require(budget <= _MAX_EDITS)
            _require(parts[kind]['count'] == sum(i < before[kind] for i in indices))
    return common[:2]


def _topology(stream, ids, before, expected):
    # Reconstruct the original hash by omitting both appended suffixes.
    # Verify even the parts of the mesh that have no selected components.
    words = stream.words
    old = evidence._topology_digest(memoryview(ids)[:before['POINT']], before['EDGE'], before['FACE'])
    old.update(words[:2 * before['EDGE']])
    old.update(words[2 * stream.edges:stream.face_start(before['FACE'])])
    _require(old.hexdigest() == expected)
    full = evidence._topology_digest(ids, stream.edges, stream.faces)
    full.update(words)
    return full.hexdigest(), [stream.edges, stream.faces, bool(stream.raw[0])]


def _append_ids(bm, owner, before, pairs, updates):
    import numpy as np
    name = tracking.layer_names(owner, 'POINT')[0]
    raw = evidence._native_read(bm, name)
    _require(isinstance(raw, bytes) and len(raw) == len(bm.verts) * 12)
    vectors = np.frombuffer(raw, dtype=np.float32)
    salt = int(owner[:6], 16)
    ids = evidence._vector_ids(vectors[:3 * before], salt, before)
    rows = vectors.reshape(-1, 3)
    values = []
    for new, source in sorted((dst, src) for src, dst in pairs.items()):
        # Reject even a signed-zero change. A failed publication must be able
        # to restore the exact inherited bits from the integer plan.
        _require(new == len(ids) and rows[source].tobytes() == rows[new].tobytes())
        _require(not np.any(np.signbit(rows[new]) & (rows[new] == 0)))
        previous = tracking._encode(ids[source] ^ salt)
        values.extend((new, *previous, *tracking._encode(new ^ salt)))
        ids.append(new)
    _require(len(ids) == len(bm.verts))
    updates[name] = values
    return ids


def _points(ids, indices):
    if 3 * len(indices) <= (len(ids) + 7) // 8:
        data = b''.join(ids[index].to_bytes(3, 'little') for index in indices)
        return dict(count=len(indices), codec='ids', data=base64.b64encode(data).decode('ascii'))
    return evidence._encode(ids, evidence._mask(ids, indices))


def _parents(bm, key, kind, part, indices, pairs, stream, ids, salt, before, updates):
    elements, _ = tracking._store(bm, kind)
    name = tracking.layer_names(key, kind)[1]
    labels = tracking._labels(bm, name, len(elements))
    _require(labels is not None)
    count = part['count']
    ranked = [None] * count
    for i in indices:
        if i < before[kind]:
            label = int(labels[i])
            _require(1 <= label <= count and ranked[label - 1] is None)
            ranked[label - 1] = i
    values = []
    for old, new in pairs.items():
        label = int(labels[old])
        _require(labels[new] == label and 0 <= label <= count and new >= before[kind])
        if label:
            _require(ranked[label - 1] == old)
            ranked.append(new)
            values.extend((new, label, len(ranked)))
    if values:
        updates[name] = values
    _require(len(ranked) == len(indices))
    original = tracking._signature(key, kind, before['POINT'], count)
    current = tracking._signature(key, kind, len(ids), len(ranked))
    for rank, index in enumerate(ranked):
        _require(index is not None)
        codes = stream.codes(kind, index, ids, salt)
        if rank < count:
            tracking._boundary(original, codes)
        tracking._boundary(current, codes)
    _require(original.hexdigest() == part['digest'])
    return dict(count=len(ranked), digest=current.hexdigest())


def propose(bm, primary, members, before, maps):
    """Return only scalar data. The edit operator owns all writes and rollback."""
    if not getattr(bm, 'is_wrapped', False) or not hasattr(bm, '_axm_labels_v1'):
        return None
    pairs = {kind: mapping or {} for kind, mapping in maps.items()}
    owner, expected = _base(primary, members, before, pairs)
    updates, rebuilt = {}, {}
    ids = _append_ids(bm, owner, before['POINT'], pairs['POINT'], updates)
    # match the streaming topology fallback after BMO has added new vertices
    bm.verts.index_update()
    stream = evidence._Stream(bm)
    topology, shape = _topology(stream, ids, before, expected)
    salt = int(owner[:6], 16)
    for token, item in primary.items():
        old = item[4]
        key = evidence.storage(token, old)
        parts = {}
        for kind, indices in members[token].items():
            if kind == 'POINT':
                parts[kind] = _points(ids, indices)
            else:
                part = old if old['version'] == 1 else old['parts'][kind]
                parts[kind] = _parents(bm, key, kind, part, indices, pairs[kind], stream, ids,
                                       salt, before, updates)
        record = dict(version=2, owner=owner, domain=old['domain'], total=len(ids),
                      parts=parts, topology=topology, shape=shape)
        record['digest'] = evidence._seal(key, record)
        if 'storage' in old:
            record['storage'] = key
            record['binding'] = evidence.binding(token, record)
        rebuilt[token] = record
    return dict(updates=updates, proposal=json.dumps(rebuilt, separators=(',', ':')))



def check_bindings(primary, rebuilt, after):
    """A new directory must not change which layer or shared base a group uses."""
    for token, item in primary.items():
        old = item[4]
        physical = evidence.storage(token, old)
        current = rebuilt[token]
        keys = {'version', 'owner', 'domain', 'total', 'parts', 'topology', 'shape', 'digest'}
        if 'storage' in old:
            keys.update(('storage', 'binding'))
        _require(current.keys() == keys and current['version'] == 2 and current['total'] == after['POINT'])
        _require(current['owner'] == old.get('owner', physical) and evidence.storage(token, current) == physical)
        _require(current['domain'] == old['domain'])
