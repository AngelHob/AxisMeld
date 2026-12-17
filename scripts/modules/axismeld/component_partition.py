# SPDX-FileCopyrightText: 2026 AxisMeld Authors
#
# SPDX-License-Identifier: GPL-2.0-or-later
"""Carry set roles through a native Separate using exact BMesh source maps."""

from array import array
from contextlib import ExitStack, contextmanager
import json

from . import component_cleanup, component_duplicate as duplicate, component_evidence as evidence
from . import component_sets as groups, component_tracking as tracking
from . import duplicate_identity, set_management as sets

_DOMAINS = ('POINT', 'EDGE', 'FACE')
_LAYER_TYPE = {'p': ('POINT', 'FLOAT_VECTOR'), 'e': ('EDGE', 'INT'),
               'f': ('FACE', 'INT'), 'w': ('FACE', 'INT')}


def _require(ok):
    if not ok:
        raise ValueError('Unverified component partition')


@contextmanager
def _view(mesh):
    """Only edit the live BMesh in edit mode. Never replace an artist's Mesh."""
    import bmesh
    if mesh.is_editmode:
        yield bmesh.from_edit_mesh(mesh)
        return
    bm = bmesh.new(use_operators=False)
    try:
        bm.from_mesh(mesh)
        yield bm
    finally:
        bm.free()


def _preflight(obj):
    rows, primary, stamp = duplicate._participants(obj, partition=True)
    # Check complete slots before native duplication creates transient extra owners.
    role = {item[0]: directory for (_, directory), items in rows.items() for item in items}
    for token in primary:
        owners = {owner: item for (owner, _), items in rows.items() for item in items if item[0] == token}
        size, _ = groups._membership_size(owners, token, directory=role[token])
        _require(size >= len(owners))
    mesh = obj.data
    with _view(mesh) as bm:
        before = duplicate._sizes(bm)
        selected = {}
        batch = evidence.ReadBatch(bm)
        for token, item in primary.items():
            part = groups._resolve(bm, token, item[4], mesh=mesh, batch=batch)
            _require(part and part.keys() <= before.keys() and all(part.values()))
            selected[token] = {key: sorted(indices) for key, indices in part.items()}
        names = groups._references(primary.values())
        records = [(token, item[4]) for token, item in primary.items()]
        names -= component_cleanup.protected(bm, names, records, verified=True)
        active = getattr(mesh.attributes.active, 'name', None)
        return json.dumps([stamp, before, selected, sorted(names), active], separators=(',', ':'))


def prepare(obj):
    try:
        return _preflight(obj)
    except Exception:
        # The editor still performs the geometry operation and reports a warning.
        return ''


def _maps(before, flat, sizes):
    """Physical order is output pieces first, original last. Boundaries can be shared."""
    _require(before.keys() == set(_DOMAINS) and all(type(n) is int and 0 <= n <= len(flat)
                                                  for n in before.values()))
    seen = {domain: bytearray(n) for domain, n in before.items()}
    maps, start = [], 0
    for counts in sizes:
        result = {}
        for domain in _DOMAINS:
            _require(start < len(flat))
            count = flat[start]
            start += 1
            _require(type(count) is int and count == counts[domain] and
                     0 <= count <= before[domain] and start + count <= len(flat))
            values = array('i')
            visited = seen[domain]
            for pos in range(start, start + count):
                index = flat[pos]
                _require(type(index) is int and 0 <= index < len(visited) and visited[index] < 2)
                if domain == 'FACE':
                    _require(not visited[index])
                visited[index] = 2
                values.append(index)
            for index in values:
                visited[index] = 1
            result[domain] = values
            start += count
        maps.append(result)
    _require(start == len(flat) and all(0 not in flags for flags in seen.values()))
    return maps


def _mask(before, selected, primary):
    _require(selected.keys() == primary.keys())
    masks = {}
    for token, part in selected.items():
        record = primary[token][4]
        domains = record['parts'].keys() if record['version'] == 2 else {record['domain']}
        _require(part and part.keys() == domains and domains <= before.keys())
        masks[token] = {}
        for domain, ids in part.items():
            mask = bytearray(before[domain])
            previous = -1
            for value in ids:
                _require(type(value) is int and previous < value < len(mask))
                mask[value] = 1
                previous = value
            _require(previous >= 0)
            masks[token][domain] = mask
    return masks


def _members(mapping, masks):
    members = {}
    for token, part in masks.items():
        for domain, flags in part.items():
            ids = [i for i, origin in enumerate(mapping[domain]) if flags[origin]]
            if ids:
                members.setdefault(token, {})[domain] = ids
    return members


def _roles(rows):
    # One logical slot can have multiple users of the original Mesh. An
    # entirely moved role should keep its original occurrence if it exists.
    roles, directories = {}, {}
    for (_, directory), items in rows.items():
        for item in items:
            token = item[0]
            if token not in roles or 'copy' not in item[4]:
                roles[token] = item
            directories[token] = directory
    return roles, directories


def _row(item, *, copied=False):
    record = dict(item[4])
    if copied:
        record['copy'] = sets.new_token()
    if record['domain'] == 'MIXED':
        record['group'] = 'MIXED'
    return [*item[:4], record]


