# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Translate complete quick sets and isolation bookmarks between direct-scene indices and local set tokens."""
from array import array
from collections import Counter, defaultdict
from contextlib import ExitStack
import json

from .. import component_evidence as evidence
from .. import component_local
from .. import component_sets as components
from .. import face_bookmarks as faces
from .. import quick_sets as objects
from .. import set_management as sets, set_origins
from .. import view_isolation as isolation


def _require(ok, code='DATA'):
    if not ok:
        raise ValueError(code)


def _index(value, total):
    return type(value) is int and 0 <= value < total


def _ring(face, total):
    _require(isinstance(face, (list, tuple)) and len(face) >= 3 and
             all(_index(i, total) for i in face) and len(set(face)) == len(face), 'FACE_RING')
    start = face.index(min(face))
    return tuple(face[start:] + face[:start])


def _topology(mesh):
    _require(isinstance(mesh, dict), 'MISSING_MESH')
    total, faces = mesh.get('total'), mesh.get('faces')
    _require(type(total) is int and total > 0 and isinstance(faces, list) and faces, 'MISSING_MESH')
    rings = [_ring(face, total) for face in faces]
    seen, pairs = set(), set()
    for ring in rings:
        key = min(ring, (ring[0], *ring[:0:-1]))
        _require(key not in seen, 'DUPLICATE_FACE')
        seen.add(key)
        pairs.update((min(i, j), max(i, j)) for i, j in zip(ring, ring[1:] + ring[:1]))
    return total, rings, pairs


def _identifier(value):
    return isinstance(value, str) and value and value.isprintable() and value == value.strip()


def _validate(group, topology):
    _require(isinstance(group, dict) and (group.get('id') == '' or _identifier(group.get('id'))))
    name, members = group.get('name'), group.get('members')
    _require(sets.validate_name(name) == name, 'NAME')
    _require(isinstance(members, list) and members, 'EMPTY')
    kinds, seen = set(), set()
    for member in members:
        _require(isinstance(member, dict))
        uid, domain, items = (member.get(k) for k in ('id', 'domain', 'items'))
        _require(_identifier(uid) and isinstance(items, list) and domain in ('OBJECT', 'POINT', 'EDGE', 'FACE'))
        _require((uid, domain) not in seen, 'DUPLICATE_MEMBER')
        seen.add((uid, domain))
        if domain == 'OBJECT':
            topology(uid, False)
            _require(not items)
            kinds.add('OBJECT')
            continue
        kinds.add('COMPONENT')
        total, rings, pairs = topology(uid, True)
        _require(items, 'EMPTY')
        if domain == 'EDGE':
            _require(all(isinstance(pair, list) and len(pair) == 2 and all(_index(i, total) for i in pair)
                         and tuple(pair) in pairs for pair in items), 'EDGE_ENDPOINTS')
        else:
            size = total if domain == 'POINT' else len(rings)
            _require(all(_index(i, size) for i in items), 'INDEX')
        _require(all(a < b for a, b in zip(items, items[1:])), 'ORDER')
    _require(len(kinds) == 1, 'MIXED_OBJECT_COMPONENT')
    return kinds.pop()


def validate(group, meshes):
    """Validate one wire group against {node_id: {total, faces} or None}. Return its kind."""
    cache = {}

    def topology(uid, component):
        _require(uid in meshes, 'MISSING_OBJECT')
        if component:
            if uid not in cache:
                cache[uid] = _topology(meshes[uid])
            return cache[uid]

    return _validate(group, topology)


def _snapshots(data):
    snapshots = {}
    for node in data.get('nodes', []):
        uid = node['id']
        _require(_identifier(uid) and uid not in snapshots, 'DUPLICATE_NODE')
        mesh = node.get('mesh')
        snapshots[uid] = dict(total=len(mesh['vertices']), faces=mesh['faces']) if mesh else None
    return snapshots


def _endpoints(edge):
    return tuple(sorted(v.index for v in edge.verts))


def _empty_directories(obj):
    _require(not getattr(obj, components.DIRECTORY, '') and not getattr(obj, faces.DIRECTORY, ''),
             'DIRECTORY_EXISTS')


