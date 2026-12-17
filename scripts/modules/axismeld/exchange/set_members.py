# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Translate complete quick sets and isolation bookmarks between direct-scene indices and local set tokens."""
from array import array
from collections import Counter, defaultdict
from contextlib import ExitStack

from .. import component_evidence as evidence
from .. import component_local
from .. import component_sets as components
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
            _require(not getattr(obj, components.DIRECTORY), 'DIRECTORY_EXISTS')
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


def _store(session, groups):
    import bpy

    scene = session.scene
    records, verify = defaultdict(list), defaultdict(list)
    bindings, added, previous = [], [], [(scene, objects.SETS, getattr(scene, objects.SETS))]
    if any(kind == 'ISOLATE' for _, kind in groups):
        previous.append((scene, isolation.BOOKMARKS, getattr(scene, isolation.BOOKMARKS)))
    active = {}
    try:
        for group, kind in groups:
            name = group['name']
            if kind in {'OBJECT', 'ISOLATE'}:
                provider = isolation if kind == 'ISOLATE' else objects
                owners = [session.mapping[m['id']] for m in group['members']]
                previous.extend((obj, provider.TAGS, getattr(obj, provider.TAGS)) for obj in owners)
                token = provider.edit(bpy.data, scene, 'CREATE', name=name, members=owners)
            else:
                token = sets.new_token()
                selected = defaultdict(dict)
                for m in group['members']:
                    uid, domain, items = m['id'], m['domain'], m['items']
                    indices = [session.edges[uid][tuple(pair)] for pair in items] if domain == 'EDGE' else items
                    selected[uid][domain] = tuple(sorted(indices))
                mixed = len({domain for part in selected.values() for domain in part}) > 1
                for slot, (uid, part) in enumerate(selected.items()):
                    bm = session.meshes[uid]
                    candidates = ((row[0], row[4]) for row in records[uid])
                    record = evidence.capture(bm, token, part, candidates)
                    component_local.stamp(bm, token, record, part)
                    record['origin'] = token
                    if mixed:
                        record['group'] = 'MIXED'
                    records[uid].append([token, name, slot, len(selected), record])
                    verify[uid].append((token, record, part))
            bindings.append(dict(id=group['id'], name=name, kind=kind, token=token, origin=token))
        for uid, rows in records.items():
            mesh = session.mapping[uid].data
            active[mesh] = getattr(mesh.attributes.active, 'name', None)
            names = set().union(*(evidence.layers(row[0], row[4]) for row in rows))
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
        changes = [(session.mapping[uid], components.DIRECTORY, components._encode(rows))
                   for uid, rows in records.items()]
        linked = (b['token'] for b in bindings if b['kind'] in {'OBJECT', 'ISOLATE'})
        changes.extend(set_origins.link_objects(scene, linked))
        sets.replace(changes)
        return bindings
    except Exception:
        for mesh, name in reversed(added):
            mesh.attributes.remove(mesh.attributes[name])
        sets.replace(reversed(previous))
        for item in bindings:
            if item['kind'] == 'OBJECT':
                objects._known.pop((scene.session_uid, item['token']), None)
        raise
    finally:
        for mesh, name in active.items():
            if name and name in mesh.attributes and mesh.attributes.active != mesh.attributes[name]:
                mesh.attributes.active = mesh.attributes[name]


def _groups(data, key):
    version = data.get(key + 'Version')
    if key not in data and key + 'Version' not in data:
        return []
    groups = data.get(key, [])
    _require(type(version) is int and version == 1 and isinstance(groups, list), 'VERSION')
    return groups


def _check_groups(session, groups, ids, valid, warnings, *, isolate):
    if not groups:
        return
    names = Counter(g['name'] for g in groups if isinstance(g, dict) and isinstance(g.get('name'), str))
    rows = isolation.bookmarks(session.scene) if isolate else objects.rows(session.scene)
    # Legacy bookmarks keep their padding but reserve the same local name as a new edit.
    existing = {row[1].strip() if isolate else row[1] for row in rows}
    reserved = existing | set(names)
    for group in groups:
        uid, name = ((group.get(k) if isinstance(group, dict) and isinstance(group.get(k), str) else '')
                     for k in ('id', 'name'))
        try:
            _require(uid and ids[uid] == 1 and names[name] == 1, 'DUPLICATE')
            if isolate:
                members = group.get('members')
                _require(isinstance(members, list) and all(isinstance(m, dict) and m.get('domain') == 'OBJECT'
                                                          for m in members), 'ISOLATE_DOMAIN')
            kind = _validate(group, session.topology)
            if kind == 'OBJECT' and name in existing:
                for number in range(1, len(reserved) + 2):
                    suffix = f'.{number:03d}'
                    label = name[:80 - len(suffix)] + suffix
                    if label not in reserved:
                        reserved.add(label)
                        group = dict(group, name=label)
                        break
            valid.append((group, 'ISOLATE' if isolate else kind))
        except ValueError as exc:
            problem = dict(id=uid, name=name, reason=str(exc))
            if isolate:
                problem['kind'] = 'ISOLATE'
            warnings.append(problem)


