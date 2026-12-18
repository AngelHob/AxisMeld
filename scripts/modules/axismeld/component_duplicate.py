# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Rebind component evidence during one native edit-mesh duplicate operation."""

from array import array
from hashlib import sha256
import json

from . import component_cleanup, component_evidence as evidence, component_local
from . import component_sets as groups, component_snapshot as compact, set_management as sets
from .component_sets import _known


_DOMAINS = ('POINT', 'EDGE', 'FACE')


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
    # A short append-only map can be proved without allocating an array
    # for every original. Check the complete suffix as well as both endpoints.
    if (len(flat) == 3 * (after - before) and after - before <= 8192 and
            all(flat[i] == flat[i + 1] for i in range(0, len(flat), 3))):
        appended = {}
        for start in range(0, len(flat), 3):
            old, current, copy = flat[start:start + 3]
            _require(type(old) is int and type(current) is int and type(copy) is int)
            _require(0 <= old < before and old not in appended and before <= copy < after)
            appended[old] = copy
        _require(len(set(appended.values())) == after - before)
        return appended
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
        elif isinstance(mapping, dict):
            result.append(i)
            if i in mapping:
                result.append(mapping[i])
        else:
            moved, copies = mapping
            result.append(moved[i])
            if copies[i] != -1:
                result.append(copies[i])
    _require(result)
    return sorted(result)


def _participants(obj, *, partition=False):
    """Only directories on the edited datablock can share its physical layers."""
    import bpy
    mesh = obj.data

    def has_data(owner):
        return getattr(owner, groups.DIRECTORY, '') or getattr(owner, groups.FACE_DIRECTORY, '')

    owners = [obj]
    if mesh.users > 1:
        owners.extend(o for o in bpy.data.objects if o != obj and o.type == 'MESH' and
                      o.data == mesh and has_data(o))
    if len(owners) == 1 and not has_data(obj):
        return None
    _require(sets.writable(mesh) and (partition or obj.mode == 'EDIT'))
    rows, stamps, primary, keys, roles = {}, {}, {}, {}, {}
    for owner in owners:
        _require(sets.writable(owner))
        if len(owners) > 1 and not partition:
            _require(owner.select_get(view_layer=bpy.context.view_layer) and
                     owner.visible_get(view_layer=bpy.context.view_layer))
        for directory in (groups.DIRECTORY, groups.FACE_DIRECTORY):
            raw = getattr(owner, directory, '')
            stamp = str(owner.session_uid)
            if directory == groups.FACE_DIRECTORY:
                if not raw:
                    continue
                from . import face_bookmarks
                _require(face_bookmarks.available())
                stamp += '/faces'
            stamps[stamp] = sha256(raw.encode('utf8')).hexdigest()
            if not raw:
                continue
            items = groups._decode(raw, directory=directory)
            _require(items)
            rows[owner, directory] = items
            for item in items:
                token, _, _, _, record = item
                if directory == groups.DIRECTORY:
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
    if _has_faces(rows):
        quick, faces = [], []
        for (_, directory), items in rows.items():
            (faces if directory == groups.FACE_DIRECTORY else quick).extend(items)
        groups._validate_pair(quick, faces)
    _require(primary)
    return rows, primary, [obj.session_uid, mesh.session_uid, stamps]


def _has_faces(rows):
    return any(directory == groups.FACE_DIRECTORY for _, directory in rows)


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
        before = _sizes(bm)
        selected = {}
        batch = evidence.ReadBatch(bm)
        for token, item in primary.items():
            members = groups._resolve(bm, token, item[4], mesh=obj.data, batch=batch)
            _require(members and members.keys() <= set(_DOMAINS) and all(members.values()))
            selected[token] = {
                d: compact.pack(indices, before[d])
                if d == 'POINT' and compact.eligible(before[d], len(indices)) else sorted(indices)
                for d, indices in members.items()
            }
            del members  # Release the current tuple before resolving the next group.
        return json.dumps([stamp, before, selected], separators=(',', ':'))
    except Exception:
        # The geometry tool remains available even for unsupported directories.
        return ''


def _changes(mesh, bm, rows, members, rebuilt, *, intact=False):
    """Read back the finished layers. Do not mutate the source rows on failure."""
    batch = evidence.ReadBatch(bm)
    for token, selection in members.items():
        if intact:
            checked = evidence.resolve(bm, token, rebuilt[token], batch=batch)
        else:
            checked = groups._resolve(bm, token, rebuilt[token], mesh=mesh, batch=batch)
        _require(checked.keys() == selection.keys())
        for domain, expected in selection.items():
            if isinstance(expected, compact.Points):
                _require(domain == 'POINT' and expected.matches(len(bm.verts), checked[domain]))
            else:
                _require(sorted(checked[domain]) == expected)
        del checked
    if intact:
        stream = getattr(batch, '_stream', None) or evidence._Stream(bm)
        digest = evidence._topology_digest(batch.ids, stream.edges, stream.faces)
        digest.update(stream.words)
        topology = digest.hexdigest()
        shape = [stream.edges, stream.faces, bool(stream.raw[0])]
        _require(all(row['topology'] == topology and row['shape'] == shape for row in rebuilt.values()))
    changes = []
    for (owner, directory), items in rows.items():
        updated = []
        for item in items:
            metadata = {field: item[4][field] for field in groups._KEEP if field in item[4]}
            updated.append([*item[:4], dict(rebuilt[item[0]], **metadata)])
        raw = groups._encode(updated, directory=directory)
        _require(groups._decode(raw, directory=directory) == updated)
        changes.append((owner, directory, raw))
    return changes