class _Session:
    """One operation only. BMesh handles never outlive the surrounding ExitStack."""

    def __init__(self, context, data, mapping, stack, *, writing=False, objects_only=False, expanding=False):
        import bpy

        self.scene = context.scene
        self.mapping = mapping
        self.stack = stack
        self.writing = writing
        self.expanding = expanding
        self.snapshots = {} if objects_only else _snapshots(data)
        self.extra = data.get('quickSetMeshes', {})
        _require(isinstance(self.extra, dict))
        self.instances = None if objects_only else Counter(o.data for o in bpy.data.objects if o.type == 'MESH')
        self.refs = Counter(mapping.values())
        self.cache = {}
        self.meshes = {}
        self.edges = {}

    def topology(self, uid, component):
        _require(uid in self.mapping, 'MISSING_OBJECT')
        obj = self.mapping[uid]
        _require(obj and self.scene.objects.get(obj.name) == obj and sets.writable(obj), 'MISSING_OBJECT')
        # A unique transform can own an object set even if its mesh is shared.
        _require(self.refs[obj] == 1 and obj.instance_type == 'NONE' and not obj.is_from_instancer and
                 not obj.is_evaluated, 'INSTANCE')
        if self.instances is None:
            _require(not component, 'UNSUPPORTED_DOMAIN')
        elif component and obj.type == 'MESH' and not self.expanding:
            # A new export can expand this group to preserve component ownership.
            # Native patches and imports must not write through shared layers.
            _require(self.instances[obj.data] == 1, 'INSTANCE')
        if not component:
            return
        if uid in self.cache:
            return self.cache[uid]
        _require(obj.type == 'MESH' and obj.mode == 'OBJECT' and not obj.modifiers and
                 sets.writable(obj.data), 'UNSUPPORTED_MESH')
        if self.writing:
            _empty_directories(obj)
        expected = _topology(self.extra.get(uid, self.snapshots.get(uid)))
        if uid in self.extra and uid in self.snapshots and self.snapshots[uid] is not None:
            _require(expected == _topology(self.snapshots[uid]), 'TOPOLOGY')
        total, rings, pairs = expected
        _require(total <= evidence.tracking._LIMIT, 'LIMIT')
        mesh = obj.data
        _require(len(mesh.vertices) == total and len(mesh.polygons) == len(rings) and
                 len(mesh.edges) == len(pairs), 'TOPOLOGY')
        import bmesh
        bm = bmesh.new()
        self.stack.callback(bm.free)
        bm.from_mesh(mesh)
        bm.verts.index_update()
        _require(len(bm.verts) == total and len(bm.faces) == len(rings) and
                 all(_ring([v.index for v in face.verts], total) == ring
                     for face, ring in zip(bm.faces, rings)), 'TOPOLOGY')
        edges = {_endpoints(edge): i for i, edge in enumerate(bm.edges)}
        _require(len(bm.edges) == len(edges) and edges.keys() == pairs, 'TOPOLOGY')
        self.meshes[uid], self.edges[uid], self.cache[uid] = bm, edges, expected
        return expected


def _copy_layers(mesh, bm, edges, names, added):
    # Do not round-trip the entire mesh through BMesh. In particular, leave custom
    # normals, UVs, attributes, material indices and object-mode selections alone.
    for name in sorted(names):
        _require(name not in mesh.attributes, 'LAYER_CONFLICT')
        point = name.endswith('_p')
        domain = 'POINT' if point else 'EDGE' if name.endswith('_e') else 'FACE'
        elements = {'POINT': bm.verts, 'EDGE': bm.edges, 'FACE': bm.faces}[domain]
        layer = (elements.layers.float_vector if point else elements.layers.int)[name]
        if point:
            values = array('f', (n for v in elements for n in v[layer]))
        else:
            values = array('i', (el[layer] for el in elements))
            if domain == 'EDGE':
                values = array('i', (values[edges[tuple(sorted(edge.vertices))]] for edge in mesh.edges))
        attr = mesh.attributes.new(name, 'FLOAT_VECTOR' if point else 'INT', domain)
        added.append((mesh, attr.name))
        _require(attr.name == name, 'LAYER_CONFLICT')
        attr.data.foreach_set('vector' if point else 'value', values)


