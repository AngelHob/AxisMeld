# SPDX-License-Identifier: GPL-2.0-or-later
"""Native Maya quick sets and model-panel bookmarks. Only use in the disposable direct-scene worker."""

from collections import Counter, defaultdict
import hashlib
import json
import re
from typing import NamedTuple


class _Role(NamedTuple):
    key: str
    marker: str
    prefix: str
    attr: str


_MARKER = 'gCharacterSet'
_ATTR = 'axismeldQuickSetName'
_QUICK = _Role('quickSets', _MARKER, 'AxisQuick_', _ATTR)
_ISOLATE = _Role('isolateSets', 'bookmarkModelView', 'AxisIsolate_', 'axismeldIsolateSetName')
_ROLES = (_QUICK, _ISOLATE)
_SEGMENT = {'POINT': 'vtx', 'EDGE': 'e', 'FACE': 'f'}


class Unsupported(ValueError):
    pass


def _require(value, code):
    if not value:
        raise Unsupported(code)


def _hash(value):
    data = json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(data.encode('ascii')).hexdigest()


def _name(value):
    _require(isinstance(value, str) and 0 < len(value) <= 80 and value.isprintable()
             and value == value.strip(), 'BAD_NAME')
    return value


def _native(name, role=_QUICK):
    if re.fullmatch('[a-zA-Z_][a-zA-Z_0-9]*', name):
        return name
    return role.prefix + _hash(name)[:32]


def _aliases(name, role=_QUICK):
    # Keep the original spelling for pre-existing non-ASCII display names.
    for i in range(32):
        yield role.prefix + _hash(name if not i else (name, i))[:32]


def _destination(c, name, protected, reserved, destinations, role=_QUICK):
    # Keep real set-name conflicts distinct from physical DAG / default node collisions.
    _require(name not in protected, 'NAME_CONFLICT')
    dest = _native(name, role)
    if name == dest and dest not in reserved and dest not in destinations and not c.objExists(dest):
        return dest
    for dest in _aliases(name, role):
        if dest not in reserved and dest not in destinations and not c.objExists(dest):
            return dest
    raise Unsupported('NAME_CONFLICT')


def _display(c, node, role=_QUICK):
    # A display attribute can never assign a role or legitimize a renamed alias.
    for candidate in _ROLES:
        if node.startswith(candidate.prefix) and c.attributeQuery(candidate.attr, node=node, exists=True):
            _require(candidate == role, 'ROLE_CONFLICT')
            name = _name(json.loads(c.getAttr(node + '.' + candidate.attr)))
            _require(name != node and node in _aliases(name, role), 'NAME_CONFLICT')
            return name
    return _name(node)


def _uuid(c, node):
    values = c.ls(node, uuid=True)
    _require(values and len(values) == 1 and values[0], 'AMBIGUOUS_UUID')
    return values[0]


def _catalog(c, protected=None):
    defaults = set(c.ls(defaultNodes=True, long=True) or ())
    groups = {}
    markers = {role.marker: role for role in _ROLES}
    for node in c.ls(exactType='objectSet', long=True) or ():
        if node in defaults:
            continue
        role = markers.get(c.sets(node, query=True, text=True))
        if protected is not None:
            for candidate in _ROLES:
                if role is None or candidate == role:
                    protected[candidate].add(node)
        if role is None:
            continue
        uid = _uuid(c, node)
        _require(uid not in groups, 'AMBIGUOUS_UUID')
        groups[uid] = role, node
    return groups


def _ring(face, total):
    _require(type(face) is list and len(face) >= 3 and
             all(type(i) is int and 0 <= i < total for i in face) and
             len(set(face)) == len(face), 'INVALID_RING')
    i = face.index(min(face))
    return tuple(face[i:] + face[:i])


def _topology(total, faces):
    _require(type(total) is int and total > 0 and type(faces) is list and faces, 'BAD_TOPOLOGY')
    digest = hashlib.sha256(str(total).encode('ascii'))
    for face in faces:
        digest.update(str(_ring(face, total)).encode('ascii'))
    return digest.hexdigest()


class _Mesh:
    def __init__(self, fn):
        self.fn = fn
        counts, ids = fn.getVertices()
        self.faces = []
        offset = 0
        for n in counts:
            self.faces.append(list(ids[offset:offset + n]))
            offset += n
        self.signature = _topology(fn.numVertices, self.faces)
        self.limits = dict(POINT=fn.numVertices, EDGE=fn.numEdges, FACE=len(self.faces))
        self.edges = None

    def edge_map(self):
        if self.edges is None:
            mapping = {}
            for i in range(self.fn.numEdges):
                pair = tuple(sorted(self.fn.getEdgeVertices(i)))
                _require(pair not in mapping, 'AMBIGUOUS_EDGE')
                mapping[pair] = i
            expected = {tuple(sorted((v, f[j-1]))) for f in self.faces for j, v in enumerate(f)}
            _require(mapping.keys() == expected, 'UNSUPPORTED_EDGE')
            self.edges = mapping
        return self.edges