def _stage(bm, rows, primary, members, staged):
    """Build independent proofs for one mesh without publishing any directory."""
    rebuilt = {}
    # A bookmark must remain independently removable, even across a downgrade.
    directories = {item[0]: key for (_, key), items in rows.items() for item in items}
    fresh = {key: evidence.FreshBase(bm) for key in set(directories.values())}
    reserved = set(groups._identifiers(primary.values()))
    for token, selection in members.items():
        key = sets.new_token()
        _require(sets.valid_token(key) and key not in reserved)
        reserved.add(key)
        record = evidence.capture(bm, key, selection, fresh=fresh[directories[token]])
        # Only the actual layers belong to this transaction. A callback may
        # claim an unused name even though it was reserved before capture.
        staged.update(evidence.layers(key, record))
        component_local.stamp(bm, key, record, selection)
        rebuilt[token] = dict(record, storage=key)
        rebuilt[token]['binding'] = evidence.binding(token, rebuilt[token])
    return rebuilt


def _commit(mesh, bm, rows, primary, members):
    """Stage all new records before changing any owner. Never borrow old layers."""
    previous = [(token, item[4]) for token, item in primary.items()]
    old = groups._references(primary.values())
    active = getattr(mesh.attributes.active, 'name', None)
    staged = set()
    committed = False
    try:
        rebuilt = _stage(bm, rows, primary, members, staged)
        # Validate only after all new layers exist, without the builder's arrays.
        changes = _changes(mesh, bm, rows, members, rebuilt)
        if (any('mergeCenter' in r or 'mergeTriangle' in r for _, r in previous)
                and groups._proof(mesh) is not None):
            changes.append((mesh, groups.MERGE_PROOF, ''))
        discard = old - staged
        # prepare already resolved each old record on the pre-duplicate mesh.
        discard -= component_cleanup.protected(bm, discard, previous, verified=True)
        sets.publish(changes, staged=staged)
        committed = True
    finally:
        try:
            evidence.remove(bm, discard if committed else staged)
        finally:
            if active:
                target = mesh.attributes.get(active)
                if target and target != mesh.attributes.active:
                    mesh.attributes.active = target


def _mapped(obj, snapshot, points, edges, faces):
    import bmesh
    rows, primary, current = _participants(obj)
    stamp, before, selected = json.loads(snapshot, object_pairs_hook=groups._unique)
    _require(current == stamp and selected.keys() == primary.keys())
    _require(before.keys() == set(_DOMAINS))
    bm = bmesh.from_edit_mesh(obj.data)
    after = _sizes(bm)
    _require(before['POINT'] < after['POINT'])
    maps = {d: _mapping(before[d], after[d], values)
            for d, values in zip(_DOMAINS, (points, edges, faces))}
    for token, selection in selected.items():
        record = primary[token][4]
        domains = record['parts'].keys() if record['version'] == 2 else {record['domain']}
        _require(selection and selection.keys() == domains and domains <= maps.keys())
        for domain, indices in selection.items():
            if isinstance(indices, list):
                selection[domain] = _remap(indices, before[domain], maps[domain])
            else:
                _require(domain == 'POINT')
                selection[domain] = compact.remap(indices, before[domain], after[domain], maps[domain])
    return rows, primary, before, bm, after, maps, selected


def _has_bitmap(selected):
    return any(isinstance(part.get('POINT'), compact.Points) for part in selected.values())


def finish(obj, snapshot, points, edges, faces, *, native=False):
    """Accept only a complete one-to-one original map plus proven offspring."""
    try:
        rows, primary, before, bm, after, maps, selected = _mapped(obj, snapshot, points, edges, faces)
        if (native and not _has_faces(rows) and obj.data.users == 1 and
                100_000 <= before['POINT'] < after['POINT'] <= 1_000_000 and
                all(value is None or isinstance(value, dict) for value in maps.values()) and
                not _has_bitmap(selected) and
                not evidence.user_layers(bm, groups._references(primary.values()))):
            from . import component_sparse
            try:
                plan = component_sparse.propose(bm, primary, selected, before, maps)
            except (ImportError, ValueError, IndexError, KeyError, OverflowError):
                plan = None
            if plan is not None:
                return plan
        _commit(obj.data, bm, rows, primary, selected)
        return True
    except Exception:
        return False


def confirm(obj, snapshot, proposal, points, edges, faces):
    """Derive the expected selection again from the editor, independently of the plan."""
    try:
        from . import component_sparse
        rows, primary, before, bm, after, maps, selected = _mapped(obj, snapshot, points, edges, faces)
        _require(not _has_faces(rows) and obj.data.users == 1 and
                 100_000 <= before['POINT'] < after['POINT'] <= 1_000_000)
        _require(all(value is None or isinstance(value, dict) for value in maps.values()))
        _require(not _has_bitmap(selected))
        _require(not evidence.user_layers(bm, groups._references(primary.values())))
        rebuilt = json.loads(proposal, object_pairs_hook=groups._unique)
        _require(primary.keys() == rebuilt.keys())
        for record in rebuilt.values():
            _known(record)
        component_sparse.check_bindings(primary, rebuilt, after)
        changes = _changes(obj.data, bm, rows, selected, rebuilt, intact=True)
    except Exception:
        return 0
    try:
        sets.replace(changes)
    except Exception:
        return -1
    return 1