def _object_changes(scene, plans):
    """Batch CREATE for object slots and non-indexed bookmark tags without early RNA writes."""
    changes, pins = [], {}
    if not plans:
        return changes, pins
    _require(sets.writable(scene), 'READ_ONLY')
    for kind, provider in (('OBJECT', objects), ('ISOLATE', isolation)):
        rows = None
        tags = {}
        for role, token, name, owners in plans:
            if role != kind:
                continue
            if rows is None:
                rows = objects.rows(scene) if kind == 'OBJECT' else isolation.bookmarks(scene)
            _require(owners and len(set(owners)) == len(owners), 'DUPLICATE_MEMBER')
            for index, owner in enumerate(owners):
                if owner not in tags:
                    raw = getattr(owner, provider.TAGS)
                    if kind == 'OBJECT':
                        tags[owner] = raw.split()
                        _require(all(map(objects._tag, tags[owner])))
                    else:
                        tags[owner] = list(isolation._tags(raw))
                tags[owner].append(f'{token}:{index}' if kind == 'OBJECT' else token)
            if kind == 'OBJECT':
                rows.append([token, name, [obj.name for obj in owners]])
                pins[scene.session_uid, token] = {i: obj.session_uid for i, obj in enumerate(owners)}
            else:
                rows.append((token, name, len(owners)))
        if rows is None:
            continue
        _require(len({row[0] for row in rows}) == len(rows), 'CONFLICT')
        changes.extend((obj, provider.TAGS, ' '.join(values)) for obj, values in tags.items())
        if kind == 'OBJECT':
            changes.append((scene, objects.SETS, objects._encode(rows)))
        else:
            raw = json.dumps(dict(version=1, sets=rows), ensure_ascii=False, separators=(',', ':'))
            changes.append((scene, isolation.BOOKMARKS, raw))
    changes.extend(set_origins.link_objects(scene, (token for _, token, _, _ in plans)))
    return changes, pins


def _store(session, groups):
    records = defaultdict(lambda: ([], []))
    verify = defaultdict(list)
    bindings, plans, added, active = [], [], [], {}
    tokens = set()
    try:
        for group, kind in groups:
            name, token = group['name'], sets.new_token()
            _require(sets.valid_token(token) and token not in tokens, 'CONFLICT')
            tokens.add(token)
            if kind in {'OBJECT', 'ISOLATE'}:
                owners = [session.mapping[m['id']] for m in group['members']]
                plans.append((kind, token, name, owners))
            else:
                selected = defaultdict(dict)
                for m in group['members']:
                    uid, domain, items = m['id'], m['domain'], m['items']
                    indices = [session.edges[uid][tuple(pair)] for pair in items] if domain == 'EDGE' else items
                    selected[uid][domain] = tuple(sorted(indices))
                mixed = len({domain for part in selected.values() for domain in part}) > 1
                for slot, (uid, part) in enumerate(selected.items()):
                    bm = session.meshes[uid]
                    quick, bookmarks = records[uid]
                    if kind == 'FACE_BOOKMARK':
                        _require(part.keys() == {'FACE'}, 'FACE_BOOKMARK_DOMAIN')
                        record = faces.capture(bm, token, part['FACE'], bookmarks, origin=token)
                        rows = bookmarks
                    else:
                        candidates = ((row[0], row[4]) for row in quick)
                        record = evidence.capture(bm, token, part, candidates)
                        component_local.stamp(bm, token, record, part)
                        if kind != 'MAX_COMPONENT' or 'maxSource' in group:
                            record['origin'] = token
                        if mixed:
                            record['group'] = 'MIXED'
                        rows = quick
                    rows.append([token, name, slot, len(selected), record])
                    verify[uid].append((token, record, part))
            bindings.append(dict(id=group['id'], name=name, kind=kind, token=token,
                                 origin='' if kind == 'MAX_COMPONENT' and 'maxSource' not in group else token))
            if kind == 'MAX_COMPONENT' and 'maxSource' in group:
                bindings[-1]['maxSource'] = group['maxSource']
        changes, pins = _object_changes(session.scene, plans)
        for uid, (quick, bookmarks) in records.items():
            obj = session.mapping[uid]
            mesh = obj.data
            faces.validate_pair(quick, bookmarks)
            if quick:
                changes.append((obj, components.DIRECTORY, components._encode(quick)))
            if bookmarks:
                changes.append((obj, faces.DIRECTORY, faces.encode(bookmarks)))
            active[mesh] = getattr(mesh.attributes.active, 'name', None)
            names = {name for token, record, _ in verify[uid] for name in evidence.layers(token, record)}
            _copy_layers(mesh, session.meshes[uid], session.edges[uid], names, added)
            import bmesh
            check = bmesh.new()
            try:
                check.from_mesh(mesh)
                for token, record, part in verify[uid]:
                    result = components._resolve(check, token, record, mesh=mesh)
                    _require({d: tuple(sorted(v)) for d, v in result.items()} == part, 'READBACK')
            finally:
                check.free()
        for uid in records:
            _empty_directories(session.mapping[uid])
        if changes:
            sets.publish(changes, staged=added)
    except Exception:
        # publish() relinquishes the cleanup list if rollback is not proven.
        for mesh, name in reversed(added):
            mesh.attributes.remove(mesh.attributes[name])
        raise
    finally:
        for mesh, name in active.items():
            if name and name in mesh.attributes and mesh.attributes.active != mesh.attributes[name]:
                mesh.attributes.active = mesh.attributes[name]
    objects._known.update(pins)
    return bindings