def _ordered(rows):
    return sorted(rows, key=lambda row: (row['id'], row['domain']))


def _check_domains(rows):
    _require(type(rows) is list and rows, 'EMPTY')
    _require(len({r['domain'] == 'OBJECT' for r in rows}) == 1, 'MIXED_DOMAINS')


class _Graph:
    def __init__(self, scene, nodes):
        self.scene = scene
        self.c = scene.c
        self.om = scene.om
        self.nodes = nodes
        self.paths = {}
        self.meshes = {}
        self.checked = {}
        for uid, (path, _, shape) in nodes.items():
            for key in (path, shape):
                if key:
                    _require(key not in self.paths, 'AMBIGUOUS_PATH')
                    self.paths[key] = uid

    def target(self, uid, component):
        _require(uid in self.nodes, 'UNKNOWN_NODE')
        path, kind, shape = self.nodes[uid]
        if uid not in self.checked:
            children = self.c.listRelatives(path, shapes=True, noIntermediate=True, fullPath=True) or []
            _require(self.c.nodeType(path) == 'transform' and children == ([shape] if shape else []),
                     'UNSUPPORTED_OBJECT')
            # A whole-object entry binds to a unique transform, never its shape.
            _require(not self.scene._dag(path).isInstanced() and
                     (kind == 'MESH' or not shape or not self.scene._dag(shape).isInstanced()), 'INSTANCE')
            self.checked[uid] = _uuid(self.c, path)
        if component:
            _require(shape and kind == 'MESH', 'NOT_MESH')
            if uid not in self.meshes:
                dag = self.scene._dag(shape)
                _require(not dag.isInstanced(), 'INSTANCE')
                self.meshes[uid] = _Mesh(self.om.MFnMesh(dag))
        return path, shape

    def members(self, node, role=_QUICK):
        om = self.om
        selection = om.MSelectionList()
        selection.add(node)
        fn = om.MFnSet(selection.getDependNode(0))
        flags = ('verticesOnlySet', 'edgesOnlySet', 'facetsOnlySet', 'editPointsOnlySet',
                 'renderableOnlySet', 'isLayer')
        _require(not any(self.c.getAttr(node + '.' + flag) for flag in flags), 'RESTRICTED_SET')
        members = fn.getMembers(False)
        domains = {om.MFn.kMeshVertComponent: 'POINT', om.MFn.kMeshEdgeComponent: 'EDGE',
                   om.MFn.kMeshPolygonComponent: 'FACE'}
        results = defaultdict(set)
        # One selection-list index may hold several component domains on
        # the same DAG path. getComponent(index) only exposes the first.
        iterator = om.MItSelectionList(members)
        while not iterator.isDone():
            _require(iterator.itemType() == om.MItSelectionList.kDagSelectionItem, 'NON_DAG_OR_PLUG')
            dag, component = iterator.getComponent()
            iterator.next()
            key = dag.fullPathName()
            uid = self.paths.get(key)
            whole = component.isNull()
            if role == _ISOLATE:
                _require(whole, 'OBJECT_ONLY')
                _require((uid, 'OBJECT') not in results, 'DUPLICATE_MEMBER')
            path, shape = self.target(uid, not whole)
            if whole:
                _require(path == key, 'SHAPE_OBJECT')
                results[uid, 'OBJECT'] = set()
                continue
            domain = domains.get(component.apiType())
            _require(shape == key and domain, 'UNSUPPORTED_COMPONENT')
            mesh = self.meshes[uid]
            part = om.MFnSingleIndexedComponent(component)
            limit = mesh.limits[domain]
            indices = range(limit) if part.isComplete else part.getElements()
            _require(len(indices) and all(0 <= j < limit for j in indices), 'OUT_OF_RANGE')
            if domain == 'EDGE':
                mesh.edge_map()
                indices = (tuple(sorted(mesh.fn.getEdgeVertices(j))) for j in indices)
            results[uid, domain].update(indices)
        rows = [dict(id=uid, domain=d, items=[list(x) if d == 'EDGE' else x for x in sorted(values)])
                for (uid, d), values in sorted(results.items())]
        _check_domains(rows)
        return rows

    def resolve(self, rows, proofs):
        _check_domains(rows)
        seen = set()
        targets = []
        for row in rows:
            uid, domain, items = row['id'], row['domain'], row['items']
            _require(set(row) == {'id', 'domain', 'items'} and type(items) is list and
                     (uid, domain) not in seen, 'BAD_ROW')
            seen.add((uid, domain))
            path, shape = self.target(uid, domain != 'OBJECT')
            self.scene._editable(path)
            if domain == 'OBJECT':
                _require(not items, 'OBJECT_INDICES')
                targets.append(path)
                continue
            self.scene._editable(shape)
            mesh = self.meshes[uid]
            _require(domain in _SEGMENT and items, 'BAD_DOMAIN')
            _require(uid in proofs and proofs[uid] == mesh.signature, 'TOPOLOGY_CHANGED')
            if domain == 'EDGE':
                edges = mesh.edge_map()
                _require(all(type(p) is list and len(p) == 2 and all(type(i) is int for i in p)
                             and tuple(p) in edges for p in items), 'BAD_EDGE')
                indices = [edges[tuple(p)] for p in items]
            else:
                _require(all(type(i) is int and 0 <= i < mesh.limits[domain] for i in items), 'BAD_INDEX')
                indices = items
            _require(all(a < b for a, b in zip(items, items[1:])), 'UNSORTED')
            targets.extend(f'{shape}.{_SEGMENT[domain]}[{i}]' for i in indices)
        return targets

    def snapshot(self, name, rows):
        stable = []
        for row in rows:
            uid = row['id']
            mesh = self.meshes[uid].signature if row['domain'] != 'OBJECT' else None
            stable.append(dict(row, id=self.checked[uid], topology=mesh))
        return name, _hash(_ordered(stable))


