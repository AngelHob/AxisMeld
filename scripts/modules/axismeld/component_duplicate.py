# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Rebind component evidence during one native edit-mesh duplicate operation."""

from array import array
from hashlib import sha256
import json

from . import component_cleanup, component_evidence as evidence, component_local
from . import component_sets as groups, set_management as sets


_DOMAINS = ('POINT', 'EDGE', 'FACE')
_KEEP = ('origin', 'group', 'copy')
_KNOWN = frozenset((*_KEEP, 'version', 'domain', 'total', 'count', 'digest', 'topology', 'owner', 'parts',
                    'shape', 'islands', 'witness', 'local', 'mergeCenter', 'mergeTriangle', 'storage', 'binding'))


def _require(ok):
    if not ok:
        raise ValueError('Unverified component duplicate')


def _mapping(before, after, flat):
    """Validate sparse triples including implicit unchanged originals."""
    _require(type(before) is int and 0 <= before <= after <= 2 * before and len(flat) % 3 == 0)
    if not flat:
        _require(before == after)
        return None
    _require(after - before <= len(flat) // 3 <= before)
    # Dense typed buffers bound peak memory for whole-mesh duplicates.
    moved = array('i', [-1]) * before
    copies = array('i', [-1]) * before
    used = bytearray(after)
    for start in range(0, len(flat), 3):
        old, current, copy = flat[start:start + 3]
        _require(type(old) is int and type(current) is int and type(copy) is int)
        _require(0 <= old < before and moved[old] == -1 and 0 <= current < after and not used[current])
        moved[old] = current
        used[current] = 1
        if copy != -1:
            _require(0 <= copy < after and not used[copy])
            copies[old] = copy
            used[copy] = 1
    for i, index in enumerate(moved):
        if index == -1:
            _require(not used[i])
            used[i] = 1
            moved[i] = i
    _require(0 not in used)
    return moved, copies


def _remap(indices, before, mapping):
    result = []
    last = -1
    for i in indices:
        _require(type(i) is int and last < i < before)
        last = i
        if mapping is None:
            result.append(i)
        else:
            moved, copies = mapping
            result.append(moved[i])
            if copies[i] != -1:
                result.append(copies[i])
    _require(result)
    return sorted(result)


def _known(record):
    # Never normalize a newer or foreign payload by dropping unfamiliar data.
    _require(record.keys() <= _KNOWN)
    _require(('count' in record) == (record['version'] == 1))
    for kind, part in record.get('parts', {}).items():
        _require(part.keys() == ({'count', 'codec', 'data'} if kind == 'POINT' else {'count', 'digest'}))
    if 'local' in record:
        evidence._digest(record['local'])
    _require('storage' not in record or sets.valid_token(record['storage']))
    _require('mergeCenter' not in record or 'mergeTriangle' not in record)
    for field, tag in (('mergeCenter', 'AMMC1'), ('mergeTriangle', 'AMMT1')):
        if field in record:
            version, a, b, digest = record[field]
            _require(version == tag and type(a) is int and type(b) is int and a != b and
                     0 <= a < 1 << 24 and 0 <= b < 1 << 24 and sets.valid_token(digest))


def _participants(obj):
    """Only directories on the edited datablock can share its physical layers."""
    import bpy
    mesh = obj.data
    owners = [obj]
    if mesh.users > 1:
        owners.extend(o for o in bpy.data.objects if o != obj and o.type == 'MESH' and
                      o.data == mesh and getattr(o, groups.DIRECTORY))
    if len(owners) == 1 and not getattr(obj, groups.DIRECTORY):
        return None
    _require(sets.writable(mesh) and obj.mode == 'EDIT')
    rows, stamps, primary, keys, roles = {}, {}, {}, {}, {}
    for owner in owners:
        _require(sets.writable(owner))
        if len(owners) > 1:
            _require(owner.select_get(view_layer=bpy.context.view_layer) and
                     owner.visible_get(view_layer=bpy.context.view_layer))
        raw = getattr(owner, groups.DIRECTORY)
        stamps[str(owner.session_uid)] = sha256(raw.encode('utf8')).hexdigest()
        if not raw:
            # The edit representative can have no sets of its own.
            continue
        rows[owner] = groups._decode(raw)
        _require(rows[owner])
        for item in rows[owner]:
            token, _, _, _, record = item
            _known(record)
            key = evidence.storage(token, record)
            _require(keys.setdefault(key, token) == token)
            first = primary.setdefault(token, item)
            identity = record.get('copy')
            occurrences = roles.setdefault(token, set())
            _require(identity not in occurrences)
            if item is not first:
                _require(item[:4] == first[:4] and
                         {k: v for k, v in record.items() if k != 'copy'} ==
                         {k: v for k, v in first[4].items() if k != 'copy'})
            occurrences.add(identity)
    _require(primary)
    return rows, primary, [obj.session_uid, mesh.session_uid, stamps]


def _sizes(bm):
    return dict(zip(_DOMAINS, (len(bm.verts), len(bm.edges), len(bm.faces))))


def prepare(obj):
    """No BMesh wrappers, borrowed pointers or selection state survive the call."""
    try:
        participants = _participants(obj)
        if participants is None:
            return None
        import bmesh
        _, primary, stamp = participants
        bm = bmesh.from_edit_mesh(obj.data)
        selected = {}
        batch = evidence.ReadBatch(bm)
        for token, item in primary.items():
            members = groups._resolve(bm, token, item[4], mesh=obj.data, batch=batch)
            _require(members and members.keys() <= set(_DOMAINS) and all(members.values()))
            selected[token] = {d: sorted(indices) for d, indices in members.items()}
        return json.dumps([stamp, _sizes(bm), selected], separators=(',', ':'))
    except Exception:
        # The geometry tool remains available even for unsupported directories.
        return ''


def _commit(mesh, bm, rows, primary, members):
    """Stage all new records before changing any owner. Never borrow old layers."""
    previous = [(token, item[4]) for token, item in primary.items()]
    old = groups._references(primary.values())
    active = getattr(mesh.attributes.active, 'name', None)
    staged, rebuilt = set(), {}
    fresh = evidence.FreshBase(bm)
    reserved = set(primary) | {record.get('storage') for _, record in previous}
    committed = False
    try:
        for token, selection in members.items():
            key = sets.new_token()
            _require(sets.valid_token(key) and key not in reserved)
            reserved.add(key)
            record = evidence.capture(bm, key, selection, fresh=fresh)
            # capture checked these four names across every layer store before
            # allocation. Register them before any fallible validation or stamp.
            staged.update('.axm_' + key + '_' + kind for kind in 'pefw')
            component_local.stamp(bm, key, record, selection)
            rebuilt[token] = dict(record, storage=key)
            rebuilt[token]['binding'] = evidence.binding(token, rebuilt[token])
        # Validate only after all new layers exist. Re-read their data through
        # a fresh view of the final BMesh, without using the builder's arrays.
        del fresh
        batch = evidence.ReadBatch(bm)
        for token, selection in members.items():
            checked = groups._resolve(bm, token, rebuilt[token], mesh=mesh, batch=batch)
            _require({d: sorted(v) for d, v in checked.items()} == selection)

        changes = []
        for owner, items in rows.items():
            for item in items:
                metadata = {field: item[4][field] for field in _KEEP if field in item[4]}
                item[4] = dict(rebuilt[item[0]], **metadata)
            raw = groups._encode(items)
            _require(groups._decode(raw) == items)
            changes.append((owner, groups.DIRECTORY, raw))
        if (any('mergeCenter' in r or 'mergeTriangle' in r for _, r in previous)
                and groups._proof(mesh) is not None):
            changes.append((mesh, groups.MERGE_PROOF, ''))
        discard = old - staged
        # prepare already resolved each old record on the pre-duplicate mesh.
        discard -= component_cleanup.protected(bm, discard, previous, verified=True)
        sets.replace(changes)
        committed = True
    finally:
        try:
            evidence.remove(bm, discard if committed else staged)
        finally:
            if active:
                target = mesh.attributes.get(active)
                if target and target != mesh.attributes.active:
                    mesh.attributes.active = target


def finish(obj, snapshot, points, edges, faces):
    """Accept only a complete one-to-one original map plus proven offspring."""
    try:
        import bmesh
        rows, primary, current = _participants(obj)
        stamp, before, selected = json.loads(snapshot)
        _require(current == stamp and selected.keys() == primary.keys())
        bm = bmesh.from_edit_mesh(obj.data)
        after = _sizes(bm)
        _require(before['POINT'] < after['POINT'])
        maps = {d: _mapping(before[d], after[d], values)
                for d, values in zip(_DOMAINS, (points, edges, faces))}
        for selection in selected.values():
            _require(selection and selection.keys() <= maps.keys())
            for domain, indices in selection.items():
                selection[domain] = _remap(indices, before[domain], maps[domain])
        _commit(obj.data, bm, rows, primary, selected)
        return True
    except Exception:
        return False