def _groups(data, key):
    version = data.get(key + 'Version')
    if key not in data and key + 'Version' not in data:
        return []
    groups = data.get(key) if key == 'faceBookmarks' else data.get(key, [])
    _require(type(version) is int and version == 1 and isinstance(groups, list), 'VERSION')
    return groups


def _bookmark_names(scene):
    # Preserve existing padded labels verbatim but reserve their trimmed spelling.
    names = {row[1].strip() for row in isolation.bookmarks(scene)}
    for obj in scene.objects:
        if obj.type == 'MESH' and getattr(obj, faces.DIRECTORY, '').startswith('AMFB1:'):
            names.update(row[1] for row in faces.read(obj))
    return names


def _check_groups(session, groups, ids, valid, warnings, *, isolate, face=False, space=None):
    if not groups:
        return
    role = 'FACE_BOOKMARK' if face else 'ISOLATE' if isolate else None
    if space is None:
        names = Counter(g['name'] for g in groups if isinstance(g, dict) and isinstance(g.get('name'), str))
        existing = _bookmark_names(session.scene) if role else {row[1] for row in objects.rows(session.scene)}
        reserved = existing | set(names)
    else:
        names, existing, reserved = space
    for group in groups:
        uid, name = ((group.get(k) if isinstance(group, dict) and isinstance(group.get(k), str) else '')
                     for k in ('id', 'name'))
        try:
            _require(uid and ids[uid] == 1 and names[name] == 1, 'DUPLICATE')
            if role:
                members = group.get('members')
                domain = 'FACE' if face else 'OBJECT'
                _require(isinstance(members, list) and all(isinstance(m, dict) and m.get('domain') == domain
                                                          for m in members), role + '_DOMAIN')
                if face:
                    _require(faces.available(), 'FACE_BOOKMARK_UNSUPPORTED')
            kind = _validate(group, session.topology)
            if (kind == 'OBJECT' or face) and name in existing:
                for number in range(1, len(reserved) + 2):
                    suffix = f'.{number:03d}'
                    label = name[:80 - len(suffix)] + suffix
                    if label not in reserved:
                        reserved.add(label)
                        group = dict(group, name=label)
                        break
            valid.append((group, role or kind))
        except ValueError as exc:
            problem = dict(id=uid, name=name, reason=str(exc))
            if role:
                problem['kind'] = role
            warnings.append(problem)