def _shards(obj, pieces, rows, maps, masks):
    roles, directories = _roles(rows)
    members = _members(maps[-1], masks)
    present = set(members)
    retained = {key: [_row(item) for item in items if item[0] in members] for key, items in rows.items()}
    yield obj.data, retained, members
    for new, mapping in zip(pieces, maps[:-1], strict=True):
        members = _members(mapping, masks)
        target = {}
        for directory in set(directories.values()):
            target[new, directory] = [_row(item, copied=token in present)
                                      for token, item in roles.items()
                                      if directories[token] == directory and token in members]
        present.update(members)
        yield new.data, target, members
    _require(present == masks.keys())


def _install(mesh, bm, rebuilt, installed):
    """Write only freshly generated attributes to a non-edit mesh."""
    names = {name for token, record in rebuilt.items() for name in evidence.layers(token, record)}
    for name in sorted(names):
        domain, kind = _LAYER_TYPE[name[-1]]
        seq, store = tracking._store(bm, domain)
        layer = store.get(name)
        _require(layer is not None and not mesh.attributes.get(name))
        attr = mesh.attributes.new(name=name, type=kind, domain=domain)
        if attr.name != name:
            mesh.attributes.remove(attr)
            raise ValueError('Attribute collision')
        installed.add(name)
        _require(len(attr.data) == len(seq))
        if domain == 'POINT':
            values = array('f', (value for elem in seq for value in elem[layer]))
            attr.data.foreach_set('vector', values)
        else:
            attr.data.foreach_set('value', array('i', (elem[layer] for elem in seq)))


def _discard(mesh, names):
    if mesh.is_editmode:
        with _view(mesh) as bm:
            evidence.remove(bm, names)
        groups._flush(mesh)
    else:
        for name in names:
            attr = mesh.attributes.get(name)
            if attr is not None and (attr.domain, attr.data_type) == _LAYER_TYPE[name[-1]]:
                mesh.attributes.remove(attr)


def _rebuild(mesh, rows, primary, members, installed):
    with _view(mesh) as bm:
        staged = installed if mesh.is_editmode else set()
        rebuilt = duplicate._stage(bm, rows, primary, members, staged)
        if mesh.is_editmode:
            return duplicate._changes(mesh, bm, rows, members, rebuilt)
        _install(mesh, bm, rebuilt, installed)
    # Check the actual RNA round-trip before releasing any copied layers.
    with _view(mesh) as bm:
        return duplicate._changes(mesh, bm, rows, members, rebuilt)


def _restore_active(mesh, active):
    layer = mesh.attributes.get(active)
    if layer and layer != mesh.attributes.active:
        mesh.attributes.active = layer


def _partition(obj, pieces, snapshot, indices):
    rows, primary, current = duplicate._participants(obj, partition=True)
    stamp, before, selected, old, active = json.loads(snapshot, object_pairs_hook=groups._unique)
    _require(current == stamp and set(old) <= groups._references(primary.values()))
    meshes = [p.data for p in pieces] + [obj.data]
    _require(len(set(meshes)) == len(meshes))
    sizes = []
    for mesh in meshes:
        _require(sets.writable(mesh))
        if mesh.is_editmode:
            with _view(mesh) as bm:
                sizes.append(duplicate._sizes(bm))
        else:
            sizes.append(dict(zip(_DOMAINS, (len(mesh.vertices), len(mesh.edges), len(mesh.polygons)))))
    maps = _maps(before, indices, sizes)
    masks = _mask(before, selected, primary)
    del selected
    staged, changes, committed = {}, [], False
    try:
        for mesh, target, members in _shards(obj, pieces, rows, maps, masks):
            staged[mesh] = set()
            changes.extend(_rebuild(mesh, target, primary, members, staged[mesh]))
            if groups._proof(mesh) is not None:
                changes.append((mesh, groups.MERGE_PROOF, ''))
        sets.publish(changes, staged=staged)
        committed = True
    finally:
        # A failed cleanup on one piece must not strand the remaining layers or
        # leave an artist's active attribute pointing at a proof on another mesh.
        with ExitStack() as cleanup:
            if active:
                for mesh in meshes:
                    cleanup.callback(_restore_active, mesh, active)
            for mesh, names in staged.items():
                cleanup.callback(_discard, mesh, set(old) - names if committed else names)


def finish(obj, pieces, snapshot=None, indices=None):
    """Revoke copied writeback receipts independently of the component transaction."""
    import bpy
    try:
        pieces = tuple(pieces)
        _require(pieces and obj not in pieces and len(set(pieces)) == len(pieces))
        duplicate_identity._detach_all((obj, new) for new in pieces)
        _require(all(new.type == 'MESH' for new in pieces))
        quick = duplicate_identity.quick
        if getattr(obj, quick.TAGS, '') and sets.writable(bpy.context.scene):
            pairs = [(obj, new) for new in pieces if duplicate_identity._copied(obj, new, quick.TAGS)]
            changes, _, pins = duplicate_identity._memberships(bpy.data, bpy.context.scene, pairs, True)
            sets.replace(changes)
            quick._known.update(pins)
        if snapshot is not None:
            _partition(obj, pieces, snapshot, indices)
        return True
    except Exception:
        return False