def read(scene, nodes, payload):
    graph = _Graph(scene, nodes)
    catalog = _catalog(scene.c)
    for role in _ROLES:
        groups, warnings = _read_role(graph, catalog, role)
        payload[role.key + 'Version'] = 1
        payload[role.key] = groups
        payload[role.key[:-1] + 'Warnings'] = warnings


def _read_role(graph, catalog, role):
    groups = []
    skipped = []

    def warn(uid, name, code):
        skipped.append(dict(id=uid, name=name, reason=code))
        graph.scene.warnings.add(f'[{role.key}:{code}] {name}')

    for uid, (kind, node) in catalog.items():
        if kind != role:
            continue
        try:
            name = _display(graph.c, node, role)
            rows = graph.members(node, role)
        except Unsupported as exc:
            warn(uid, node, str(exc))
        except (ValueError, TypeError, RuntimeError):
            warn(uid, node, 'UNSUPPORTED_MEMBER')
        else:
            groups.append(dict(id=uid, name=name, sourceName=name, sourceHash=_hash(rows), members=rows))
    counts = Counter(g['name'] for g in groups)
    for group in groups:
        if counts[group['name']] > 1:
            warn(group['id'], group['name'], 'NAME_CONFLICT')
    return [g for g in groups if counts[g['name']] == 1], skipped


def _proofs(data, patch):
    needed = {row['id'] for group in data['quickSets'] for row in group['members']
              if row['domain'] != 'OBJECT'}
    if not needed:
        return {}
    if patch:
        return {uid: _topology(item['total'], item['faces'])
                for uid, item in data.get('quickSetMeshes', {}).items() if uid in needed}
    return {n['id']: _topology(len(n['mesh']['vertices']), n['mesh']['faces'])
            for n in data['nodes'] if n['type'] == 'MESH' and n['id'] in needed}


def _writable(c, node):
    _require(not c.referenceQuery(node, isNodeReferenced=True) and
             not c.lockNode(node, query=True, lock=True)[0] and
             not c.listConnections(node, type='partition'), 'PROTECTED_SET')


def _alias_editable(c, node, role):
    # A valid display alias can also feed a user-authored dependency graph.
    # Removing the plug would silently sever those connections in the copy.
    plug = node + '.' + role.attr
    _require(c.getAttr(plug, type=True) == 'string' and not c.getAttr(plug, lock=True) and
             not c.listConnections(plug, source=True, destination=True, plugs=True),
             'PROTECTED_ALIAS')