def _max_local_groups(session, data, valid, warnings):
    """Grant a source identity only for explicitly writable Max owners."""
    def key(row):
        if isinstance(row, dict) and all(isinstance(row.get(k), str) for k in ('handle', 'domain', 'name')):
            return row['handle'], row['domain'], row['name']
        return None

    from . import direct, max_component_bindings as native
    writable = native.writable(data, session.mapping)
    hashes = {}
    rows = data['maxComponentSets']
    counts = Counter(map(key, rows))
    nodes = {node['id'] for node in data.get('nodes', ()) if node.get('type') == 'MESH'}
    shared = {uid for group in data.get('meshInstances', ()) for uid in group}
    reserved = {name for _, name, _ in objects.rows(session.scene)}
    reserved.update(group['name'] for group, _ in valid)
    for obj in session.scene.objects:
        if obj.type == 'MESH' and getattr(obj, components.DIRECTORY, ''):
            try:
                reserved.update(row[1] for row in components._read(obj))
            except ValueError:
                pass  # An unrelated damaged local catalog cannot identify these new owners.
    for row in rows:
        identity = key(row)
        try:
            _require(identity and row.keys() == {'handle', 'domain', 'name', 'items'}, 'DATA')
            uid, domain, name = identity
            _require(uid.isascii() and uid.isdecimal() and not uid.startswith('0') and uid in nodes
                     and uid in session.mapping, 'MISSING_OBJECT')
            _require(uid not in shared, 'INSTANCE')
            _require(domain in ('POINT', 'EDGE', 'FACE') and _identifier(name), 'NAME_OR_DOMAIN')
            _require(counts[identity] == 1, 'DUPLICATE')
            items = row['items']
            _require(isinstance(items, list), 'DATA')
            if domain == 'EDGE':
                _require(all(isinstance(pair, list) and len(pair) == 2 and
                             all(type(i) is int for i in pair) for pair in items), 'EDGE_ENDPOINTS')
            else:
                _require(all(type(i) is int for i in items), 'INDEX')
            owner = session.mapping[uid].name
            display = owner if len(owner) <= 32 else owner[:20] + '…' + owner[-11:]
            label = f'[{domain}] {display} · {name}'[:80].rstrip()
            number, base = 1, label
            while label in reserved:
                # Leave .001 etc. free for a second import of the native object set.
                suffix = f' #{number}'
                label = base[:80 - len(suffix)] + suffix
                number += 1
            group = dict(id='', name=label, members=[dict(id=uid, domain=domain, items=sorted(items))])
            _require(_validate(group, session.topology) == 'COMPONENT')
            if uid in writable:
                if uid not in hashes:
                    hashes[uid] = native.topology_hash(session, uid)
                group['maxSource'] = dict(handle=uid, domain=domain, name=name,
                                          sourceHash=direct.fingerprint(group['members'][0]['items']),
                                          topologyHash=hashes[uid])
            reserved.add(label)
            valid.append((group, 'MAX_COMPONENT'))
        except ValueError as exc:
            warnings.append(dict(id='', name=identity[2] if identity and _identifier(identity[2]) else '',
                                 kind='MAX_COMPONENT', reason=str(exc)))


def install(context, data, mapping, *, objects_only=False):
    """Install complete sets and bookmarks in one transaction. Return (bindings, warnings)."""
    if objects_only:
        from .direct import validate_max_sets
        _require('faceBookmarks' not in data and 'faceBookmarksVersion' not in data, 'MAX_OBJECT_ONLY')
        validate_max_sets(data, reading=True)
    else:
        _require('maxComponentSets' not in data and 'maxComponentSetsVersion' not in data, 'MAX_ONLY')
    local = data.get('maxComponentSets')
    quick, isolated = _groups(data, 'quickSets'), _groups(data, 'isolateSets')
    bookmarks = _groups(data, 'faceBookmarks')
    if not quick and not isolated and not bookmarks and not local:
        return [], []
    valid, warnings = [], []
    ids = Counter(g['id'] for groups in (quick, isolated, bookmarks) for g in groups
                  if isinstance(g, dict) and isinstance(g.get('id'), str))
    with ExitStack() as stack:
        session = _Session(context, data, mapping, stack, writing=True, objects_only=objects_only and not local)
        _check_groups(session, quick, ids, valid, warnings, isolate=False)
        if local:
            _max_local_groups(session, data, valid, warnings)
        if isolated or bookmarks:
            names = Counter(g['name'] for group in (isolated, bookmarks) for g in group
                            if isinstance(g, dict) and isinstance(g.get('name'), str))
            existing = _bookmark_names(session.scene)
            space = names, existing, existing | set(names)
            _check_groups(session, isolated, ids, valid, warnings, isolate=True, space=space)
            _check_groups(session, bookmarks, ids, valid, warnings, isolate=False, face=True, space=space)
        return _store(session, valid), warnings


def _isolate_candidates(scene, reverse, full_scene, *, unowned=False):
    import bpy

    rows = isolation.bookmarks(scene)
    if not rows:
        return
    owners = {token: [] for token, _, _ in rows}
    # Include other scenes to detect copies beyond the write scope. Check
    # the syntax of relevant tags per group so unrelated sets still export.
    for obj in bpy.data.objects:
        for tag in set(getattr(obj, isolation.TAGS).split()):
            if tag in owners:
                owners[tag].append(obj)
    for token, name, count in rows:
        members = owners[token]
        if full_scene or (unowned and not members) or any(obj in reverse for obj in members):
            yield token, name, (count, members)


