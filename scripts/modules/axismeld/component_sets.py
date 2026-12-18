# SPDX-FileCopyrightText: 2026 AxisMeld Authors
# SPDX-License-Identifier: GPL-2.0-or-later
"""Object-scoped component sets with mesh-local topology evidence."""
from collections import Counter, OrderedDict
import json
import sys

from . import component_evidence as evidence
from . import component_bend, component_bevel, component_cleanup, component_dissolve
from . import component_extrusion, component_local, component_merge
from . import component_tracking as tracking
from . import set_management as sets, set_origins


DIRECTORY = 'axismeld_component_sets'
FACE_DIRECTORY = 'axismeld_face_bookmarks'
MERGE_PROOF = 'axismeld_merge_proof'
_PREFIX = 'AMCS1:'  # Also checked by editmesh_undo.cc.
_PREFIXES = {DIRECTORY: _PREFIX, FACE_DIRECTORY: 'AMFB1:'}
_DOMAINS = ('POINT', 'EDGE', 'FACE')
_MODES = ('VERT', 'EDGE', 'FACE')


_KEEP = ('origin', 'group', 'copy')
_KNOWN = frozenset((*_KEEP, 'version', 'domain', 'total', 'count', 'digest', 'topology', 'owner', 'parts',
                    'shape', 'islands', 'witness', 'local', 'mergeCenter', 'mergeTriangle', 'storage', 'binding'))
_menu_cache = OrderedDict()


def clear_session():
    _menu_cache.clear()


def _read(owner, *, directory=DIRECTORY):
    return _decode(getattr(owner, directory, ''), directory=directory)