def write(scene, nodes, data, *, patch):
    """Preflight before editing. Worker discards the entire temp scene on any error."""
    groups = []
    for role in _ROLES:
        version = role.key + 'Version'
        if version not in data and role.key not in data:
            continue
        _require(type(data.get(version)) is int and data[version] == 1
                 and type(data.get(role.key)) is list, 'BAD_VERSION')
        for group in data[role.key]:
            _require(isinstance(group, dict) and {'id', 'name', 'members'} <= group.keys(), 'BAD_GROUP')
            groups.append((role, group))
    if not groups:
        return {}
    c = scene.c
    graph = _Graph(scene, nodes)
    proofs = _proofs(data, patch) if data.get('quickSets') else {}
    protected = {role: set() for role in _ROLES}
    catalog = _catalog(c, protected)
    # maya_direct.patch applies object renames after resolving all old DAG paths.
    reserved = {n['name'] for n in data.get('nodes', ()) if patch and 'name' in n.get('changes', ())}
    existing = {}
    for uid, (role, node) in catalog.items():
        try:
            existing[uid] = _display(c, node, role)
        except (ValueError, TypeError, RuntimeError):
            # Preserve unrepresentable sets while barring updates to these IDs.
            continue
    labels = Counter((catalog[uid][0], name) for uid, name in existing.items())
    names, ids, destinations = set(), set(), set()
    plans = []
    origins = {}
    for role, group in groups:
        uid, name, rows = group['id'], _name(group['name']), group['members']
        _require(set(group) <= {'id', 'name', 'sourceName', 'sourceHash', 'members'}
                 and type(uid) is str and (role, name) not in names, 'BAD_GROUP')
        names.add((role, name))
        if role == _ISOLATE:
            _require(type(rows) is list and rows and all(
                isinstance(row, dict) and row.get('domain') == 'OBJECT' and row.get('items') == []
                and type(row.get('id')) is str and row['id'] for row in rows), 'OBJECT_ONLY')
        node = None
        previous = None
        if uid:
            _require(patch and uid in existing and uid not in ids, 'UNKNOWN_SET')
            ids.add(uid)
            origins[uid] = group.get('sourceHash')
            kind, node = catalog[uid]
            _require(kind == role, 'ROLE_CONFLICT')
            _writable(c, node)
            previous = graph.members(node, role)
            for item in previous:
                path, _, shape = nodes[item['id']]
                scene._editable(path)
                if item['domain'] != 'OBJECT':
                    scene._editable(shape)
            _require(existing[uid] == group.get('sourceName') and
                     _hash(previous) == group.get('sourceHash'), 'STALE_SET')
            if name != existing[uid]:
                _require(':' not in node and (not c.attributeQuery(role.attr, node=node, exists=True)
                         or existing[uid] != node), 'NAME_CONFLICT')
                if existing[uid] != node:
                    _alias_editable(c, node, role)
        else:
            _require(group.get('sourceName', '') == '' and group.get('sourceHash', '') == '', 'BAD_ORIGIN')
        _require(labels[role, name] == int(existing.get(uid) == name), 'NAME_CONFLICT')
        dest = node if node and existing[uid] == name else _destination(
            c, name, protected[role], reserved, destinations, role)
        destinations.add(dest)
        targets = graph.resolve(rows, proofs)
        plans.append((role, uid, node, name, dest, targets, previous != _ordered(rows), graph.snapshot(name, rows)))

    checks = {}
    for role, uid, node, name, dest, targets, replace, expected in plans:
        if node:
            _require(_uuid(c, node) == uid and c.sets(node, query=True, text=True) == role.marker, 'STALE_SET')
            _writable(c, node)
            _require(_display(c, node, role) == existing[uid] and
                     _hash(graph.members(node, role)) == origins[uid], 'STALE_SET')
            if dest != node:
                if existing[uid] != node:
                    _alias_editable(c, node, role)
                    c.deleteAttr(node + '.' + role.attr)
                _require(c.rename(node, dest) == dest, 'NAME_CONFLICT')
        else:
            _require(c.sets(empty=True, name=dest, text=role.marker) == dest, 'NAME_CONFLICT')
            uid = _uuid(c, dest)
        if dest != node and dest != name:
            c.addAttr(dest, longName=role.attr, dataType='string')
            c.setAttr(dest + '.' + role.attr, json.dumps(name, ensure_ascii=True), type='string')
        if replace:
            if node:
                c.sets(clear=dest)
            c.sets(targets, addElement=dest)
        _require(uid not in checks, 'AMBIGUOUS_UUID')
        checks[uid] = role.marker, expected
    verify(scene, nodes, checks)
    return checks


def verify(scene, nodes, checks):
    if not checks:
        return
    graph = _Graph(scene, nodes)
    catalog = _catalog(scene.c)
    for uid, (marker, expected) in checks.items():
        _require(uid in catalog, 'SET_LOST')
        role, node = catalog[uid]
        _require(role.marker == marker, 'ROLE_CONFLICT')
        rows = graph.members(node, role)
        _require(graph.snapshot(_display(scene.c, node, role), rows) == expected, 'SET_CHANGED')
