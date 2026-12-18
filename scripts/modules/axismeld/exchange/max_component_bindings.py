# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Max component updates require a batch receipt and a single surviving local role."""
from collections import defaultdict
from contextlib import ExitStack
import re

from .. import component_sets as catalog, set_management as sets
from . import direct, set_members as members


def _require(ok, reason='MAX_COMPONENT_BINDING'):
    if not ok:
        raise ValueError(reason)


def _handle(uid, mapping):
    return isinstance(uid, str) and re.fullmatch('[1-9][0-9]*', uid) and uid in mapping


def writable(data, mapping):
    handles = data.get('maxComponentWritable', [])
    _require(isinstance(handles, list) and all(_handle(uid, mapping) for uid in handles)
             and len(handles) == len(set(handles)), 'MAX_COMPONENT_WRITABLE')
    return set(handles)


def topology_hash(session, uid):
    # _Session verifies BMesh connectivity, winding and face order. Preserve the
    # original first corner here too, unlike the cyclic normalization in _ring.
    total, _, pairs = session.topology(uid, True)
    return direct.fingerprint([total, session.snapshots[uid]['faces'], sorted(pairs)])


def validate(manifest, mapping, objects):
    rows = manifest.get('maxComponentBindings')
    version = manifest.get('maxComponentBindingsVersion')
    _require(type(version) is int and version == 1 and isinstance(rows, list) and rows)
    result, identities, hashes = {}, set(), {}
    for row in rows:
        _require(isinstance(row, dict) and row.keys() == {
            'origin', 'handle', 'domain', 'name', 'localName', 'sourceHash', 'topologyHash'})
        origin, uid, domain, name = (row[key] for key in ('origin', 'handle', 'domain', 'name'))
        _require(sets.valid_token(origin) and origin not in objects and origin not in result and
                 _handle(uid, mapping) and domain in ('POINT', 'EDGE', 'FACE') and members._identifier(name)
                 and sets.validate_name(row['localName']) == row['localName']
                 and all(isinstance(row[k], str) and re.fullmatch('[0-9a-f]{64}', row[k])
                         for k in ('sourceHash', 'topologyHash')))
        identity = uid, domain, name
        _require(identity not in identities and hashes.setdefault(uid, row['topologyHash']) == row['topologyHash'])
        identities.add(identity)
        result[origin] = row
    return result


def _claims(targets, owners):
    """Also catch copies with revised tokens outside this scene or selection."""
    import bpy

    claims, records = defaultdict(list), {}
    for obj in bpy.data.objects:
        if obj.type != 'MESH':
            continue
        for directory in (catalog.DIRECTORY, catalog.FACE_DIRECTORY):
            raw = getattr(obj, directory, '')
            if not raw or (obj not in owners and '"origin"' not in raw and
                           not any(origin in raw for origin in targets)):
                continue
            try:
                rows = catalog._read(obj, directory=directory)
            except ValueError:
                for origin in targets:
                    if origin in raw:
                        claims[origin].append(None)
                continue
            if directory == catalog.DIRECTORY and obj in owners:
                records[obj] = rows
            for row in rows:
                for origin in {row[0], row[4].get('origin')} & targets.keys():
                    claims[origin].append((obj, directory, row))
    return claims, records


def capture(context, data, mapping, bound, scope, problems):
    targets = {origin: row for origin, row in bound.items() if mapping[row['handle']] in scope}
    if not targets:
        return set()
    owners = {mapping[row['handle']] for row in targets.values()}
    claims, records = _claims(targets, owners)
    reverse = {obj: uid for uid, obj in mapping.items()}
    checked, hashes, edits = defaultdict(set), {}, []
    with ExitStack() as stack:
        session = members._Session(context, data, mapping, stack)
        for origin, before in targets.items():
            uid = before['handle']
            obj = mapping[uid]
            try:
                matches = claims[origin]
                _require(matches, 'SOURCE_SET_RETAINED')
                _require(len(matches) == 1 and matches[0] and matches[0][:2] == (obj, catalog.DIRECTORY),
                         'AMBIGUOUS_ORIGIN')
                row = matches[0][2]
                token, label, slot, count, record = row
                _require(record.get('origin') == origin and 'copy' not in record and
                         (slot, count) == (0, 1) and 'group' not in record, 'PARTIAL_OR_COPY')
                _require(label == before['localName'], 'MAX_COMPONENT_RENAMED')
                _require(obj.visible_get() and obj.data.users == 1, 'MAX_COMPONENT_RESTRICTED')
                if uid not in hashes:
                    hashes[uid] = topology_hash(session, uid)
                _require(hashes[uid] == before['topologyHash'], 'TOPOLOGY')
                parts = members._members(session, reverse, 'COMPONENT', token, {obj: row})
                _require(len(parts) == 1 and parts[0]['domain'] == before['domain'], 'MAX_COMPONENT_DOMAIN')
                members._validate(dict(id='', name=label, members=parts), session.topology)
                items = parts[0]['items']
                if direct.fingerprint(items) != before['sourceHash']:
                    _require(token != origin, 'MEMBERS_CHANGED')
                    edits.append(dict(handle=uid, domain=before['domain'], name=before['name'], items=items,
                                      sourceHash=before['sourceHash'], topologyHash=before['topologyHash']))
                checked[obj].add(token)
            except ValueError as exc:
                problems.append(dict(kind='MAX_COMPONENT', name=before['name'], reason=str(exc)))
    if edits:
        data.update(maxComponentEditsVersion=1, maxComponentEdits=edits)
    return {obj for obj, rows in records.items() if rows and all(row[0] in checked[obj] for row in rows)}