def install(context, data, mapping, *, objects_only=False):
    """Install both kinds in one transaction. Return (bindings, warnings)."""
    if objects_only:
        from .direct import validate_max_sets
        validate_max_sets(data, reading=True)
    quick, isolated = _groups(data, 'quickSets'), _groups(data, 'isolateSets')
    if not quick and not isolated:
        return [], []
    valid, warnings = [], []
    ids = Counter(g['id'] for groups in (quick, isolated) for g in groups
                  if isinstance(g, dict) and isinstance(g.get('id'), str))
    with ExitStack() as stack:
        session = _Session(context, data, mapping, stack, writing=True, objects_only=objects_only)
        _check_groups(session, quick, ids, valid, warnings, isolate=False)
        _check_groups(session, isolated, ids, valid, warnings, isolate=True)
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
    for obj in bpy.data.objects:
        if obj.type == 'MESH' and obj not in parts and token in getattr(obj, components.DIRECTORY):
            _require(not any(row[0] == token for row in components._read(obj)), 'PARTIAL_OR_COPY')
    components._group({token: parts}, token)
    members = []
    for obj, (_, _, _, _, record) in parts.items():
        uid = reverse[obj]
        session.topology(uid, True)
        result = components._resolve(session.meshes[uid], token, record, mesh=obj.data)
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
        raw = getattr(obj, components.DIRECTORY)
        if '"origin"' not in raw:
            continue
        try:
            for token, _, _, _, record in components._read(obj):
                origin = record.get('origin')
                if origin in claims:
                    claims[origin].add(token)
        except ValueError:
            damaged(raw)


def max_omissions(scene, scope, *, full_scene, untracked):
    """Report unsupported directories without decoding or evaluating component geometry."""
    for obj in sorted(scope, key=lambda item: item.name):
        if obj.type == 'MESH' and getattr(obj, components.DIRECTORY, ''):
            yield dict(name=obj.name, kind='COMPONENT', reason='MAX_COMPONENT_UNSUPPORTED')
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


def capture(context, data, mapping, *, tokens=None, warnings=None, full_scene=False,
            report_unbound=False, objects_only=False, expanding=False):
    """Return [(binding, wire_group)] for intersecting sets, with empty source IDs.

    Supplying warnings opts in to omitting *whole* unsupported groups. A token
    filter is an iterable of (kind, token) pairs, never a partial member mask.
    Use full_scene only for whole-scene exports. A full patch can report
    unowned local bookmarks without touching groups from another batch.
    """
    wanted = None if tokens is None else set(tokens)
    if wanted is not None and not wanted:
        return []
    if objects_only and wanted is not None:
        _require(all(kind == 'OBJECT' for kind, _ in wanted), 'MAX_OBJECT_ONLY')
    reverse = {obj: uid for uid, obj in mapping.items()}
    candidates, result = {}, []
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
            for token, name, _ in objects.rows(context.scene):
                if token in tagged or (objects_only and full_scene):
                    candidates['OBJECT', token] = (name, None)
                    if origin := links.get(token):
                        claims[origin].add(token)
        except ValueError as exc:
            reject(dict(id='', name='', kind='OBJECT', token=''), exc)
    if not objects_only and (wanted is None or any(kind == 'ISOLATE' for kind, _ in wanted)):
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
    if not objects_only and (wanted is None or any(kind == 'COMPONENT' for kind, _ in wanted)):
        for obj in reverse:
            if obj.type != 'MESH':
                continue
            try:
                for row in components._read(obj):
                    candidates.setdefault(('COMPONENT', row[0]), (row[1], {}))[1][obj] = row
                    # Count before filtering invalid groups or requested tokens.
                    if origin := row[4].get('origin'):
                        claims[origin].add(row[0])
            except ValueError as exc:
                reject(dict(id='', name=obj.name, kind='COMPONENT', token=''), exc)
    _external_claims(context, reverse, claims, objects_only=objects_only)
    if wanted is not None:
        for kind, token in wanted - candidates.keys():
            reject(dict(id='', name='', kind=kind, token=token), ValueError('MISSING'))
        candidates = {key: value for key, value in candidates.items() if key in wanted}
    if not candidates:
        return []
    names = Counter((key[0] == 'ISOLATE', entry[0]) for key, entry in candidates.items())
    with ExitStack() as stack:
        session = _Session(context, data, mapping, stack, objects_only=objects_only, expanding=expanding)
        for (kind, token), (name, parts) in candidates.items():
            binding = dict(id='', name=name, kind=kind, token=token)
            try:
                _require(names[kind == 'ISOLATE', name] == 1, 'DUPLICATE')
                binding['origin'] = set_origins.component(parts) if kind == 'COMPONENT' else links.get(token, '')
                if binding['origin']:
                    _require(len(claims[binding['origin']]) == 1, 'AMBIGUOUS_ORIGIN')
                members = _members(session, reverse, kind, token, parts)
                members.sort(key=lambda m: (m['id'], m['domain']))
                group = dict(id='', name=name, members=members)
                _require(_validate(group, session.topology) == ('OBJECT' if kind == 'ISOLATE' else kind))
                result.append((binding, group))
            except ValueError as exc:
                reject(binding, exc)
    return result
