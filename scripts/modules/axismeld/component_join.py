# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Carry component roles through the exact ordered domains used by Object Join."""

from array import array
from contextlib import ExitStack
from hashlib import sha256
import json

from . import component_cleanup, component_duplicate as duplicate, component_evidence as evidence
from . import component_partition as partition, component_sets as groups, component_tracking as tracking
from . import component_mesh_points as mesh_points, component_snapshot as compact
from . import join_objects, quick_sets, set_management as sets

_PREFIX = 'AMJOIN1:'
_ROLES = (groups.DIRECTORY, groups.FACE_DIRECTORY)
_DOMAINS = ('POINT', 'EDGE', 'FACE')


def _require(ok, reason='DATA'):
    if not ok:
        raise ValueError(reason)


def _digest(value):
    return sha256(value.encode('utf8')).hexdigest()


def _stamp(obj):
    return [_digest(getattr(obj, role, '')) for role in _ROLES]


def _sizes(mesh):
    return (len(mesh.vertices), len(mesh.edges), len(mesh.polygons))


def _ranges(objects, flat):
    """Verify all inputs, including untagged and empty meshes, before taking offsets."""
    _require(len(flat) == 3 * (len(objects) + 1))
    offsets = [tuple(flat[start:start + 3]) for start in range(0, len(flat), 3)]
    _require(offsets[0] == (0, 0, 0) and all(type(n) is int and 0 <= n <= 2**31 - 1 for n in flat))
    for obj, start, end in zip(objects, offsets[:-1], offsets[1:], strict=True):
        _require(obj.type == 'MESH' and not obj.data.is_editmode and sets.writable(obj))
        _require(tuple(b - a for a, b in zip(start, end)) == _sizes(obj.data))
    return offsets


def _owners(data, objects, labels):
    """Collect the other occurrences once, never using an object name as identity."""
    external = {}
    joined = set(objects)
    for obj in data.objects:
        if obj in joined or obj.type != 'MESH':
            continue
        for role in _ROLES:
            raw = getattr(obj, role, '')
            if not raw:
                continue
            _require(obj.data != objects[0].data, 'SHARED')
            if not any(token in raw for token in labels):
                continue
            rows = groups._decode(raw, directory=role)
            for row in rows:
                if row[0] in labels:
                    _require(role == labels[row[0]])
                    external[obj, role] = rows
    return external


def _slot(inputs, others):
    """A group can span input objects, true copies of a slot, and unaffected objects."""
    token, name, slot, size, first = inputs[0]
    logical_domain = first.get('group', first['domain'])
    seen, copies, slots = set(), set(), set()
    for row in inputs + others:
        key, label, index, total, record = row
        _require(key == token and label == name and total == size)
        _require(record.get('group', record['domain']) == logical_domain)
        _require(record.get('origin') == first.get('origin'))
        identity = record.get('copy')
        _require((index, identity) not in seen and identity not in copies)
        if identity:
            copies.add(identity)
        seen.add((index, identity))
        slots.add(index)
    _require(len(slots) == size)

    # Keep the first input's logical role. Prefer its original occurrence if a
    # duplicate and its source are joining. Preserve all other surviving roles.
    surviving = sorted({slot, *(row[2] for row in others)})
    remap = {old: i for i, old in enumerate(surviving)}
    for row in others:
        row[2], row[3] = remap[row[2]], len(surviving)
    meta = {}
    if 'origin' in first:
        meta['origin'] = first['origin']
    if logical_domain == 'MIXED':
        meta['group'] = 'MIXED'
    if others and 'copy' in first and (slot, None) not in {(r[2], r[4].get('copy')) for r in inputs}:
        meta['copy'] = first['copy']
    return [token, name, remap[slot], len(surviving), meta]


def _collect(objects, offsets):
    """Resolve while each original mesh and its physical layers still exist."""
    labels, roles, sources, members = {}, {}, {}, {}
    layers = {}
    for source, (obj, start) in enumerate(zip(objects, offsets[:-1], strict=True)):
        mesh = obj.data
        items = {key: groups._read(obj, directory=key) for key in _ROLES}
        groups._validate_pair(*items.values())
        if items[groups.FACE_DIRECTORY]:
            from . import face_bookmarks
            _require(face_bookmarks.available())
        records = []
        for role, rows in items.items():
            for row in rows:
                token, name, _, _, record = row
                groups._known(record)
                _require(labels.setdefault((role, name), token) == token, 'LABEL')
                _require(roles.setdefault(token, role) == role)
                sources.setdefault(token, []).append(row)
                records.append((token, record))
        owned = set()
        points = mesh_points.read(mesh, records, start[0]) if records else None
        if points is not None:
            # All V1 and V2 identities were verified as complete permutations.
            # No other layer is owned by an eligible, point-only record.
            for token, record in records:
                target = members.setdefault(token, {}).setdefault('POINT', array('I'))
                target.extend(points[token])
                owned.update(evidence.layers(token, record))
            del points
        elif records:
            with partition._view(mesh) as bm:
                _require(tuple(duplicate._sizes(bm).values()) == _sizes(mesh))
                batch = evidence.ReadBatch(bm)
                for token, record in records:
                    selection = groups._resolve(bm, token, record, mesh=mesh, batch=batch)
                    _require(selection and selection.keys() <= set(_DOMAINS))
                    target = members.setdefault(token, {})
                    for domain, selected in selection.items():
                        index = _DOMAINS.index(domain)
                        ordered = sorted(selected)
                        _require(ordered and 0 <= ordered[0] <= ordered[-1] < _sizes(mesh)[index])
                        if domain not in target:
                            target[domain] = array('I') if domain == 'POINT' else []
                        target[domain].extend(start[index] + i for i in ordered)
                    owned.update(evidence.layers(token, record))
                owned -= component_cleanup.protected(bm, owned, records, verified=True)
        # Ignore an evidence layer only on the source where we proved ownership.
        # A non-member's artist data of the same name is still a native attribute.
        for name in sorted(owned):
            layers.setdefault(name, []).append(source)
    return roles, sources, members, layers