def _members(session, reverse, kind, token, parts):
    import bpy

    if kind == 'ISOLATE':
        # Scene tags are independent of Local View, visibility and layer exclusion.
        count, owners = parts
        # Duplicate transforms inherit a bookmark. The recorded count is a
        # lower bound, never a reason to drop an extra member.
        _require(owners or count, 'EMPTY')
        _require(len(owners) >= count, 'INCOMPLETE')
        for obj in owners:
            _require(isolation._tags(getattr(obj, isolation.TAGS)).count(token) == 1, 'DATA')
            _require(session.scene.objects.get(obj.name) == obj, 'PARTIAL_OR_COPY')
            _require(obj in reverse, 'PARTIAL')
        return [dict(id=reverse[obj], domain='OBJECT', items=[]) for obj in owners]

    if kind == 'OBJECT':
        owners = objects.members(session.scene, token)
        for obj in bpy.data.objects:
            if obj not in owners and token in getattr(obj, objects.TAGS):
                _require(not any(tag.startswith(token + ':') for tag in getattr(obj, objects.TAGS).split()),
                         'PARTIAL_OR_COPY')
        _require(all(obj in reverse for obj in owners), 'PARTIAL')
        return [dict(id=reverse[obj], domain='OBJECT', items=[]) for obj in owners]

    # The UI intentionally allows single-object copies in isolation. A file
    # binding cannot disambiguate those copies, even outside the export scope.
    directory = faces.DIRECTORY if kind == 'FACE_BOOKMARK' else components.DIRECTORY
    for obj in bpy.data.objects:
        if obj.type == 'MESH' and obj not in parts and token in getattr(obj, directory, ''):
            _require(not any(row[0] == token for row in components._read(obj, directory=directory)),
                     'PARTIAL_OR_COPY')
    components._group({token: parts}, token, directory=directory)
    members = []
    for obj, (_, _, _, _, record) in parts.items():
        uid = reverse[obj]
        session.topology(uid, True)
        result = components._resolve(session.meshes[uid], token, record, mesh=obj.data)
        if kind == 'FACE_BOOKMARK':
            _require(result.keys() == {'FACE'}, 'FACE_BOOKMARK_DOMAIN')
        pairs = list(session.edges[uid]) if 'EDGE' in result else ()
        for domain, indices in result.items():
            items = sorted(list(pairs[i]) for i in indices) if domain == 'EDGE' else sorted(indices)
            members.append(dict(id=uid, domain=domain, items=items))
    return members


def _external_claims(context, reverse, claims, *, objects_only=False):
    """An update on a copy in another scene can fork a source without copying its token."""
    if not claims:
        return
    import bpy

    def damaged(raw):
        for origin in claims:
            if origin in raw:
                claims[origin].add(None)

    for scene in bpy.data.scenes:
        if scene == context.scene:
            continue
        raw = getattr(scene, set_origins.OBJECT_LINKS, '')
        if raw:
            try:
                for token, origin in set_origins.object_links(scene).items():
                    if origin in claims:
                        claims[origin].add(token)
            except ValueError:
                damaged(raw)
    if objects_only:
        return
    for obj in bpy.data.objects:
        if obj.type != 'MESH' or obj in reverse:
            continue
        for directory in (components.DIRECTORY, faces.DIRECTORY):
            raw = getattr(obj, directory, '')
            if not raw or '"origin"' not in raw:
                continue
            try:
                for token, _, _, _, record in components._read(obj, directory=directory):
                    origin = record.get('origin')
                    if origin in claims:
                        claims[origin].add((directory, token))
            except ValueError:
                damaged(raw)