def _unique(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError
    return row


def _known(record):
    # Never normalize a newer or foreign payload by dropping unfamiliar data.
    def _require(ok):
        if not ok:
            raise sets.SetError('DATA')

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


def _decode(raw, *, directory=DIRECTORY):
    if raw == '':
        return []
    try:
        prefix = _PREFIXES[directory]
        if not isinstance(raw, str) or not raw.startswith(prefix):
            raise ValueError
        face = directory == FACE_DIRECTORY
        if face and len(raw.encode('utf8')) >= 4 * 1024 * 1024:
            raise ValueError
        items = json.loads(raw[len(prefix):], object_pairs_hook=_unique)
        if not isinstance(items, list) or (face and not 1 <= len(items) <= 8192):
            raise ValueError
        tokens, labels, keys = set(), set(), set()
        for item in items:
            token, name, slot, size, record = item
            if (not isinstance(item, list) or not sets.valid_token(token) or token in tokens or
                    sets.validate_name(name) != name or name in labels or
                    type(slot) is not int or type(size) is not int or not 0 <= slot < size or
                    not isinstance(record, dict) or ('copy' in record and not sets.valid_token(record['copy'])) or
                    ('origin' in record and not sets.valid_token(record['origin'])) or
                    ('group' in record and record['group'] != 'MIXED')):
                raise ValueError
            evidence.validate(token, record)
            if face:
                if record['domain'] != 'FACE' or 'group' in record:
                    raise ValueError
                _known(record)
            key = evidence.storage(token, record)
            if key in keys or key in tokens or token in keys:
                raise ValueError
            keys.add(key)
            labels.add(name)
            tokens.add(token)
        return items
    except (TypeError, ValueError, RecursionError):
        raise sets.SetError('DATA') from None


def _encode(items, *, directory=DIRECTORY):
    if not items:
        return ''
    raw = _PREFIXES[directory] + json.dumps(items, ensure_ascii=False, separators=(',', ':'))
    if directory == FACE_DIRECTORY:
        _decode(raw, directory=directory)
    return raw


def _identifiers(rows):
    # A relocated group may still borrow a point layer from an earlier group.
    for token, _, _, _, record in rows:
        yield token
        for key in ('storage', 'owner', 'origin', 'copy'):
            if key in record:
                yield record[key]


def _validate_pair(quick, faces):
    if quick and faces and not set(_identifiers(quick)).isdisjoint(_identifiers(faces)):
        raise sets.SetError('CONFLICT')


def _other_directory(owners, directory):
    # Shared users may be outside the active scene. Check before allocating
    # or discarding layers, including calls made by the relationship editor.
    users = set(owners)
    shared = {obj.data for obj in users if getattr(obj.data, 'users', 1) > 1}
    if shared:
        import bpy
        users.update(obj for obj in bpy.data.objects if obj.type == 'MESH' and obj.data in shared)
    if directory == DIRECTORY and not any(getattr(obj, FACE_DIRECTORY, '') for obj in users):
        return []
    peer = DIRECTORY if directory == FACE_DIRECTORY else FACE_DIRECTORY
    other = [item for obj in users for item in _read(obj, directory=peer)]
    if other:
        current = [item for obj in users for item in _read(obj, directory=directory)]
        _validate_pair(current, other)
    return other


def _owners(context):
    objects = tuple(obj for obj in context.objects_in_mode if obj.type == 'MESH')
    if not objects or context.mode != 'EDIT_MESH':
        raise sets.SetError('MISSING')
    if len({obj.data for obj in objects}) != len(objects):
        raise sets.SetError('AMBIGUOUS')
    return objects


def signature(context):
    """Bind a pending menu/dialog to the same edit session owners."""
    return ','.join(sorted(f'{obj.session_uid}/{obj.data.session_uid}' for obj in _owners(context)))


def _catalog(owners, *, directory=DIRECTORY):
    records, groups = {}, {}
    for owner in owners:
        records[owner] = _read(owner, directory=directory)
        for item in records[owner]:
            groups.setdefault(item[0], {})[owner] = item
    return records, groups


def _rows(groups):
    for token, parts in groups.items():
        _, name, _, _, record = next(iter(parts.values()))
        yield token, name, record.get('group', record['domain'])


def _labels(owner, *, directory=DIRECTORY):
    """Keep immutable menu headers only. Mutations and recall always parse the live directory."""
    raw = getattr(owner, directory, '')
    key = (directory, owner.session_uid)
    cached = _menu_cache.pop(key, None)
    if not raw:
        return ()
    # Non-BMP characters can make the in-memory string four times wider.
    key_text = raw if sys.getsizeof(raw) <= 16 * 1024 * 1024 else raw.encode('utf8')
    if cached and cached[0] == key_text:
        _menu_cache[key] = cached
        return cached[1]
    labels = tuple((token, name, record.get('group', record['domain']))
                   for token, name, _, _, record in _decode(raw, directory=directory))
    # A scene with many very large directories must not double its total storage.
    size = sys.getsizeof(key_text)
    if size <= 16 * 1024 * 1024 and len(labels) <= 8192:
        _menu_cache[key] = (key_text, labels, size)
        while (len(_menu_cache) > 32 or sum(len(v[1]) for v in _menu_cache.values()) > 8192 or
               sum(v[2] for v in _menu_cache.values()) > 16 * 1024 * 1024):
            _menu_cache.popitem(last=False)
    return labels


def _display(context, *, directory=DIRECTORY):
    records = {}
    owners = {}
    for obj in _owners(context):
        for row in _labels(obj, directory=directory):
            records.setdefault(row[0], row)
            owners.setdefault(row[0], []).append(obj)
    return list(records.values()), owners


def rows(context):
    # Drawing a menu must never enumerate vertices or touch the mesh.
    return _display(context)[0]


def menu_rows(context):
    """Only disambiguate labels that collide across different objects."""
    records, groups = _display(context)
    counts = Counter(row[1] for row in records)
    taken = set(counts)
    for token, name, domain in records:
        if counts[name] > 1:
            # A literal set name or another owner list may already spell this label.
            name += '  ·  ' + ', '.join(obj.name for obj in groups[token])
            base, index = name, 1
            while name in taken:
                index += 1
                name = f'{base} ({index})'
            taken.add(name)
        yield token, name, domain


def _membership_size(parts, token, *, reading=False, directory=DIRECTORY):
    """Count validated participants. A slot can have explicit editor-made copies."""
    import bpy
    _, label, _, total, first = next(iter(parts.values()))
    if directory == DIRECTORY and total == 1 and reading and len(parts) == 1 and 'copy' not in first:
        return 1, False  # Common case. A single legacy record stands on its own.
    slots, seen, copies = set(), set(), set()
    damaged = False
    count = 0
    for obj in bpy.data.objects:
        if ((directory == DIRECTORY and obj.library is not None) or obj.type != 'MESH' or
                token not in getattr(obj, directory, '')):
            continue
        item = parts.get(obj)
        if item is None:
            item = next((row for row in _read(obj, directory=directory) if row[0] == token), None)
        if item is None:
            continue
        _, name, slot, size, record = item
        occurrence = record.get('copy')
        if (name != label or size != total or (slot, occurrence) in seen or occurrence in copies or
                (directory == FACE_DIRECTORY and record.get('origin') != first.get('origin')) or
                record.get('group', record['domain']) != first.get('group', first['domain'])):
            damaged = True
        if occurrence:
            copies.add(occurrence)
        slots.add(slot)
        seen.add((slot, occurrence))
        count += 1
    if directory == DIRECTORY and total == 1 and not copies:
        # Preserve native data API copies: usable separately, ambiguous together.
        return 1, False
    if damaged or len(slots) != total:
        return 0, False
    return count, bool(copies)


def _broken(parts, token):
    return not _membership_size(parts, token)[0]


def needs_repair(context, token):
    parts = _catalog(_owners(context))[1].get(token)
    return bool(parts and _broken(parts, token))


def _group(groups, token, *, detach=False, reading=False, directory=DIRECTORY):
    if token not in groups:
        raise sets.SetError('MISSING')
    parts = groups[token]
    total, copied = _membership_size(parts, token, reading=reading, directory=directory)
    if not total:
        if detach:
            return parts
        raise sets.SetError('BROKEN')
    if detach:
        raise sets.SetError('MISSING')
    if len(parts) > total:
        raise sets.SetError('COPIES')
    # Read only the objects currently in edit mode. Mutations and exports
    # must still account for every participant, including hidden copies.
    if len(parts) < total and not (reading and copied):
        raise sets.SetError('PARTIAL')
    return parts


def _elements(bm, domain):
    return (bm.verts, bm.edges, bm.faces)[_DOMAINS.index(domain)]


def _flush(mesh):
    import bmesh
    bmesh.update_edit_mesh(mesh, loop_triangles=False, destructive=False)


def _proof(mesh):
    """Read the most recent operation from Mesh, separately from any Object's directory."""
    text = getattr(mesh, MERGE_PROOF, '')
    if not text.startswith('AMMP1:') or len(text) > 4095:
        return None
    loss, sep, values = text[6:].partition(':')
    entries = values.split(',')
    if not sep or loss not in ('0', '1', '2') or not 1 <= len(entries) <= 64:
        return None
    previous, codes = '', {}
    for entry in entries:
        fields = entry.split('/')
        if len(fields) != 3:
            return None
        owner, a, b = fields
        if (not sets.valid_token(owner) or owner <= previous or a == b or
                any(not (s.isascii() and s.isdecimal() and len(s) <= 8 and str(int(s)) == s and
                         int(s) < 1 << 24) for s in (a, b))):
            return None
        codes[owner] = (int(a), int(b))
        previous = owner
    return int(loss), codes


def _bound_record(mesh, bm, token, record):
    # A mesh can be linked to another object after two identical-looking merges in opposite
    # orders. The object's note alone cannot say which edit actually produced this mesh.
    if 'mergeCenter' not in record and 'mergeTriangle' not in record:
        return record
    proof = _proof(mesh)
    if proof is not None:
        lost, codes = proof
        key = 'mergeTriangle' if lost else 'mergeCenter'
        note = record.get(key)
        if (('mergeTriangle' in record) != ('mergeCenter' in record) and
                record.get('witness') == len(bm.faces) + lost and isinstance(note, list) and
                len(note) == 4 and codes.get(record.get('owner', token)) == tuple(note[1:3])):
            return record
    # Keep independent evidence usable, e.g. a distant edge with intact parents.
    return {k: v for k, v in record.items() if k not in {'mergeCenter', 'mergeTriangle'}}


def _resolve(bm, token, record, *, mesh=None, batch=None):
    try:
        return evidence.resolve(bm, token, record, batch=batch)
    except tracking.TrackingError as exc:
        # A bad binding must never enter the ancestry fallbacks. Those
        # resolvers expect an ordinary physical record and validate it again.
        if 'storage' in record or 'binding' in record:
            evidence.validate(token, record)
            token = record['storage']
            record = {k: v for k, v in record.items() if k not in {'storage', 'binding'}}
        if str(exc) == 'BOUNDARY' and len(bm.verts) == record.get('total', 0) + 6:
            try:
                return component_bevel.resolve(bm, token, record)
            except tracking.TrackingError:
                pass
        if str(exc) == 'IDENTITY':
            # Each bent chain adds one face. Adjacent chains can share split points.
            shape = record.get('shape')
            added = len(bm.verts) - record.get('total', 0)
            cuts = len(bm.faces) - shape[1] if shape else 0
            if 1 <= cuts <= added - 2 and len(bm.edges) == shape[0] + added + cuts:
                try:
                    return component_bend.resolve(bm, token, record)
                except tracking.TrackingError:
                    pass
            try:
                return component_extrusion.resolve(bm, token, record)
            except tracking.TrackingError:
                pass
        if str(exc) == 'ORIGINS' and 'witness' in record and len(bm.verts) == record.get('total'):
            try:
                return component_dissolve.resolve(bm, token, record)
            except tracking.TrackingError:
                pass
        if str(exc) in {'IDENTITY', 'DATA', 'LAYER', 'ORIGINS'}:
            if len(bm.verts) + 1 == record.get('total'):
                try:
                    bound = _bound_record(mesh, bm, token, record)
                    return component_merge.resolve(bm, token, bound, inherit=True)
                except tracking.TrackingError:
                    pass
            try:
                return component_local.resolve(bm, token, record)
            except tracking.TrackingError:
                pass
        raise sets.SetError('TOPOLOGY') from None


def _meshes(objects):
    # Hold one Python wrapper per edit mesh only for the duration of this
    # operation. Repeatedly freeing it rebuilds per-element Python mappings.
    import bmesh
    return {obj.data: bmesh.from_edit_mesh(obj.data) for obj in objects}


def _visible(bm, members):
    visible = {}
    missed = 0
    for domain, indices in members.items():
        flags = _point_visibility(bm) if domain == 'POINT' else None
        if flags is not None:
            selected = [i for i in indices if flags[i]]
        else:
            elements = _elements(bm, domain)
            elements.ensure_lookup_table()
            selected = [i for i in indices if not elements[i].hide]
        if selected:
            visible[domain] = selected
        missed += len(indices) - len(selected)
    return visible, missed


def _select(obj, bm, domains, members):
    bm.select_mode = {_MODES[_DOMAINS.index(domain)] for domain in domains}
    bm.select_history.clear()
    bm.faces.active = None
    if (domains == {'POINT'} and members.keys() <= domains and
            _select_points(bm, members.get('POINT', []))):
        bm.select_flush_mode()
        _flush(obj.data)
        return
    # Vertex-mode flush derives every edge and face flag from the vertices.
    # Touching the other domains here allocates their Python wrapper layers.
    clear = (bm.verts,) if domains == {'POINT'} else (bm.faces, bm.edges, bm.verts)
    for seq in clear:
        for elem in seq:
            if elem.select:
                elem.select_set(False)
    for domain in _DOMAINS:
        if domain not in members:
            continue
        seq = _elements(bm, domain)
        seq.ensure_lookup_table()
        for i in members[domain]:
            seq[i].select_set(True)
        last = seq[members[domain][-1]]
        bm.select_history.add(last)
        if domain == 'FACE':
            bm.faces.active = last
    bm.select_flush_mode()
    _flush(obj.data)


def recall(context, token, *, member=''):
    owners = _owners(context)
    parts = _group(_catalog(owners)[1], token, reading=True)
    meshes = _meshes(owners)
    visible, domains = {}, set()
    missed = 0
    # Verify every participant before changing selection mode, history, or any flags.
    for obj, item in parts.items():
        members = _resolve(meshes[obj.data], token, item[4], mesh=obj.data)
        if member:
            members = {kind: indices for kind, indices in members.items() if sets.member_key(obj, kind) == member}
        domains.update(members)
        visible[obj], hidden = _visible(meshes[obj.data], members)
        missed += hidden
    if member and not domains:
        raise sets.SetError('MISSING')
    if not any(visible.values()):
        raise sets.SetError('UNAVAILABLE')

    context.tool_settings.mesh_select_mode = tuple(d in domains for d in _DOMAINS)
    for obj in owners:
        _select(obj, meshes[obj.data], domains, visible.get(obj, {}))
    return missed


def _point_flags(bm, method):
    read = getattr(bm, method, None)
    if read is None or not 100_000 <= len(bm.verts) <= 1_000_000:
        return None
    raw = read()
    if (type(raw) is not bytes or len(raw) != len(bm.verts) or
            raw.count(0) + raw.count(1) != len(raw)):
        return None
    return raw


def _point_visibility(bm):
    return _point_flags(bm, '_axm_point_visibility_v1')


def _select_points(bm, indices):
    write = getattr(bm, '_axm_select_points_v1', None)
    return (write is not None and 100_000 <= len(bm.verts) <= 1_000_000 and
            write(indices) is True)


def _point_selection(bm):
    """Return iterator positions, or None when the optional native read is unavailable."""
    raw = _point_flags(bm, '_axm_point_selection_v1')
    if raw is None:
        return None
    try:
        import numpy as np
    except ImportError:
        return [i for i, flag in enumerate(raw) if flag]
    return np.flatnonzero(np.frombuffer(raw, dtype=np.uint8)).tolist()


def _independent(bm, modes):
    if modes == (True, False, False):
        indices = _point_selection(bm)
        if indices is not None:
            return {'POINT': indices} if indices else {}
    # A selected face selects its boundary in Blender. A selected edge also
    # selects its two endpoints. Store these only in the highest enabled domain.
    _, edges, faces = modes
    result = {}
    for enabled, domain in zip(modes, _DOMAINS):
        if not enabled:
            continue
        indices = []
        for i, elem in enumerate(_elements(bm, domain)):
            if not elem.select or elem.hide:
                continue
            if domain != 'FACE' and faces and any(f.select and not f.hide for f in elem.link_faces):
                continue
            if domain == 'POINT' and edges and any(e.select and not e.hide for e in elem.link_edges):
                continue
            indices.append(i)
        if indices:
            result[domain] = indices
    return result


def _selection(context, owners, meshes):
    modes = tuple(context.tool_settings.mesh_select_mode)
    selected = {}
    for obj in owners:
        parts = _independent(meshes[obj.data], modes)
        if parts:
            selected[obj] = parts
    if not selected:
        raise sets.SetError('COMPONENT_EMPTY')
    return selected


def members(context, token):
    """Read all verified members, including hidden ones, without changing selection."""
    parts = _group(_catalog(_owners(context))[1], token, reading=True)
    return _members(parts, token, _meshes(parts))


def details(context, token):
    """Aggregate visibility while the same BMesh wrappers are still alive."""
    parts = _group(_catalog(_owners(context))[1], token, reading=True)
    meshes = _meshes(parts)
    return [(obj, domains, _visible(meshes[obj.data], domains)[0])
            for obj, domains in _members(parts, token, meshes).items()]


def _members(parts, token, meshes):
    return {obj: _resolve(meshes[obj.data], token, item[4], mesh=obj.data)
            for obj, item in sorted(parts.items(), key=lambda pair: pair[1][2])}


def _combine(previous, selected, action):
    result = {}
    changed = False
    for obj in dict.fromkeys((*previous, *selected)):
        domains = {}
        for domain in _DOMAINS:
            old = previous.get(obj, {}).get(domain, ())
            delta = selected.get(obj, {}).get(domain, ())
            indices = sets.combine(old, delta, action) if delta else old
            if indices:
                domains[domain] = indices
            # Each operation only adds or only removes members.
            changed |= len(old) != len(indices)
        if domains:
            result[obj] = domains
    if not result:
        raise sets.SetError('LAST')
    return result if changed else None


def _references(items):
    return {name for token, _, _, _, record in items for name in evidence.layers(token, record)}


def _edit_aliases(context, records, parts, token, *, directory=DIRECTORY):
    """Include proven selected copies sharing one edit-mode representative.

    Only expand an existing editable group. The global membership check still
    rejects hidden or missing participants, duplicate IDs and damaged groups.
    """
    by_mesh = {obj.data: obj for obj in parts if obj.data.users > 1}
    aliases = {}
    if not by_mesh:
        return aliases
    selected = set(context.selected_objects)
    for obj in selected:
        if obj.type != 'MESH' or obj in records:
            continue
        owner = by_mesh.get(obj.data)
        if owner is None or token not in getattr(obj, directory, ''):
            continue
        rows = _read(obj, directory=directory)
        item = next((row for row in rows if row[0] == token), None)
        if item is None:
            continue
        source = parts[owner]
        if 'copy' not in item[4] and 'copy' not in source[4]:
            raise sets.SetError('COPIES')
        if (item[:4] != source[:4] or
                {k: v for k, v in item[4].items() if k != 'copy'} !=
                {k: v for k, v in source[4].items() if k != 'copy'}):
            raise sets.SetError('BROKEN')
        if owner not in selected or obj.mode != 'OBJECT':
            raise sets.SetError('PARTIAL')
        for participant in (owner, obj):
            if (not participant.select_get(view_layer=context.view_layer) or
                    not participant.visible_get(view_layer=context.view_layer)):
                raise sets.SetError('PARTIAL')
            if not sets.writable(participant) or not sets.writable(participant.data):
                raise sets.SetError('READ_ONLY')
        records[obj] = rows
        parts[obj] = item
        aliases[obj] = owner
    return aliases


def _discarded(parts, records, meshes, *, directory=DIRECTORY):
    """Remove unused layers, including an orphaned base owned by an older generation."""
    import bpy
    discard = {}
    # The removed group has identical evidence on its selected aliases,
    # but other groups on the same mesh may differ between directories.
    removed, retained = {}, {}
    for obj, item in parts.items():
        removed.setdefault(obj.data, item)
        retained.setdefault(obj.data, set()).update(_references(records[obj]))
    for mesh, item in removed.items():
        names = evidence.layers(item[0], item[4]) - retained[mesh]
        if names:
            strict = directory == FACE_DIRECTORY or 'storage' in item[4]
            bm = meshes[mesh]
            if strict or component_cleanup.same_layout(bm, item[4]):
                # A user may have recreated just one attribute with its old name.
                try:
                    _resolve(bm, item[0], item[4], mesh=mesh)
                except ValueError:
                    if directory == FACE_DIRECTORY:
                        continue
                    if 'storage' in item[4]:
                        names = component_cleanup.surviving(bm, names, item[4])
                    else:
                        names -= component_cleanup.unconfirmed(bm, names, item[0], item[4])
            keep = component_cleanup.protected(meshes[mesh], names, [(item[0], item[4])], verified=True)
            discard[mesh] = names - keep
    shared = {mesh for mesh in discard if mesh.users > 1}
    if shared:
        # Local, linked, overridden, and off-scene users can still share mesh data.
        for obj in bpy.data.objects:
            if obj not in parts and obj.type == 'MESH' and obj.data in shared:
                discard[obj.data] -= _references(_read(obj, directory=directory))
    return {mesh: names for mesh, names in discard.items() if names}


class CleanupWarning(RuntimeError):
    """The directory was committed. A caller must still create an undo step."""
    def __init__(self, token):
        super().__init__('CLEANUP')
        self.token = token


def _finish(changes, active, meshes, *, live=None):
    clean = True
    for mesh, name in active.items():
        try:
            if changes.get(mesh):
                names = changes[mesh]
                if live is not None and live.get(mesh):
                    # A callback may have replaced an attribute during publication.
                    claimed = live[mesh]
                    lost = claimed - component_cleanup.live(meshes[mesh], claimed)
                    if lost:
                        clean = False
                        names = names - lost
                if names and not evidence.remove(meshes[mesh], names):
                    clean = False
        except (ReferenceError, RuntimeError, TypeError, ValueError):
            clean = False
        try:
            if name:
                # Adding a layer on an earlier domain shifts the active custom
                # attribute index. The previously captured RNA pointer is stale.
                attrs = mesh.attributes
                target = attrs.get(name)
                if target and attrs.active != target:
                    attrs.active = target
            _flush(mesh)
        except (AttributeError, ReferenceError, RuntimeError, TypeError, ValueError):
            clean = False
    return clean


def _commit(records, parts, selected, name, meshes, *, directory=DIRECTORY):
    other = _other_directory(parts.keys() | selected.keys(), directory)
    token = sets.new_token()
    if token in _identifiers(other):
        raise sets.SetError('CONFLICT')
    if (any(token == item[0] for item in parts.values()) or
            any(token == item[0] for items in records.values() for item in items)):
        raise sets.SetError('DATA')
    origin = set_origins.component(parts) if selected else ''
    mixed = len({d for members in selected.values() for d in members}) > 1
    # Compact surviving roles, not individual occurrences. New owners
    # introduced by an explicit ADD/UPDATE start distinct roles.
    slots = {}
    for obj in selected:
        role = parts[obj][2] if obj in parts else obj
        slots.setdefault(role, len(slots))
    staged, captured = {}, {}
    active = {mesh: getattr(mesh.attributes.active, 'name', None)
              for mesh in {obj.data for obj in parts.keys() | selected.keys()}}
    try:
        for obj, members in selected.items():
            if obj.data in captured:
                if captured[obj.data][0] != members:
                    raise sets.SetError('AMBIGUOUS')
                continue
            bm = meshes[obj.data]
            candidates = ((item[0], item[4]) for item in records[obj])
            record = evidence.capture(bm, token, members, candidates)
            # A borrowed point layer was present before this operation. Only
            # newly allocated layers can be rolled back here.
            staged[obj.data] = evidence.layers(token, record) - _references(records[obj])
            component_local.stamp(bm, token, record, members)
            if origin:
                record['origin'] = origin
            if mixed:
                record['group'] = 'MIXED'
            if directory == FACE_DIRECTORY:
                expected = {kind: tuple(sorted(indices)) for kind, indices in members.items()}
                if _resolve(bm, token, record, mesh=obj.data) != expected:
                    raise sets.SetError('DATA')
            captured[obj.data] = members, record
        for obj in selected:
            role = parts[obj][2] if obj in parts else obj
            record = captured[obj.data][1].copy()
            if obj in parts and 'copy' in parts[obj][4]:
                record['copy'] = parts[obj][4]['copy']
            records[obj].append([token, name, slots[role], len(slots), record])
        discard = _discarded(parts, records, meshes, directory=directory)
        live = {mesh: component_cleanup.live(meshes[mesh], names) for mesh, names in discard.items()}
        changes = [(obj, directory, _encode(records[obj], directory=directory))
                   for obj in parts.keys() | selected.keys()]
        for obj, old in parts.items():
            if (obj.data.users == 1 and ('mergeCenter' in old[4] or 'mergeTriangle' in old[4]) and
                    not any('mergeCenter' in r[4] or 'mergeTriangle' in r[4] for r in records[obj]) and
                    not any('mergeCenter' in r[4] or 'mergeTriangle' in r[4] for r in other) and
                    _proof(obj.data) is not None):
                changes.append((obj.data, MERGE_PROOF, ''))
        sets.publish(changes, staged=staged)
    except Exception:
        _finish(staged, active, meshes)
        raise
    if not _finish(discard, active, meshes, live=live):
        raise CleanupWarning(token)
    return token


def edit(context, action, *, name='', token=''):
    return _edit(context, action, name=name, token=token, directory=DIRECTORY)


def _mask_selection(owner, bm, indices):
    if type(indices) is not tuple:
        raise sets.SetError('DATA')
    if not indices:
        raise sets.SetError('COMPONENT_EMPTY')
    faces = bm.faces
    if (len(indices) > len(faces) or any(type(i) is not int or not 0 <= i < len(faces) for i in indices)
            or len(set(indices)) != len(indices)):
        raise sets.SetError('DATA')
    faces.ensure_lookup_table()
    if any(faces[i].hide for i in indices):
        raise sets.SetError('UNAVAILABLE')
    return {owner: {'FACE': tuple(sorted(indices))}}


def _edit(context, action, *, name, token, directory, visible_faces=None):
    if action not in {'CREATE', 'UPDATE', 'DELETE', 'RENAME', 'DETACH', 'ADD', 'REMOVE'}:
        raise sets.SetError('DATA')
    owners = _owners(context)
    if visible_faces is not None:
        if directory != FACE_DIRECTORY or action not in {'CREATE', 'UPDATE'}:
            raise sets.SetError('DATA')
        owner = owners[0]
        mesh = owner.data
        if (len(owners) != 1 or owner != context.active_object or owner != context.edit_object or
                owner.mode != 'EDIT' or not mesh.is_editmode or owner.is_evaluated or mesh.is_evaluated or
                mesh.users != 1):
            raise sets.SetError('AMBIGUOUS')
        if not sets.writable(owner) or not sets.writable(mesh):
            raise sets.SetError('READ_ONLY')
    records, groups = _catalog(owners, directory=directory)
    aliases = {}
    if action not in {'CREATE', 'DETACH'} and token in groups:
        aliases = _edit_aliases(context, records, groups[token], token, directory=directory)
    parts = {} if action == 'CREATE' else _group(groups, token, detach=action == 'DETACH', directory=directory)
    if action in {'CREATE', 'RENAME'}:
        name = sets.unique_name((row for row in _rows(groups) if not parts or row[0] != token), name)
    elif action in {'UPDATE', 'ADD', 'REMOVE'}:
        name = next(iter(parts.values()))[1]

    saving = action in {'CREATE', 'UPDATE', 'ADD', 'REMOVE'}
    meshes = _meshes(owners if saving else parts.keys() - aliases.keys()) if action != 'RENAME' else {}
    if visible_faces is not None:
        selected = _mask_selection(owner, meshes[mesh], visible_faces)
    else:
        selected = _selection(context, owners, meshes) if saving else {}
    if action in {'ADD', 'REMOVE'}:
        primary = {obj: item for obj, item in parts.items() if obj not in aliases}
        selected = _combine(_members(primary, token, meshes), selected, action)
        if selected is None:
            return token
    for obj, owner in aliases.items():
        if owner in selected:
            selected[obj] = selected[owner]
    for obj in selected:
        if any((action == 'CREATE' or item[0] != token) and item[1] == name for item in records[obj]):
            raise sets.SetError('DUPLICATE')
    if any(not sets.writable(obj) or not sets.writable(obj.data) for obj in parts.keys() | selected.keys()):
        raise sets.SetError('READ_ONLY')

    if directory == FACE_DIRECTORY and action in {'ADD', 'UPDATE'}:
        from . import face_bookmarks
        face_bookmarks._check_new_scenes(parts, selected, name)

    if action == 'RENAME':
        _other_directory(parts, directory)
        for item in parts.values():
            item[1] = name
        sets.replace((obj, directory, _encode(records[obj], directory=directory)) for obj in parts)
        return
    for obj, item in parts.items():
        records[obj].remove(item)
    return _commit(records, parts, selected, name, meshes, directory=directory)