def _pack(members, total):
    """Pack only dense point selections in the existing validated snapshot range."""
    for selection in members.values():
        points = selection.get('POINT')
        if points is None:
            continue
        if compact.eligible(total, len(points)):
            selection['POINT'] = compact.pack(points, total)
        elif isinstance(points, array):
            selection['POINT'] = points.tolist()


def _unpack(members, total):
    for selection in members.values():
        points = selection.get('POINT')
        if isinstance(points, dict):
            # All offsets already refer to final indices. No duplicate or vertex map is involved.
            selection['POINT'] = compact.remap(points, total, total, None)


def _prepare(data, scene, objects, flat):
    _require(len(set(objects)) == len(objects) >= 2)
    offsets = _ranges(objects, flat)
    active = objects[0]
    _require(sets.writable(active.data))
    plan = join_objects.prepare(data, scene, objects)
    roles, sources, members, layers = _collect(objects, offsets)
    external = _owners(data, objects, roles)
    _require(not roles or offsets[-1][0] <= tracking._LIMIT)
    whole = {uid for field in ('slots', 'marks') for ids in plan.get(field, {}).values() for uid in ids}
    for obj in objects[1:]:
        # A member in a second scene may survive unlinking from the active one.
        if obj.session_uid in whole or any(getattr(obj, role, '') for role in _ROLES):
            _require(not obj.use_fake_user and len(obj.users_scene) == 1, 'SHARED')
    remaining = {}
    for rows in external.values():
        for row in rows:
            if row[0] in roles:
                remaining.setdefault(row[0], []).append(row)
    targets = {role: [] for role in _ROLES}
    for token, inputs in sources.items():
        targets[roles[token]].append(_slot(inputs, remaining.get(token, [])))
    groups._validate_pair(targets[groups.DIRECTORY], targets[groups.FACE_DIRECTORY])
    _pack(members, offsets[-1][0])
    updates = []
    for (owner, role), rows in external.items():
        raw = groups._encode(rows, directory=role)
        previous = getattr(owner, role)
        if raw != previous:
            _require(sets.writable(owner) and groups._decode(raw, directory=role) == rows)
            updates.append([owner.session_uid, role, _digest(previous), raw])
    return dict(active=active.session_uid, mesh=active.data.session_uid, stamp=_stamp(active),
                removed=[o.session_uid for o in objects[1:] if any(getattr(o, key, '') for key in _ROLES)],
                sizes=offsets[-1], layer=getattr(active.data.attributes.active, 'name', None),
                members=members, rows=targets, layers=layers, updates=updates, objects=plan)


def prepare(objects, offsets):
    import bpy
    try:
        value = _prepare(bpy.data, bpy.context.scene, tuple(objects), list(offsets))
        # Avoid creating one full-size temporary layer per piece during native Join.
        layers = value.pop('layers')
        return dict(snapshot=_PREFIX + json.dumps(value, ensure_ascii=False, separators=(',', ':')),
                    layers=layers)
    except ValueError as error:
        return str(error) if str(error) in {'LABEL', 'SHARED'} else 'DATA'
    except Exception:
        return 'DATA'


def _finish(data, scene, active, snap):
    mesh = active.data
    _require(active.session_uid == snap['active'] and mesh.session_uid == snap['mesh'])
    _require(sets.writable(active) and sets.writable(mesh) and _stamp(active) == snap['stamp'])
    _require(tuple(snap['sizes']) == _sizes(mesh) and not mesh.is_editmode)
    live = {o.session_uid: o for o in data.objects}
    _require(live.keys().isdisjoint(snap['removed']))
    changes, pins = join_objects.finish(data, scene, active, snap['objects'])
    for uid, role, digest, raw in snap['updates']:
        owner = live[uid]
        _require(sets.writable(owner) and role in _ROLES and _digest(getattr(owner, role)) == digest)
        changes.append((owner, role, raw))

    members = snap['members']
    rows = {(active, role): items for role, items in snap['rows'].items() if items}
    primary = {row[0]: row for items in rows.values() for row in items}
    _require(primary.keys() == members.keys())
    _unpack(members, len(mesh.vertices))
    installed, committed = set(), False
    try:
        if primary:
            staged = mesh_points.rebuild(mesh, rows, primary, members, installed)
            if staged is None:
                staged = partition._rebuild(mesh, rows, primary, members, installed)
            changes.extend(staged)
            if groups._proof(mesh) is not None:
                changes.append((mesh, groups.MERGE_PROOF, ''))
        sets.publish(changes, staged=installed)
        committed = True
        quick_sets._known.update(pins)
    finally:
        with ExitStack() as cleanup:
            if snap['layer']:
                cleanup.callback(partition._restore_active, mesh, snap['layer'])
            # All superseded layers were excluded at the source. Never delete a
            # same-named artist attribute on the destination after a successful join.
            if not committed and installed:
                cleanup.callback(partition._discard, mesh, installed)


def finish(active, snapshot):
    import bpy
    try:
        _require(snapshot.startswith(_PREFIX))
        snap = json.loads(snapshot[len(_PREFIX):], object_pairs_hook=groups._unique)
        _finish(bpy.data, bpy.context.scene, active, snap)
        return True
    except Exception:
        import os
        if os.environ.get('AXISMELD_TEST_DESKTOP', '').startswith('AxisMeldTest_'):
            import traceback
            traceback.print_exc()
        return False