def max_omissions(scene, scope, *, full_scene, untracked, synchronized=()):
    """Report unsupported directories without decoding or evaluating component geometry."""
    for obj in sorted(scope, key=lambda item: item.name):
        if obj.type == 'MESH' and obj not in synchronized and getattr(obj, components.DIRECTORY, ''):
            yield dict(name=obj.name, kind='COMPONENT', reason='MAX_COMPONENT_UNSUPPORTED')
        if obj.type == 'MESH' and getattr(obj, faces.DIRECTORY, '').startswith('AMFB1:'):
            yield dict(name=obj.name, kind='FACE_BOOKMARK', reason='MAX_FACE_BOOKMARK_UNSUPPORTED')
        if obj.type == 'ARMATURE' and getattr(obj, 'selection_sets', ()):
            yield dict(name=obj.name, kind='POSE', reason='MAX_POSE_UNSUPPORTED')
    try:
        tagged = {token for obj in scope for token in getattr(obj, isolation.TAGS, '').split()}
        for token, name, _ in isolation.bookmarks(scene) if tagged or full_scene else ():
            if full_scene or token in tagged:
                yield dict(name=name, kind='ISOLATE', reason='MAX_ISOLATE_UNSUPPORTED')
    except ValueError as exc:
        yield dict(name='', kind='ISOLATE', reason=str(exc))
    if untracked:
        try:
            tagged = {tag.partition(':')[0] for obj in scope for tag in getattr(obj, objects.TAGS).split()}
            for token, name, _ in objects.rows(scene) if tagged or full_scene else ():
                if full_scene or token in tagged:
                    yield dict(name=name, kind='OBJECT', reason='SOURCE_UNTRACKED')
        except ValueError as exc:
            yield dict(name='', kind='OBJECT', reason=str(exc))


def _excluded_mesh_sets(scene, reverse, candidates, face_bookmarks, reject):
    # Report only. Never add off-layer names, geometry or origins to the export.
    catalogs = [('COMPONENT', components.DIRECTORY, 'AMCS1:')]
    if face_bookmarks:
        catalogs.append(('FACE_BOOKMARK', faces.DIRECTORY, 'AMFB1:'))
    missing, damaged = defaultdict(set), Counter()
    for obj in scene.objects:
        if obj in reverse or obj.type != 'MESH':
            continue
        for kind, directory, prefix in catalogs:
            raw = getattr(obj, directory, '')
            if not raw.startswith(prefix):
                continue
            try:
                for token, *_ in components._decode(raw, directory=directory):
                    if (kind, token) not in candidates:  # Partial groups already get a diagnostic.
                        missing[kind].add(token)
            except ValueError:
                damaged[kind] += 1
    for kind, tokens in missing.items():
        reject(dict(id='', kind=kind, name=f'Outside export / 导出范围外 ×{len(tokens)}', token=''),
               ValueError('OUT_OF_SCOPE'))
    for kind, count in damaged.items():
        reject(dict(id='', kind=kind, name=f'Unreadable catalogs / 无法读取的目录 ×{count}', token=''),
               ValueError('DATA'))


def capture(context, data, mapping, *, tokens=None, warnings=None, full_scene=False,
            report_unbound=False, objects_only=False, expanding=False, face_bookmarks=False):
    """Return [(binding, wire_group)] for intersecting sets, with empty source IDs.

    Supplying warnings opts in to omitting *whole* unsupported groups. A token
    filter is an iterable of (kind, token) pairs, never a partial member mask.
    Use full_scene only for whole-scene exports. A full patch can report
    unowned local bookmarks without touching groups from another batch.
    """
    _require(type(face_bookmarks) is bool and not (face_bookmarks and objects_only), 'FACE_BOOKMARK_MODE')
    wanted = None if tokens is None else set(tokens)
    if wanted is not None and not wanted:
        return []
    if objects_only and wanted is not None:
        _require(all(kind == 'OBJECT' for kind, _ in wanted), 'MAX_OBJECT_ONLY')
    reverse = {obj: uid for uid, obj in mapping.items()}
    candidates, result = {}, []
    report_excluded = full_scene and expanding and not objects_only and wanted is None
    links = {}
    claims = defaultdict(set)

    def reject(binding, exc):
        if warnings is None:
            raise exc
        warnings.append(dict(binding, reason=str(exc)))

    if wanted is None or any(kind == 'OBJECT' for kind, _ in wanted):
        tagged = {tag.partition(':')[0] for obj in reverse for tag in getattr(obj, objects.TAGS).split()}
        try:
            links = set_origins.object_links(context.scene)
            missing = 0
            for token, name, _ in objects.rows(context.scene):
                if token in tagged or (objects_only and full_scene):
                    candidates['OBJECT', token] = (name, None)
                    if origin := links.get(token):
                        claims[origin].add(token)
                elif report_excluded:
                    missing += 1
            if missing:
                reject(dict(id='', kind='OBJECT', name=f'No exported owners / 无导出成员 ×{missing}', token=''),
                       ValueError('OUT_OF_SCOPE'))
        except ValueError as exc:
            reject(dict(id='', name='', kind='OBJECT', token=''), exc)
    if not objects_only and (wanted is None or any(kind == 'ISOLATE' or
                                                   (face_bookmarks and kind == 'FACE_BOOKMARK')
                                                   for kind, _ in wanted)):
        try:
            links = set_origins.object_links(context.scene)
            for token, name, parts in _isolate_candidates(
                    context.scene, reverse, full_scene or wanted is not None, unowned=report_unbound):
                if not parts[1] and report_unbound and token in links:
                    # The manifest reports missing bound groups for its own batch.
                    continue
                candidates['ISOLATE', token] = (name, parts)
                if origin := links.get(token):
                    claims[origin].add(token)
        except ValueError as exc:
            reject(dict(id='', name='', kind='ISOLATE', token=''), exc)
    mesh_requested = wanted is None or any(k == 'COMPONENT' or (face_bookmarks and k == 'FACE_BOOKMARK')
                                           for k, _ in wanted)
    if not objects_only and mesh_requested:
        for obj in reverse:
            if obj.type != 'MESH':
                continue
            quick = bookmarks = ()
            kind = 'COMPONENT'
            try:
                if getattr(obj, components.DIRECTORY, ''):
                    quick = components._read(obj)
                raw = getattr(obj, faces.DIRECTORY, '')
                if raw.startswith('AMFB1:') and (face_bookmarks or quick or '"origin"' in raw):
                    kind = 'FACE_BOOKMARK'
                    bookmarks = faces.read(obj)
                    faces.validate_pair(quick, bookmarks)
                for kind, directory, rows in (('COMPONENT', components.DIRECTORY, quick),
                                              ('FACE_BOOKMARK', faces.DIRECTORY, bookmarks)):
                    for row in rows:
                        # Even a filtered-out role can fork a source identity.
                        if origin := row[4].get('origin'):
                            claims[origin].add((directory, row[0]))
                        if kind == 'COMPONENT' or face_bookmarks:
                            candidates.setdefault((kind, row[0]), (row[1], {}))[1][obj] = row
            except ValueError as exc:
                reject(dict(id='', name=obj.name, kind=kind, token=''), exc)
    if report_excluded:
        _excluded_mesh_sets(context.scene, reverse, candidates, face_bookmarks, reject)
    _external_claims(context, reverse, claims, objects_only=objects_only)
    bookmark_roles = {'ISOLATE', 'FACE_BOOKMARK'}
    # Filtered export must not disguise a face/object bookmark conflict.
    bookmark_names = Counter(entry[0].strip() for key, entry in candidates.items() if key[0] in bookmark_roles)
    repeated = {token for token, n in Counter(t for _, t in candidates).items() if n > 1}
    if wanted is not None:
        for kind, token in wanted - candidates.keys():
            reject(dict(id='', name='', kind=kind, token=token), ValueError('MISSING'))
        candidates = {key: value for key, value in candidates.items() if key in wanted}
    if not candidates:
        return []
    names = Counter(entry[0] for key, entry in candidates.items() if key[0] not in bookmark_roles)
    with ExitStack() as stack:
        session = _Session(context, data, mapping, stack, objects_only=objects_only, expanding=expanding)
        for (kind, token), (name, parts) in candidates.items():
            binding = dict(id='', name=name, kind=kind, token=token)
            try:
                _require(token not in repeated, 'CONFLICT')
                _require((bookmark_names[name.strip()] if kind in bookmark_roles else names[name]) == 1,
                         'DUPLICATE')
                if kind in {'COMPONENT', 'FACE_BOOKMARK'}:
                    binding['origin'] = set_origins.component(parts)
                else:
                    binding['origin'] = links.get(token, '')
                if binding['origin']:
                    _require(len(claims[binding['origin']]) == 1, 'AMBIGUOUS_ORIGIN')
                members = _members(session, reverse, kind, token, parts)
                members.sort(key=lambda m: (m['id'], m['domain']))
                group = dict(id='', name=name, members=members)
                expected = {'ISOLATE': 'OBJECT', 'FACE_BOOKMARK': 'COMPONENT'}.get(kind, kind)
                _require(_validate(group, session.topology) == expected)
                result.append((binding, group))
            except ValueError as exc:
                reject(binding, exc)
    return result
